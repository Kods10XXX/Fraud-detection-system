"""Exploration rapide du dataset PaySim — Sprint 0."""

from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"


def find_paysim_csv(raw_dir: Path) -> Path:
    csv_files = sorted(raw_dir.glob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(
            f"Aucun fichier CSV trouvé dans {raw_dir}. "
            "Téléchargez PaySim (ealaxi/paysim1) et placez-le dans data/raw/."
        )
    return csv_files[0]


def main() -> None:
    csv_path = find_paysim_csv(RAW_DATA_DIR)
    print(f"Chargement : {csv_path.name}\n")

    df = pd.read_csv(csv_path)

    print("=" * 60)
    print("TAUX DE FRAUDE GLOBAL")
    print("=" * 60)
    fraud_counts = df["isFraud"].value_counts().sort_index()
    fraud_pct = df["isFraud"].value_counts(normalize=True).sort_index() * 100

    for label in fraud_counts.index:
        print(f"  isFraud={label} : {fraud_counts[label]:,} ({fraud_pct[label]:.4f} %)")

    print("\n" + "=" * 60)
    print("RÉPARTITION DE LA FRAUDE PAR TYPE DE TRANSACTION")
    print("=" * 60)
    fraud_by_type = (
        df.groupby("type")["isFraud"]
        .agg(count="sum", total="count", rate="mean")
        .assign(rate_pct=lambda x: x["rate"] * 100)
        .sort_values("count", ascending=False)
    )
    print(fraud_by_type.to_string())

    print("\n" + "=" * 60)
    print("STATISTIQUES DESCRIPTIVES DU MONTANT — FRAUDE vs NON-FRAUDE")
    print("=" * 60)
    amount_stats = df.groupby("isFraud")["amount"].describe()
    print(amount_stats.to_string())


if __name__ == "__main__":
    main()
