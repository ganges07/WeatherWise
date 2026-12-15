from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

import requests

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIClient
from rest_framework.exceptions import APIException

from .recommendation import recommend_best_route
from .risk_engine import (
    assess_checkpoint_risk,
    classify_rain,
    classify_snow,
    classify_wind,
)
from .services import calculate_route, geocode_address
from .weather_services import fetch_checkpoint_weather
from .route_risk import calculate_route_risk
from .route_utils import generate_checkpoints, generate_route_segments


class RiskThresholdTests(SimpleTestCase):
    def test_exact_weather_thresholds(self):
        self.assertEqual(classify_wind(24.99), "Low")
        self.assertEqual(classify_wind(25), "Moderate")
        self.assertEqual(classify_wind(34.99), "Moderate")
        self.assertEqual(classify_wind(35), "High")
        self.assertEqual(classify_wind(44.99), "High")
        self.assertEqual(classify_wind(45), "Severe")
        self.assertEqual(classify_wind(54.99), "Severe")
        self.assertEqual(classify_wind(55), "No Travel")

        self.assertEqual(classify_rain(0.099), "Low")
        self.assertEqual(classify_rain(0.10), "Moderate")
        self.assertEqual(classify_rain(0.249), "Moderate")
        self.assertEqual(classify_rain(0.25), "High")
        self.assertEqual(classify_rain(0.499), "High")
        self.assertEqual(classify_rain(0.50), "Severe")
        self.assertEqual(classify_rain(1.00), "Severe")
        self.assertEqual(classify_rain(1.01), "No Travel")

        self.assertEqual(classify_snow(0.499), "Low")
        self.assertEqual(classify_snow(0.5), "Moderate")
        self.assertEqual(classify_snow(0.999), "Moderate")
        self.assertEqual(classify_snow(1.0), "High")
        self.assertEqual(classify_snow(1.999), "High")
        self.assertEqual(classify_snow(2.0), "Severe")
        self.assertEqual(classify_snow(3.0), "Severe")
        self.assertEqual(classify_snow(3.01), "No Travel")

    def test_load_wind_rules_keep_boundaries_exact(self):
        checkpoint = {
            "wind_speed_mph": 45,
            "precipitation_inches": 0,
            "snowfall_cm": 0,
        }
        self.assertFalse(assess_checkpoint_risk(checkpoint, 30000)["is_no_travel"])
        self.assertTrue(assess_checkpoint_risk(checkpoint, 30000.01)["is_no_travel"])

        checkpoint["wind_speed_mph"] = 35
        self.assertEqual(
            assess_checkpoint_risk(checkpoint, 40000)["overall_risk"],
            "High",
        )
        self.assertEqual(
            assess_checkpoint_risk(checkpoint, 40000.01)["overall_risk"],
            "Severe",
        )

        checkpoint["wind_speed_mph"] = 55
        self.assertTrue(assess_checkpoint_risk(checkpoint, 1)["is_no_travel"])


class RecommendationTests(SimpleTestCase):
    @staticmethod
    def route(
        route_id,
        severe,
        high,
        average,
        duration,
        no_travel=False,
        available=True,
    ):
        return {
            "route_id": route_id,
            "duration_seconds": duration,
            "risk_analysis": {
                "is_available": available,
                "is_no_travel": no_travel,
                "risk_miles": {"Severe": severe, "High": high},
                "average_risk_score": average,
            },
        }

    def test_unavailable_route_is_excluded_when_evaluable_route_exists(self):
        routes = [
            self.route(
                "unavailable",
                0,
                0,
                None,
                100,
                no_travel=None,
                available=False,
            ),
            self.route("evaluable", 0, 0, 2, 200),
        ]

        result = recommend_best_route(routes)

        self.assertEqual(result["recommended_route_id"], "evaluable")
        self.assertEqual(
            [route["route_id"] for route in result["ranked_routes"]],
            ["evaluable"],
        )
        self.assertEqual(result["unsafe_routes"], [])

    def test_all_unavailable_routes_have_no_recommendation(self):
        routes = [
            self.route(
                "unavailable-one",
                0,
                0,
                None,
                100,
                no_travel=None,
                available=False,
            ),
            self.route(
                "unavailable-two",
                0,
                0,
                None,
                200,
                no_travel=None,
                available=False,
            ),
        ]

        result = recommend_best_route(routes)

        self.assertIsNone(result["recommended_route_id"])
        self.assertEqual(result["ranked_routes"], [])
        self.assertEqual(result["unsafe_routes"], [])
        self.assertIn("fully evaluable", result["message"])

    def test_no_travel_and_unavailable_routes_are_both_ineligible(self):
        routes = [
            self.route(
                "unsafe",
                0,
                0,
                5,
                100,
                no_travel=True,
            ),
            self.route(
                "unavailable",
                0,
                0,
                None,
                200,
                no_travel=None,
                available=False,
            ),
        ]

        result = recommend_best_route(routes)

        self.assertIsNone(result["recommended_route_id"])
        self.assertEqual(result["ranked_routes"], [])
        self.assertEqual(result["unsafe_routes"], ["unsafe"])
        self.assertIn("fully evaluable", result["message"])

    def test_recommendation_uses_priority_order_and_excludes_unsafe_routes(self):
        routes = [
            self.route("fastest", 1, 0, 1, 100),
            self.route("safest", 0, 1, 3, 500),
            self.route("unsafe", 0, 0, 1, 1, no_travel=True),
        ]

        result = recommend_best_route(routes)

        self.assertEqual(result["recommended_route_id"], "safest")
        self.assertEqual(result["unsafe_routes"], ["unsafe"])

    def test_all_unsafe_routes_have_no_recommendation(self):
        result = recommend_best_route([
            self.route("one", 0, 0, 1, 100, no_travel=True),
            self.route("two", 0, 0, 1, 200, no_travel=True),
        ])

        self.assertIsNone(result["recommended_route_id"])
        self.assertEqual(result["ranked_routes"], [])
        self.assertIn("All generated routes", result["message"])

    def test_every_priority_and_stable_ties(self):
        routes = [
            self.route("fast-first", 0, 0, 1, 100),
            self.route("fast-second", 0, 0, 1, 100),
            self.route("higher-average", 0, 0, 2, 1),
            self.route("more-high-miles", 0, 1, 1, 1),
            self.route("more-severe-miles", 1, 0, 1, 1),
        ]

        result = recommend_best_route(routes)

        self.assertEqual(
            [route["route_id"] for route in result["ranked_routes"]],
            [
                "fast-first",
                "fast-second",
                "higher-average",
                "more-high-miles",
                "more-severe-miles",
            ],
        )


class RouteSamplingTests(SimpleTestCase):
    def test_checkpoints_use_provider_distance_and_actual_route_geometry(self):
        geometry = {
            "type": "LineString",
            "coordinates": [
                [0.0, 0.0],
                [0.2, 0.0],
                [0.4, 0.0],
                [0.6, 0.0],
                [0.8, 0.0],
                [1.0, 0.0],
            ],
        }

        for interval in (10, 25, 50):
            checkpoints = generate_checkpoints(
                geometry,
                duration_seconds=3600,
                interval_miles=interval,
                route_distance_miles=100,
            )
            distances = [
                checkpoint["distance_from_start_miles"]
                for checkpoint in checkpoints
            ]
            self.assertEqual(distances[-1], 100)
            self.assertTrue(
                all(
                    current - previous == interval
                    for previous, current in zip(distances, distances[1:])
                )
            )

            segments = generate_route_segments(geometry, checkpoints)
            self.assertEqual(len(segments), len(checkpoints) - 1)
            self.assertTrue(
                all(len(segment["coordinates"]) >= 2 for segment in segments)
            )


class ForecastRiskAnalysisTests(SimpleTestCase):
    @staticmethod
    def weather_sample(wind, available=True):
        if not available:
            return {"forecast_hour": 2, "is_available": False}
        return {
            "forecast_hour": 0,
            "is_available": True,
            "wind_speed_mph": wind,
            "precipitation_inches": 0,
            "snowfall_cm": 0,
            "overall_risk": (
                "No Travel" if wind >= 55
                else "High" if wind >= 35
                else "Moderate" if wind >= 25
                else "Low"
            ),
        }

    def test_hourly_segment_risk_is_recomputed_and_missing_data_is_unknown(self):
        checkpoints = [
            {
                "checkpoint_id": 1,
                "distance_from_start_miles": 0,
                "wind_speed_mph": 10,
                "precipitation_inches": 0,
                "snowfall_cm": 0,
                "forecast_hourly": [
                    self.weather_sample(10),
                    self.weather_sample(10),
                    self.weather_sample(0, available=False),
                ],
            },
            {
                "checkpoint_id": 2,
                "distance_from_start_miles": 10,
                "wind_speed_mph": 25,
                "precipitation_inches": 0,
                "snowfall_cm": 0,
                "forecast_hourly": [
                    self.weather_sample(25),
                    self.weather_sample(55),
                    self.weather_sample(0, available=False),
                ],
            },
        ]

        result = calculate_route_risk(checkpoints, 25000)

        self.assertEqual(result["total_distance_miles"], 10)
        self.assertEqual(sum(result["risk_miles"].values()), 10)
        self.assertEqual(result["forecast_hourly"][0]["risk_miles"]["Moderate"], 10)
        self.assertEqual(result["forecast_hourly"][1]["risk_miles"]["No Travel"], 10)
        self.assertTrue(result["forecast_hourly"][1]["is_no_travel"])
        self.assertEqual(
            result["forecast_hourly"][2]["route_status"],
            "FORECAST_UNAVAILABLE",
        )
        self.assertIsNone(result["forecast_hourly"][2]["average_risk_score"])

class RouteRequestValidationTests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()
        self.url = "/api/routes/"
        self.valid_payload = {
            "origin": "Coimbatore, Tamil Nadu, India",
            "destination": "Chennai, Tamil Nadu, India",
            "departure_time": "2026-12-15T08:00",
            "departure_timezone": "Asia/Kolkata",
            "load_weight": 25000,
            "checkpoint_interval": 25,
        }

    def test_empty_addresses_are_rejected(self):
        for field in ("origin", "destination"):
            payload = {**self.valid_payload, field: "   "}
            response = self.client.post(self.url, payload, format="json")
            self.assertEqual(response.status_code, 400)

    def test_invalid_load_weights_are_rejected(self):
        for weight in ("NaN", "Infinity", 0, -1):
            payload = {**self.valid_payload, "load_weight": weight}
            response = self.client.post(self.url, payload, format="json")
            self.assertEqual(response.status_code, 400)

    def test_invalid_checkpoint_intervals_are_rejected(self):
        for interval in (15, 10.5, "invalid"):
            payload = {
                **self.valid_payload,
                "checkpoint_interval": interval,
            }
            response = self.client.post(self.url, payload, format="json")
            self.assertEqual(response.status_code, 400)

    def test_invalid_timezone_is_rejected(self):
        payload = {**self.valid_payload, "departure_timezone": "Not/AZone"}
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, 400)

    @patch("routing.views.fetch_checkpoint_weather")
    @patch("routing.views.generate_route_candidates")
    @patch("routing.views.geocode_address")
    def test_coimbatore_to_chennai_route_response(
        self,
        mock_geocode,
        mock_routes,
        mock_weather,
    ):
        mock_geocode.side_effect = [
            {
                "latitude": 11.0168,
                "longitude": 76.9558,
                "formatted": "Coimbatore, Tamil Nadu, India",
            },
            {
                "latitude": 13.0827,
                "longitude": 80.2707,
                "formatted": "Chennai, Tamil Nadu, India",
            },
        ]
        mock_routes.return_value = [
            {
                "route_id": f"route_{index}",
                "label": f"Route {index}",
                "distance_miles": 100,
                "duration_seconds": 3600,
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[76.95, 11.01], [77.95, 12.01]],
                },
                "legs": [],
            }
            for index in range(1, 4)
        ]
        mock_weather.side_effect = lambda checkpoints, *_args: [
            {
                **checkpoint,
                "wind_speed_mph": 10,
                "precipitation_inches": 0,
                "snowfall_cm": 0,
                "forecast_hourly": [],
            }
            for checkpoint in checkpoints
        ]

        response = self.client.post(self.url, self.valid_payload, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["route_count"], 3)
        self.assertEqual(len(response.data["routes"]), 3)
        self.assertIsNotNone(response.data["recommendation"]["recommended_route_id"])
        mock_weather.assert_called_once()
        checkpoints_per_route = generate_checkpoints(
            mock_routes.return_value[0]["geometry"],
            mock_routes.return_value[0]["duration_seconds"],
            25,
            route_distance_miles=100,
        )
        self.assertEqual(
            len(mock_weather.call_args.args[0]),
            3 * len(checkpoints_per_route),
        )

        alias_payload = {
            **self.valid_payload,
            "departure_datetime": self.valid_payload["departure_time"],
        }
        alias_payload.pop("departure_time")
        mock_geocode.side_effect = [
            {
                "latitude": 11.0168,
                "longitude": 76.9558,
                "formatted": "Coimbatore, Tamil Nadu, India",
            },
            {
                "latitude": 13.0827,
                "longitude": 80.2707,
                "formatted": "Chennai, Tamil Nadu, India",
            },
        ]
        alias_response = self.client.post(
            self.url,
            alias_payload,
            format="json",
        )

        self.assertEqual(alias_response.status_code, 200)
        self.assertEqual(
            alias_response.data["departure_time"],
            alias_payload["departure_datetime"],
        )
        self.assertEqual(
            mock_weather.call_args.args[1],
            alias_payload["departure_datetime"],
        )

    @patch("routing.views.geocode_address")
    def test_external_provider_failure_is_reported(self, mock_geocode):
        mock_geocode.side_effect = APIException("Geocoding is unavailable.")
        response = self.client.post(self.url, self.valid_payload, format="json")

        self.assertEqual(response.status_code, 502)
        self.assertIn("Geocoding is unavailable", response.data["message"])


@override_settings(WEATHERAPI_KEY="test-weatherapi-key")
class WeatherForecastTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_hourly_forecast_is_retained_and_uses_departure_timezone(self):
        start = datetime(2026, 12, 15, 2, tzinfo=timezone.utc)
        hourly = [
            {
                "time_epoch": int((start + timedelta(hours=index)).timestamp()),
                "wind_mph": index,
                "precip_in": 0,
                "snow_cm": 0,
            }
            for index in range(73)
        ]
        response = Mock()
        response.status_code = 200
        response.ok = True
        response.json.return_value = {
            "forecast": {
                "forecastday": [
                    {"hour": hourly},
                ],
            },
        }
        checkpoint = {
            "checkpoint_id": 1,
            "distance_from_start_miles": 0,
            "latitude": 11.0,
            "longitude": 77.0,
            "arrival_offset_seconds": 0,
        }

        with patch(
            "routing.weather_services.requests.get",
            return_value=response,
        ) as request:
            result = fetch_checkpoint_weather(
                [checkpoint],
                "2026-12-15T08:00",
                25000,
                "Asia/Kolkata",
            )

        request.assert_called_once()
        self.assertEqual(
            request.call_args.kwargs["params"]["key"],
            "test-weatherapi-key",
        )
        self.assertEqual(
            request.call_args.args[0],
            "https://api.weatherapi.com/v1/forecast.json",
        )
        self.assertEqual(len(result[0]["forecast_hourly"]), 49)
        self.assertEqual(result[0]["forecast_hourly"][0]["wind_speed_mph"], 0)
        self.assertEqual(
            result[0]["forecast_hourly"][12]["forecast_hour"],
            12,
        )
        self.assertTrue(result[0]["forecast_hourly"][48]["is_available"])
        self.assertTrue(result[0]["is_available"])

    def test_provider_failure_raises_an_explicit_api_error(self):
        checkpoint = {
            "checkpoint_id": 1,
            "distance_from_start_miles": 0,
            "latitude": 11.0,
            "longitude": 77.0,
            "arrival_offset_seconds": 0,
        }
        with patch(
            "routing.weather_services.requests.get",
            side_effect=requests.ConnectionError("offline"),
        ):
            with self.assertRaises(APIException):
                fetch_checkpoint_weather(
                    [checkpoint],
                    "2026-12-15T08:00",
                    25000,
                    "Asia/Kolkata",
                )


class GeoapifyResponseTests(SimpleTestCase):
    @patch("routing.services.get_api_key", return_value="test-key")
    @patch("routing.services.requests.get")
    def test_geocoding_prefers_matching_city_over_county(self, mock_get, _mock_key):
        response = mock_get.return_value
        response.json.return_value = {
            "results": [
                {
                    "lat": 11.490528,
                    "lon": 77.350527,
                    "name": "Erode",
                    "result_type": "county",
                    "county": "Erode",
                    "formatted": "Erode, India",
                },
                {
                    "lat": 11.330648,
                    "lon": 77.727652,
                    "name": "Erode",
                    "city": "Erode",
                    "result_type": "city",
                    "formatted": "Erode - 638001, TN, India",
                },
            ]
        }

        location = geocode_address("erode")

        self.assertEqual(location["latitude"], 11.330648)
        self.assertEqual(location["longitude"], 77.727652)
        self.assertEqual(location["formatted"], "Erode - 638001, TN, India")
        self.assertEqual(mock_get.call_args.kwargs["params"]["limit"], 5)

    @patch("routing.services.get_api_key", return_value="test-key")
    @patch("routing.services.requests.get")
    def test_unroutable_geocode_has_a_helpful_non_secret_error(
        self,
        mock_get,
        _mock_key,
    ):
        response = requests.Response()
        response.status_code = 400
        response._content = (
            b'{"message":"No suitable edges near location. Please check '
            b'waypoint coordinate order (lat/lon)."}'
        )
        mock_get.return_value = response

        with self.assertRaises(APIException) as error:
            calculate_route(
                {"latitude": 11.490528, "longitude": 77.350527},
                {"latitude": 11.101781, "longitude": 77.345192},
            )

        self.assertIn("Add the city, state, and country", str(error.exception))
        self.assertNotIn("apiKey", str(error.exception))

    @patch("routing.services.get_api_key", return_value="test-key")
    @patch("routing.services.requests.get")
    def test_provider_instructions_are_preserved(self, mock_get, _mock_key):
        response = mock_get.return_value
        response.json.return_value = {
            "features": [{
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[77.0, 11.0], [78.0, 12.0]],
                },
                "properties": {
                    "distance": 75,
                    "time": 3600,
                    "legs": [{
                        "distance": 75,
                        "time": 3600,
                        "steps": [{
                            "distance": 1.5,
                            "time": 90,
                            "instruction": {"text": "Turn left"},
                        }],
                    }],
                },
            }]
        }

        route = calculate_route(
            {"latitude": 11.0, "longitude": 77.0},
            {"latitude": 12.0, "longitude": 78.0},
        )

        self.assertEqual(
            route["legs"][0]["steps"][0]["instruction"],
            "Turn left",
        )
        self.assertNotIn("road_name", route["legs"][0]["steps"][0])
