"""Vérifie un rapport de mesures réel contre les seuils AgroFrugal.

Ce script ne fabrique aucune métrique. Il consomme un fichier JSON produit par
un benchmark documenté dans docs/evaluation.md.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ACCURACY_TARGET = 0.92
CO2_TARGET_KG = 0.001
DEFAULT_METRICS_PATH = Path(__file__).parent / "out/metrics.json"


def _number(metrics: dict, key: str) -> float:
    value = metrics.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"mesure manquante ou invalide : {key}")
    if not math.isfinite(float(value)):
        raise ValueError(f"mesure non finie : {key}")
    return float(value)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metrics", type=Path, default=DEFAULT_METRICS_PATH)
    args = parser.parse_args()

    if not args.metrics.is_file():
        print(
            f"Aucun rapport de mesure : {args.metrics}. "
            "Suis docs/evaluation.md avant de lancer ce gate.",
            file=sys.stderr,
        )
        return 2

    try:
        metrics = json.loads(args.metrics.read_text(encoding="utf-8"))
        accuracy = _number(metrics, "accuracy")
        co2_kg = _number(metrics, "co2_kg_per_inference")
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        print(f"Rapport invalide : {exc}", file=sys.stderr)
        return 2

    if not 0.0 <= accuracy <= 1.0:
        print("Rapport invalide : accuracy doit être comprise entre 0 et 1.", file=sys.stderr)
        return 2
    if co2_kg < 0.0:
        print("Rapport invalide : le CO2 ne peut pas être négatif.", file=sys.stderr)
        return 2

    failures: list[str] = []
    if accuracy <= ACCURACY_TARGET:
        failures.append(f"accuracy {accuracy:.4f} <= {ACCURACY_TARGET:.2f}")
    if co2_kg >= CO2_TARGET_KG:
        failures.append(f"CO2 {co2_kg:.6f} kg >= {CO2_TARGET_KG:.3f} kg")

    if failures:
        print("Green Gate : échec")
        for failure in failures:
            print(f"- {failure}")
        return 1

    print("Green Gate : succès")
    print(f"- accuracy : {accuracy:.4f}")
    print(f"- CO2 par inférence : {co2_kg:.6f} kg")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
