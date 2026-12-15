import math


def _is_finite_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _is_eligible_route(route):
    risk_analysis = route["risk_analysis"]
    risk_miles = risk_analysis.get("risk_miles", {})

    return (
        risk_analysis.get("is_available") is True
        and risk_analysis.get("is_no_travel") is False
        and _is_finite_number(risk_analysis.get("average_risk_score"))
        and _is_finite_number(risk_miles.get("Severe"))
        and _is_finite_number(risk_miles.get("High"))
    )


def _unsafe_route_ids(routes):
    return [
        route["route_id"]
        for route in routes
        if route["risk_analysis"].get("is_no_travel") is True
    ]


def recommend_best_route(routes):
    """
    Rank fully evaluable routes using the assessment's exact priority order.
    Never recommend an unavailable or No Travel route.
    """

    if not routes:
        return {
            "recommended_route_id": None,
            "message": "No routes are available.",
            "ranked_routes": [],
        }

    eligible_routes = [
        route for route in routes
        if _is_eligible_route(route)
    ]

    if not eligible_routes:
        unsafe_routes = _unsafe_route_ids(routes)
        all_unsafe = all(
            route["risk_analysis"].get("is_no_travel") is True
            for route in routes
        )
        return {
            "recommended_route_id": None,
            "message": (
                "No safe route is available. "
                "All generated routes contain No Travel conditions."
                if all_unsafe
                else (
                    "No fully evaluable safe route is available. "
                    "Routes with unavailable or incomplete forecast data "
                    "cannot be recommended."
                )
            ),
            "ranked_routes": [],
            "unsafe_routes": unsafe_routes,
        }

    ranked_routes = sorted(
        eligible_routes,
        key=lambda route: (
            route["risk_analysis"]["risk_miles"]["Severe"],
            route["risk_analysis"]["risk_miles"]["High"],
            route["risk_analysis"]["average_risk_score"],
            route["duration_seconds"],
        ),
    )

    for index, route in enumerate(ranked_routes, start=1):
        route["recommendation_rank"] = index

    return {
        "recommended_route_id": ranked_routes[0]["route_id"],
        "message": "Safest available route selected.",
        "ranked_routes": ranked_routes,
        "unsafe_routes": _unsafe_route_ids(routes),
    }
