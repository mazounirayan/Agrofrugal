from __future__ import annotations

import pytest

import shared.codecarbon_middleware as carbon_module
from shared.codecarbon_middleware import CodeCarbonMiddleware


async def dummy_app(scope, receive, send) -> None:
    return None


class FakeTracker:
    values = iter((0.1, 0.3, 0.3))

    def __init__(self, *args, **kwargs) -> None:
        return None

    def start(self) -> None:
        return None

    def flush(self) -> float:
        return next(self.values)

    def stop(self) -> None:
        return None


def test_codecarbon_utilise_des_deltas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(carbon_module, "EmissionsTracker", FakeTracker)
    middleware = CodeCarbonMiddleware(dummy_app)

    assert middleware._measure_delta() == pytest.approx(0.1)
    assert middleware._measure_delta() == pytest.approx(0.2)
    assert middleware._measure_delta() == pytest.approx(0.0)
    assert middleware._last_cumulative_kg == pytest.approx(0.3)
