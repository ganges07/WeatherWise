import hashlib
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests
from django.conf import settings
from django.core.cache import cache
from rest_framework.exceptions import APIException

from .risk_engine import assess_checkpoint_risk


WEATHERAPI_URL = "https://api.weatherapi.com/v1/forecast.json"

FORECAST_HOURS = 48
FORECAST_DAYS = 3
WEATHER_CACHE_TIMEOUT = 30 * 60
REQUEST_TIMEOUT = 20
MAX_WORKERS = 5


class WeatherProviderRateLimitError(APIException):
    status_code = 503
    default_detail = (
        "Weather data is temporarily unavailable because the weather "
        "provider limit has been reached. Please try again later."
    )
    default_code = "weather_provider_rate_limit"


def _coordinate_key(latitude, longitude):
    try:
        lat = float(latitude)
        lon = float(longitude)
    except (TypeError, ValueError):
        raise APIException("Invalid checkpoint coordinates.")

    if (
        not math.isfinite(lat)
        or not math.isfinite(lon)
        or not -90 <= lat <= 90
        or not -180 <= lon <= 180
    ):
        raise APIException("Invalid checkpoint coordinates.")

    return f"{lat:.6f},{lon:.6f}"


def _weather_cache_key(coordinate):
    digest = hashlib.sha256(coordinate.encode("utf-8")).hexdigest()
    return f"weatherwise:weatherapi:v1:{digest}"


def _weather_value(value):
    try:
        numeric_value = float(value)
    except (TypeError, ValueError):
        return None

    return numeric_value if math.isfinite(numeric_value) else None


def _fetch_location_weather(coordinate):
    api_key = getattr(settings, "WEATHERAPI_KEY", "")

    if not api_key:
        raise APIException(
            "Weather service is not configured. Please contact support."
        )

    try:
        response = requests.get(
            WEATHERAPI_URL,
            params={
                "key": api_key,
                "q": coordinate,
                "days": FORECAST_DAYS,
                "aqi": "no",
                "alerts": "no",
            },
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException:
        raise APIException(
            "Unable to connect to the weather provider. Please try again."
        )

    if response.status_code == 429:
        raise WeatherProviderRateLimitError()

    try:
        data = response.json()
    except ValueError:
        raise APIException(
            "The weather provider returned an invalid response."
        )

    if not isinstance(data, dict):
        raise APIException(
            "The weather provider returned an invalid response."
        )

    provider_error = data.get("error")
    if provider_error:
        if not isinstance(provider_error, dict):
            raise APIException(
                "The weather provider could not retrieve forecast data."
            )

        error_code = str(provider_error.get("code", ""))

        if error_code == "2007":
            raise WeatherProviderRateLimitError()

        if error_code in {"1002", "2006", "2008", "2009"}:
            raise APIException(
                "Weather service authentication failed. Please contact support."
            )

        if error_code == "1006":
            return {}

        raise APIException(
            "The weather provider could not retrieve forecast data."
        )

    if not response.ok:
        raise APIException(
            "The weather provider is temporarily unavailable."
        )

    forecast = data.get("forecast")
    forecast_days = (
        forecast.get("forecastday", [])
        if isinstance(forecast, dict)
        else []
    )
    if not isinstance(forecast_days, list):
        forecast_days = []

    hourly_forecasts = {}

    for forecast_day in forecast_days:
        if not isinstance(forecast_day, dict):
            continue

        hours = forecast_day.get("hour", [])
        if not isinstance(hours, list):
            continue

        for hour in hours:
            if not isinstance(hour, dict):
                continue

            try:
                timestamp = int(hour["time_epoch"])
            except (KeyError, TypeError, ValueError, OverflowError):
                continue

            hourly_forecasts[timestamp] = {
                "wind_speed_mph": _weather_value(hour.get("wind_mph")),
                "precipitation_inches": _weather_value(hour.get("precip_in")),
                "snowfall_cm": _weather_value(hour.get("snow_cm")),
            }

    return hourly_forecasts


def _get_location_weather(coordinate):
    cache_key = _weather_cache_key(coordinate)
    cached_forecast = cache.get(cache_key)

    if cached_forecast is not None:
        return cached_forecast

    forecast = _fetch_location_weather(coordinate)
    cache.set(
        cache_key,
        forecast,
        timeout=WEATHER_CACHE_TIMEOUT,
    )
    return forecast


def _departure_datetime(departure_datetime, timezone_name):
    try:
        if isinstance(departure_datetime, str):
            departure_datetime = datetime.fromisoformat(departure_datetime)

        if not isinstance(departure_datetime, datetime):
            raise TypeError

        if departure_datetime.tzinfo is None:
            departure_datetime = departure_datetime.replace(
                tzinfo=ZoneInfo(timezone_name)
            )
    except (TypeError, ValueError, ZoneInfoNotFoundError):
        raise APIException(
            "Departure time and timezone must be valid."
        )

    return departure_datetime


def _unavailable_forecast_hour(forecast_hour):
    return {
        "forecast_hour": forecast_hour,
        "forecast_time": None,
        "is_available": False,
    }


def _forecast_sample(hourly_forecast, target_timestamp):
    if not hourly_forecast:
        return None, None

    nearest_timestamp = min(
        hourly_forecast,
        key=lambda timestamp: abs(timestamp - target_timestamp),
    )

    if abs(nearest_timestamp - target_timestamp) > 1800:
        return None, None

    values = hourly_forecast[nearest_timestamp]
    if any(
        values.get(field) is None
        for field in (
            "wind_speed_mph",
            "precipitation_inches",
            "snowfall_cm",
        )
    ):
        return None, None

    return nearest_timestamp, values


def _assess_checkpoint_weather(
    checkpoint,
    load_weight,
    hourly_forecast,
    departure_datetime,
):
    target_time = departure_datetime + timedelta(
        seconds=float(checkpoint["arrival_offset_seconds"])
    )
    target_utc = target_time.astimezone(timezone.utc)
    target_timestamp = target_utc.timestamp()
    forecast_hourly = []

    for forecast_hour in range(FORECAST_HOURS + 1):
        sample_timestamp = target_timestamp + forecast_hour * 3600
        nearest_timestamp, weather = _forecast_sample(
            hourly_forecast,
            sample_timestamp,
        )

        if weather is None:
            forecast_hourly.append(
                _unavailable_forecast_hour(forecast_hour)
            )
            continue

        sample = assess_checkpoint_risk(
            {
                **checkpoint,
                "estimated_arrival": target_time.isoformat(),
                **weather,
            },
            load_weight,
        )
        sample["forecast_hour"] = forecast_hour
        sample["forecast_time"] = datetime.fromtimestamp(
            nearest_timestamp,
            tz=timezone.utc,
        ).isoformat()
        sample["is_available"] = True
        forecast_hourly.append(sample)

    baseline = forecast_hourly[0]
    result = {
        **checkpoint,
        "estimated_arrival": target_time.isoformat(),
        "forecast_hourly": forecast_hourly,
        "is_available": baseline["is_available"],
    }

    if not baseline["is_available"]:
        result.update({
            "overall_risk": None,
            "risk_score": None,
            "is_no_travel": None,
            "weather_error": (
                "Forecast is unavailable for this checkpoint's arrival time."
            ),
        })
        return result

    result.update(baseline)
    result.update(checkpoint)
    result["estimated_arrival"] = target_time.isoformat()
    result["forecast_hourly"] = forecast_hourly
    result["is_available"] = True
    return result


def fetch_checkpoint_weather(
    checkpoints,
    departure_datetime,
    load_weight,
    timezone_name="Asia/Kolkata",
):
    if not checkpoints:
        return []

    if not getattr(settings, "WEATHERAPI_KEY", ""):
        raise APIException(
            "Weather service is not configured. Please contact support."
        )

    departure_datetime = _departure_datetime(
        departure_datetime,
        timezone_name,
    )
    departure_utc = departure_datetime.astimezone(timezone.utc)
    coordinates = {}

    for checkpoint in checkpoints:
        coordinate = _coordinate_key(
            checkpoint.get("latitude"),
            checkpoint.get("longitude"),
        )
        coordinates[coordinate] = coordinate

    forecasts = {}
    missing_coordinates = []

    for coordinate in coordinates:
        cached_forecast = cache.get(_weather_cache_key(coordinate))

        if cached_forecast is not None:
            forecasts[coordinate] = cached_forecast
        else:
            missing_coordinates.append(coordinate)

    if missing_coordinates:
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            futures = {
                executor.submit(_get_location_weather, coordinate): coordinate
                for coordinate in missing_coordinates
            }

            for future in as_completed(futures):
                coordinate = futures[future]
                forecasts[coordinate] = future.result()

    results = []

    for checkpoint in checkpoints:
        coordinate = _coordinate_key(
            checkpoint["latitude"],
            checkpoint["longitude"],
        )

        results.append(
            _assess_checkpoint_weather(
                checkpoint,
                load_weight,
                forecasts[coordinate],
                departure_utc,
            )
        )

    return results
