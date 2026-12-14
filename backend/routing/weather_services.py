
import requests

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from rest_framework.exceptions import APIException

from .risk_engine import assess_checkpoint_risk

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
FORECAST_HOURS = 48


def fetch_checkpoint_weather(
    checkpoints,
    departure_time,
    load_weight,
    departure_timezone="Asia/Kolkata",
):
    """Fetch and assess hourly weather around each checkpoint ETA."""

    if not checkpoints:
        raise APIException("No route checkpoints were provided.")

    try:
        departure = datetime.fromisoformat(departure_time)

        if departure.tzinfo is not None:
            raise ValueError(
                "Departure time must be timezone-naive."
            )

        local_timezone = ZoneInfo(departure_timezone)
        departure = departure.replace(tzinfo=local_timezone)
        departure_utc = departure.astimezone(timezone.utc)

    except (ValueError, TypeError, ZoneInfoNotFoundError):
        raise APIException(
            "Departure time must use YYYY-MM-DDTHH:MM format and a valid "
            "IANA timezone."
        )

    latitudes = ",".join(
        str(checkpoint["latitude"])
        for checkpoint in checkpoints
    )

    longitudes = ",".join(
        str(checkpoint["longitude"])
        for checkpoint in checkpoints
    )

    params = {
        "latitude": latitudes,
        "longitude": longitudes,
        "hourly": "wind_speed_10m,precipitation,snowfall",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "forecast_days": 7,
        "timezone": "GMT",
    }

    try:
        response = requests.get(
            OPEN_METEO_URL,
            params=params,
            timeout=30,
        )

        response.raise_for_status()
        data = response.json()

    except requests.HTTPError as error:
        response_text = (
            response.text[:1000] if response is not None else str(error)
        )

        raise APIException(
            f"Open-Meteo HTTP error ({response.status_code}): "
            f"{response_text}"
        )

    except requests.RequestException as error:
        raise APIException(
            f"Open-Meteo connection error: {error}"
        )

    except ValueError:
        raise APIException(
            "Open-Meteo returned invalid JSON."
        )

    if not isinstance(data, list):
        data = [data]

    if len(data) != len(checkpoints):
        raise APIException(
            f"Expected {len(checkpoints)} weather responses, "
            f"but received {len(data)}."
        )

    results = []

    for checkpoint, location_weather in zip(checkpoints, data):

        hourly = location_weather.get("hourly", {})
        times = hourly.get("time", [])

        if not times:
            raise APIException(
                "Hourly forecast is missing for a checkpoint."
            )

        try:
            forecast_times = [
                datetime.fromisoformat(timestamp).replace(
                    tzinfo=timezone.utc
                )
                for timestamp in times
            ]
        except (TypeError, ValueError):
            raise APIException(
                "Open-Meteo returned invalid hourly timestamps."
            )

        target_time = departure + timedelta(
            seconds=checkpoint["arrival_offset_seconds"]
        )
        target_utc = target_time.astimezone(timezone.utc)
        forecast_hourly = []

        for forecast_hour in range(FORECAST_HOURS + 1):
            sample_time = target_utc + timedelta(hours=forecast_hour)

            if sample_time < forecast_times[0] or sample_time > forecast_times[-1]:
                forecast_hourly.append({
                    "forecast_hour": forecast_hour,
                    "forecast_time": None,
                    "is_available": False,
                })
                continue

            nearest_index = min(
                range(len(forecast_times)),
                key=lambda index: abs(
                    (forecast_times[index] - sample_time).total_seconds()
                ),
            )
            wind = hourly.get("wind_speed_10m", [])
            precipitation = hourly.get("precipitation", [])
            snowfall = hourly.get("snowfall", [])

            if (
                nearest_index >= len(wind)
                or nearest_index >= len(precipitation)
                or nearest_index >= len(snowfall)
                or wind[nearest_index] is None
                or precipitation[nearest_index] is None
                or snowfall[nearest_index] is None
            ):
                forecast_hourly.append({
                    "forecast_hour": forecast_hour,
                    "forecast_time": None,
                    "is_available": False,
                })
                continue

            sample = assess_checkpoint_risk(
                {
                    **checkpoint,
                    "estimated_arrival": target_time.isoformat(),
                    "wind_speed_mph": wind[nearest_index],
                    "precipitation_inches": precipitation[nearest_index],
                    "snowfall_cm": snowfall[nearest_index],
                },
                load_weight,
            )
            sample["forecast_hour"] = forecast_hour
            sample["forecast_time"] = forecast_times[nearest_index].isoformat()
            sample["is_available"] = True
            forecast_hourly.append(sample)

        baseline = forecast_hourly[0]

        if not baseline["is_available"]:
            raise APIException(
                "Weather forecast is unavailable for checkpoint "
                f"#{checkpoint['checkpoint_id']} at its estimated arrival "
                "time. Choose a departure within the available forecast "
                "window."
            )

        results.append({
            **baseline,
            **checkpoint,
            "estimated_arrival": target_time.isoformat(),
            "forecast_hourly": forecast_hourly,
        })

    return results
