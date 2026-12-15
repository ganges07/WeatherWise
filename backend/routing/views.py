
from datetime import datetime, timezone
import math
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from rest_framework.exceptions import APIException

from .services import geocode_address, generate_route_candidates
from .route_utils import generate_checkpoints, generate_route_segments
from .weather_services import (
    WeatherProviderRateLimitError,
    fetch_checkpoint_weather,
)
from .route_risk import calculate_route_risk
from .recommendation import recommend_best_route


@api_view(["GET"])
def health_check(request):
    return Response(
        {
            "success": True,
            "message": "WeatherWise API is running successfully.",
            "application": "WeatherWise",
            "version": "1.0.0",
            "status": "healthy",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
def generate_routes(request):

    origin_address = request.data.get("origin")
    destination_address = request.data.get("destination")
    departure_time = request.data.get("departure_time")
    if departure_time is None:
        departure_time = request.data.get("departure_datetime")
    load_weight = request.data.get("load_weight")
    checkpoint_interval = request.data.get("checkpoint_interval", 25)
    departure_timezone = request.data.get(
        "departure_timezone",
        settings.TIME_ZONE,
    )

    # Validate required inputs.
    if not origin_address or not destination_address:
        return Response(
            {
                "success": False,
                "message": "Origin and destination are required.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not isinstance(origin_address, str) or not origin_address.strip():
        return Response(
            {
                "success": False,
                "message": "Origin must be a non-empty address.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not isinstance(destination_address, str) or not destination_address.strip():
        return Response(
            {
                "success": False,
                "message": "Destination must be a non-empty address.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not departure_time or load_weight is None:
        return Response(
            {
                "success": False,
                "message": "Departure time and load weight are required.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Validate departure time.
    try:
        departure = datetime.fromisoformat(departure_time)

        if departure.tzinfo is not None:
            raise ValueError("Use a local timezone-naive departure time.")

    except (ValueError, TypeError):
        return Response(
            {
                "success": False,
                "message": (
                    "Invalid departure time. Use YYYY-MM-DDTHH:MM format."
                ),
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        ZoneInfo(departure_timezone)
    except (TypeError, ZoneInfoNotFoundError):
        return Response(
            {
                "success": False,
                "message": "Departure timezone must be a valid IANA timezone.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Validate load weight.
    try:
        load_weight = float(load_weight)

        if not math.isfinite(load_weight) or load_weight <= 0:
            raise ValueError

    except (ValueError, TypeError):
        return Response(
            {
                "success": False,
                "message": "Load weight must be a positive number.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Validate checkpoint interval.
    try:
        checkpoint_interval = int(checkpoint_interval)

        if (
            isinstance(request.data.get("checkpoint_interval"), float)
            and not request.data.get("checkpoint_interval").is_integer()
        ) or checkpoint_interval not in [10, 25, 50]:
            raise ValueError

    except (ValueError, TypeError):
        return Response(
            {
                "success": False,
                "message": "Checkpoint interval must be 10, 25, or 50 miles.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        # Step 1: Convert addresses into coordinates.
        origin = geocode_address(origin_address)
        destination = geocode_address(destination_address)

        # Step 2: Generate alternative truck routes.
        routes = generate_route_candidates(origin, destination)

        if not routes:
            return Response(
                {
                    "success": False,
                    "message": "No truck routes could be generated.",
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        if len(routes) < 3:
            return Response(
                {
                    "success": False,
                    "message": (
                        "Geoapify returned fewer than three distinct truck "
                        "routes for this journey. Try different locations."
                    ),
                    "route_count": len(routes),
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        route_checkpoints = []

        # Step 3: Prepare checkpoints for all route options.
        for route in routes:
            checkpoints = generate_checkpoints(
                route["geometry"],
                route["duration_seconds"],
                checkpoint_interval,
                route_distance_miles=route["distance_miles"],
            )
            route["risk_segments"] = generate_route_segments(
                route["geometry"],
                checkpoints,
            )
            route_checkpoints.append(checkpoints)

        all_checkpoints = [
            checkpoint
            for checkpoints in route_checkpoints
            for checkpoint in checkpoints
        ]
        all_weather_checkpoints = fetch_checkpoint_weather(
            all_checkpoints,
            departure_time,
            load_weight,
            departure_timezone,
        )

        analyzed_routes = []
        weather_offset = 0

        # Step 4: Calculate weather and load risks for each route.
        for route, checkpoints in zip(routes, route_checkpoints):
            weather_end = weather_offset + len(checkpoints)
            weather_checkpoints = all_weather_checkpoints[
                weather_offset:weather_end
            ]
            weather_offset = weather_end
            risk_analysis = calculate_route_risk(
                weather_checkpoints,
                load_weight,
            )

            route["checkpoints"] = risk_analysis["checkpoints"]
            route["risk_analysis"] = {
                "total_distance_miles": risk_analysis["total_distance_miles"],
                "risk_miles": risk_analysis["risk_miles"],
                "average_risk_score": risk_analysis["average_risk_score"],
                "route_status": risk_analysis["route_status"],
                "is_no_travel": risk_analysis["is_no_travel"],
                "is_available": risk_analysis["is_available"],
                "forecast_hourly": risk_analysis["forecast_hourly"],
            }

            analyzed_routes.append(route)

        # Step 5: Compare routes and recommend the safest option.
        recommendation = recommend_best_route(analyzed_routes)

        return Response(
            {
                "success": True,
                "origin": origin,
                "destination": destination,
                "departure_time": departure_time,
                "departure_timezone": departure_timezone,
                "load_weight": load_weight,
                "checkpoint_interval_miles": checkpoint_interval,
                "route_count": len(analyzed_routes),
                "routes": analyzed_routes,
                "recommendation": recommendation,
                "message": (
                    "Weather-aware route analysis completed successfully."
                ),
            },
            status=status.HTTP_200_OK,
        )

    except APIException as error:
        response_status = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if isinstance(error, WeatherProviderRateLimitError)
            else status.HTTP_502_BAD_GATEWAY
        )
        return Response(
            {
                "success": False,
                "message": str(error.detail),
            },
            status=response_status,
        )

    except (ValueError, KeyError) as error:
        return Response(
            {
                "success": False,
                "message": str(error),
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
