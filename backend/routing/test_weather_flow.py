from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from rest_framework.exceptions import APIException
from rest_framework.test import APIClient

from .route_risk import calculate_route_risk
from .weather_services import (
    WeatherProviderRateLimitError,
    fetch_checkpoint_weather,
)


def make_weather_response(hourly=None, status_code=200, error=None):
    if hourly is None:
        start = datetime(2026, 12, 15, 0, tzinfo=timezone.utc)
        hourly = [
            {
                "time_epoch": int(
                    (start + timedelta(hours=index)).timestamp()
                ),
                "wind_mph": 10,
                "precip_in": 0,
                "snow_cm": 0,
            }
            for index in range(73)
        ]

    response = Mock()
    response.status_code = status_code
    response.ok = 200 <= status_code < 400
    if error is not None:
        response.json.return_value = {"error": error}
    else:
        response.json.return_value = {
            "forecast": {
                "forecastday": [
                    {"hour": hourly},
                ],
            },
        }
    return response


def make_checkpoint(checkpoint_id, latitude, longitude, arrival_offset=0):
    return {
        "checkpoint_id": checkpoint_id,
        "distance_from_start_miles": checkpoint_id * 10,
        "latitude": latitude,
        "longitude": longitude,
        "arrival_offset_seconds": arrival_offset,
    }


@override_settings(WEATHERAPI_KEY="test-weatherapi-key")
class WeatherRequestOptimizationTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_duplicate_coordinates_share_one_weatherapi_request(self):
        checkpoints = [
            make_checkpoint(1, 11, 77),
            make_checkpoint(2, 11.0, 77.0, 3600),
            make_checkpoint(3, 12, 78),
        ]

        with patch(
            "routing.weather_services.requests.get",
            return_value=make_weather_response(),
        ) as request:
            results = fetch_checkpoint_weather(
                checkpoints,
                "2026-12-15T08:00",
                25000,
                "Asia/Kolkata",
            )

        self.assertEqual(request.call_count, 2)
        requested_coordinates = {
            call.kwargs["params"]["q"]
            for call in request.call_args_list
        }
        self.assertEqual(
            requested_coordinates,
            {"11.000000,77.000000", "12.000000,78.000000"},
        )
        self.assertEqual(len(results), 3)
        self.assertEqual(
            [result["checkpoint_id"] for result in results],
            [1, 2, 3],
        )

    def test_exact_journey_retry_uses_cached_forecast(self):
        checkpoint = make_checkpoint(1, 11, 77)

        with patch(
            "routing.weather_services.requests.get",
            return_value=make_weather_response(),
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

    def test_cached_location_forecast_can_cover_a_different_arrival_time(self):
        checkpoint = make_checkpoint(1, 11, 77)

        with patch(
            "routing.weather_services.requests.get",
            return_value=make_weather_response(),
        ) as request:
            fetch_checkpoint_weather(
                [checkpoint],
                "2026-12-15T08:00",
                25000,
                "Asia/Kolkata",
            )
            later_result = fetch_checkpoint_weather(
                [checkpoint],
                "2026-12-15T09:00",
                25000,
                "Asia/Kolkata",
            )

        request.assert_called_once()
        self.assertTrue(later_result[0]["is_available"])

    def test_http_429_raises_a_clear_provider_rate_limit_error(self):
        with patch(
            "routing.weather_services.requests.get",
            return_value=make_weather_response(status_code=429),
        ):
            with self.assertRaises(WeatherProviderRateLimitError) as error:
                fetch_checkpoint_weather(
                    [make_checkpoint(1, 11, 77)],
                    "2026-12-15T08:00",
                    25000,
                    "Asia/Kolkata",
                )

        self.assertEqual(error.exception.status_code, 503)
        self.assertIn("provider limit", str(error.exception.detail))
        self.assertIn("try again later", str(error.exception.detail))
        self.assertNotIn(
            "test-weatherapi-key",
            str(error.exception.detail),
        )

    def test_weatherapi_quota_error_code_is_rate_limited(self):
        with patch(
            "routing.weather_services.requests.get",
            return_value=make_weather_response(
                status_code=403,
                error={"code": 2007, "message": "Quota exceeded"},
            ),
        ):
            with self.assertRaises(WeatherProviderRateLimitError):
                fetch_checkpoint_weather(
                    [make_checkpoint(1, 11, 77)],
                    "2026-12-15T08:00",
                    25000,
                    "Asia/Kolkata",
                )

    def test_missing_forecast_is_unavailable_not_low_risk(self):
        hourly = [
            {
                "time_epoch": int(
                    datetime(
                        2026,
                        12,
                        15,
                        2,
                        tzinfo=timezone.utc,
                    ).timestamp()
                ),
                "wind_mph": None,
                "precip_in": None,
                "snow_cm": None,
            }
        ]
        checkpoints = [
            make_checkpoint(1, 11, 77),
            make_checkpoint(2, 12, 78),
        ]

        with patch(
            "routing.weather_services.requests.get",
            return_value=make_weather_response(hourly=hourly),
        ):
            weather = fetch_checkpoint_weather(
                checkpoints,
                "2026-12-15T08:00",
                25000,
                "Asia/Kolkata",
            )

        self.assertFalse(weather[0]["is_available"])
        self.assertIsNone(weather[0]["overall_risk"])
        self.assertIsNone(weather[0]["risk_score"])
        self.assertFalse(weather[0]["forecast_hourly"][0]["is_available"])

        route_risk = calculate_route_risk(weather, 25000)
        self.assertEqual(route_risk["route_status"], "FORECAST_UNAVAILABLE")
        self.assertIsNone(route_risk["average_risk_score"])
        self.assertIsNone(route_risk["checkpoints"][0]["overall_risk"])

    @override_settings(WEATHERAPI_KEY="test-weatherapi-key")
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
                side_effect=WeatherProviderRateLimitError(),
            ) as weather,
        ):
            response = client.post("/api/routes/", payload, format="json")

        self.assertEqual(response.status_code, 503)
        self.assertIn("provider limit", response.data["message"])
        self.assertIn("try again later", response.data["message"])
        weather.assert_called_once()
        self.assertEqual(len(weather.call_args.args[0]), 6)

    def test_provider_error_does_not_expose_the_api_key(self):
        with patch(
            "routing.weather_services.requests.get",
            return_value=make_weather_response(
                status_code=403,
                error={
                    "code": 2006,
                    "message": "Invalid key: test-weatherapi-key",
                },
            ),
        ):
            with self.assertRaises(APIException) as error:
                fetch_checkpoint_weather(
                    [make_checkpoint(1, 11, 77)],
                    "2026-12-15T08:00",
                    25000,
                    "Asia/Kolkata",
                )

        self.assertNotIn("test-weatherapi-key", str(error.exception.detail))
