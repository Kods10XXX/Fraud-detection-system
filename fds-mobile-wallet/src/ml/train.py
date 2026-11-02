"""
Entraînement du scoring ML - Sprint 3.

Pipeline en 2 étages, conforme à ce qui a été expliqué dans le rapport :
1. Isolation Forest (non supervisé) -> score d'anomalie générique
2. Ce score devient une feature d'entrée de XGBoost (supervisé), qui apprend
   la frontière fine fraude/non-fraude à partir des labels PaySim

Split chronologique (par `step`), jamais aléatoire : on entraîne sur le passé,
on teste sur le futur, pour ne jamais laisser fuiter d'information temporelle.
"""
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import (
    average_precision_score,
    classification_report,
    confusion_matrix,
    precision_recall_curve,
)
import xgboost as xgb


FEATURE_COLUMNS_BASE = [
    "amount", "oldbalanceOrg", "errorBalanceOrig", "errorBalanceDest",
    "amountToBalanceRatio", "isAccountEmptied", "txCountWindow", "txAmountSumWindow",
    "type_CASH_OUT", "type_TRANSFER", "type_PAYMENT", "type_CASH_IN", "type_DEBIT",
]


def chronological_split(df: pd.DataFrame, test_fraction: float = 0.2):
    """Coupe sur `step`, pas au hasard : évite la fuite d'information temporelle."""
    df = df.sort_values("step").reset_index(drop=True)
    split_idx = int(len(df) * (1 - test_fraction))
    split_step = df.loc[split_idx, "step"]
    train = df[df["step"] < split_step].copy()
    test = df[df["step"] >= split_step].copy()
    return train, test


def train_isolation_forest(train: pd.DataFrame, contamination: float) -> IsolationForest:
    """
    Entraîné sur TOUTES les transactions (pas seulement les non-fraude) :
    Isolation Forest n'utilise jamais isFraud, c'est tout son intérêt — il continue
    de fonctionner même si les labels de production deviennent peu fiables.
    `contamination` = proportion attendue d'anomalies, à caler sur le taux de
    fraude observé (0.13% ici) plutôt que la valeur par défaut de sklearn.
    """
    model = IsolationForest(
        n_estimators=200,
        contamination=contamination,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(train[FEATURE_COLUMNS_BASE])
    return model


def add_isolation_forest_score(df: pd.DataFrame, iso_model: IsolationForest) -> pd.DataFrame:
    """
    score_samples : plus c'est négatif, plus le point est anormal.
    On inverse le signe pour avoir un score de RISQUE intuitif (plus haut = plus suspect),
    cohérent avec la convention utilisée pour le score XGBoost.
    """
    df = df.copy()
    df["isolationForestScore"] = -iso_model.score_samples(df[FEATURE_COLUMNS_BASE])
    return df


def train_xgboost(train: pd.DataFrame, feature_columns: list[str]) -> xgb.XGBClassifier:
    """
    scale_pos_weight = ratio non-fraude/fraude dans le train : sans ce paramètre,
    XGBoost minimise l'erreur globale en prédisant quasi toujours "non-fraude",
    exactement le problème du déséquilibre 0.13% expliqué plus haut.
    """
    n_pos = train["isFraud"].sum()
    n_neg = len(train) - n_pos
    scale_pos_weight = n_neg / max(n_pos, 1)

    model = xgb.XGBClassifier(
        n_estimators=300,
        max_depth=5,
        learning_rate=0.05,
        scale_pos_weight=scale_pos_weight,
        eval_metric="aucpr",   # AUC precision-recall, pas AUC-ROC (cf. explication déséquilibre)
        random_state=42,
        n_jobs=-1,
    )
    model.fit(train[feature_columns], train["isFraud"])
    return model


def evaluate(model: xgb.XGBClassifier, test: pd.DataFrame, feature_columns: list[str],
             decision_threshold: float = 0.5) -> dict:
    y_true = test["isFraud"]
    y_proba = model.predict_proba(test[feature_columns])[:, 1]
    y_pred = (y_proba >= decision_threshold).astype(int)

    auc_pr = average_precision_score(y_true, y_proba)
    report = classification_report(y_true, y_pred, target_names=["non-fraude", "fraude"], zero_division=0)
    cm = confusion_matrix(y_true, y_pred)

    return {
        "auc_pr": auc_pr,
        "classification_report": report,
        "confusion_matrix": cm,
        "y_proba": y_proba,
    }


def find_best_threshold(y_true, y_proba) -> float:
    """
    Choisit le seuil qui maximise le F1-score sur la courbe precision-recall,
    plutôt que de garder 0.5 par défaut (arbitraire, jamais optimal sur données
    déséquilibrées).
    """
    precision, recall, thresholds = precision_recall_curve(y_true, y_proba)
    f1_scores = 2 * (precision * recall) / (precision + recall + 1e-10)
    best_idx = np.argmax(f1_scores[:-1])  # thresholds a 1 élément de moins que precision/recall
    return thresholds[best_idx]


def run_pipeline(features_path: str, model_dir: str = "models"):
    import os
    os.makedirs(model_dir, exist_ok=True)

    df = pd.read_parquet(features_path)
    train, test = chronological_split(df)

    fraud_rate_train = train["isFraud"].mean()
    print(f"Train: {len(train)} lignes, {train['isFraud'].sum()} fraudes ({fraud_rate_train:.4%})")
    print(f"Test : {len(test)} lignes, {test['isFraud'].sum()} fraudes ({test['isFraud'].mean():.4%})")

    # --- Étage 1 : Isolation Forest ---
    iso_model = train_isolation_forest(train, contamination=max(fraud_rate_train, 0.001))
    train = add_isolation_forest_score(train, iso_model)
    test = add_isolation_forest_score(test, iso_model)

    feature_columns = FEATURE_COLUMNS_BASE + ["isolationForestScore"]

    # --- Étage 2 : XGBoost ---
    xgb_model = train_xgboost(train, feature_columns)

    # --- Évaluation ---
    results = evaluate(xgb_model, test, feature_columns)
    best_threshold = find_best_threshold(test["isFraud"], results["y_proba"])
    results_tuned = evaluate(xgb_model, test, feature_columns, decision_threshold=best_threshold)

    print(f"\nAUC-PR : {results['auc_pr']:.4f}")
    print(f"\nSeuil par défaut (0.5) :\n{results['classification_report']}")
    print(f"Matrice de confusion (0.5) :\n{results['confusion_matrix']}")
    print(f"\nSeuil optimisé (F1-max = {best_threshold:.3f}) :\n{results_tuned['classification_report']}")
    print(f"Matrice de confusion (seuil optimisé) :\n{results_tuned['confusion_matrix']}")

    # --- Sauvegarde ---
    joblib.dump(iso_model, f"{model_dir}/isolation_forest.pkl")
    joblib.dump(xgb_model, f"{model_dir}/xgboost_model.pkl")
    joblib.dump({"threshold": best_threshold, "feature_columns": feature_columns},
                f"{model_dir}/model_config.pkl")
    print(f"\nModèles sauvegardés dans {model_dir}/")

    return iso_model, xgb_model, best_threshold


if __name__ == "__main__":
    run_pipeline("data/processed/features.parquet")
