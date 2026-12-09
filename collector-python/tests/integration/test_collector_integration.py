"""
Testes de integração para o collector (Open-Meteo -> Kafka).

Precisam de um Kafka acessível e de acesso à internet. Para rodar:
    docker compose up -d zookeeper kafka
    RUN_INTEGRATION=1 pytest -m integration
"""
import json
import os

import pytest

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("RUN_INTEGRATION") != "1",
        reason="defina RUN_INTEGRATION=1 com Kafka rodando",
    ),
]


@pytest.fixture
def kafka_consumer():
    from kafka import KafkaConsumer
    from src.shared.config import Config

    consumer = KafkaConsumer(
        Config.KAFKA_TOPIC_RAW,
        bootstrap_servers=Config.KAFKA_BOOTSTRAP_SERVERS.split(","),
        auto_offset_reset="earliest",
        consumer_timeout_ms=10000,
    )
    yield consumer
    consumer.close()


def test_end_to_end_collection_and_publish(kafka_consumer):
    """Fluxo completo: buscar dados na Open-Meteo e publicar no Kafka."""
    from src.application.usecases.fetch_and_publish import FetchAndPublishUseCase
    from src.infra.http.openmeteo_client import OpenMeteoClient
    from src.infra.messaging.kafka_producer import KafkaProducerImpl
    from src.shared.config import Config

    client = OpenMeteoClient(
        latitude=Config.LATITUDE,
        longitude=Config.LONGITUDE,
        timezone=Config.TIMEZONE,
    )
    kafka_producer = KafkaProducerImpl()
    use_case = FetchAndPublishUseCase(openmeteo_client=client, kafka_producer=kafka_producer)

    try:
        use_case.execute()
        messages = list(kafka_consumer)
    finally:
        kafka_producer.close()

    assert len(messages) > 0
    message = json.loads(messages[-1].value.decode("utf-8"))
    assert message["source"] == "openmeteo"
    assert message["city"] == "Coronel Fabriciano"
    assert len(message["payload"]) > 0

    first = message["payload"][0]
    for field in ("temperature_c", "clouds_percent", "precipitation_mm", "wind_speed_m_s"):
        assert field in first
