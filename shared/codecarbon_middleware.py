"""Middleware de latence et mesure CO2 optionnelle.

CodeCarbon est optionnel : sans cette dépendance, l'API fonctionne et expose
la latence. La métrique `codecarbon_available` indique explicitement si une
mesure CO2 est disponible.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable

from prometheus_client import Gauge
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

try:
    from codecarbon import EmissionsTracker
except ImportError:
    EmissionsTracker = None

logger = logging.getLogger("agrofrugal.carbon")
CO2_TOTAL = Gauge("co2_kg_total", "CO2 cumulé estimé par CodeCarbon, en kg")
CODECARBON_AVAILABLE = Gauge("codecarbon_available", "CodeCarbon est-il actif ? 1 oui, 0 non")


class CodeCarbonMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, project_name: str = "frugal-api", measure_power_secs: int = 15):
        super().__init__(app)
        self.project_name = project_name
        self._total_kg = 0.0
        self._last_cumulative_kg = 0.0
        self._tracker = None

        if EmissionsTracker is not None:
            self._tracker = EmissionsTracker(
                project_name=project_name,
                measure_power_secs=measure_power_secs,
                save_to_file=False,
                log_level="error",
                tracking_mode="process",
            )
            self._tracker.start()

        CODECARBON_AVAILABLE.set(1 if self._tracker is not None else 0)

    def _measure_delta(self) -> float:
        if self._tracker is None:
            return 0.0

        try:
            cumulative = float(self._tracker.flush() or 0.0)
        except Exception:
            logger.debug("Mesure CodeCarbon indisponible", exc_info=True)
            return 0.0

        delta = max(cumulative - self._last_cumulative_kg, 0.0)
        self._last_cumulative_kg = cumulative
        return delta

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        elapsed = time.perf_counter() - start

        delta_kg = self._measure_delta()
        self._total_kg += delta_kg
        CO2_TOTAL.set(self._total_kg)

        response.headers["X-CO2-kg"] = f"{delta_kg:.6f}"
        response.headers["X-Latency-ms"] = f"{elapsed * 1000:.2f}"
        response.headers["X-CO2-Total-kg"] = f"{self._total_kg:.6f}"
        response.headers["X-CO2-Measured"] = "true" if self._tracker is not None else "false"
        return response

    def __del__(self):
        if self._tracker is not None:
            try:
                self._tracker.stop()
            except Exception:
                logger.debug("Arrêt CodeCarbon impossible", exc_info=True)
