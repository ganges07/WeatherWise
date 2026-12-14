
def recommend_best_route(routes):
    """
    Rank safe routes using the assessment's exact priority order.
    Never silently recommend a route containing No Travel segments.
    """

    if not routes:
        return {
            "recommended_route_id": None,
            "message": "No routes are available.",
            "ranked_routes": [],
        }

    safe_routes = [
        route for route in routes
        if not route["risk_analysis"]["is_no_travel"]
    ]

    if not safe_routes:
        return {
            "recommended_route_id": None,
            "message": (
                "No safe route is available. "
                "All generated routes contain No Travel conditions."
            ),
            "ranked_routes": [],
            "unsafe_routes": [
                route["route_id"] for route in routes
            ],
        }

    ranked_routes = sorted(
        safe_routes,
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
        "unsafe_routes": [
            route["route_id"]
            for route in routes
            if route["risk_analysis"]["is_no_travel"]
        ],
    }
