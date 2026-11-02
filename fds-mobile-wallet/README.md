# FDS Mobile Wallet

Système de détection de fraude (Fraud Detection System) en temps réel pour une application de mobile wallet, dans le contexte du marché tunisien et en conformité avec les exigences réglementaires BCT, TUNPAY et CTAF.

## Vue d'ensemble

| Sprint | Objectif | Statut |
|--------|----------|--------|
| **0** | Cadre, EDA PaySim, typologies de fraude | Fait |
| **1** | Feature engineering batch (`features.parquet`) | Fait |
| **2** | Moteur de règles + état Redis (vélocité) | Fait |
| **3** | Scoring ML (Isolation Forest → XGBoost) + SHAP | Fait |
| **4** | API FastAPI de scoring unifié | Fait |
| **Infra** | Docker (Redis, API, Kafka) + générateur de charge | Fait |

**Chaîne de scoring :** transaction → règles (Redis) → ML (si pas déjà `BLOCK`) → décision finale `ACCEPT` / `REVIEW` / `BLOCK` + raisons.

## Périmètre fonctionnel — Sprint 0

Les typologies de fraude ciblées en priorité :

- **Structuring** — fractionnement de montants pour contourner les seuils de déclaration
- **Abus de vélocité** — volume ou fréquence anormale de transactions sur une fenêtre temporelle courte
- **Fraude à la connexion** — comportements suspects liés à l'authentification ou à la prise de contrôle de compte *(hors scope implémenté pour l'instant)*

> **Note :** l'analyse de graphes (Neo4j / NetworkX) est un **bonus optionnel**, hors scope ferme du projet.

## Contrainte de latence

Le moteur de scoring doit répondre en **quelques dizaines de millisecondes** par transaction évaluée, afin de rester compatible avec un flux temps réel.

## Architecture

| Module | Rôle |
|--------|------|
| `src/features/` | Feature engineering batch (Sprint 1) |
| `src/rules/` | Moteur de règles temps réel + `VelocityStore` Redis (Sprint 2) |
| `src/ml/` | Entraînement et explicabilité ML (Sprint 3) |
| `src/api/` | API FastAPI d'exposition du scoring (Sprint 4) |
| `models/` | Modèles sérialisés (`isolation_forest.pkl`, `xgboost_model.pkl`, `model_config.pkl`) |
| `notebooks/` | Explorations et EDA |
| `docker-compose.yml` | Stack Redis + API + Kafka (KRaft) |
| `generate_transactions.py` | Générateur de charge (100k tx, mode API ou Kafka) |

```
PaySim CSV
    │
    ▼
feature_engineering.py ──► features.parquet
    │
    ▼
train.py ──► models/ (IF + XGBoost)
    │
    ▼
POST /score-transaction ◄── Redis (vélocité par compte)
    │
    ├── règles (instantané + historique court terme)
    └── ML (Isolation Forest + XGBoost, sauf si BLOCK déjà décidé)
```

## Installation

```bash
# Créer et activer un environnement virtuel
python -m venv venv

# Windows
venv\Scripts\activate

# Linux / macOS
source venv/bin/activate

# Dépendances complètes (dev, ML, notebooks, tests, Kafka)
pip install -r requirements.txt

# Dépendances minimales pour l'image Docker API uniquement
pip install -r requirements-api.txt
```

## Dataset PaySim

Le projet s'appuie sur le dataset **PaySim** ([ealaxi/paysim1 sur Kaggle](https://www.kaggle.com/datasets/ealaxi/paysim1)), un simulateur de transactions mobile money inspiré de données réelles.

Placez le fichier CSV téléchargé dans `data/raw/` (ex. `PS_20174392719_1491204439457_log.csv`).

### Option A — CLI Kaggle (avec token API)

1. Créer un compte Kaggle et générer un token API : [Account → API → Create New Token](https://www.kaggle.com/settings/account)
2. Placer le fichier `kaggle.json` dans `~/.kaggle/` (Linux/macOS) ou `%USERPROFILE%\.kaggle\` (Windows)
3. Télécharger le dataset :

```bash
pip install kaggle
kaggle datasets download -d ealaxi/paysim1 -p data/raw/ --unzip
```

### Option B — Téléchargement manuel

1. Ouvrir [https://www.kaggle.com/datasets/ealaxi/paysim1](https://www.kaggle.com/datasets/ealaxi/paysim1)
2. Se connecter à Kaggle, cliquer sur **Download**
3. Extraire l'archive et copier le fichier CSV dans `data/raw/`

## Sprint 1 — Feature engineering

`src/features/feature_engineering.py` transforme les transactions brutes en features exploitables :

- **Solde** : `errorBalanceOrig`, `errorBalanceDest`, `amountToBalanceRatio`, `isAccountEmptied`
- **Vélocité** : `txCountWindow`, `txAmountSumWindow` (fenêtre glissante 24h, implémentation vectorisée)
- **Catégorielles** : one-hot encoding du type de transaction

```bash
# Pipeline complet (~86 s sur 6,3M lignes)
python -m src.features.feature_engineering

# Première exploration
python notebooks/00_eda_quicklook.py
```

Sortie : `data/processed/features.parquet` (6 362 620 lignes × 19 colonnes).

## Sprint 2 — Moteur de règles

Le moteur (`src/rules/rule_engine.py`) évalue chaque transaction en temps réel. La sévérité la plus haute l'emporte toujours (un `BLOCK` ne peut pas être rétrogradé).

L'historique court terme est maintenu dans Redis via `VelocityStore` (`src/rules/velocity_store.py`) : un sorted set (ZSET) par compte (`nameOrig`).

| Règle | Condition | Décision |
|-------|-----------|----------|
| Vidage de compte | `newbalanceOrig == 0`, `oldbalanceOrg > 0` et `amount >= 50 000` | **block** |
| Ratio montant/solde | `amount / oldbalanceOrg >= 0,95` sur un compte avec `oldbalanceOrg >= 10 000` | **review** |
| Abus de vélocité | plus de **5 transactions en 1 h** sur le même compte | **review** |
| Structuring | au moins **3 transactions < 10 000** en **24 h** sur le même compte | **review** |

> Ces seuils sont des **points de départ pour le prototype**, pas des valeurs calibrées sur des données de production réelles.

Un serveur Redis doit être accessible sur `localhost:6379` (par ex. via Docker).

## Sprint 3 — Scoring ML

Pipeline en deux étages (`src/ml/train.py`) :

1. **Isolation Forest** (non supervisé) — score d'anomalie générique, entraîné sur toutes les transactions
2. **XGBoost** (supervisé) — le score IF devient une feature ; `scale_pos_weight` compense le déséquilibre (~0,13 % de fraude)

Split **chronologique** sur `step` (jamais aléatoire) pour éviter toute fuite temporelle. Seuil de décision optimisé par F1-max sur la courbe precision-recall.

```bash
python -m src.ml.train

# Explicabilité SHAP sur les transactions les plus à risque
python -m src.ml.explain
```

Modèles sauvegardés dans `models/`.

## Sprint 4 — API de scoring

FastAPI (`src/api/main.py`) expose le scoring unifié :

- **Étape 1** : règles (via `apply_rules` + Redis)
- **Étape 2** : ML (Isolation Forest + XGBoost), **sauf** si les règles ont déjà renvoyé `BLOCK`
- Décision finale = max(règles, ML) ; un score ML élevé peut faire remonter un `ACCEPT` vers `REVIEW`/`BLOCK`, jamais l'inverse

### Endpoints

| Méthode | Route | Description |
|---------|-------|-------------|
| `GET` | `/health` | Santé de l'API |
| `POST` | `/score-transaction` | Scoring d'une transaction |

Exemple de requête :

```bash
curl -X POST http://localhost:8000/score-transaction \
  -H "Content-Type: application/json" \
  -d '{
    "nameOrig": "TN-W123456",
    "amount": 100.0,
    "oldbalanceOrg": 5000.0,
    "newbalanceOrig": 4900.0,
    "type": "PAYMENT"
  }'
```

Réponse :

```json
{
  "decision": "ACCEPT",
  "reasons": ["Aucune règle déclenchée"],
  "rule_decision": "ACCEPT",
  "ml_decision": "ACCEPT",
  "ml_score": 0.012
}
```

### Lancer l'API en local

```bash
# Redis requis (voir Docker ci-dessous)
uvicorn src.api.main:app --reload --port 8000
```

Documentation interactive : [http://localhost:8000/docs](http://localhost:8000/docs)

## Infrastructure Docker

```bash
docker compose up -d
```

Services :

| Service | Port | Rôle |
|---------|------|------|
| `redis` | 6379 | État vélocité par compte |
| `api` | 8000 | API FastAPI (image construite via `Dockerfile`) |
| `kafka` | 9092 | Bus de messages (topics `transactions-raw`, `transactions-scored`) |

L'API dans Docker se connecte à Redis via la variable `REDIS_HOST=redis`.

## Générateur de charge

`generate_transactions.py` produit jusqu'à **100 000 transactions** (95 % normales / 5 % frauduleuses, profils inspirés du marché tunisien) et les envoie en parallèle :

```bash
# Mode Kafka (défaut) — nécessite Kafka actif
python generate_transactions.py

# Mode API direct (HTTP vers /score-transaction)
python generate_transactions.py --mode api --total 10000 --workers 20

# Génération sans envoi
python generate_transactions.py --dry-run
```

Options principales : `--total`, `--fraud-ratio`, `--workers`, `--mode {kafka,api}`, `--api-url`, `--output`.

## Tests

Redis doit tourner sur `localhost:6379` pour les tests règles et API.

```bash
# Toute la suite
pytest -v

# Par module
pytest tests/test_feature_engineering.py -v
pytest tests/test_rule_engine.py -v
pytest tests/test_ml_pipeline.py -v
pytest tests/test_api.py -v
```

| Fichier | Couverture |
|---------|------------|
| `test_feature_engineering.py` | Features solde, vélocité (cas limites), one-hot |
| `test_rule_engine.py` | 6 scénarios règles (normal, vidage, ratio, vélocité, structuring, fenêtre expirée) |
| `test_ml_pipeline.py` | Split chronologique, Isolation Forest, XGBoost |
| `test_api.py` | Endpoints scoring (ACCEPT, BLOCK sans ML, REVIEW avec ML) |

## Structure du projet

```
fds-mobile-wallet/
├── data/
│   ├── raw/                  # PaySim CSV
│   └── processed/            # features.parquet
├── models/                   # Modèles ML sérialisés
├── notebooks/                # EDA, échantillons de test
├── src/
│   ├── features/             # Sprint 1
│   ├── rules/                # Sprint 2
│   ├── ml/                   # Sprint 3
│   └── api/                  # Sprint 4
├── tests/
├── docker-compose.yml
├── Dockerfile
├── generate_transactions.py
├── requirements.txt
└── requirements-api.txt
```
