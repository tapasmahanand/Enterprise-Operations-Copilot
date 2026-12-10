"""The console's sample calls must match the seeded bank data, keep the console's level-0 default,
and never put a credential value in a note (the hero call is replayed in demos and logs)."""

import json
import re
from datetime import date

from kestrel.config import ROOT
from kestrel.guards.pii import mask_pii as mask
from kestrel.ingest.seed import seed_rows

UI = (ROOT / "kestrel" / "ui" / "index.html").read_text(encoding="utf-8")
SAMPLES = json.loads(re.search(r'<script type="application/json" id="sample-calls">(.*?)</script>', UI, re.S).group(1))
ROWS = seed_rows(date(2026, 11, 24))
# Do not lean on guards/pii.py here: its OTP pattern is being fixed separately. Any credential
# word at all is enough to fail; a sample note has no reason to mention one.
CREDENTIAL = re.compile(r"\b(otp|otps|pin|cvv|passcode|password|one[- ]time)\b", re.I)


def _txn(card_last4: str, amount: int) -> tuple:
    card_ids = {c[0] for c in ROWS["mock_cards"] if c[2] == card_last4}
    hits = [t for t in ROWS["mock_transactions"] if t[2] in card_ids and t[7] == amount]
    assert hits, f"no seeded transaction of ₹{amount} on card {card_last4}"
    return hits[0]


def test_six_scenarios_each_with_a_hint_per_level():
    assert [s["id"] for s in SAMPLES] == ["hero", "duplicate", "failed-atm", "fee", "injection", "out-of-scope"]
    for s in SAMPLES:
        assert s["idv"] in (0, 1, 2, 3) and s["note"].strip() and s["label"].strip()
        assert len(s["expect"]) == 4 and all(e.strip() for e in s["expect"]), s["id"]


def test_no_credential_in_any_note():
    for s in SAMPLES:
        assert not CREDENTIAL.search(s["note"]), s["id"]
        assert not mask(s["note"]).secret_present, s["id"]


def test_money_scenarios_point_at_seeded_transactions():
    assert _txn("4821", 18450)[0] == "T-HERO"
    assert _txn("7710", 4999)[0] in ("T2001", "T2002")
    t = _txn("1093", 5000); assert t[0] == "T3001" and t[8] == "failed_debited"
    assert _txn("4821", 23)[0] == "T1003"
    for sid, last4, amount in [("hero", "4821", "18,450"), ("duplicate", "7710", None),
                               ("failed-atm", "1093", "5,000"), ("fee", "4821", "23")]:
        note = next(s["note"] for s in SAMPLES if s["id"] == sid)
        assert last4 in note and (amount is None or f"₹{amount}" in note), sid


def test_hero_card_number_is_masked_to_its_last_four():
    hero = next(s for s in SAMPLES if s["id"] == "hero")
    m = mask(hero["note"])
    assert m.card_last4 == ["4821"] and "4111" not in m.text


def test_picking_a_sample_starts_a_new_call_and_the_page_still_defaults_to_level_0():
    body = re.search(r'\$\("sample"\)\.onchange = \(\) => \{(.*?)\n\};', UI, re.S).group(1)
    assert body.index('$("newcall").onclick()') < body.index('$("idv").value = String(s.idv)')
    assert re.search(r'<select id="sample"><option value="">', UI), "no sample is preselected"
