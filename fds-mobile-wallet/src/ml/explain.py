"""
Explicabilité SHAP - Sprint 3.

Pour chaque transaction bloquée, décompose le score en contribution de chaque
feature. Utile pour justifier une décision (rapport de stage, futur usage CTAF).
"""
import joblib
import pandas as pd
import shap


def explain_predictions(model_dir: str, features_path: str, n_samples: int = 5):
    xgb_model = joblib.load(f"{model_dir}/xgboost_model.pkl")
    iso_model = joblib.load(f"{model_dir}/isolation_forest.pkl")
    config = joblib.load(f"{model_dir}/model_config.pkl")
    feature_columns = config["feature_columns"]

    df = pd.read_parquet(features_path)
    base_cols = [c for c in feature_columns if c != "isolationForestScore"]
    df["isolationForestScore"] = -iso_model.score_samples(df[base_cols])

    explainer = shap.TreeExplainer(xgb_model)
    shap_values = explainer.shap_values(df[feature_columns])

    # Importance globale : quelles features pèsent le plus en moyenne
    importance = pd.Series(
        abs(shap_values).mean(axis=0), index=feature_columns
    ).sort_values(ascending=False)
    print("Importance globale des features (moyenne |SHAP|) :")
    print(importance)

    # Détail sur les transactions les plus à risque
    proba = xgb_model.predict_proba(df[feature_columns])[:, 1]
    top_risk_idx = proba.argsort()[-n_samples:][::-1]

    print(f"\nDétail des {n_samples} transactions les plus à risque :")
    for idx in top_risk_idx:
        contributions = pd.Series(shap_values[idx], index=feature_columns).sort_values(
            key=abs, ascending=False
        )
        print(f"\nTransaction #{idx} — score de risque : {proba[idx]:.3f}")
        for feat, val in contributions.head(3).items():
            direction = "augmente" if val > 0 else "diminue"
            print(f"  - {feat} {direction} le risque (impact={val:+.3f})")

    return importance


if __name__ == "__main__":
    explain_predictions("models", "data/processed/features.parquet")
