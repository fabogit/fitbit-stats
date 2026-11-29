"""POST /api/brief: a failure is logged with its traceback and not leaked in the answer."""
import logging

import pytest
from fastapi.testclient import TestClient

import api

SECRET = "/home/someone/private/dashboard_data.json is broken"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("FITSTATS_API_TOKEN", raising=False)
    with TestClient(api.app) as c:
        yield c


def fail(_date=None):
    raise ValueError(SECRET)


def test_a_failed_brief_is_logged_with_its_traceback(client, monkeypatch, caplog):
    monkeypatch.setattr(api, "get_daily_brief", fail)
    with caplog.at_level(logging.ERROR, logger="fitstats"):
        r = client.post("/api/brief", json={"date": "2024-01-01"})
    assert r.status_code == 500
    records = [rec for rec in caplog.records if rec.levelno == logging.ERROR]
    assert any("Daily brief failed" in rec.getMessage() for rec in records)
    # The traceback is in the log: that is where the user is sent to read the error.
    assert any(rec.exc_info and SECRET in str(rec.exc_info[1]) for rec in records)


def test_the_answer_does_not_carry_the_exception_message(client, monkeypatch):
    monkeypatch.setattr(api, "get_daily_brief", fail)
    r = client.post("/api/brief", json={})
    assert r.status_code == 500
    assert r.json() == {"detail": "Could not generate the brief"}
    assert SECRET not in r.text
    assert "/home/" not in r.text


def test_no_data_is_still_a_404(client, monkeypatch):
    monkeypatch.setattr(api, "get_daily_brief", lambda _d=None: {"error": "Data file not found. Run ETL first."})
    r = client.post("/api/brief", json={})
    assert r.status_code == 404
