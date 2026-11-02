"""
generate_transactions.py
════════════════════════
Générateur de 100 000 transactions pour le Fraud Detection System.

Ratio : 95% normales / 5% frauduleuses (réaliste marché tunisien)
Envoi : via Kafka (défaut) ou directement via l'API /score-transaction (--mode api)
Concurrence : ThreadPoolExecutor pour simuler plusieurs utilisateurs

Usage :
    python generate_transactions.py
    python generate_transactions.py --total 10000 --workers 20
    python generate_transactions.py --mode api
    python generate_transactions.py --dry-run   (génère sans envoyer)
"""

import argparse
import csv
import json
import random
import string
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
import threading

import requests

try:
    from kafka import KafkaProducer
    from kafka.errors import KafkaError
except ImportError:  # kafka-python optional until --mode kafka
    KafkaProducer = None
    KafkaError = Exception

# ── Configuration ────────────────────────────────────────────
API_URL = "http://localhost:8000/score-transaction"
KAFKA_BOOTSTRAP = "localhost:9092"
KAFKA_TOPIC_RAW = "transactions-raw"
TOTAL = 100_000
FRAUD_RATIO = 0.05          # 5% fraudes
MAX_WORKERS = 50            # threads concurrents
TIMEOUT_SEC = 10            # timeout par requête
OUTPUT_CSV = "transactions_log.csv"
PRINT_EVERY = 1_000         # afficher progress tous les N envois

# ── Données réalistes marché tunisien ────────────────────────

TRANSACTION_TYPES = [
    "PAYMENT", "TRANSFER", "CASH_OUT", "CASH_IN", "DEBIT"
]

# Poids réalistes (PAYMENT et TRANSFER dominent le wallet)
TYPE_WEIGHTS = [0.40, 0.30, 0.15, 0.10, 0.05]

# Préfixes comptes mobile wallet tunisien (format fictif)
WALLET_PREFIXES = ["TN-W", "TN-M", "TN-P", "TN-K", "TN-S"]

# Profils de risque clients (BCT)
RISK_PROFILES = ["LOW", "MEDIUM", "HIGH"]
RISK_WEIGHTS = [0.70, 0.25, 0.05]

# Niveaux de compte (tier)
ACCOUNT_TIERS = [1, 2, 3]
TIER_WEIGHTS = [0.60, 0.30, 0.10]

# ── Compteurs thread-safe ─────────────────────────────────────
_lock = threading.Lock()
_sent = 0
_accepted = 0
_blocked = 0
_reviewed = 0
_errors = 0
_fraud_sent = 0
_normal_sent = 0


def _inc(field: str):
    global _sent, _accepted, _blocked, _reviewed, _errors
    global _fraud_sent, _normal_sent
    with _lock:
        if field == "sent":
            _sent += 1
        elif field == "accept":
            _accepted += 1
        elif field == "block":
            _blocked += 1
        elif field == "review":
            _reviewed += 1
        elif field == "error":
            _errors += 1
        elif field == "fraud":
            _fraud_sent += 1
        elif field == "normal":
            _normal_sent += 1


# ════════════════════════════════════════════════════════════
# 1. GÉNÉRATEUR DE COMPTES
# ════════════════════════════════════════════════════════════

def _account_id(prefix: Optional[str] = None) -> str:
    """Génère un ID de compte wallet fictif."""
    pfx = prefix or random.choice(WALLET_PREFIXES)
    return f"{pfx}-{''.join(random.choices(string.digits, k=10))}"


# Pool de comptes partagés (simule des utilisateurs récurrents)
_ACCOUNT_POOL = [_account_id() for _ in range(500)]


# ════════════════════════════════════════════════════════════
# 2. GÉNÉRATEURS DE TRANSACTIONS
# ════════════════════════════════════════════════════════════

def _random_timestamp() -> str:
    """Timestamp aléatoire dans les 30 derniers jours."""
    delta = timedelta(
        days=random.randint(0, 30),
        hours=random.randint(0, 23),
        minutes=random.randint(0, 59),
    )
    ts = datetime.now(timezone.utc) - delta
    return ts.isoformat()


def generate_normal_transaction() -> dict:
    """
    Transaction normale :
    - Montant raisonnable (< 5 000 TND)
    - Compte origine ≠ destination
    - Profil de risque majoritairement LOW/MEDIUM
    - Type PAYMENT ou TRANSFER dominant
    """
    tx_type = random.choices(TRANSACTION_TYPES, TYPE_WEIGHTS)[0]
    amount = round(random.uniform(5.0, 4_500.0), 3)
    orig = random.choice(_ACCOUNT_POOL)
    dest = random.choice([a for a in _ACCOUNT_POOL if a != orig])
    orig_bal = round(random.uniform(amount * 1.1, amount * 10), 3)
    dest_bal = round(random.uniform(0, 50_000), 3)

    return {
        "transaction_id": str(uuid.uuid4()),
        "type": tx_type,
        "amount": amount,
        "nameOrig": orig,
        "oldbalanceOrg": orig_bal,
        "newbalanceOrig": round(orig_bal - amount, 3),
        "nameDest": dest,
        "oldbalanceDest": dest_bal,
        "newbalanceDest": round(dest_bal + amount, 3),
        "timestamp": _random_timestamp(),
        "client_risk_profile": random.choices(RISK_PROFILES, RISK_WEIGHTS)[0],
        "account_tier": random.choices(ACCOUNT_TIERS, TIER_WEIGHTS)[0],
        "is_fraud_label": 0,
    }


def generate_fraud_transaction() -> dict:
    """
    Transaction frauduleuse — 5 patterns réalistes :

    1. Account Emptying   : vide totalement le compte source
    2. Velocity Abuse     : montant moyen mais compte déjà vidé
    3. Structuring        : montant juste sous seuil BCT (4 999 TND)
    4. Suspicious Ratio   : destination qui reçoit sans jamais envoyer
    5. High Amount Single : transaction unique très élevée
    """
    pattern = random.choices(
        ["emptying", "velocity", "structuring", "ratio", "high_single"],
        weights=[0.30, 0.25, 0.20, 0.15, 0.10],
    )[0]

    tx_type = random.choices(
        ["CASH_OUT", "TRANSFER", "PAYMENT"],
        weights=[0.5, 0.35, 0.15],
    )[0]

    orig = random.choice(_ACCOUNT_POOL)
    dest = random.choice([a for a in _ACCOUNT_POOL if a != orig])

    if pattern == "emptying":
        orig_bal = round(random.uniform(500, 20_000), 3)
        amount = orig_bal
        new_orig = 0.0

    elif pattern == "velocity":
        orig_bal = round(random.uniform(0, 50), 3)
        amount = round(random.uniform(100, 5_000), 3)
        new_orig = round(orig_bal - amount, 3)

    elif pattern == "structuring":
        amount = round(random.uniform(4_850, 4_999), 3)
        orig_bal = round(random.uniform(amount * 1.5, amount * 3), 3)
        new_orig = round(orig_bal - amount, 3)

    elif pattern == "ratio":
        amount = round(random.uniform(1_000, 15_000), 3)
        orig_bal = round(random.uniform(amount, amount * 1.2), 3)
        new_orig = round(orig_bal - amount, 3)

    else:  # high_single
        amount = round(random.uniform(15_000, 80_000), 3)
        orig_bal = round(random.uniform(amount, amount * 2), 3)
        new_orig = round(orig_bal - amount, 3)

    dest_bal = round(random.uniform(0, 5_000), 3)

    return {
        "transaction_id": str(uuid.uuid4()),
        "type": tx_type,
        "amount": amount,
        "nameOrig": orig,
        "oldbalanceOrg": orig_bal,
        "newbalanceOrig": new_orig,
        "nameDest": dest,
        "oldbalanceDest": dest_bal,
        "newbalanceDest": round(dest_bal + amount, 3),
        "timestamp": _random_timestamp(),
        "client_risk_profile": random.choices(
            RISK_PROFILES,
            [0.10, 0.30, 0.60],
        )[0],
        "account_tier": random.choices(
            ACCOUNT_TIERS,
            [0.60, 0.30, 0.10],
        )[0],
        "is_fraud_label": 1,
    }


def generate_transaction(is_fraud: bool) -> dict:
    """Point d'entrée unique — délègue selon le type."""
    if is_fraud:
        return generate_fraud_transaction()
    return generate_normal_transaction()


# ════════════════════════════════════════════════════════════
# 3. ENVOI — MODE API (comportement historique)
# ════════════════════════════════════════════════════════════

def send_transaction_api(tx: dict, dry_run: bool = False) -> dict:
    """
    Envoie une transaction à l'API /score-transaction.
    Retourne la réponse enrichie pour le log CSV.
    """
    tx = tx.copy()
    is_fraud_label = tx.pop("is_fraud_label", 0)
    api_payload = {
        k: v for k, v in tx.items()
        if k in {
            "nameOrig", "amount", "oldbalanceOrg", "newbalanceOrig",
            "oldbalanceDest", "newbalanceDest", "type",
        }
    }

    if dry_run:
        _inc("sent")
        _inc("accept")
        decision = "ACCEPT"
        raw = '{"decision":"ACCEPT","reasons":["dry-run"]}'
        ml_score = 0.0
    else:
        try:
            resp = requests.post(
                API_URL,
                json=api_payload,
                timeout=TIMEOUT_SEC,
                headers={"Content-Type": "application/json"},
            )
            resp.raise_for_status()
            data = resp.json()
            decision = data.get("decision", "UNKNOWN")
            raw = json.dumps(data)
            ml_score = data.get("ml_score", 0.0) or 0.0

            _inc("sent")
            if decision == "ACCEPT":
                _inc("accept")
            elif decision == "BLOCK":
                _inc("block")
            elif decision == "REVIEW":
                _inc("review")

        except requests.RequestException as e:
            _inc("error")
            decision = "ERROR"
            raw = str(e)
            ml_score = -1.0

    if is_fraud_label == 1:
        _inc("fraud")
    else:
        _inc("normal")

    return {
        **tx,
        "is_fraud_label": is_fraud_label,
        "api_decision": decision,
        "ml_score": ml_score,
        "raw_response": raw,
        "sent_at": datetime.now(timezone.utc).isoformat(),
    }


# ════════════════════════════════════════════════════════════
# 4. ENVOI — MODE KAFKA (défaut)
# ════════════════════════════════════════════════════════════

def send_transaction_kafka(
    producer: Optional["KafkaProducer"],
    tx: dict,
    dry_run: bool = False,
) -> dict:
    """
    Publie une transaction dans le topic Kafka transactions-raw.
    Clé = transaction_id, valeur = JSON UTF-8.
    """
    tx = tx.copy()
    is_fraud_label = tx.get("is_fraud_label", 0)
    tx_id = tx["transaction_id"]
    payload = json.dumps(tx, ensure_ascii=False).encode("utf-8")

    if dry_run:
        _inc("sent")
        _inc("accept")
        decision = "KAFKA_DRY_RUN"
        raw = json.dumps({"topic": KAFKA_TOPIC_RAW, "key": tx_id, "dry_run": True})
        ml_score = 0.0
    else:
        try:
            future = producer.send(
                KAFKA_TOPIC_RAW,
                key=tx_id.encode("utf-8"),
                value=payload,
            )
            metadata = future.get(timeout=TIMEOUT_SEC)
            _inc("sent")
            decision = "KAFKA_SENT"
            raw = json.dumps({
                "topic": metadata.topic,
                "partition": metadata.partition,
                "offset": metadata.offset,
            })
            ml_score = 0.0
        except KafkaError as e:
            _inc("error")
            decision = "ERROR"
            raw = str(e)
            ml_score = -1.0

    if is_fraud_label == 1:
        _inc("fraud")
    else:
        _inc("normal")

    return {
        **tx,
        "is_fraud_label": is_fraud_label,
        "api_decision": decision,
        "ml_score": ml_score,
        "raw_response": raw,
        "sent_at": datetime.now(timezone.utc).isoformat(),
    }


def create_kafka_producer(bootstrap_servers: str) -> "KafkaProducer":
    if KafkaProducer is None:
        raise RuntimeError(
            "kafka-python is required for --mode kafka. Install with: pip install kafka-python"
        )
    return KafkaProducer(
        bootstrap_servers=bootstrap_servers,
        key_serializer=lambda k: k,
        value_serializer=lambda v: v,
        acks="all",
        retries=3,
        linger_ms=5,
    )


# ════════════════════════════════════════════════════════════
# 5. PIPELINE PRINCIPAL
# ════════════════════════════════════════════════════════════

def build_transaction_list(total: int, fraud_ratio: float) -> list[dict]:
    """Construit la liste de toutes les transactions, mélangée aléatoirement."""
    n_fraud = int(total * fraud_ratio)
    n_normal = total - n_fraud

    print(f"📦 Génération de {total:,} transactions :")
    print(f"   ✅ Normales  : {n_normal:,}  ({(1 - fraud_ratio) * 100:.0f}%)")
    print(f"   🚨 Fraudes   : {n_fraud:,}   ({fraud_ratio * 100:.0f}%)")

    transactions = (
        [generate_transaction(False) for _ in range(n_normal)]
        + [generate_transaction(True) for _ in range(n_fraud)]
    )
    random.shuffle(transactions)
    return transactions


def run(
    total: int,
    fraud_ratio: float,
    workers: int,
    dry_run: bool,
    output_csv: str,
    mode: str,
    kafka_bootstrap: str,
):
    print("\n" + "═" * 55)
    print("  🚀 FDS — Générateur de transactions en temps réel")
    print("═" * 55)
    if dry_run:
        print("  ⚠️  MODE DRY-RUN (aucun envoi réel)")
    print(f"  Mode     : {mode.upper()}")
    if mode == "kafka":
        print(f"  Kafka    : {kafka_bootstrap} → topic {KAFKA_TOPIC_RAW}")
    else:
        print(f"  API      : {API_URL}")
    print(f"  Workers  : {workers} threads concurrents")
    print(f"  Output   : {output_csv}")
    print("═" * 55 + "\n")

    transactions = build_transaction_list(total, fraud_ratio)

    csv_path = Path(output_csv)
    csv_file = csv_path.open("w", newline="", encoding="utf-8")

    fieldnames = list(transactions[0].keys()) + [
        "is_fraud_label", "api_decision", "ml_score",
        "raw_response", "sent_at",
    ]
    writer = csv.DictWriter(csv_file, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()

    producer = None
    if mode == "kafka" and not dry_run:
        producer = create_kafka_producer(kafka_bootstrap)

    t_start = time.time()
    last_print = 0

    def submit_tx(tx: dict) -> dict:
        if mode == "kafka":
            return send_transaction_kafka(producer, tx, dry_run)
        return send_transaction_api(tx, dry_run)

    try:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(submit_tx, tx.copy()): tx
                for tx in transactions
            }

            for future in as_completed(futures):
                try:
                    result = future.result()
                    writer.writerow(result)
                    csv_file.flush()

                    with _lock:
                        current = _sent

                    if current - last_print >= PRINT_EVERY:
                        last_print = current
                        elapsed = time.time() - t_start
                        rate = current / elapsed if elapsed > 0 else 0
                        eta = (total - current) / rate if rate > 0 else 0
                        print(
                            f"  [{current:>7,}/{total:,}] "
                            f"✅ {_accepted:,}  🔴 {_blocked:,}  "
                            f"🟡 {_reviewed:,}  ❌ {_errors:,}  "
                            f"| {rate:.0f} tx/s | ETA {eta:.0f}s"
                        )
                except Exception as e:
                    print(f"  ⚠️  Future error : {e}")
                    _inc("error")
    finally:
        if producer is not None:
            producer.flush()
            producer.close()
        csv_file.close()

    elapsed = time.time() - t_start

    print("\n" + "═" * 55)
    print("  📊  RÉSUMÉ FINAL")
    print("═" * 55)
    print(f"  Total envoyé   : {_sent:,}")
    if _sent:
        if mode == "api":
            print(f"  ✅ ACCEPT       : {_accepted:,}  ({_accepted / _sent * 100:.1f}%)")
            print(f"  🔴 BLOCK        : {_blocked:,}  ({_blocked / _sent * 100:.1f}%)")
            print(f"  🟡 REVIEW       : {_reviewed:,}  ({_reviewed / _sent * 100:.1f}%)")
        else:
            print(f"  📨 KAFKA_SENT   : {_sent - _errors:,}")
        print(f"  🚨 Fraudes gen. : {_fraud_sent:,}  ({_fraud_sent / _sent * 100:.1f}%)")
    print(f"  ❌ ERREURS      : {_errors:,}")
    print(f"  📈 Débit moyen  : {_sent / elapsed:.0f} tx/s" if elapsed > 0 else "")
    print(f"  ⏱️  Durée totale : {elapsed:.1f}s")
    print(f"  💾 Log CSV      : {csv_path.resolve()}")
    print("═" * 55 + "\n")

    if mode == "api" and _fraud_sent > 0 and _blocked > 0:
        detection_rate = (_blocked / _fraud_sent) * 100
        print(f"  🎯 Taux détection (BLOCK/fraudes) : ~{detection_rate:.1f}%")
        print("     (approximatif — inclut faux positifs)")
        print()


# ════════════════════════════════════════════════════════════
# 6. POINT D'ENTRÉE CLI
# ════════════════════════════════════════════════════════════

def main():
    global API_URL
    parser = argparse.ArgumentParser(
        description="Générateur de transactions pour le FDS"
    )
    parser.add_argument(
        "--total", type=int, default=TOTAL,
        help=f"Nombre de transactions (défaut : {TOTAL:,})",
    )
    parser.add_argument(
        "--fraud-ratio", type=float, default=FRAUD_RATIO,
        help=f"Ratio de fraudes entre 0 et 1 (défaut : {FRAUD_RATIO})",
    )
    parser.add_argument(
        "--workers", type=int, default=MAX_WORKERS,
        help=f"Threads concurrents (défaut : {MAX_WORKERS})",
    )
    parser.add_argument(
        "--mode", type=str, choices=["kafka", "api"], default="kafka",
        help="Mode d'envoi : kafka (défaut) ou api (HTTP direct)",
    )
    parser.add_argument(
        "--api-url", type=str, default=API_URL,
        help=f"URL de l'API en mode api (défaut : {API_URL})",
    )
    parser.add_argument(
        "--kafka-bootstrap", type=str, default=KAFKA_BOOTSTRAP,
        help=f"Bootstrap servers Kafka (défaut : {KAFKA_BOOTSTRAP})",
    )
    parser.add_argument(
        "--output", type=str, default=OUTPUT_CSV,
        help=f"Fichier CSV de log (défaut : {OUTPUT_CSV})",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Générer les transactions sans envoyer",
    )
    args = parser.parse_args()

    
    API_URL = args.api_url

    run(
        total=args.total,
        fraud_ratio=args.fraud_ratio,
        workers=args.workers,
        dry_run=args.dry_run,
        output_csv=args.output,
        mode=args.mode,
        kafka_bootstrap=args.kafka_bootstrap,
    )


if __name__ == "__main__":
    main()