"""
Pipeline de feature engineering 

Transforme les transactions brutes en features exploitables par le moteur de règles
(Sprint 2) et le scoring ML (Sprint 3).

Trois familles de features, alignées sur les constats de l'EDA du Sprint 0 :
1. Features de solde (détectent les vidages de compte, cf. isAccountEmptied)
2. Features de vélocité (détectent le structuring / abus de fréquence)
3. Features catégorielles (le type de transaction est fortement corrélé à la fraude)
"""
import pandas as pd
import numpy as np


def load_raw_data(path: str) -> pd.DataFrame:
    return pd.read_csv(path)


def add_balance_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Features basées sur les soldes avant/après transaction.

    - errorBalanceOrig / errorBalanceDest : écart entre le solde attendu et le
      solde réel après transaction. Un écart non nul signale une incohérence
      (PaySim en contient nativement, souvent corrélées à la fraude).
    - amountToBalanceRatio : le montant seul ne suffit pas ; un virement de 5000
      n'a pas le même sens selon que le solde de départ est de 5000 ou 500000.
    - isAccountEmptied : signal fort observé lors de l'EDA (montant frauduleux
      souvent égal au solde total).
    """
    df = df.copy()
    df["errorBalanceOrig"] = df["newbalanceOrig"] + df["amount"] - df["oldbalanceOrg"]
    df["errorBalanceDest"] = df["oldbalanceDest"] + df["amount"] - df["newbalanceDest"]
    df["amountToBalanceRatio"] = df["amount"] / (df["oldbalanceOrg"] + 1)
    df["isAccountEmptied"] = (
        (df["newbalanceOrig"] == 0) & (df["oldbalanceOrg"] > 0)
    ).astype(int)
    return df


def add_velocity_features(df: pd.DataFrame, window_hours: int = 24) -> pd.DataFrame:
    """
    Compte les transactions et le montant cumulé par compte émetteur (nameOrig)
    sur une fenêtre glissante de `window_hours`, incluant la transaction courante.
    Équivalent fonctionnel de df.groupby().rolling(f'{window_hours}h'), mais vectorisé
    via une clé composite (compte, step) + recherche binaire, sans coût par groupe.
    """
    df = df.sort_values(["nameOrig", "step"], kind="mergesort").reset_index(drop=True).copy()
    codes, _ = pd.factorize(df["nameOrig"], sort=False)
    step = df["step"].to_numpy().astype(np.int64)
    amount = df["amount"].to_numpy()
    n = len(df)

    span = step.max() + 2
    codes64 = codes.astype(np.int64)
    composite = codes64 * span + step
    lower_key = codes64 * span + (step - window_hours)
    idx_raw = np.searchsorted(composite, lower_key, side="right")

    # jamais avant le début du groupe (évite la fuite vers le compte précédent)
    cumcount = df.groupby("nameOrig", sort=False).cumcount().to_numpy()
    group_start = np.arange(n) - cumcount
    idx_lower = np.maximum(idx_raw, group_start)

    global_cumsum = np.cumsum(amount)
    prev_cumsum = np.where(idx_lower > 0, global_cumsum[np.clip(idx_lower - 1, 0, None)], 0.0)
    df["txAmountSumWindow"] = global_cumsum - prev_cumsum
    df["txCountWindow"] = (np.arange(n) - idx_lower + 1).astype(float)
    return df


def add_categorical_features(df: pd.DataFrame) -> pd.DataFrame:
    """One-hot encoding du type de transaction (fraude concentrée sur CASH_OUT/TRANSFER)."""
    return pd.get_dummies(df, columns=["type"], prefix="type")


def build_feature_pipeline(raw_path: str, output_path: str) -> pd.DataFrame:
    df = load_raw_data(raw_path)
    df = add_balance_features(df)
    df = add_velocity_features(df)
    df = add_categorical_features(df)

    # Colonnes non exploitables telles quelles pour le ML (identifiants texte)
    df = df.drop(columns=["nameOrig", "nameDest"], errors="ignore")

    df.to_parquet(output_path, index=False)
    print(f"Features sauvegardées : {output_path} ({df.shape[0]} lignes, {df.shape[1]} colonnes)")
    return df


if __name__ == "__main__":
    build_feature_pipeline(
        raw_path="data/raw/PS_20174392719_1491204439457_log.csv",
        output_path="data/processed/features.parquet",
    )
