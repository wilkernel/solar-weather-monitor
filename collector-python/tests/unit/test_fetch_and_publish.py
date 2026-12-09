"""
Testes unitários para FetchAndPublishUseCase (fonte Open-Meteo).
"""
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

import pytest
import pytz

from src.application.usecases.fetch_and_publish import FetchAndPublishUseCase
from src.domain.entities.weather_reading import WeatherReading

TZ = pytz.timezone("America/Sao_Paulo")


def _iso(dt: datetime) -> str:
    """Formata como a API Open-Meteo (sem offset, no timezone pedido)."""
    return dt.strftime("%Y-%m-%dT%H:%M")


def _hourly_payload(times):
    n = len(times)
    return {
        "hourly": {
            "time": times,
            "temperature_2m": [25.5] * n,
            "relative_humidity_2m": [70] * n,
            "precipitation": [2.5] * n,
            "wind_speed_10m": [3.2] * n,
            "cloud_cover": [50] * n,
            "weather_code": [3] * n,
        }
    }


def _daily_payload():
    return {
        "daily": {
            "time": ["2025-01-01", "2025-01-02"],
            "temperature_2m_max": [30.0, 32.0],
            "temperature_2m_min": [20.0, 22.0],
            "precipitation_sum": [5.0, 0.0],
            "wind_speed_10m_max": [4.5, 6.0],
            "cloud_cover_mean": [60, 10],
            "weather_code": [61, 0],
        }
    }


class TestFetchAndPublishUseCase:
    @pytest.fixture
    def openmeteo_client(self):
        return Mock()

    @pytest.fixture
    def kafka_producer(self):
        return Mock()

    @pytest.fixture
    def use_case(self, openmeteo_client, kafka_producer):
        return FetchAndPublishUseCase(
            openmeteo_client=openmeteo_client,
            kafka_producer=kafka_producer,
        )

    def test_parse_hourly_maps_fields(self, use_case):
        past = datetime.now(TZ) - timedelta(hours=2)
        readings = use_case._parse_hourly_data_openmeteo(_hourly_payload([_iso(past)]))

        assert len(readings) == 1
        r = readings[0]
        assert r.temperature_c == 25.5
        assert r.relative_humidity == 70
        assert r.precipitation_mm == 2.5
        assert r.wind_speed_m_s == 3.2
        assert r.clouds_percent == 50
        assert r.weather_code == 3
        assert r.timestamp.tzinfo is not None

    def test_parse_hourly_ignores_future_entries(self, use_case):
        now = datetime.now(TZ)
        times = [_iso(now - timedelta(hours=1)), _iso(now + timedelta(hours=5))]
        readings = use_case._parse_hourly_data_openmeteo(_hourly_payload(times))

        assert len(readings) == 1

    def test_parse_hourly_empty_payload(self, use_case):
        assert use_case._parse_hourly_data_openmeteo({}) == []

    def test_parse_daily_uses_average_temperature(self, use_case):
        readings = use_case._parse_daily_data_openmeteo(_daily_payload())

        assert len(readings) == 2
        assert readings[0].temperature_c == 25.0
        assert readings[1].temperature_c == 27.0
        assert readings[0].precipitation_mm == 5.0
        assert readings[0].clouds_percent == 60
        assert readings[1].weather_code == 0

    def test_build_message(self, use_case):
        readings = [
            WeatherReading(
                timestamp=datetime.now(tz=TZ),
                temperature_c=25.5,
                relative_humidity=70,
                precipitation_mm=0.0,
                wind_speed_m_s=3.2,
                clouds_percent=50,
                weather_code=0,
            )
        ]

        message = use_case._build_message(readings, "hourly")

        assert message["source"] == "openmeteo"
        assert message["city"] == "Coronel Fabriciano"
        assert message["country"] == "BR"
        assert message["interval"] == "hourly"
        assert len(message["payload"]) == 1
        assert "coords" in message
        assert "fetched_at" in message

    def test_execute_hourly_publishes(self, use_case, openmeteo_client, kafka_producer):
        past = datetime.now(TZ) - timedelta(hours=1)
        openmeteo_client.fetch_forecast.return_value = _hourly_payload([_iso(past)])

        with patch("src.application.usecases.fetch_and_publish.Config") as cfg:
            cfg.COLLECT_INTERVAL_TYPE = "hourly"
            cfg.LATITUDE, cfg.LONGITUDE = -19.5186, -42.6289
            use_case.execute()

        openmeteo_client.fetch_forecast.assert_called_once()
        kafka_producer.publish_to_default_topic.assert_called_once()
        message = kafka_producer.publish_to_default_topic.call_args[0][0]
        assert message["interval"] == "hourly"
        assert len(message["payload"]) == 1

    def test_execute_daily_publishes(self, use_case, openmeteo_client, kafka_producer):
        openmeteo_client.fetch_forecast.return_value = _daily_payload()

        with patch("src.application.usecases.fetch_and_publish.Config") as cfg:
            cfg.COLLECT_INTERVAL_TYPE = "daily"
            cfg.LATITUDE, cfg.LONGITUDE = -19.5186, -42.6289
            use_case.execute()

        message = kafka_producer.publish_to_default_topic.call_args[0][0]
        assert message["interval"] == "daily"
        assert len(message["payload"]) == 2

    def test_execute_without_readings_does_not_publish(
        self, use_case, openmeteo_client, kafka_producer
    ):
        openmeteo_client.fetch_forecast.return_value = {}

        with patch("src.application.usecases.fetch_and_publish.Config") as cfg:
            cfg.COLLECT_INTERVAL_TYPE = "hourly"
            use_case.execute()

        kafka_producer.publish_to_default_topic.assert_not_called()

    def test_execute_propagates_client_errors(self, use_case, openmeteo_client, kafka_producer):
        openmeteo_client.fetch_forecast.side_effect = RuntimeError("API fora do ar")

        with pytest.raises(RuntimeError):
            use_case.execute()

        kafka_producer.publish_to_default_topic.assert_not_called()
