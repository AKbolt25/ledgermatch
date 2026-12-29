"""Runs against a real PostgreSQL database, because uniqueness and money types behave differently elsewhere."""

import os

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://ledger:ledger@localhost:5432/ledger_test"
)

import pytest
from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app
from app.matching import mentions, name_score

INVOICES = """number,customer,amount,issued_on
INV-1,Asha Traders Pvt Ltd,1000.00,2026-01-05
INV-10,Blue Door Cafe,2500.50,2026-01-06
INV-11,Kiran Stores,700.00,2026-01-07
INV-12,Kiran Store,700.00,2026-01-08
"""
PAYMENTS = """bank_id,payer,reference,amount,paid_on
T1,BLUE DOOR,payment inv 10,2000.00,2026-01-10
T2,Asha Traders,thanks,1000.00,2026-01-11
T3,Kiran Stores,,700.00,2026-01-12
T4,Unknown,INV-1 and INV-10,50.00,2026-01-13
"""


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        c.post("/api/register", json={"email": "a@example.com", "password": "correct horse"})
        yield c


def upload(c, kind, text):
    return c.post(f"/api/import/{kind}", files={"file": ("x.csv", text, "text/csv")})


def payments(c):
    return {p["bank_id"]: p for p in c.get("/api/ledger").json()["payments"]}


def balances(c):
    return {i["number"]: i["balance"] for i in c.get("/api/ledger").json()["invoices"]}


@pytest.mark.parametrize(
    "reference,number,expected",
    [
        ("Payment for INV-10", "INV-10", True),
        ("inv 10 thanks", "INV-10", True),
        ("INV10", "INV-10", True),
        ("INV-10", "INV-1", False),
        ("XINV-1", "INV-1", False),
        ("", "INV-1", False),
        ("anything", "---", False),
    ],
)
def test_mentions(reference, number, expected):
    assert mentions(reference, number) is expected


def test_name_score_ignores_company_suffixes():
    assert name_score("ASHA TRADERS", "Asha Traders Pvt Ltd") == 1
    assert name_score("Ltd", "Ltd") == 0


def test_matching_flow(client):
    assert upload(client, "invoices", INVOICES).json() == {"imported": 4}
    assert upload(client, "payments", PAYMENTS).json() == {"imported": 4}
    assert client.post("/api/match").json() == {"matched": 1, "suggested": 1, "unmatched": 2}

    p = payments(client)
    assert p["T1"]["status"] == "matched"
    assert p["T2"]["status"] == "suggested"
    assert "equally well" in p["T3"]["reason"]
    assert "more than one" in p["T4"]["reason"]
    assert balances(client)["INV-10"] == "500.50"  # part paid
    assert balances(client)["INV-1"] == "1000.00"  # a suggestion does not count yet

    url = f"/api/payments/{p['T2']['id']}/invoice"
    assert client.put(url, json={"invoice_id": p["T2"]["invoice_id"]}).json()["status"] == "matched"
    assert balances(client)["INV-1"] == "0.00"
    client.post("/api/match")
    assert payments(client)["T2"]["reason"] == "Confirmed by you"  # re-running keeps a person's decision
    assert client.put(url, json={"invoice_id": None}).json()["status"] == "unmatched"


def test_bad_file_adds_nothing(client):
    bad = INVOICES + "INV-13,X,-5,2026-01-01\nINV-14,Y,ten,not-a-date\n"
    r = upload(client, "invoices", bad)
    assert r.status_code == 422
    assert [e.split(":")[0] for e in r.json()["detail"]] == ["Line 6, amount", "Line 7, amount", "Line 7, issued_on"]
    assert client.get("/api/ledger").json()["invoices"] == []
    assert "Missing columns" in upload(client, "invoices", "a,b\n1,2\n").json()["detail"][0]
    assert upload(client, "invoices", b"\xff\xfe\x00").status_code == 422


def test_same_file_twice_is_refused(client):
    upload(client, "invoices", INVOICES)
    assert upload(client, "invoices", INVOICES).status_code == 409
    assert len(balances(client)) == 4


def test_accounts_are_separate(client):
    upload(client, "invoices", INVOICES)
    upload(client, "payments", PAYMENTS)
    payment_id = payments(client)["T1"]["id"]
    invoice_id = client.get("/api/ledger").json()["invoices"][0]["id"]

    client.post("/api/register", json={"email": "b@example.com", "password": "another pass"})
    assert client.get("/api/ledger").json() == {"invoices": [], "payments": []}
    assert client.put(f"/api/payments/{payment_id}/invoice", json={"invoice_id": invoice_id}).status_code == 404


def test_login(client):
    client.post("/api/logout")
    assert client.get("/api/ledger").status_code == 401
    assert client.post("/api/login", json={"email": "a@example.com", "password": "wrong password"}).status_code == 401
    assert client.post("/api/login", json={"email": "A@Example.com", "password": "correct horse"}).status_code == 200
    assert client.get("/api/ledger").status_code == 200
    assert client.post("/api/register", json={"email": "a@example.com", "password": "correct horse"}).status_code == 409
    client.cookies.clear()
    client.cookies.set("session", "forged")
    assert client.get("/api/ledger").status_code == 401
