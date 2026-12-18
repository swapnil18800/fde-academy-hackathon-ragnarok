"""The payable amount on an own-damage claim, worked out from the claim's items and the governing wording.

It never returns the stored payable_amount (AGENTS.md). It follows clause C8's order, clause C7 for a constructive
total loss, the add-on wording for Nil Depreciation and Consumables, and exception E4 with Engine Protect. Every
rate and limit comes from the RuleBook, which reads them from the wording. The result is rounded to the nearest rupee.
"""
from __future__ import annotations

import math
from datetime import date

from app.tools.rules import RuleBook


def completed_months(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + end.month - start.month - (1 if end.day < start.day else 0)


def rupees(x: float) -> int:
    return max(0, math.floor(x + 0.5))


def fmt(n) -> str:
    return f"₹{int(n):,}"


def payable(b: dict, rb: RuleBook) -> dict:
    claim, pol, items = b["claim"], b["policy"], b["items"]
    start, loss = date.fromisoformat(pol["start_date"]), date.fromisoformat(claim["loss_date"])
    reg = date.fromisoformat(pol["registration_date"])
    version = rb.version_for(start)
    w = rb.wordings.get(version or "")
    if w is None:
        return {"ok": False, "why": "no wording in the data covers this policy's start date"}
    notes, steps, used = [], [], []

    def cite(locator, book=None):
        c = (book or w.cites).get(locator)
        if c and c not in used:
            used.append(c)

    recorded = str(pol.get("wording_version") or "").lstrip("vV")
    if recorded and recorded != version:
        notes.append(f"The policy record says wording v{recorded}, but a start date of {start:%d %B %Y} falls under v{version} (clause A1). v{version} is used.")
    cite("clause A1")
    addons = {a.strip().upper() for a in (pol.get("addons") or "").split(",") if a.strip()}
    age = completed_months(reg, loss)
    estimate = sum((i["part_cost"] or 0) + (i["labour_cost"] or 0) for i in items)
    comp, vol = w.compulsory(pol["engine_cc"] or 0), pol.get("voluntary_deductible") or 0

    if w.total_loss_share is not None and estimate > w.total_loss_share * pol["idv"]:
        amount = rupees(pol["idv"] - comp - vol)
        steps += [f"Repair estimate before depreciation {fmt(estimate)} is more than {w.total_loss_share:.0%} of the IDV {fmt(pol['idv'])}, so this is a constructive total loss",
                  f"IDV {fmt(pol['idv'])}", f"less compulsory deductible {fmt(comp)}", f"less voluntary deductible {fmt(vol)}"]
        for loc in ("clause C7", "Schedule B", "clause C6"):
            cite(loc)
        return {"ok": True, "amount": amount, "version": version, "total_loss": True, "steps": steps, "notes": notes,
                "cites": used, "estimate": estimate, "addons": sorted(addons)}

    # Nil Depreciation: the first N claims of the policy year, in order of intimation, rejected claims not counted
    nil_dep = False
    if "ZD" in addons:
        counted = [c["claim_no"] for c in b["policy_claims"] if c["status"] != "rejected" or c["claim_no"] == claim["claim_no"]]
        position = counted.index(claim["claim_no"]) + 1 if claim["claim_no"] in counted else 1
        limit = rb.addons.nil_dep_claims
        nil_dep = limit is None or position <= limit
        cite("clause N3", rb.addons.cites)
        if nil_dep:
            cite("clause N1", rb.addons.cites)
            steps.append(f"Nil Depreciation applies: this is claim {position} of the policy year" + (f" (limit {limit})" if limit else ""))
        else:
            steps.append(f"Nil Depreciation does not apply: this is claim {position} of the policy year and the add-on covers the first {limit}, so Schedule A applies in full")
        max_age = rb.addons.nil_dep_max_age_years
        if max_age is not None and completed_months(reg, start) > max_age * 12:
            notes.append(f"The car was more than {max_age} years old on the policy start date, which clause N4 of the add-on wording does not allow for Nil Depreciation. The record still shows the add-on; a Claims Manager should check it.")
            cite("clause N4", rb.addons.cites)

    engine_excluded = claim.get("cause") == "flood_engine" and "EP" not in addons
    parts = labour = consumables = 0.0
    for i in items:
        cost, lab = i["part_cost"] or 0, i["labour_cost"] or 0
        if (i.get("category") or "").lower() == "consumable" or (i.get("material") or "").lower() == "consumable":
            consumables += cost + lab
            continue
        if engine_excluded and (i.get("category") or "").lower() == "engine":
            steps.append(f"{i['part_name']}: not payable, water damage to the engine without Engine Protect (exception E4)")
            cite("clause E4")
            continue
        rate, group = w.part_rate(i.get("material"), age)
        if nil_dep and rate and not (rb.addons.nil_dep_excluded and group == rb.addons.nil_dep_excluded):
            rate, group = 0.0, group + ", Nil Depreciation"
        elif nil_dep and rate:
            cite("clause N2", rb.addons.cites)
        parts += cost * (1 - rate)
        labour += lab
        steps.append(f"{i['part_name']} ({group}): {fmt(cost)} less {rate:.0%} = {fmt(cost * (1 - rate))}; labour {fmt(lab)}")
    cite("clause C3")
    cite("Schedule A")
    if "EP" in addons and claim.get("cause") == "flood_engine":
        cite("clause P1", rb.addons.cites)
    pay_cons = 0.0
    if consumables:
        if "CON" in addons:
            cap = w.consumables_cap
            pay_cons = consumables if cap is None else min(consumables, cap)
            steps.append(f"Consumables {fmt(consumables)}: payable {fmt(pay_cons)} under the Consumables add-on" + (f" (limit {fmt(cap)} a claim)" if cap is not None else " (in full)"))
            cite("clause C4A")
            cite("clause K1", rb.addons.cites)
        else:
            steps.append(f"Consumables {fmt(consumables)}: not payable, no Consumables add-on")
            cite("clause C4")
    subtotal = parts + labour + pay_cons
    amount = rupees(subtotal - comp - vol)
    steps += [f"Parts after depreciation {fmt(parts)} plus labour {fmt(labour)} plus consumables {fmt(pay_cons)} = {fmt(subtotal)}",
              f"less compulsory deductible {fmt(comp)}", f"less voluntary deductible {fmt(vol)}"]
    for loc in ("clause C8", "Schedule B", "clause C5"):
        cite(loc)
    return {"ok": True, "amount": amount, "version": version, "total_loss": False, "steps": steps, "notes": notes,
            "cites": used, "estimate": estimate, "addons": sorted(addons), "vehicle_age_months": age}
