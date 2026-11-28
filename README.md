# AgroFrugal

Prototype ESGI d’API HTTP pour le diagnostic agricole. Il fonctionne sans modèle avec des règles de démonstration, et peut charger un DistilBERT INT8 si un checkpoint fine-tuné est fourni.

Le flux SMS n’est pas intégré : le dépôt expose le cœur HTTP qu’un adaptateur SMS pourrait appeler.

## Architecture

```mermaid
flowchart LR
    C[Client HTTP] --> API[FastAPI]
    API --> CACHE{Cache Redis}
    CACHE -->|Hit| API
    CACHE -->|Miss| MOTEUR{Moteur}
    MOTEUR -->|DEMO_MODE=true| REGLES[Règles déterministes]
    MOTEUR -->|DEMO_MODE=false| BERT[DistilBERT INT8]
    REGLES --> FAQ[FAQ JSON]
    BERT --> FAQ
    FAQ --> API
    API -->|Réponse JSON| C
    API --> METRICS[Prometheus /metrics]
```

## Ce que j’ai fait

> À compléter avec la contribution réelle de Rayan. Si le projet a été réalisé en groupe, précise aussi le périmètre des autres membres.

- **[MA PART : ...]**
- [Si applicable] API FastAPI et endpoint `/diagnose`.
- [Si applicable] Cache Redis et métriques Prometheus.
- [Si applicable] Script de quantification et documentation du protocole d’évaluation.
- [Si applicable] Docker Compose, tests et workflow CI.

## Résultats

Aucun chiffre de performance n’est présenté comme une mesure reproductible dans cette version.

| Indicateur | Résultat | Mesure à faire |
|---|---:|---|
| Accuracy du modèle | [À MESURER] | Jeu de test annoté, séparé de l’entraînement |
| CO2 par inférence | [À MESURER] | CodeCarbon sur un matériel et une période documentés |
| Latence P95 | [À MESURER] | Benchmark HTTP avec et sans cache |
| Taille du modèle INT8 | [À MESURER] | Sortie de `scripts/quantize.py` |
| Taille de l’image Docker | [À MESURER] | `docker image inspect agrofrugal:demo` |

Les anciennes valeurs de `soutenance.md` sont conservées comme traces du projet, mais ne sont pas validées par les fichiers actuels. Le protocole est dans `docs/evaluation.md`.

## Stack technique

- Python 3.12
- FastAPI
- Redis
- Prometheus
- Docker et Docker Compose
- DistilBERT et PyTorch en option
- CodeCarbon en option
- Kubernetes : template historique, non validé

## Lancer le projet

Prérequis : Docker et Docker Compose.

```bash
git clone https://github.com/mazounirayan/Agrofrugal.git
cd Agrofrugal
docker compose up --build -d
curl --fail http://localhost:8000/health && curl --fail -X POST http://localhost:8000/diagnose -H 'Content-Type: application/json' -d '{"message":"Quand arroser mes tomates ?"}'
```

L’API est disponible sur `http://localhost:8000` et Prometheus sur `http://localhost:9090`.

Pour arrêter les services :

```bash
docker compose down
```

## Lancer en local avec Python

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r agrofrugal/requirements.txt
DEMO_MODE=true FAQ_PATH=agrofrugal/data/faq_demo.json python -m uvicorn agrofrugal.app:app --reload
```

Redis est optionnel en local. S’il est absent, l’API fonctionne sans cache.

## Activer le mode DistilBERT

Le checkpoint source doit être fine-tuné pour trois classes : `maladie`, `irrigation`, `recolte`.

```bash
python -m pip install -r agrofrugal/requirements-model.txt
python agrofrugal/scripts/quantize.py --base-model <checkpoint_fine_tune>
DEMO_MODE=false MODEL_PATH=agrofrugal/models/distilbert-int8 python -m uvicorn agrofrugal.app:app --reload
```

Le script vérifie que le checkpoint expose trois labels. Tu dois fournir un modèle réellement fine-tuné : cette présence de labels ne prouve pas, à elle seule, la qualité du modèle. Aucun modèle entraîné n’est versionné.

## Tests et CI

```bash
python -m pytest -q
python -m compileall -q agrofrugal shared
```

Le workflow `.github/workflows/ci.yml` installe les dépendances, lance les tests et construit l’image Docker. Il ne prétend pas mesurer l’accuracy ou le CO2.

Pour activer la mesure CO2 optionnelle :

```bash
python -m pip install -r agrofrugal/requirements-monitoring.txt
```

La métrique `codecarbon_available` indique si CodeCarbon est actif. Sans lui, les valeurs CO2 restent à zéro et ne doivent pas être interprétées comme une mesure.

Pour vérifier un rapport de mesures réel :

```bash
python agrofrugal/evaluate.py --metrics agrofrugal/out/metrics.json
```

## Données

- La FAQ de démonstration est fictive et placée sous licence CC0.
- La FAQ historique n’a pas de source ni de licence documentée. Elle n’est pas utilisée par défaut.
- Le modèle de base `distilbert-base-uncased` est distribué sous licence Apache-2.0. Un éventuel checkpoint fine-tuné doit avoir sa propre documentation.

## Limites et pistes d’amélioration

- Le mode démo utilise des règles : il ne démontre pas la qualité d’un modèle.
- Le mode DistilBERT nécessite un jeu de données annoté et un checkpoint fine-tuné, absents du dépôt.
- L’intégration SMS, les mesures de performance et le déploiement Kubernetes restent à réaliser ou à valider.
