"""Every kit question answered without a model (database, calculator, garage timeline, refusals) must still
pass the organisers' own check. Runs in CI with LLM_MOCK=1, so it costs no model calls.

Written after a regression: a change for spoken claim numbers ate the space after a typed one, and four
payable questions silently went to document search instead of the calculator."""
import json
import os
import sys
from pathlib import Path

os.environ["LLM_MOCK"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "kit" / "tools")]

import score as kit  # noqa: E402
from app import pipeline  # noqa: E402

NO_MODEL = {"calc", "db", "timeline", "refuse"}


def test_no_model_paths_pass_the_kit_check():
    notes = json.loads((ROOT / "eval" / "annotations.json").read_text())
    key = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / "kit" / "scenarios" / "key.jsonl")}
    failed, checked = [], 0
    for line in open(ROOT / "kit" / "scenarios" / "questions.jsonl"):
        q = json.loads(line)
        resp = pipeline.answer(q["question"], q["user"], q.get("conversation_id"), debug=False)  # in order: follow-ups need state
        if notes.get(q["id"], {}).get("path") not in NO_MODEL:
            continue
        checked += 1
        ok, why = kit.check(key[q["id"]]["expect"], resp)
        if not ok:
            failed.append(f"{q['id']}: {why}")
    assert checked >= 20, f"only {checked} questions checked: annotations missing?"
    assert not failed, failed


def test_typed_and_spoken_ids_keep_their_words():
    cases = {
        "Work out the payable amount on claim CL-26-0004802 under the policy terms.":
            "Work out the payable amount on claim CL-26-0004802 under the policy terms.",
        "What is the status of my claim CL 26000 1184?": "What is the status of my claim CL-26-0001184?",
        "policy LS PC 26 015 836 now": "policy LS-PC-26-015836 now",
        "garage G 131 cashless?": "garage G-131 cashless?",
    }
    for said, want in cases.items():
        assert pipeline.normalise_ids(said) == want
