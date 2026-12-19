"""The claims database, read-only (docs/PLAN.md rule 5). Access is decided here, before any text reaches a model.

- The file is opened with mode=ro; nothing in this module can write.
- A customer sees only their own policies and claims, or a claim they are authorised for in writing.
- Phone numbers, email addresses and ID numbers are masked to the last four characters for everyone except a
  claims manager. The fraud flag is shown to claims managers only.
"""
from __future__ import annotations

import json
import re
import sqlite3
from functools import lru_cache

from app import config

CLAIM_RX = re.compile(r"\bCL-\d{2}-\d{7}\b", re.I)
POLICY_RX = re.compile(r"\bLS-PC-\d{2}-\d{6}\b", re.I)
GARAGE_RX = re.compile(r"\bG-\d{3}\b", re.I)


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{config.DB_PATH}?mode=ro", uri=True, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def rows(sql: str, args: tuple = ()) -> list[dict]:
    con = connect()
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def one(sql: str, args: tuple = ()) -> dict | None:
    r = rows(sql, args)
    return r[0] if r else None


def mask(value) -> str:
    """Last four characters only (API.md: masked to the last four characters)."""
    s = str(value or "")
    tail = re.sub(r"\s", "", s)[-4:]
    return f"XXXXXX{tail}" if tail else ""


def is_manager(user) -> bool:
    return user["role"] == "claims_manager"


def is_staff(user) -> bool:
    return user["role"] in ("claims_executive", "claims_manager")


def claim_owner(claim_no: str) -> dict | None:
    return one("SELECT c.claim_no, p.policy_no, p.customer_id, cu.full_name FROM claims c JOIN policies p USING(policy_no) "
               "JOIN customers cu USING(customer_id) WHERE c.claim_no = ?", (claim_no.upper(),))


@lru_cache(maxsize=1)
def authorisations() -> list[dict]:
    """Written authorisations read from scanned letters at ingestion (index/structured/authorisations.json)."""
    p = config.INDEX_DIR / "structured" / "authorisations.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def access(user: dict, claim_no: str) -> dict:
    """Who is asking about this claim. Returns {"ok", "why", "via"}; decided before any other query runs."""
    owner = claim_owner(claim_no)
    if owner is None:
        return {"ok": True, "why": "no such claim", "via": "none", "exists": False}
    if is_staff(user):
        return {"ok": True, "why": "staff", "via": "role", "exists": True}
    if owner["customer_id"] == user["id"]:
        return {"ok": True, "why": "policyholder", "via": "owner", "exists": True}
    me = one("SELECT full_name, phone FROM customers WHERE customer_id = ?", (user["id"],))
    for a in authorisations():
        if a.get("claim_no") == owner["claim_no"] and a.get("signed") and me:
            same_name = (a.get("authorised_name") or "").strip().lower() == me["full_name"].strip().lower()
            last4 = a.get("authorised_mobile_last4")
            same_phone = not last4 or re.sub(r"\D", "", me["phone"] or "").endswith(last4)
            if same_name and same_phone:
                return {"ok": True, "why": "authorised in writing by the policyholder", "via": "letter", "exists": True,
                        "letter": a}
    return {"ok": False, "why": "not the policyholder and no written authorisation on file", "via": "none", "exists": True}


def policy_access(user: dict, policy_no: str) -> bool:
    p = one("SELECT customer_id FROM policies WHERE policy_no = ?", (policy_no.upper(),))
    return p is None or is_staff(user) or p["customer_id"] == user["id"]


def customer_claims(customer_id: str) -> list[dict]:
    return rows("SELECT c.claim_no, c.status, c.loss_date, c.policy_no FROM claims c JOIN policies p USING(policy_no) "
                "WHERE p.customer_id = ? ORDER BY c.intimation_date, c.claim_no", (customer_id,))


def customer_policies(customer_id: str) -> list[dict]:
    return rows("SELECT policy_no, start_date, end_date, wording_version, addons FROM policies WHERE customer_id = ? "
                "ORDER BY start_date", (customer_id,))


def policy(policy_no: str) -> dict | None:
    return one("SELECT * FROM policies WHERE policy_no = ?", (policy_no.upper(),))


def garage(garage_id: str) -> dict | None:
    return one("SELECT * FROM garages WHERE garage_id = ?", (garage_id.upper(),))


def bundle(claim_no: str) -> dict | None:
    """Everything the calculator and the answer need for one claim. Call access() first."""
    c = one("SELECT * FROM claims WHERE claim_no = ?", (claim_no.upper(),))
    if not c:
        return None
    p = policy(c["policy_no"])
    siblings = rows("SELECT claim_no, intimation_date, status FROM claims WHERE policy_no = ? "
                    "ORDER BY intimation_date, claim_no", (c["policy_no"],))
    return {
        "claim": c, "policy": p,
        "items": rows("SELECT part_name, material, category, action, part_cost, labour_cost FROM claim_items "
                      "WHERE claim_no = ? ORDER BY item_id", (c["claim_no"],)),
        "surveys": rows("SELECT survey_id, surveyor_id, survey_type, survey_date, remarks FROM surveys "
                        "WHERE claim_no = ? ORDER BY survey_date", (c["claim_no"],)),
        "payments": rows("SELECT paid_on, amount, paid_to, reference FROM payments WHERE claim_no = ? ORDER BY paid_on",
                         (c["claim_no"],)),
        "garage": garage(c["garage_id"]) if c.get("garage_id") else None,
        "customer": one("SELECT * FROM customers WHERE customer_id = ?", (p["customer_id"],)) if p else None,
        "policy_claims": siblings,
    }


@lru_cache(maxsize=1)
def vocabulary() -> dict:
    """The values the records actually use, so a count question is matched against data and not a typed list."""
    def col(sql):
        return sorted({r["v"] for r in rows(sql) if r["v"]})
    return {"status": col("SELECT DISTINCT status v FROM claims"), "cause": col("SELECT DISTINCT cause v FROM claims"),
            "loss_city": col("SELECT DISTINCT loss_city v FROM claims"), "mode": col("SELECT DISTINCT mode v FROM claims")}


def count_claims(filters: dict, customer_id: str | None = None) -> int:
    allowed = {"status", "cause", "loss_city", "mode", "garage_id"}
    where, args = [], []
    for k, v in filters.items():
        if k in allowed and v:
            vals = v if isinstance(v, list) else [v]
            where.append(f"c.{k} IN ({','.join('?' * len(vals))})")
            args += vals
    if customer_id:
        where.append("p.customer_id = ?")
        args.append(customer_id)
    sql = "SELECT COUNT(*) n FROM claims c JOIN policies p USING(policy_no)" + (" WHERE " + " AND ".join(where) if where else "")
    return one(sql, tuple(args))["n"]
