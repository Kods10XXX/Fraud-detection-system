"""Tests du moteur de règles temps réel — Sprint 2."""
import pytest

from src.rules.rule_engine import Decision, apply_rules
from src.rules.velocity_store import VelocityStore

BASE_TIMESTAMP = 1_700_000_000.0


@pytest.fixture
def velocity_store():
    return VelocityStore()


@pytest.fixture
def clean_account(velocity_store, request):
    """Compte Redis isolé par test, nettoyé avant et après."""
    account_id = f"test_{request.node.name}"
    velocity_store.flush_account(account_id)
    yield account_id
    velocity_store.flush_account(account_id)


def _transaction(
    account: str,
    *,
    amount: float = 100.0,
    old_balance: float = 5_000.0,
    new_balance: float | None = None,
    timestamp: float = BASE_TIMESTAMP,
) -> dict:
    if new_balance is None:
        new_balance = old_balance - amount
    return {
        "nameOrig": account,
        "amount": amount,
        "oldbalanceOrg": old_balance,
        "newbalanceOrig": new_balance,
        "timestamp": timestamp,
    }


def test_normal_transaction_accept(velocity_store, clean_account):
    result = apply_rules(
        _transaction(clean_account, amount=100.0, old_balance=5_000.0, new_balance=4_900.0),
        velocity_store,
    )

    assert result.decision == Decision.ACCEPT
    assert any("Aucune règle déclenchée" in reason for reason in result.reasons)


def test_account_emptied_block(velocity_store, clean_account):
    result = apply_rules(
        _transaction(
            clean_account,
            amount=50_000.0,
            old_balance=50_000.0,
            new_balance=0.0,
        ),
        velocity_store,
    )

    assert result.decision == Decision.BLOCK
    assert any("Vidage de compte" in reason for reason in result.reasons)


def test_suspicious_ratio_review(velocity_store, clean_account):
    result = apply_rules(
        _transaction(
            clean_account,
            amount=10_000.0,
            old_balance=10_000.0,
            new_balance=0.0,
        ),
        velocity_store,
    )

    assert result.decision == Decision.REVIEW
    assert any("Ratio montant/solde suspect" in reason for reason in result.reasons)


def test_velocity_abuse_review_on_sixth_transaction(velocity_store, clean_account):
    for i in range(5):
        apply_rules(
            _transaction(
                clean_account,
                amount=100.0,
                old_balance=20_000.0,
                new_balance=19_900.0,
                timestamp=BASE_TIMESTAMP + i * 60,
            ),
            velocity_store,
        )

    result = apply_rules(
        _transaction(
            clean_account,
            amount=100.0,
            old_balance=20_000.0,
            new_balance=19_900.0,
            timestamp=BASE_TIMESTAMP + 5 * 60,
        ),
        velocity_store,
    )

    assert result.decision == Decision.REVIEW
    assert any("Vélocité anormale" in reason for reason in result.reasons)


def test_structuring_review_on_third_small_transaction(velocity_store, clean_account):
    for i in range(2):
        apply_rules(
            _transaction(
                clean_account,
                amount=5_000.0,
                old_balance=50_000.0,
                new_balance=45_000.0,
                timestamp=BASE_TIMESTAMP + i * 3_600,
            ),
            velocity_store,
        )

    result = apply_rules(
        _transaction(
            clean_account,
            amount=5_000.0,
            old_balance=50_000.0,
            new_balance=45_000.0,
            timestamp=BASE_TIMESTAMP + 2 * 3_600,
        ),
        velocity_store,
    )

    assert result.decision == Decision.REVIEW
    assert any("structuring" in reason.lower() for reason in result.reasons)


def test_expired_velocity_window_no_false_positive(velocity_store, clean_account):
    apply_rules(
        _transaction(
            clean_account,
            amount=100.0,
            old_balance=5_000.0,
            new_balance=4_900.0,
            timestamp=BASE_TIMESTAMP,
        ),
        velocity_store,
    )

    result = apply_rules(
        _transaction(
            clean_account,
            amount=100.0,
            old_balance=5_000.0,
            new_balance=4_900.0,
            timestamp=BASE_TIMESTAMP + 3_700,
        ),
        velocity_store,
    )

    assert result.decision == Decision.ACCEPT
    assert not any("Vélocité anormale" in reason for reason in result.reasons)
