"""Tests unitaires minimaux — Sprint 1 feature engineering."""
import numpy as np
import pandas as pd
import pytest

from src.features.feature_engineering import (
    add_balance_features,
    add_categorical_features,
    add_velocity_features,
)


def _sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "step": [1, 2, 3],
            "type": ["TRANSFER", "CASH_OUT", "PAYMENT"],
            "amount": [1000.0, 500.0, 50.0],
            "nameOrig": ["C1", "C1", "C2"],
            "oldbalanceOrg": [1000.0, 2000.0, 500.0],
            "newbalanceOrig": [0.0, 1500.0, 450.0],
            "nameDest": ["M1", "M2", "M3"],
            "oldbalanceDest": [0.0, 100.0, 0.0],
            "newbalanceDest": [1000.0, 600.0, 0.0],
            "isFraud": [1, 0, 0],
            "isFlaggedFraud": [0, 0, 0],
        }
    )


def test_add_balance_features_detects_emptied_account():
    df = add_balance_features(_sample_df())
    assert df.loc[0, "isAccountEmptied"] == 1
    assert df.loc[1, "isAccountEmptied"] == 0
    assert "amountToBalanceRatio" in df.columns
    assert "errorBalanceOrig" in df.columns


def test_add_categorical_features_one_hot():
    df = add_categorical_features(_sample_df())
    assert "type" not in df.columns
    assert "type_TRANSFER" in df.columns
    assert "type_CASH_OUT" in df.columns
    assert "type_PAYMENT" in df.columns


def test_full_pipeline_preserves_rows():
    df = _sample_df()
    n = len(df)
    df = add_balance_features(df)
    df = add_velocity_features(df)
    df = add_categorical_features(df)
    df = df.drop(columns=["nameOrig", "nameDest"], errors="ignore")
    assert len(df) == n
    assert "txCountWindow" in df.columns
    assert "isAccountEmptied" in df.columns


def test_velocity_features_negative_window_and_duplicate_step():
    """
    Non-régression sur deux cas limites du calcul de vélocité :
    - step - window_hours < 0 (début de période)
    - doublon (nameOrig, step) — le tri mergesort doit rester stable
    """
    df = pd.DataFrame(
        {
            "step": [1, 2, 5, 5, 30, 3],
            "type": ["PAYMENT"] * 6,
            "amount": [100.0, 50.0, 10.0, 20.0, 5.0, 200.0],
            "nameOrig": ["A", "A", "A", "A", "A", "B"],
            "oldbalanceOrg": [0.0] * 6,
            "newbalanceOrig": [0.0] * 6,
            "nameDest": ["M1"] * 6,
            "oldbalanceDest": [0.0] * 6,
            "newbalanceDest": [0.0] * 6,
            "isFraud": [0] * 6,
            "isFlaggedFraud": [0] * 6,
        }
    )

    # Référence : même sémantique que groupby().rolling('24h') (fenêtre inclusive)
    expected = (
        df.sort_values(["nameOrig", "step"], kind="mergesort")
        .reset_index(drop=True)
        .assign(
            _pseudo_datetime=lambda d: pd.to_datetime(
                d["step"], unit="h", origin="2024-01-01"
            )
        )
        .set_index("_pseudo_datetime")
    )
    grouped = expected.groupby("nameOrig")["amount"]
    expected["txCountWindow"] = grouped.transform(lambda s: s.rolling("24h").count())
    expected["txAmountSumWindow"] = grouped.transform(lambda s: s.rolling("24h").sum())
    expected = expected.reset_index(drop=True)

    out = add_velocity_features(df, window_hours=24)
    out = out.sort_values(["nameOrig", "step"], kind="mergesort").reset_index(drop=True)
    expected = expected.sort_values(["nameOrig", "step"], kind="mergesort").reset_index(
        drop=True
    )

    assert (out["step"] - 24 < 0).any(), "cas step - window négatif manquant"
    assert out.duplicated(subset=["nameOrig", "step"]).any(), "doublon (nameOrig, step) manquant"
    assert np.allclose(out["txCountWindow"], expected["txCountWindow"])
    assert np.allclose(out["txAmountSumWindow"], expected["txAmountSumWindow"])
