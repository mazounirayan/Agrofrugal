from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

EVALUATE = Path(__file__).parents[1] / "evaluate.py"


@pytest.mark.parametrize(
    ("metrics", "expected"),
    [
        ({"accuracy": 0.95, "co2_kg_per_inference": 0.0001}, 0),
        ({"accuracy": 0.90, "co2_kg_per_inference": 0.0001}, 1),
        ({"accuracy": 0.95, "co2_kg_per_inference": 0.002}, 1),
        ({"accuracy": 1.1, "co2_kg_per_inference": 0.0001}, 2),
        ({"accuracy": 0.95, "co2_kg_per_inference": -0.1}, 2),
    ],
)
def test_green_gate(metrics: dict[str, float], expected: int, tmp_path: Path) -> None:
    report = tmp_path / "metrics.json"
    report.write_text(json.dumps(metrics), encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(EVALUATE), "--metrics", str(report)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == expected
