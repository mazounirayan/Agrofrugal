"""AgroFrugal - API HTTP de diagnostic agricole.

Le mode démo utilise des règles explicites et ne nécessite aucun modèle.
Le mode DistilBERT nécessite un checkpoint fine-tuné généré par scripts/quantize.py.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
import unicodedata
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import redis.asyncio as redis
from fastapi import FastAPI, HTTPException
from prometheus_client import Counter, Histogram, make_asgi_app
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from shared.codecarbon_middleware import CodeCarbonMiddleware

logger = logging.getLogger("agrofrugal")

INTENTS = ["maladie", "irrigation", "recolte"]
DEMO_MODE = os.getenv("DEMO_MODE", "true").strip().lower() in {"1", "true", "yes", "on"}
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
FAQ_PATH = Path(os.getenv("FAQ_PATH", str(Path(__file__).parent / "data/faq_demo.json")))
MODEL_PATH = Path(os.getenv("MODEL_PATH", str(Path(__file__).parent / "models/distilbert-int8")))
CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "86400"))

INFERENCE_SECONDS = Histogram("model_inference_seconds", "Latence du mode DistilBERT INT8")
CACHE_HITS = Counter("cache_hits_total", "Réponses lues dans Redis")
CACHE_MISSES = Counter("cache_misses_total", "Réponses calculées puis écrites dans Redis")
REQUEST_SECONDS = Histogram(
    "http_request_duration_seconds",
    "Latence des requêtes HTTP",
    buckets=(0.01, 0.025, 0.05, 0.1, 0.2, 0.5, 1.0),
)
REQUESTS_TOTAL = Counter("http_requests_total", "Requêtes HTTP", labelnames=("endpoint", "status"))

MODE = "demo" if DEMO_MODE else "distilbert-int8"

_redis: redis.Redis | None = None
_faq: list[dict[str, Any]] = []
_model: Any = None
_tokenizer: Any = None


class DiagnoseRequest(BaseModel):
    message: str = Field(..., min_length=3, max_length=320, description="Message à analyser")
    phone_hash: str | None = Field(None, max_length=64, description="Identifiant optionnel haché")


class DiagnoseResponse(BaseModel):
    intent: str
    entities: dict[str, str]
    answer: str
    confidence: float
    cached: bool
    latency_ms: float
    mode: str


def _load_faq() -> list[dict[str, Any]]:
    try:
        data = json.loads(FAQ_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RuntimeError(f"FAQ introuvable : {FAQ_PATH}") from exc
    if not isinstance(data, list) or not data:
        raise RuntimeError(f"FAQ vide ou invalide : {FAQ_PATH}")
    return data


def _load_model() -> None:
    """Charge un state dict INT8 dans une architecture quantifiée cohérente."""
    global _model, _tokenizer

    try:
        import torch
        from transformers import (
            AutoConfig,
            AutoModelForTokenClassification,
            AutoTokenizer,
        )
    except ImportError as exc:
        raise RuntimeError(
            "Le mode DistilBERT nécessite agrofrugal/requirements-model.txt"
        ) from exc

    if not MODEL_PATH.is_dir():
        raise RuntimeError(
            f"Modèle absent : {MODEL_PATH}. Lance scripts/quantize.py avec un checkpoint fine-tuné."
        )

    _tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH)
    config = AutoConfig.from_pretrained(MODEL_PATH)
    if config.num_labels != len(INTENTS):
        raise RuntimeError(
            f"Le checkpoint doit avoir {len(INTENTS)} labels, trouvé {config.num_labels}."
        )

    labels = [config.id2label[index] for index in range(len(INTENTS))]
    if labels != INTENTS:
        raise RuntimeError(
            f"Ordre des labels incompatible : attendu {INTENTS}, trouvé {labels}."
        )

    model = AutoModelForTokenClassification.from_config(config)
    if "qnnpack" in torch.backends.quantized.supported_engines:
        torch.backends.quantized.engine = "qnnpack"
    model = torch.quantization.quantize_dynamic(model, {torch.nn.Linear}, dtype=torch.qint8)
    state_dict = torch.load(MODEL_PATH / "pytorch_model.bin", map_location="cpu", weights_only=True)
    model.load_state_dict(state_dict)
    _model = model.eval()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _redis, _faq
    _faq = _load_faq()

    if not DEMO_MODE:
        _load_model()

    try:
        _redis = redis.from_url(
            REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        await _redis.ping()
    except redis.RedisError:
        logger.warning("Redis indisponible : le cache est désactivé.")
        _redis = None

    yield

    if _redis is not None:
        await _redis.aclose()


app = FastAPI(
    title="AgroFrugal",
    version="0.2.0",
    description="Prototype ESGI de diagnostic agricole par HTTP",
    lifespan=lifespan,
)
app.add_middleware(CodeCarbonMiddleware, project_name="agrofrugal")
app.mount("/metrics", make_asgi_app())


def _normalize(text: str) -> str:
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", text.lower())
        if not unicodedata.combining(char)
    )


DEMO_INTENT_KEYWORDS = {
    "irrigation": ("irrigation", "arroser", "arrosage", "eau", "secheresse"),
    "recolte": ("recolte", "recolter", "maturite", "cueillir"),
    "maladie": (
        "maladie",
        "mildiou",
        "pourriture",
        "chlorose",
        "jaune",
        "parasite",
        "traitement",
    ),
}

CULTURE_ALIASES = (
    ("pommes de terre", "pomme_de_terre"),
    ("pomme de terre", "pomme_de_terre"),
    ("patate", "pomme_de_terre"),
    ("pommier", "pommier"),
    ("pomme", "pommier"),
    ("vigne", "vigne"),
    ("vignes", "vigne"),
    ("raisin", "vigne"),
    ("tomate", "tomate"),
    ("courgette", "courgette"),
    ("courge", "courge"),
    ("carotte", "carotte"),
    ("salade", "salade"),
    ("ble", "ble"),
    ("mais", "mais"),
    ("feve", "feve"),
)


def _contains_term(text: str, term: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(term)}s?(?!\w)", text) is not None


def _extract_demo(message: str) -> tuple[str, dict[str, str], float]:
    """Classifieur de démonstration déterministe, sans prétention de ML."""
    normalized = _normalize(message)

    intent = "inconnu"
    for candidate, keywords in DEMO_INTENT_KEYWORDS.items():
        if any(_contains_term(normalized, keyword) for keyword in keywords):
            intent = candidate
            break

    culture = "non_specifie"
    for alias, value in CULTURE_ALIASES:
        if _contains_term(normalized, alias):
            culture = value
            break

    confidence = 0.6 if intent != "inconnu" else 0.0
    return intent, {"culture": culture}, confidence


def _extract_model(message: str) -> tuple[str, dict[str, str], float]:
    if _model is None or _tokenizer is None:
        raise RuntimeError("Le modèle DistilBERT n'est pas chargé.")

    import torch

    with INFERENCE_SECONDS.time():
        inputs = _tokenizer(message, return_tensors="pt", truncation=True, max_length=64)
        with torch.no_grad():
            outputs = _model(**inputs)

        probs = torch.softmax(outputs.logits[0, 0, :], dim=0)
        intent_idx = torch.argmax(probs).item()
        confidence = float(probs[intent_idx].item())

    intent = INTENTS[intent_idx] if intent_idx < len(INTENTS) else "maladie"

    normalized = _normalize(message)
    culture = "non_specifie"
    for alias, value in CULTURE_ALIASES:
        if _contains_term(normalized, alias):
            culture = value
            break

    return intent, {"culture": culture}, round(confidence, 3)


def _find_faq(intent: str, entities: dict[str, str]) -> tuple[str, float]:
    culture = entities.get("culture", "non_specifie")
    allowed_cultures = {culture}
    if culture == "non_specifie":
        allowed_cultures.update({"general", "non_specifie"})

    matches = [
        item
        for item in _faq
        if item.get("intent") == intent
        and item.get("entities", {}).get("culture") in allowed_cultures
    ]
    if not matches:
        return "Aucune réponse trouvée pour cette culture. Contactez un conseiller agricole.", 0.0
    return str(matches[0]["answer"]), 0.8


def _cache_key(message: str) -> str:
    normalized = _normalize(message).strip()
    payload = f"{MODE}:{normalized}".encode()
    return "diag:" + hashlib.sha256(payload).hexdigest()[:24]


@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "mode": MODE,
        "faq_loaded": len(_faq),
        "model_loaded": _model is not None,
        "redis_connected": _redis is not None,
    }


@app.post("/diagnose", response_model=DiagnoseResponse)
async def diagnose(req: DiagnoseRequest) -> DiagnoseResponse:
    global _redis
    start = time.perf_counter()
    key = _cache_key(req.message)

    cached = None
    if _redis is not None:
        try:
            cached = await _redis.get(key)
        except redis.RedisError:
            logger.warning("Lecture Redis impossible : cache ignoré.")
            _redis = None

    if cached:
        CACHE_HITS.inc()
        data = json.loads(cached)
        latency = (time.perf_counter() - start) * 1000
        REQUEST_SECONDS.observe(latency / 1000)
        REQUESTS_TOTAL.labels("/diagnose", "200").inc()
        return DiagnoseResponse(**data, cached=True, latency_ms=latency, mode=MODE)

    CACHE_MISSES.inc()
    try:
        if DEMO_MODE:
            intent, entities, conf_intent = _extract_demo(req.message)
        else:
            intent, entities, conf_intent = await run_in_threadpool(_extract_model, req.message)
        answer, conf_faq = _find_faq(intent, entities)
    except Exception as exc:
        REQUESTS_TOTAL.labels("/diagnose", "500").inc()
        logger.exception("Erreur pendant le diagnostic")
        raise HTTPException(status_code=500, detail="diagnostic indisponible") from exc

    payload = {
        "intent": intent,
        "entities": entities,
        "answer": answer,
        "confidence": round(conf_intent * conf_faq, 3),
    }

    if _redis is not None:
        try:
            await _redis.setex(key, CACHE_TTL_SECONDS, json.dumps(payload))
        except redis.RedisError:
            logger.warning("Écriture Redis impossible : cache ignoré.")
            _redis = None

    latency = (time.perf_counter() - start) * 1000
    REQUEST_SECONDS.observe(latency / 1000)
    REQUESTS_TOTAL.labels("/diagnose", "200").inc()
    return DiagnoseResponse(**payload, cached=False, latency_ms=latency, mode=MODE)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
