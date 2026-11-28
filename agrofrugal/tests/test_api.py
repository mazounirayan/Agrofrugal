from __future__ import annotations

import os
from pathlib import Path

os.environ["DEMO_MODE"] = "true"
os.environ["FAQ_PATH"] = str(Path(__file__).parents[1] / "data/faq_demo.json")
os.environ["REDIS_URL"] = "redis://localhost:6379/0"

import pytest
import redis
from fastapi.testclient import TestClient

from agrofrugal.app import app


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def ping(self) -> bool:
        return True

    async def get(self, key: str) -> str | None:
        return self.values.get(key)

    async def setex(self, key: str, ttl: int, value: str) -> bool:
        self.values[key] = value
        return True

    async def aclose(self) -> None:
        return None


@pytest.fixture
def fake_redis(monkeypatch: pytest.MonkeyPatch) -> FakeRedis:
    redis = FakeRedis()
    monkeypatch.setattr("redis.asyncio.from_url", lambda *args, **kwargs: redis)
    return redis


def test_health(fake_redis: FakeRedis) -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["mode"] == "demo"
    assert data["model_loaded"] is False
    assert data["redis_connected"] is True


def test_diagnose_maladie(fake_redis: FakeRedis) -> None:
    with TestClient(app) as client:
        response = client.post(
            "/diagnose",
            json={"message": "J'ai de la pourriture sur mes tomates"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["intent"] == "maladie"
    assert data["entities"]["culture"] == "tomate"
    assert data["mode"] == "demo"
    assert data["answer"]


def test_diagnose_irrigation(fake_redis: FakeRedis) -> None:
    with TestClient(app) as client:
        response = client.post(
            "/diagnose",
            json={"message": "Quand arroser mes vignes ?"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["intent"] == "irrigation"
    assert data["entities"]["culture"] == "vigne"


def test_diagnose_recolte_et_accents(fake_redis: FakeRedis) -> None:
    with TestClient(app) as client:
        response = client.post(
            "/diagnose",
            json={"message": "Quand récolter le maïs ?"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["intent"] == "recolte"
    assert data["entities"]["culture"] == "mais"


def test_cache_logic(fake_redis: FakeRedis) -> None:
    payload = {"message": "Quand arroser mes tomates ?"}

    with TestClient(app) as client:
        first = client.post("/diagnose", json=payload)
        second = client.post("/diagnose", json=payload)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["cached"] is False
    assert second.json()["cached"] is True
    assert len(fake_redis.values) == 1


def test_message_trop_court(fake_redis: FakeRedis) -> None:
    with TestClient(app) as client:
        response = client.post("/diagnose", json={"message": "x"})

    assert response.status_code == 422


def test_metrics_prometheus(fake_redis: FakeRedis) -> None:
    with TestClient(app) as client:
        response = client.get("/metrics/")

    assert response.status_code == 200
    assert "co2_kg_total" in response.text
    assert "codecarbon_available" in response.text
    assert "http_requests_total" in response.text


def test_redis_indisponible(monkeypatch: pytest.MonkeyPatch) -> None:
    def unavailable(*args, **kwargs):
        raise redis.ConnectionError("Redis de test indisponible")

    monkeypatch.setattr("redis.asyncio.from_url", unavailable)

    with TestClient(app) as client:
        health = client.get("/health")
        response = client.post("/diagnose", json={"message": "Quand arroser mes tomates ?"})

    assert health.status_code == 200
    assert health.json()["redis_connected"] is False
    assert response.status_code == 200
    assert response.json()["cached"] is False


@pytest.mark.parametrize("message", ["J'ai beaucoup de plants", "Ma maison est chaude"])
def test_pas_de_faux_positif_demo(message: str, fake_redis: FakeRedis) -> None:
    with TestClient(app) as client:
        response = client.post("/diagnose", json={"message": message})

    assert response.status_code == 200
    assert response.json()["intent"] == "inconnu"
    assert response.json()["confidence"] == 0.0


def test_pas_de_reponse_d_une_autre_culture(fake_redis: FakeRedis) -> None:
    with TestClient(app) as client:
        response = client.post(
            "/diagnose",
            json={"message": "Quand arroser mes carottes ?"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["intent"] == "irrigation"
    assert data["entities"]["culture"] == "carotte"
    assert "Aucune réponse trouvée" in data["answer"]
    assert data["confidence"] == 0.0
