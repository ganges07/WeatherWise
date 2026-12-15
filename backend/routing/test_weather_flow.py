from datetime import datetime, timedelta
from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.test import APIClient

from .weather_services import (
    OpenMeteoRateLimitError,
    fetch_checkpoint_weather,
)


def make_weather_response(location_count):
    start = datetime(2026, 12, 15)
    times = [
        (start + timedelta(hours=index)).isoformat()
        for index in range(169)
    ]
    locations = [
        {
            "hourly": {
                "time": times,
                "wind_speed_10m": [10] * len(times),
                "precipitation": [0] * len(times),
                "snowfall": [0] * len(times),
            }
        }
        for _ in range(location_count)
    ]
    response = Mock()
    response.json.return_value = locations[0] if location_count == 1 else locations
    return response


def make_checkpoint(checkpoint_id, latitude, longitude, arrival_offset=0):
    return {
        "checkpoint_id": checkpoint_id,
        "distance_from_start_miles": checkpoint_id * 10,
        "latitude": latitude,
        "longitude": longitude,
        "arrival_offset_seconds": arrival_offset,
    }


class WeatherRequestOptimizationTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_multiple_checkpoints_are_batched_and_duplicate_coordinates_reused(self):
        checkpoints = [
            make_checkpoint(1, 11, 77),
            make_checkpoint(2, 11.0, 77.0, 3600),
            make_checkpoint(3, 12, 78),
        ]
        response = make_weather_response(2)

        with patch(
            "routing.weather_services.requests.get",
            return_value=response,
        ) as request:
            results = fetch_checkpoint_weather(
                checkpoints,
                "2026-12-15T08:00",
                25000,
                "Asia/Kolkata",
            )

        request.assert_called_once()
        params = request.call_args.kwargs["params"]
        self.assertEqual(params["latitude"], "11.000000,12.000000")
        self.assertEqual(params["longitude"], "77.000000,78.000000")
        self.assertEqual(len(results), 3)
        self.assertEqual(
            [result["checkpoint_id"] for result in results],
            [1, 2, 3],
        )

    def test_exact_journey_retry_uses_cached_forecast(self):
        checkpoint = make_checkpoint(1, 11, 77)

        with patch(
            "routing.weather_services.requests.get",
            return_value=make_weather_response(1),
        ) as request:
            first_result = fetch_checkpoint_weather(
                [checkpoint],
                "2026-12-15T08:00",
                25000,
                "Asia/Kolkata",
            )
            retry_result = fetch_checkpoint_weather(
                [checkpoint],
                "2026-12-15T08:00",
                25000,
                "Asia/Kolkata",
            )

        request.assert_called_once()
        self.assertEqual(
            first_result[0]["wind_speed_mph"],
            retry_result[0]["wind_speed_mph"],
        )

    def test_cache_key_changes_when_forecast_time_changes(self):
        checkpoint = make_checkpoint(1, 11, 77)

        with patch(
            "routing.weather_services.requests.get",
            side_effect=[
                make_weather_response(1),
                make_weather_response(1),
            ],
        ) as request:
            fetch_checkpoint_weather(
                [checkpoint],
                "2026-12-15T08:00",
                25000,
                "Asia/Kolkata",
            )
            fetch_checkpoint_weather(
                [checkpoint],
                "2026-12-15T09:00",
                25000,
                "Asia/Kolkata",
            )

        self.assertEqual(request.call_count, 2)

    def test_http_429_raises_a_clear_provider_rate_limit_error(self):
        response = requests.Response()
        response.status_code = 429
        response._content = b'{"error":"daily request limit exceeded"}'

        with patch(
            "routing.weather_services.requests.get",
            return_value=response,
        ):
            with self.assertRaises(OpenMeteoRateLimitError) as error:
                fetch_checkpoint_weather(
                    [make_checkpoint(1, 11, 77)],
                    "2026-12-15T08:00",
                    25000,
                    "Asia/Kolkata",
                )

        self.assertEqual(error.exception.status_code, 503)
        self.assertIn("daily request limit", str(error.exception.detail))
        self.assertIn("try again later", str(error.exception.detail))

    def test_view_returns_a_clear_service_unavailable_response_for_429(self):
        from . import views

        client = APIClient()
        payload = {
            "origin": "Coimbatore, Tamil Nadu, India",
            "destination": "Chennai, Tamil Nadu, India",
            "departure_time": "2026-12-15T08:00",
            "departure_timezone": "Asia/Kolkata",
            "load_weight": 25000,
            "checkpoint_interval": 25,
        }
        route = {
            "route_id": "route_1",
            "distance_miles": 100,
            "duration_seconds": 3600,
            "geometry": {
                "type": "LineString",
                "coordinates": [[77, 11], [78, 12]],
            },
        }

        with (
            patch.object(
                views,
                "geocode_address",
                side_effect=[
                    {"latitude": 11, "longitude": 77},
                    {"latitude": 12, "longitude": 78},
                ],
            ),
            patch.object(
                views,
                "generate_route_candidates",
                return_value=[
                    {**route, "route_id": f"route_{index}"}
                    for index in range(1, 4)
                ],
            ),
            patch.object(
                views,
                "generate_checkpoints",
                return_value=[
                    make_checkpoint(1, 11, 77),
                    make_checkpoint(2, 12, 78, 3600),
                ],
            ),
            patch.object(views, "generate_route_segments", return_value=[]),
            patch.object(
                views,
                "fetch_checkpoint_weather",
                side_effect=OpenMeteoRateLimitError(),
            ) as weather,
        ):
            response = client.post("/api/routes/", payload, format="json")

        self.assertEqual(response.status_code, 503)
        self.assertIn("daily request limit", response.data["message"])
        self.assertIn("try again later", response.data["message"])
        weather.assert_called_once()
        self.assertEqual(len(weather.call_args.args[0]), 6)
