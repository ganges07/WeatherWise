
from .risk_engine import assess_route_checkpoints, RISK_SCORES


RISK_CATEGORIES = ("Low", "Moderate", "High", "Severe", "No Travel")


def _summarize_segments(checkpoints, samples):
    risk_miles = {risk: 0.0 for risk in RISK_CATEGORIES}
    weighted_risk_total = 0.0
    total_distance = 0.0
    all_available = True
    segments = []

    for index in range(1, len(checkpoints)):
        previous = checkpoints[index - 1]
        current = checkpoints[index]
        segment_distance = (
            current["distance_from_start_miles"]
            - previous["distance_from_start_miles"]
        )

        if segment_distance < 0:
            raise ValueError("Checkpoint distances must be ordered.")

        total_distance += segment_distance
        previous_sample = samples[index - 1]
        current_sample = samples[index]
        available = (
            previous_sample is not None
            and current_sample is not None
            and previous_sample.get("is_available", True)
            and current_sample.get("is_available", True)
        )

        if not available:
            all_available = False
            segments.append({
                "from_checkpoint_id": previous["checkpoint_id"],
                "to_checkpoint_id": current["checkpoint_id"],
                "distance_miles": round(segment_distance, 2),
                "overall_risk": None,
                "is_available": False,
            })
            continue

        segment_risk = max(
            (previous_sample["overall_risk"], current_sample["overall_risk"]),
            key=lambda risk: RISK_SCORES[risk],
        )
        risk_miles[segment_risk] += segment_distance
        weighted_risk_total += RISK_SCORES[segment_risk] * segment_distance
        segments.append({
            "from_checkpoint_id": previous["checkpoint_id"],
            "to_checkpoint_id": current["checkpoint_id"],
            "distance_miles": round(segment_distance, 2),
            "overall_risk": segment_risk,
            "is_available": True,
        })

    if total_distance <= 0:
        raise ValueError("Route distance must be greater than zero.")

    no_travel = risk_miles["No Travel"] > 0
    return {
        "total_distance_miles": round(total_distance, 2),
        "risk_miles": {
            risk: round(miles, 2)
            for risk, miles in risk_miles.items()
        },
        "average_risk_score": (
            round(weighted_risk_total / total_distance, 2)
            if all_available
            else None
        ),
        "route_status": (
            "FORECAST_UNAVAILABLE"
            if not all_available
            else "NO_TRAVEL" if no_travel else "SAFE_TO_EVALUATE"
        ),
        "is_no_travel": no_travel if all_available else None,
        "is_available": all_available,
        "segments": segments,
    }


def calculate_route_risk(checkpoints, load_weight):
    """
    Calculate risk distribution across the complete route.

    Each segment uses the higher risk of its two endpoint
    checkpoints as a conservative estimate.
    """

    if len(checkpoints) < 2:
        raise ValueError("At least two checkpoints are required.")

    assessed = assess_route_checkpoints(
        checkpoints,
        load_weight,
    )

    summary = _summarize_segments(assessed, assessed)
    forecast_count = min(
        (len(checkpoint.get("forecast_hourly", [])) for checkpoint in assessed),
        default=0,
    )
    forecast_hourly = []

    for forecast_hour in range(forecast_count):
        samples = [
            checkpoint["forecast_hourly"][forecast_hour]
            for checkpoint in assessed
        ]
        forecast_summary = _summarize_segments(assessed, samples)
        forecast_summary["forecast_hour"] = forecast_hour
        forecast_hourly.append(forecast_summary)

    return {
        **summary,
        "checkpoints": assessed,
        "forecast_hourly": forecast_hourly,
    }
