"""
Génère un petit dataset PaySim synthétique pour valider le pipeline
de feature engineering sans charger les 6,3M lignes réelles.
"""
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_PATH = PROJECT_ROOT / "data" / "raw" / "paysim_sample.csv"

N_ACCOUNTS = 50
N_TX = 2000
N_FRAUD = 15
RNG = np.random.default_rng(42)

TX_TYPES = ["CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER"]


def main() -> None:
    accounts = [f"C{i:06d}" for i in range(N_ACCOUNTS)]
    dest_accounts = [f"M{i:06d}" for i in range(N_ACCOUNTS * 2)]

    rows = []
    for i in range(N_TX - N_FRAUD):
        name_orig = RNG.choice(accounts)
        old_bal = float(RNG.uniform(1_000, 100_000))
        amount = float(RNG.uniform(10, min(5_000, old_bal * 0.5)))
        tx_type = RNG.choice(TX_TYPES)
        new_bal = max(0.0, old_bal - amount) if tx_type in ("CASH_OUT", "TRANSFER", "DEBIT", "PAYMENT") else old_bal + amount

        dest_old = float(RNG.uniform(0, 50_000))
        dest_new = dest_old + amount if tx_type in ("CASH_OUT", "TRANSFER") else dest_old

        rows.append(
            {
                "step": int(RNG.integers(1, 200)),
                "type": tx_type,
                "amount": amount,
                "nameOrig": name_orig,
                "oldbalanceOrg": old_bal,
                "newbalanceOrig": new_bal,
                "nameDest": RNG.choice(dest_accounts),
                "oldbalanceDest": dest_old,
                "newbalanceDest": dest_new,
                "isFraud": 0,
                "isFlaggedFraud": 0,
            }
        )

    # Fraudes injectées : TRANSFER/CASH_OUT avec vidage total du compte
    fraud_accounts = RNG.choice(accounts, size=N_FRAUD, replace=False)
    for j, name_orig in enumerate(fraud_accounts):
        old_bal = float(RNG.uniform(5_000, 50_000))
        amount = old_bal  # vidage total
        tx_type = RNG.choice(["TRANSFER", "CASH_OUT"])
        dest_old = float(RNG.uniform(0, 10_000))

        rows.append(
            {
                "step": int(RNG.integers(50, 150)),
                "type": tx_type,
                "amount": amount,
                "nameOrig": name_orig,
                "oldbalanceOrg": old_bal,
                "newbalanceOrig": 0.0,
                "nameDest": RNG.choice(dest_accounts),
                "oldbalanceDest": dest_old,
                "newbalanceDest": dest_old + amount,
                "isFraud": 1,
                "isFlaggedFraud": 0,
            }
        )

    df = pd.DataFrame(rows)
    # Quelques transactions supplémentaires par compte pour que la vélocité varie
    extra = []
    for acc in accounts[:20]:
        for k in range(RNG.integers(3, 8)):
            old_bal = float(RNG.uniform(500, 20_000))
            amount = float(RNG.uniform(50, 500))
            extra.append(
                {
                    "step": int(RNG.integers(1, 30)),
                    "type": "PAYMENT",
                    "amount": amount,
                    "nameOrig": acc,
                    "oldbalanceOrg": old_bal,
                    "newbalanceOrig": old_bal - amount,
                    "nameDest": RNG.choice(dest_accounts),
                    "oldbalanceDest": 0.0,
                    "newbalanceDest": 0.0,
                    "isFraud": 0,
                    "isFlaggedFraud": 0,
                }
            )
    df = pd.concat([df, pd.DataFrame(extra)], ignore_index=True)
    df = df.sample(frac=1, random_state=42).reset_index(drop=True)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUTPUT_PATH, index=False)
    print(
        f"Échantillon écrit : {OUTPUT_PATH} "
        f"({len(df)} lignes, {df['isFraud'].sum()} fraudes, {df['nameOrig'].nunique()} comptes)"
    )


if __name__ == "__main__":
    main()
