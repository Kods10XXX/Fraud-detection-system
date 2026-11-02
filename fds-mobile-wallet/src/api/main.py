"""
API de scoring - Sprint 4.

Orchestration : règles d'abord (rapide, explicable), ML ensuite pour affiner—
sauf si les règles ont déjà décidé BLOCK, auquel cas on ne va pas plus loin
(pas la peine de payer le coût du scoring ML sur un cas déjà tranché).

La décision finale est toujours la plus sévère des deux (règles vs ML) :
un score ML élevé peut faire remonter un ACCEPT des règles vers REVIEW/BLOCK,
mais un ACCEPT du ML ne peut jamais redescendre un REVIEW des règles.
"""
import time

import joblib
import pandas as pd
from fastapi import FastAPI
from pydantic import BaseModel

from src.rules.rule_engine import Decision, apply_rules
from src.rules.velocity_store import VelocityStore

MODEL_DIR = "models"
TYPE_VALUES = ["CASH_OUT", "TRANSFER", "PAYMENT", "CASH_IN", "DEBIT"]

app = FastAPI(title="FDS - Fraud Detection API", version="0.1.0")


class TransactionIn(BaseModel):
    nameOrig: str
    amount: float
    oldbalanceOrg: float
    newbalanceOrig: float
    oldbalanceDest: float = 0.0
    newbalanceDest: float = 0.0
    type: str  # CASH_OUT, TRANSFER, PAYMENT, CASH_IN, DEBIT


@app.on_event("startup")
def load_resources():
    app.state.velocity_store = VelocityStore()
    app.state.iso_model = joblib.load(f"{MODEL_DIR}/isolation_forest.pkl")
    app.state.xgb_model = joblib.load(f"{MODEL_DIR}/xgboost_model.pkl")
    config = joblib.load(f"{MODEL_DIR}/model_config.pkl")
    app.state.feature_columns = config["feature_columns"]
    app.state.ml_threshold = config["threshold"]


def compute_ml_features(tx: TransactionIn, velocity_store: VelocityStore) -> dict:
    """Reproduit exactement la logique de src/features/feature_engineering.py
    et src/ml/train.py, mais calculée à la volée pour une seule transaction."""
    now = time.time()
    error_orig = tx.newbalanceOrig + tx.amount - tx.oldbalanceOrg
    error_dest = tx.oldbalanceDest + tx.amount - tx.newbalanceDest
    ratio = tx.amount / (tx.oldbalanceOrg + 1)
    is_emptied = int(tx.newbalanceOrig == 0 and tx.oldbalanceOrg > 0)

    # même fenêtre 24h que celle utilisée pour construire txCountWindow/txAmountSumWindow
    # à l'entraînement (Sprint 1) — cohérence obligatoire entre train et scoring temps réel
    count_24h, sum_24h = velocity_store.get_window_stats(tx.nameOrig, 24 * 3600, now=now)

    features = {
        "amount": tx.amount,
        "oldbalanceOrg": tx.oldbalanceOrg,
        "errorBalanceOrig": error_orig,
        "errorBalanceDest": error_dest,
        "amountToBalanceRatio": ratio,
        "isAccountEmptied": is_emptied,
        "txCountWindow": count_24h,
        "txAmountSumWindow": sum_24h,
    }
    for t in TYPE_VALUES:
        features[f"type_{t}"] = 1 if tx.type == t else 0
    return features


@app.post("/score-transaction")
def score_transaction(tx: TransactionIn):
    velocity_store = app.state.velocity_store
    feature_columns = app.state.feature_columns

    # --- Étage 1 : règles ---
    rule_result = apply_rules(tx.dict(), velocity_store)
    reasons = list(rule_result.reasons)
    final_decision = rule_result.decision
    ml_score = None
    ml_decision_name = None

    # --- Étage 2 : ML, sauf si déjà tranché BLOCK par les règles ---
    if rule_result.decision != Decision.BLOCK:
        features = compute_ml_features(tx, velocity_store)
        base_cols = [c for c in feature_columns if c != "isolationForestScore"]

        X_base = pd.DataFrame([features])[base_cols]
        features["isolationForestScore"] = -app.state.iso_model.score_samples(X_base)[0]
        X_full = pd.DataFrame([features])[feature_columns]

        ml_score = float(app.state.xgb_model.predict_proba(X_full)[0, 1])
        if ml_score >= 0.9:
            ml_decision = Decision.BLOCK
        elif ml_score >= app.state.ml_threshold:
            ml_decision = Decision.REVIEW
        else:
            ml_decision = Decision.ACCEPT
        ml_decision_name = ml_decision.name

        if ml_decision > final_decision:
            reasons.append(f"Score ML élevé ({ml_score:.3f})")
        final_decision = max(final_decision, ml_decision)

    if not reasons:
        reasons.append("Aucune règle ni score ML déclenché")

    return {
        "decision": final_decision.name,
        "reasons": reasons,
        "rule_decision": rule_result.decision.name,
        "ml_decision": ml_decision_name,
        "ml_score": ml_score,
    }


@app.get("/health")
def health():
    return {"status": "ok"}
