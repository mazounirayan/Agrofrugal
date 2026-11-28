# Protocole d'évaluation

Le dépôt ne contient pas de résultats de performance vérifiés. Les valeurs de `soutenance.md` sont des affirmations historiques, pas des mesures reproductibles avec les fichiers actuels.

## 1. Accuracy

- Utiliser un jeu de test annoté avec les champs `message` et `intent`.
- Séparer les données d'entraînement et de test.
- Exécuter le même jeu de test en mode démo et en mode DistilBERT.
- Calculer le nombre de prédictions correctes divisé par le nombre total.

Le mode démo mesure seulement les règles heuristiques. Il ne mesure pas la qualité du modèle.

## 2. Latence P95

- Fixer une machine, un processeur et une version de Python.
- Consigner le nombre de requêtes et la durée du test.
- Séparer les requêtes avec cache et sans cache.
- Relever le 95e percentile de la latence HTTP.

Ne pas mélanger une latence à chaud et une latence de démarrage du modèle.

## 3. CO2 par inférence

- Installer `agrofrugal/requirements-monitoring.txt`.
- Fixer la localisation, le matériel et la période de mesure.
- Mesurer les émissions totales avec CodeCarbon.
- Diviser le total par le nombre d'inférences réellement exécutées.

Sans cette mesure, la valeur CO2 reste `[À MESURER]`.

## 4. Taille du modèle et de l'image

```bash
python agrofrugal/scripts/quantize.py --base-model <checkpoint_fine_tune>
docker build -f agrofrugal/Dockerfile -t agrofrugal:demo .
docker image inspect agrofrugal:demo --format '{{.Size}}'
```

## 5. Green Gate

Après avoir produit un rapport réel :

```bash
python agrofrugal/evaluate.py --metrics agrofrugal/out/metrics.json
```

Schéma attendu :

```json
{
  "accuracy": 0.0,
  "co2_kg_per_inference": 0.0
}
```

Les valeurs ci-dessus sont des exemples de format, pas des résultats. Le script échoue si le fichier est absent ou si les seuils ne sont pas respectés.
