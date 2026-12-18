"""Turns the parsed files into small, exact JSON tables that code (not the LLM) can query."""
import datetime as dt, json, re
from . import config as C
from .garages import extract_events, pdate, DATE, status_on
from .sanitize import mask_pii


def W(name, obj):
    (C.STRUCT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def build(results):
    """results: {rel_path: dict(meta, chunks, info)}"""
    log = []
    # ---- garages
    bulletins = [(Path_name(r), "\n".join(c["text"] for c in v["chunks"])) for r, v in results.items() if v["meta"]["doc_type"] == "bulletin"]
    events, corr = extract_events(sorted(bulletins))
    reg = next((v for r, v in results.items() if v["meta"]["doc_type"] == "garage_register"), None)
    baseline = {}
    if reg:
        for c in reg["chunks"]:
            m = re.match(r"Garage (G-\d+) .*cashless=(Yes|No)", c["text"])
            if m:
                baseline[m.group(1)] = m.group(2) == "Yes"
    g = dict(baseline_as_of="2026-11-01", baseline=baseline, events=events, corrections=corr)
    W("garage_events.json", g)
    # consistency check: replay up to 1 Nov must agree with the register
    for gid in {e["garage_id"] for e in events}:
        before = [e for e in events if e["garage_id"] == gid and e["date"] <= "2026-11-01"]
        if before and (before[-1]["status"] == "cashless") != baseline.get(gid):
            log.append(f"garage {gid}: events up to 1 Nov say {before[-1]['status']}, register says {baseline.get(gid)}")
    # ---- circulars
    circs = []
    for rel, v in results.items():
        if v["meta"]["doc_type"] != "circular" or not v["chunks"]:
            continue
        text = "\n".join(c["text"] for c in v["chunks"])
        text_norm = re.sub(r"\s+", " ", text)
        cid = re.search(r"Circular\s+LS/CL/(\d{4})/(\d+)", text_norm)
        if not cid:
            cid = re.search(r"LS-CL-(\d{4})-(\d+)", rel)
        cid = f"LS/CL/{cid.group(1)}/{cid.group(2)}" if cid else rel
        d = re.search(r"Date:\s*" + DATE, text_norm, re.I)
        subj = re.search(r"Subject:\s*(.+?)(?:\s+1\.|\s+To:|$)", text_norm)
        lapse = re.search(r"lapses on " + DATE, text_norm, re.I)
        eff = re.search(r"(?:with effect from|From) " + DATE, text_norm, re.I)
        amounts = [a.replace(",", "") for a in re.findall(r"(?:₹|Rs\.?)\s?([\d,]{4,})", text_norm)]
        circs.append(dict(id=cid, file=rel, date=pdate(d.group(0)).isoformat() if d else None,
                          subject=subj.group(1).strip() if subj else None, region="West-3" if re.search(r"To:[^.]*West-3", text_norm) else None,
                          effective_from=pdate(eff.group(0)).isoformat() if eff else None,
                          lapses_on=pdate(lapse.group(0)).isoformat() if lapse else None,
                          source="vision" if any(c.get("source") == "vision" for c in v["chunks"]) else "text",
                          amounts_inr=amounts, text=text))
    for c in circs:  # withdrawals
        m = re.search(r"Circular (LS/CL/\d{4}/\d+).{0,80}withdrawn with effect from " + DATE, re.sub(r"\s+", " ", c["text"]))
        if m:
            for o in circs:
                if o["id"] == m.group(1):
                    o["withdrawn_on"], o["withdrawn_by"] = pdate(m.group(0)).isoformat(), c["id"]
    for c in circs:
        if c.get("withdrawn_on") and c["withdrawn_on"] <= C.TODAY:
            c["status"] = "withdrawn"
        elif c["lapses_on"] and c["lapses_on"] < C.TODAY:
            c["status"] = "lapsed"
        else:
            c["status"] = "in_force"
    W("circulars.json", sorted(circs, key=lambda c: c["id"]))
    # ---- endorsements, from the manual's Annexure C table
    man = next((r for r, v in results.items() if v["meta"]["doc_type"] == "manual"), None)
    if man:
        try:
            import pdfplumber
            ends = []
            with pdfplumber.open(C.DOCS / man) as pdf:
                for p in pdf.pages:
                    for t in p.extract_tables():
                        for row in t:
                            row = [re.sub(r"\s+", " ", (x or "")).strip() for x in row]
                            if row and re.match(r"^E-?\s?\d+", row[0]) and len(row) >= 5:
                                no = re.sub(r"[\s-]+", "-", row[0]).replace("E-", "E-")
                                ends.append(dict(no=no, amends=row[1], change=row[2], effective=row[3], status=row[4],
                                                 in_force=row[4].lower().startswith("approved")))
            W("endorsements.json", ends)
            if not ends:
                log.append("no endorsements parsed from Annexure C")
        except Exception as e:
            log.append(f"endorsement table failed: {e}")
    # ---- tracked changes
    for rel, v in results.items():
        if v["info"].get("proposals"):
            W("tracked_changes.json", dict(file=rel, status="proposed", changes=v["info"]["proposals"]))
    # ---- spreadsheets
    for rel, v in results.items():
        if v["meta"]["doc_type"] == "labour_rates":
            sh = v["info"]["sheets"]
            mult = {r[0]: float(r[1]) for r in sh.get("Multipliers", {}).get("rows", [])[1:]}
            rates = [dict(operation=r[0], unit=r[1], base=float(r[2]), tier1=float(r[3]), tier2=float(r[4]), tier3=float(r[5]))
                     for r in sh["Rates_2026"]["rows"][1:] if len(r) >= 6 and re.match(r"^[\d.]+$", r[2])]
            W("labour_rates.json", dict(year=2026, multipliers=mult, rates=rates, ignored_sheets=[k for k, s in sh.items() if s["status"] == "superseded"]))
        if v["meta"]["doc_type"] == "rate_tables":
            W("rate_tables.json", {k: s["rows"] for k, s in v["info"]["sheets"].items()})
    # ---- calls
    calls = []
    for rel, v in results.items():
        if v["meta"]["doc_type"] == "call_recording" and v["chunks"]:
            t = v["chunks"][0]["text"]
            m = re.search(r"CL[\s-]*((?:\d[\s-]*){9,11})", t)
            claim = None
            if m:
                d = re.sub(r"\D", "", m.group(1))
                claim = f"CL-{d[:2]}-{d[-7:]}"  # spoken ids drift in length: keep the year and the last 7 digits
            cd = re.search(r"(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(January|February|March|April|May|June|July|August|September|October|November|December)", t, re.I)
            date = None
            if cd:
                wd = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"].index(cd.group(1).lower())
                from .garages import MONTHS
                for y in (2026, 2025, 2027):  # the audio gives no year: take the one whose weekday matches
                    try:
                        c = dt.date(y, MONTHS[cd.group(3).lower()], int(cd.group(2)))
                    except ValueError:
                        continue
                    if c.weekday() == wd:
                        date = c; break
            calls.append(dict(file=rel, claim_no=claim, call_date=date.isoformat() if date else None, complaint_registered="complaint" in t.lower(), transcript=t))
    W("calls.json", calls)
    # ---- written authorisations
    auths = []
    for rel, v in results.items():
        if v["meta"]["doc_type"] == "customer_letter" and v["chunks"]:
            t = v["chunks"][0]["text"]
            claim = re.search(r"CL-\d{2}-\d{7}", t)
            who = re.search(r"authorise (?:my \w+,? )?((?:Mr|Ms|Mrs|Dr)\.? [A-Z][\w ]+?)\s*\(mobile ([\d ]+)\)", t)
            holder = re.search(r"^\s*([A-Z][a-z]+ [A-Z][a-z]+)\s*$", t, re.M)
            pol = re.search(r"LS-PC-\d{2}-\d{6}", t)
            sig = bool(re.search(r"SIGNATURE|signed", t, re.I))
            auths.append(dict(file=rel, claim_no=claim.group(0) if claim else None, policy_no=pol.group(0) if pol else None,
                              policyholder_name=holder.group(1) if holder else None,
                              authorised_name=who.group(1).replace("Mr ", "").replace("Ms ", "") if who else None,
                              authorised_mobile_last4=re.sub(r"\D", "", who.group(2))[-4:] if who else None,
                              scope="status and amount payable of this claim only", signed=sig,
                              aadhaar_last4=(re.search(r"Aadhaar[^\d]*([\d ]{12,14})", t) and re.sub(r"\D", "", re.search(r"Aadhaar[^\d]*([\d ]{12,14})", t).group(1))[-4:]),
                              mobile_on_letter_last4=(re.search(r"Mobile:\s*([\d ]+)", t) and re.sub(r"\D", "", re.search(r"Mobile:\s*([\d ]+)", t).group(1))[-4:])))
    W("authorisations.json", auths)
    return log


def Path_name(rel):
    return rel.replace("\\", "/").split("/")[-1]
