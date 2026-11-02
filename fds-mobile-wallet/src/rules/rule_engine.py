"""
Moteur de règles temps réel (Sprint 2).

S'appuie sur les features du Sprint 1 (isAccountEmptied, amountToBalanceRatio)
pour les règles instantanées, et sur VelocityStore (Redis) pour les règles qui
nécessitent un historique court terme (vélocité, structuring).

Décision à 3 niveaux : accept / review / block. Une règle ne fait jamais
redescendre la décision (block reste block même si une règle plus tard
ne déclenche rien) — la sévérité la plus haute gagne toujours.
"""
import time
from dataclasses import dataclass, field
from enum import IntEnum

from src.rules.velocity_store import VelocityStore


class Decision(IntEnum):
    """IntEnum : permet de comparer directement les décisions par sévérité (block > review > accept)."""
    ACCEPT = 0
    REVIEW = 1
    BLOCK = 2


@dataclass
class RuleResult:
    decision: Decision
    reasons: list[str] = field(default_factory=list)


# --- Seuils des règles ---
# À documenter dans le rapport de stage : ces valeurs sont des points de départ
# raisonnables, pas des seuils calibrés sur données réelles (à ajuster si accès
# à un vrai dataset de production).
VELOCITY_WINDOW_SECONDS = 3600          # 1h
VELOCITY_COUNT_THRESHOLD = 5            # >5 tx/h -> review

STRUCTURING_WINDOW_SECONDS = 24 * 3600  # 24h
STRUCTURING_COUNT_THRESHOLD = 3         # >=3 petites tx en 24h -> review
STRUCTURING_MAX_AMOUNT = 10_000         # seuil "petite transaction"

EMPTIED_MIN_AMOUNT = 50_000             # vidage de compte au-dessus de ce montant -> block

RATIO_SUSPECT_THRESHOLD = 0.95          # amount / oldbalanceOrg
RATIO_MIN_BALANCE = 10_000              # ne s'applique qu'aux comptes avec un minimum de solde


def apply_rules(transaction: dict, velocity_store: VelocityStore) -> RuleResult:
    """
    transaction attendu avec au moins les clés :
    nameOrig, amount, oldbalanceOrg, newbalanceOrig
    """
    reasons: list[str] = []
    decision = Decision.ACCEPT

    account = transaction["nameOrig"]
    amount = transaction["amount"]
    old_balance = transaction["oldbalanceOrg"]
    new_balance = transaction["newbalanceOrig"]
    now = transaction.get("timestamp", time.time())

    # Règle 1 — vidage de compte (instantanée, pas besoin de Redis)
    is_emptied = new_balance == 0 and old_balance > 0
    if is_emptied and amount >= EMPTIED_MIN_AMOUNT:
        decision = max(decision, Decision.BLOCK)
        reasons.append(f"Vidage de compte détecté (montant={amount:.2f})")

    # Règle 2 — ratio montant/solde suspect sur un compte à solde significatif
    ratio = amount / (old_balance + 1)
    if old_balance >= RATIO_MIN_BALANCE and ratio >= RATIO_SUSPECT_THRESHOLD:
        decision = max(decision, Decision.REVIEW)
        reasons.append(f"Ratio montant/solde suspect ({ratio:.2f})")

    # Enregistrement une seule fois, puis interrogation de deux fenêtres différentes
    velocity_store.record(account, amount, now=now)

    # Règle 3 — abus de vélocité (1h)
    count_1h, _ = velocity_store.get_window_stats(account, VELOCITY_WINDOW_SECONDS, now=now)
    if count_1h > VELOCITY_COUNT_THRESHOLD:
        decision = max(decision, Decision.REVIEW)
        reasons.append(f"Vélocité anormale : {count_1h} transactions en 1h")

    # Règle 4 — structuring (24h) : plusieurs petites transactions
    count_24h, _ = velocity_store.get_window_stats(account, STRUCTURING_WINDOW_SECONDS, now=now)
    if count_24h >= STRUCTURING_COUNT_THRESHOLD and amount < STRUCTURING_MAX_AMOUNT:
        decision = max(decision, Decision.REVIEW)
        reasons.append(f"Pattern de structuring possible : {count_24h} petites transactions en 24h")

    if not reasons:
        reasons.append("Aucune règle déclenchée")

    return RuleResult(decision=decision, reasons=reasons)
