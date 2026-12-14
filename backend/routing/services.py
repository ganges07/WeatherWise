
import math

import requests
from django.conf import settings
from rest_framework.exceptions import APIException


GEOAPIFY_BASE_URL = "https://api.geoapify.com/v1"


def get_api_key():
    api_key = settings.GEOAPIFY_API_KEY

    if not api_key:
        raise APIException("Geoapify API key is not configured.")

    return api_key


def geocode_address(address):
    if not isinstance(address, str) or not address.strip():
        raise APIException("A valid address is required.")

    try:
        response = requests.get(
            f"{GEOAPIFY_BASE_URL}/geocode/search",
            params={
                "text": address.strip(),
                "format": "json",
                "limit": 5,
                "apiKey": get_api_key(),
            },
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()

    except requests.RequestException:
        raise APIException("Unable to contact the geocoding service.")

    results = data.get("results", [])

    if not results:
        raise APIException(
            f"Location not found: {address}. Check the spelling or add the "
            "city, state, and country."
        )

    location = results[0]
    if (
        location.get("result_type") in {"county", "district", "state"}
        and not location.get("city")
    ):
        location_name = (location.get("name") or "").casefold()
        matching_city = None
        if location_name:
            matching_city = next(
                (
                    result
                    for result in results[1:]
                    if result.get("result_type") in {"city", "town", "village"}
                    and (result.get("name") or "").casefold() == location_name
                ),
                None,
            )
        if matching_city:
            location = matching_city

    return {
        "latitude": location["lat"],
        "longitude": location["lon"],
        "formatted": location.get("formatted", address),
    }


def calculate_route(origin, destination, route_type="balanced", avoid=None):
    allowed_types = ["balanced", "short", "less_maneuvers"]

    if route_type not in allowed_types:
        raise APIException("Invalid route preference.")

    params = {
        "waypoints": (
            f"{origin['latitude']},{origin['longitude']}|"
            f"{destination['latitude']},{destination['longitude']}"
        ),
        "mode": "truck",
        "type": route_type,
        "format": "geojson",
        "units": "imperial",
        "apiKey": get_api_key(),
    }

    if avoid:
        params["avoid"] = avoid

    try:
        response = requests.get(
            f"{GEOAPIFY_BASE_URL}/routing",
            params=params,
            timeout=25,
        )
        response.raise_for_status()
        data = response.json()

    except requests.HTTPError as error:
        response = error.response
        status_code = response.status_code if response is not None else None
        provider_message = ""
        if response is not None:
            try:
                provider_message = str(response.json().get("message", ""))
            except (ValueError, AttributeError):
                pass

        if "No suitable edges near location" in provider_message:
            raise APIException(
                "Geoapify could not find a truck-route road near one of the "
                "selected locations. Add the city, state, and country to "
                "clarify the address."
            )
        if status_code == 429:
            raise APIException(
                "Geoapify's routing limit was reached. Please try again later."
            )
        if status_code in {401, 403}:
            raise APIException(
                "Geoapify rejected the configured API key. Check the "
                "backend configuration."
            )
        raise APIException(
            f"Geoapify could not calculate this truck route "
            f"(HTTP {status_code or 'unknown'})."
        )

    except requests.RequestException:
        raise APIException("Unable to calculate the truck route.")

    features = data.get("features", [])

    if not features:
        raise APIException("No route was returned by Geoapify.")

    feature = features[0]
    properties = feature.get("properties", {})
    distance_miles = properties.get("distance")
    duration_seconds = properties.get("time")

    try:
        distance_miles = float(distance_miles)
        duration_seconds = float(duration_seconds)
    except (TypeError, ValueError):
        raise APIException(
            "Geoapify returned a route without valid distance and duration."
        )

    if (
        not math.isfinite(distance_miles)
        or distance_miles <= 0
        or not math.isfinite(duration_seconds)
        or duration_seconds <= 0
    ):
        raise APIException(
            "Geoapify returned a route without valid distance and duration."
        )

    legs = []

    for leg in properties.get("legs", []):
        steps = []

        for step in leg.get("steps", []):
            instruction = step.get("instruction", {})
            text = instruction.get("text") if isinstance(instruction, dict) else None

            if text:
                route_step = {
                    "instruction": text,
                    "distance_miles": step.get("distance"),
                    "duration_seconds": step.get("time"),
                }
                if step.get("road_name"):
                    route_step["road_name"] = step["road_name"]
                steps.append(route_step)

        legs.append({
            "distance_miles": leg.get("distance"),
            "duration_seconds": leg.get("time"),
            "steps": steps,
        })

    return {
        "distance_miles": distance_miles,
        "duration_seconds": duration_seconds,
        "geometry": feature.get("geometry"),
        "legs": legs,
        "route_type": route_type,
        "avoid": avoid,
    }


def get_geometry_key(geometry):
    if not geometry:
        return None

    coordinates = geometry.get("coordinates", [])

    def normalize_points(points):
        return tuple(
            (round(point[0], 5), round(point[1], 5))
            for point in points
        )

    if geometry.get("type") == "LineString":
        return normalize_points(coordinates)

    if geometry.get("type") == "MultiLineString":
        return tuple(
            normalize_points(line)
            for line in coordinates
        )

    return None


def generate_route_candidates(origin, destination):
    candidates = [
        ("balanced", None),
        ("short", None),
        ("less_maneuvers", None),
        ("balanced", "tolls"),
        ("balanced", "highways"),
    ]

    routes = []
    seen_geometries = set()

    for route_type, avoid in candidates:
        try:
            route = calculate_route(
                origin,
                destination,
                route_type=route_type,
                avoid=avoid,
            )
        except APIException:
            if not routes:
                raise
            continue

        geometry_key = get_geometry_key(route.get("geometry"))

        if not geometry_key or geometry_key in seen_geometries:
            continue

        seen_geometries.add(geometry_key)

        route["route_id"] = f"route_{len(routes) + 1}"

        if avoid:
            route["label"] = f"Avoid {avoid.title()}"
        else:
            route["label"] = route_type.replace("_", " ").title()

        routes.append(route)

        if len(routes) == 3:
            break

    return routes
