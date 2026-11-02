"""Tests unitaires — Sprint 3 pipeline ML."""
import numpy as np
import pandas as pd
import pytest

from src.ml.train import (
    FEATURE_COLUMNS_BASE,
    add_isolation_forest_score,
    chronological_split,
    train_isolation_forest,
    train_xgboost,
)


def _sample_features_df() -> pd.DataFrame:
    """Petit jeu de données avec lignes clairement normales et frauduleuses."""
    rows = []
    for step in range(1, 11):
        rows.append(
            {
                "step": step,
                "amount": 50.0,
                "oldbalanceOrg": 5000.0,
                "newbalanceOrig": 4950.0,
                "oldbalanceDest": 0.0,
                "newbalanceDest": 50.0,
                "isFraud": 0,
                "isFlaggedFraud": 0,
                "errorBalanceOrig": 0.0,
                "errorBalanceDest": 0.0,
                "amountToBalanceRatio": 0.01,
                "isAccountEmptied": 0,
                "txAmountSumWindow": 50.0,
                "txCountWindow": 1.0,
                "type_CASH_IN": 0,
                "type_CASH_OUT": 0,
                "type_DEBIT": 0,
                "type_PAYMENT": 1,
                "type_TRANSFER": 0,
            }
        )
    for step in range(11, 16):
        rows.append(
            {
                "step": step,
                "amount": 500000.0,
                "oldbalanceOrg": 500000.0,
                "newbalanceOrig": 0.0,
                "oldbalanceDest": 0.0,
                "newbalanceDest": 500000.0,
                "isFraud": 1,
                "isFlaggedFraud": 0,
                "errorBalanceOrig": 0.0,
                "errorBalanceDest": 0.0,
                "amountToBalanceRatio": 0.99,
                "isAccountEmptied": 1,
                "txAmountSumWindow": 500000.0,
                "txCountWindow": 10.0,
                "type_CASH_IN": 0,
                "type_CASH_OUT": 1,
                "type_DEBIT": 0,
                "type_PAYMENT": 0,
                "type_TRANSFER": 0,
            }
        )
    return pd.DataFrame(rows)


def test_chronological_split_no_temporal_leakage():
    df = _sample_features_df()
    train, test = chronological_split(df, test_fraction=0.2)

    assert train["step"].max() < test["step"].min()
    assert not set(train["step"]).intersection(set(test["step"]))


def test_full_pipeline_runs_and_scores_in_range():
    df = _sample_features_df()
    train, test = chronological_split(df, test_fraction=0.2)

    fraud_rate = train["isFraud"].mean()
    iso_model = train_isolation_forest(train, contamination=max(fraud_rate, 0.001))
    train = add_isolation_forest_score(train, iso_model)
    test = add_isolation_forest_score(test, iso_model)

    feature_columns = FEATURE_COLUMNS_BASE + ["isolationForestScore"]
    xgb_model = train_xgboost(train, feature_columns)

    proba = xgb_model.predict_proba(test[feature_columns])[:, 1]
    assert len(proba) == len(test)
    assert np.all(proba >= 0.0)
    assert np.all(proba <= 1.0)
