"""Tests API — Sprint 4."""
import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.rules.velocity_store import VelocityStore


@pytest.fixture
def redis_cleanup():
    store = VelocityStore()
    accounts = ["test_normal", "test_block", "test_review"]
    for account in accounts:
        store.flush_account(account)
    yield accounts
    for account in accounts:
        store.flush_account(account)


@pytest.fixture
def client(redis_cleanup):
    with TestClient(app) as c:
        yield c


def test_normal_transaction_accept(client):
    response = client.post(
        "/score-transaction",
        json={
            "nameOrig": "test_normal",
            "amount": 100.0,
            "oldbalanceOrg": 5000.0,
            "newbalanceOrig": 4900.0,
            "oldbalanceDest": 0.0,
            "newbalanceDest": 100.0,
            "type": "PAYMENT",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["decision"] == "ACCEPT"
    assert data["rule_decision"] == "ACCEPT"
    assert data["ml_score"] is not None


def test_account_emptying_block_skips_ml(client):
    response = client.post(
        "/score-transaction",
        json={
            "nameOrig": "test_block",
            "amount": 60000.0,
            "oldbalanceOrg": 60000.0,
            "newbalanceOrig": 0.0,
            "oldbalanceDest": 0.0,
            "newbalanceDest": 60000.0,
            "type": "CASH_OUT",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["decision"] == "BLOCK"
    assert data["rule_decision"] == "BLOCK"
    assert data["ml_score"] is None


def test_suspicious_ratio_review_runs_ml(client):
    response = client.post(
        "/score-transaction",
        json={
            "nameOrig": "test_review",
            "amount": 9700.0,
            "oldbalanceOrg": 10000.0,
            "newbalanceOrig": 300.0,
            "oldbalanceDest": 0.0,
            "newbalanceDest": 9700.0,
            "type": "TRANSFER",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["rule_decision"] == "REVIEW"
    assert data["ml_score"] is not None
