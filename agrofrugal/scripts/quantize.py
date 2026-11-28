"""Quantifie un checkpoint DistilBERT déjà fine-tuné pour 3 intentions.

Exemple :
    python agrofrugal/scripts/quantize.py --base-model ./checkpoint-fine-tune

Le checkpoint source doit contenir une tête de classification entraînée.
Ce script refuse de transformer distilbert-base-uncased en modèle entraîné.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch
from transformers import AutoModelForTokenClassification, AutoTokenizer

BASE_DIR = Path(__file__).parent.parent
DEFAULT_OUTPUT = BASE_DIR / "models/distilbert-int8"
DEFAULT_METRICS_PATH = BASE_DIR / "out/model_size_bytes.json"
EXPECTED_LABELS = 3


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-model", required=True, help="Chemin ou dépôt Hugging Face du checkpoint fine-tuné")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    tokenizer = AutoTokenizer.from_pretrained(args.base_model)
    model = AutoModelForTokenClassification.from_pretrained(args.base_model)

    if model.config.num_labels != EXPECTED_LABELS:
        raise ValueError(
            f"Le checkpoint doit avoir {EXPECTED_LABELS} labels, trouvé {model.config.num_labels}."
        )

    expected_labels = ["maladie", "irrigation", "recolte"]
    labels = [model.config.id2label[index] for index in range(EXPECTED_LABELS)]
    if labels != expected_labels:
        raise ValueError(
            f"Ordre des labels incompatible : attendu {expected_labels}, trouvé {labels}."
        )

    args.output.mkdir(parents=True, exist_ok=True)
    if "qnnpack" in torch.backends.quantized.supported_engines:
        torch.backends.quantized.engine = "qnnpack"
    model_int8 = torch.quantization.quantize_dynamic(
        model,
        {torch.nn.Linear},
        dtype=torch.qint8,
    )

    torch.save(model_int8.state_dict(), args.output / "pytorch_model.bin")
    model.config.save_pretrained(args.output)
    tokenizer.save_pretrained(args.output)

    size_bytes = sum(path.stat().st_size for path in args.output.rglob("*") if path.is_file())
    DEFAULT_METRICS_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_METRICS_PATH.write_text(
        json.dumps({"model_size_bytes": size_bytes}, indent=2),
        encoding="utf-8",
    )

    print(f"Modèle INT8 écrit dans {args.output}")
    print(f"Taille mesurée : {size_bytes} octets")


if __name__ == "__main__":
    main()
