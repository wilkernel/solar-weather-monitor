"""
Testes unitários para OpenMeteoClient.
"""
from unittest.mock import Mock, patch

import pytest
import requests

from src.infra.http.openmeteo_client import OpenMeteoClient


@pytest.fixture
def client():
    return OpenMeteoClient(
        latitude=-19.5186,
        longitude=-42.6289,
        timeout=15,
        max_retries=3,
        retry_backoff_base=2,
    )


@patch("src.infra.http.openmeteo_client.requests.Session.get")
def test_fetch_forecast_success(mock_get, client):
    mock_response = Mock()
    mock_response.json.return_value = {"hourly": {"time": ["2025-01-01T00:00"]}, "daily": {}}
    mock_response.raise_for_status = Mock()
    mock_get.return_value = mock_response

    result = client.fetch_forecast()

    assert result["hourly"]["time"] == ["2025-01-01T00:00"]
    mock_get.assert_called_once()


@patch("src.infra.http.openmeteo_client.requests.Session.get")
def test_fetch_forecast_sends_location_and_timeout(mock_get, client):
    mock_get.return_value = Mock(json=Mock(return_value={}), raise_for_status=Mock())

    client.fetch_forecast(forecast_days=3)

    _, kwargs = mock_get.call_args
    assert kwargs["params"]["latitude"] == -19.5186
    assert kwargs["params"]["longitude"] == -42.6289
    assert kwargs["params"]["timezone"] == "America/Sao_Paulo"
    assert kwargs["params"]["forecast_days"] == 3
    assert kwargs["timeout"] == 15


@patch("src.infra.http.openmeteo_client.requests.Session.get")
def test_fetch_forecast_http_error_is_raised(mock_get, client):
    mock_response = Mock()
    mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError(
        "500 Server Error", response=Mock(status_code=500)
    )
    mock_get.return_value = mock_response

    with pytest.raises(requests.exceptions.HTTPError):
        client.fetch_forecast()


@patch("src.infra.http.openmeteo_client.requests.Session.get")
def test_fetch_forecast_network_error_is_raised(mock_get, client):
    mock_get.side_effect = requests.exceptions.ConnectionError("sem rede")

    with pytest.raises(requests.exceptions.RequestException):
        client.fetch_forecast()


def test_session_has_retry_adapter(client):
    adapter = client.session.get_adapter("https://api.open-meteo.com")
    assert adapter.max_retries.total == 3
    assert 503 in adapter.max_retries.status_forcelist
