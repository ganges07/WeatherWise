import hashlib
import math
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests
from django.core.cache import cache
from rest_framework.exceptions import APIException

from .risk_engine import assess_checkpoint_risk

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
FORECAST_HOURS = 48
FORECAST_DAYS = 7
WEATHER_CACHE_TIMEOUT = 30 * 60
MAX_LOCATIONS_PER_REQUEST = 1000
MAX_REQUEST_URL_LENGTH = 7500


class OpenMeteoRateLimitError(APIException):
    status_code = 503
    default_detail = (
        "Weather data is temporarily unavailable because the provider has "
        "reached its daily request limit. Please try again later."
    )
    default_code = "weather_provider_rate_limited"


def _coordinate_key(checkpoint):
    try:
        latitude = float(checkpoint["latitude"])
        longitude = float(checkpoint["longitude"])
    except (KeyError, TypeError, ValueError):
        raise APIException("Checkpoint coordinates must be valid numbers.")

    if (
        not math.isfinite(latitude)
        or not math.isfinite(longitude)
        or not -90 <= latitude <= 90
        or not -180 <= longitude <= 180
    ):
        raise APIException("Checkpoint coordinates must be valid numbers.")

    return f"{latitude:.6f},{longitude:.6f}"


def _weather_cache_key(coordinate_key, target_utc):
    cache_identity = (
        f"{coordinate_key}|{target_utc.isoformat()}|"
        f"{FORECAST_DAYS}|{FORECAST_HOURS}"
    )
    digest = hashlib.sha256(cache_identity.encode("utf-8")).hexdigest()
    return f"weatherwise:open-meteo:v1:{digest}"


def _request_params(coordinates):
    return {
        "latitude": ",".join(
            coordinate.split(",")[0] for coordinate in coordinates
        ),
        "longitude": ",".join(
            coordinate.split(",")[1] for coordinate in coordinates
        ),
        "hourly": "wind_speed_10m,precipitation,snowfall",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "forecast_days": FORECAST_DAYS,
        "timezone": "GMT",
    }


def _location_batches(coordinates):
    batch = []

    for coordinate in coordinates:
        candidate = batch + [coordinate]
        params = _request_params(candidate)
        prepared_request = requests.Request(
            "GET",
            OPEN_METEO_URL,
            params=params,
        ).prepare()
        exceeds_url_limit = len(prepared_request.url) > MAX_REQUEST_URL_LENGTH

        if batch and (
            len(candidate) > MAX_LOCATIONS_PER_REQUEST
            or exceeds_url_limit
        ):
            yield batch
            batch = [coordinate]
        else:
            batch = candidate

    if batch:
        yield batch


def _fetch_location_weather(coordinates):
    params = _request_params(coordinates)
    response = None

    try:
        response = requests.get(
            OPEN_METEO_URL,
            params=params,
            timeout=30,
        )
        response.raise_for_status()

    except requests.HTTPError as error:
        failed_response = (
            error.response if error.response is not None else response
        )
        status_code = (
            failed_response.status_code
            if failed_response is not None
            else None
        )

        if status_code == 429:
            raise OpenMeteoRateLimitError()

        response_text = (
            failed_response.text[:1000]
            if failed_response is not None
            else str(error)
        )
        raise APIException(
            f"Open-Meteo HTTP error ({status_code or 'unknown'}): "
            f"{response_text}"
        )

    except requests.RequestException as error:
        raise APIException(f"Open-Meteo connection error: {error}")

    try:
        data = response.json()
    except ValueError:
        raise APIException("Open-Meteo returned invalid JSON.")

    if not isinstance(data, list):
        data = [data]

    if len(data) != len(coordinates):
        raise APIException(
            f"Expected {len(coordinates)} weather responses, "
            f"but received {len(data)}."
        )

    weather_by_coordinate = {}

    for coordinate, location_weather in zip(coordinates, data):
        if not isinstance(location_weather, dict):
            raise APIException("Open-Meteo returned invalid weather data.")

        hourly = location_weather.get("hourly")
        if not isinstance(hourly, dict):
            raise APIException(
                "Hourly forecast is missing for a checkpoint."
            )

        weather_by_coordinate[coordinate] = hourly

    return weather_by_coordinate


def _parse_forecast_times(hourly):
    times = hourly.get("time", [])

    if not times:
        raise APIException(
            "Hourly forecast is missing for a checkpoint."
        )

    try:
        return [
            datetime.fromisoformat(timestamp).replace(tzinfo=timezone.utc)
            for timestamp in times
        ]
    except (TypeError, ValueError):
        raise APIException(
            "Open-Meteo returned invalid hourly timestamps."
        )


def _assess_checkpoint_weather(
    checkpoint,
    hourly,
    forecast_times,
    target_time,
    target_utc,
    load_weight,
):
    forecast_hourly = []
    wind = hourly.get("wind_speed_10m", [])
    precipitation = hourly.get("precipitation", [])
    snowfall = hourly.get("snowfall", [])

    for forecast_hour in range(FORECAST_HOURS + 1):
        sample_time = target_utc + timedelta(hours=forecast_hour)

        if (
            sample_time < forecast_times[0]
            or sample_time > forecast_times[-1]
        ):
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

    return {
        **baseline,
        **checkpoint,
        "estimated_arrival": target_time.isoformat(),
        "forecast_hourly": forecast_hourly,
    }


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
            raise ValueError("Departure time must be timezone-naive.")

        local_timezone = ZoneInfo(departure_timezone)
        departure = departure.replace(tzinfo=local_timezone)

    except (ValueError, TypeError, ZoneInfoNotFoundError):
        raise APIException(
            "Departure time must use YYYY-MM-DDTHH:MM format and a valid "
            "IANA timezone."
        )

    prepared_checkpoints = []

    for checkpoint in checkpoints:
        target_time = departure + timedelta(
            seconds=checkpoint["arrival_offset_seconds"]
        )
        target_utc = target_time.astimezone(timezone.utc)
        coordinate_key = _coordinate_key(checkpoint)
        prepared_checkpoints.append({
            "checkpoint": checkpoint,
            "target_time": target_time,
            "target_utc": target_utc,
            "coordinate_key": coordinate_key,
            "cache_key": _weather_cache_key(coordinate_key, target_utc),
        })

    weather_by_coordinate = {}
    cached_keys = set()

    for prepared in prepared_checkpoints:
        cached_hourly = cache.get(prepared["cache_key"])
        if cached_hourly is not None:
            cached_keys.add(prepared["cache_key"])
            weather_by_coordinate.setdefault(
                prepared["coordinate_key"],
                cached_hourly,
            )

    uncached_coordinates = list(dict.fromkeys(
        prepared["coordinate_key"]
        for prepared in prepared_checkpoints
        if prepared["coordinate_key"] not in weather_by_coordinate
    ))

    for batch in _location_batches(uncached_coordinates):
        batch_weather = _fetch_location_weather(batch)
        weather_by_coordinate.update(batch_weather)

        for prepared in prepared_checkpoints:
            if (
                prepared["coordinate_key"] in batch_weather
                and prepared["cache_key"] not in cached_keys
            ):
                cache.set(
                    prepared["cache_key"],
                    batch_weather[prepared["coordinate_key"]],
                    timeout=WEATHER_CACHE_TIMEOUT,
                )
                cached_keys.add(prepared["cache_key"])

    for prepared in prepared_checkpoints:
        hourly = weather_by_coordinate.get(prepared["coordinate_key"])
        if hourly is None:
            raise APIException(
                "Hourly forecast is missing for a checkpoint."
            )
        if prepared["cache_key"] not in cached_keys:
            cache.set(
                prepared["cache_key"],
                hourly,
                timeout=WEATHER_CACHE_TIMEOUT,
            )
            cached_keys.add(prepared["cache_key"])

    results = []

    for prepared in prepared_checkpoints:
        checkpoint = prepared["checkpoint"]
        hourly = weather_by_coordinate[prepared["coordinate_key"]]
        forecast_times = _parse_forecast_times(hourly)
        results.append(
            _assess_checkpoint_weather(
                checkpoint,
                hourly,
                forecast_times,
                prepared["target_time"],
                prepared["target_utc"],
                load_weight,
            )
        )

    return results
