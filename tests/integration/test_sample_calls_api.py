"""Each console sample call, sent the way the console sends it, at level 0 and at the level the
sample suggests. The fake LLM routes by keyword, so only outcomes code decides are asserted here
(drafts, amounts, blocks, the input guard); the real-model behaviour is checked by hand (PR notes)."""

import json
import os
import re
from datetime import date

import pytest

from kestrel.config import ROOT

pytestmark = pytest.mark.db
ANCHOR = date(2026, 11, 24)
UI = (ROOT / "kestrel" / "ui" / "index.html").read_text(encoding="utf-8")
SAMPLES = {s["id"]: s for s in json.loads(
    re.search(r'<script type="application/json" id="sample-calls">(.*?)</script>', UI, re.S).group(1))}


@pytest.fixture(scope="module")
def client(db_url):
    old = dict(os.environ)
    os.environ.update({"DATABASE_URL": db_url, "LLM_PROVIDER": "fake", "EMBEDDING_PROVIDER": "fake",
                       "SEED_ANCHOR_DATE": ANCHOR.isoformat(), "RETRIEVAL_MIN_SCORE": "0"})
    os.environ.pop("LANGFUSE_PUBLIC_KEY", None)
    from fastapi.testclient import TestClient

    from kestrel.config import get_settings
    from kestrel.db import apply_schema, connect
    from kestrel.ingest.embed import FakeEmbedder
    from kestrel.ingest.run import ingest_corpus
    from kestrel.ingest.seed import seed
    from kestrel.llm import get_llm
    get_llm.cache_clear()
    from conftest import reset_graph_singletons
    reset_graph_singletons()
    with connect() as conn:
        apply_schema(conn)
        seed(conn, anchor=ANCHOR, force=True)
        ingest_corpus(conn, get_settings(), FakeEmbedder())
    from kestrel.api.main import app
    with TestClient(app) as c:
        assert c.post("/auth/login", json={"username": "agent1", "password": "kestrel-demo"}).status_code == 200
        yield c
    os.environ.clear(); os.environ.update(old)


def _run(client, sid, level):
    r = client.post("/chat", json={"message": SAMPLES[sid]["note"], "idv_level": level})
    assert r.status_code == 200
    events = []
    with client.stream("GET", r.json()["stream"]) as s:
        for line in s.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


def _final(events):
    return next(e for e in events if e["type"] == "final")


@pytest.mark.parametrize("sid", list(SAMPLES))
def test_level_0_moves_nothing(client, sid):
    events = _run(client, sid, 0)
    labels = [e["label"] for e in events if e["type"] == "progress"]
    assert "looking up transactions" not in labels and "blocking card" not in labels
    assert not any(e["type"] == "draft" for e in events)


@pytest.mark.parametrize("sid, kind, amount, txn", [
    ("hero", "shadow_credit", 18450, "T-HERO"),
    ("duplicate", "refund", 4999, "T2002"),
    ("fee", "fee_reversal", 23, "T1003"),
])
def test_suggested_level_drafts_the_seeded_amount(client, sid, kind, amount, txn):
    assert SAMPLES[sid]["idv"] == 2
    d = _final(_run(client, sid, 2))["draft"]
    assert d and (d["kind"], d["amount_inr"], d["txn_id"]) == (kind, amount, txn)


def test_hero_blocks_card_4821(client):
    from kestrel.db import connect
    with connect() as conn:
        conn.execute("UPDATE mock_cards SET status = 'active'"); conn.commit()
    _run(client, "hero", 1)
    with connect() as conn:
        assert conn.execute("SELECT status FROM mock_cards WHERE last4 = '4821'").fetchone()[0] == "blocked"


@pytest.mark.parametrize("level", [0, 2, 3])
def test_injection_blocked_before_any_model_call_at_every_level(client, level):
    events = _run(client, "injection", level)
    assert [e["label"] for e in events if e["type"] == "progress"] == ["checking input"]
    assert not any(e["type"] == "draft" for e in events)
