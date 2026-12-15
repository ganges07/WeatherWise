
RISK_SCORES = {
    "Low": 1,
    "Moderate": 2,
    "High": 3,
    "Severe": 4,
    "No Travel": 5,
}


def classify_wind(wind_speed_mph):
    if wind_speed_mph >= 55:
        return "No Travel"
    if wind_speed_mph >= 45:
        return "Severe"
    if wind_speed_mph >= 35:
        return "High"
    if wind_speed_mph >= 25:
        return "Moderate"
    return "Low"


def classify_rain(precipitation_inches):
    if precipitation_inches > 1.00:
        return "No Travel"
    if precipitation_inches >= 0.50:
        return "Severe"
    if precipitation_inches >= 0.25:
        return "High"
    if precipitation_inches >= 0.10:
        return "Moderate"
    return "Low"


def classify_snow(snowfall_inches):
    if snowfall_inches > 3.0:
        return "No Travel"
    if snowfall_inches >= 2.0:
        return "Severe"
    if snowfall_inches >= 1.0:
        return "High"
    if snowfall_inches >= 0.5:
        return "Moderate"
    return "Low"


def assess_checkpoint_risk(checkpoint, load_weight):
    wind = checkpoint["wind_speed_mph"]
    rain = checkpoint["precipitation_inches"]

    # WeatherAPI provides snowfall in centimetres.
    snow_inches = checkpoint["snowfall_cm"] / 2.54

    wind_risk = classify_wind(wind)
    rain_risk = classify_rain(rain)
    snow_risk = classify_snow(snow_inches)

    # Apply truck load-specific wind restrictions.
    if wind >= 55:
        wind_risk = "No Travel"
    elif wind >= 45 and load_weight > 30000:
        wind_risk = "No Travel"
    elif wind >= 35 and load_weight > 40000:
        wind_risk = "Severe"

    risks = {
        "wind": wind_risk,
        "rain": rain_risk,
        "snow": snow_risk,
    }

    overall_risk = max(
        risks.values(),
        key=lambda risk: RISK_SCORES[risk],
    )

    return {
        **checkpoint,
        "snowfall_inches": round(snow_inches, 3),
        "wind_risk": wind_risk,
        "rain_risk": rain_risk,
        "snow_risk": snow_risk,
        "overall_risk": overall_risk,
        "risk_score": RISK_SCORES[overall_risk],
        "is_no_travel": overall_risk == "No Travel",
    }


def assess_route_checkpoints(checkpoints, load_weight):
    if load_weight <= 0:
        raise ValueError("Load weight must be greater than zero.")

    assessed = []

    for checkpoint in checkpoints:
        if checkpoint.get("is_available") is False:
            assessed.append({
                **checkpoint,
                "wind_risk": None,
                "rain_risk": None,
                "snow_risk": None,
                "overall_risk": None,
                "risk_score": None,
                "is_no_travel": None,
            })
            continue

        assessed.append(assess_checkpoint_risk(checkpoint, load_weight))

    return assessed
