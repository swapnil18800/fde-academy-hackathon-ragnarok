"""Document-level metadata. Decided from the file name and folder (the data room's own naming), so retrieval can filter on it.
status: in_force | proposed | draft | archived | outdated | unreadable | restricted | not_lanesure | irrelevant
authority: 5 wording/add-on, 4 circular/rates, 3 manual/SOP, 2 bulletin/records, 1 FAQ/brochure, 0 not usable as a rule
"""
import re


def classify(rel: str) -> dict:
    n = rel.replace("\\", "/")
    base = n.split("/")[-1]
    m = dict(doc_type="other", doc_version=None, status="in_force", authority=2, region=None, access="all",
             owner="lanesure", effective_from=None, effective_to=None, retrievable=True, note="")
    if n.startswith("_archive/"):
        m.update(doc_type="archive", status="draft" if "DRAFT" in base else "archived", authority=0, retrievable=False,
                 note="Manual 2.5: a draft or archive document has no effect on any claim.")
        if "v6" in base:
            m["doc_type"], m["doc_version"] = "wording", "v6-draft"
    elif base.startswith("01_"):
        m.update(doc_type="wording", doc_version="v4", authority=5, effective_from="2026-10-01")
    elif base.startswith("02_"):
        m.update(doc_type="wording", doc_version="v3", authority=5, effective_from="2025-04-01", effective_to="2026-09-30")
    elif base.startswith("15_"):
        m.update(doc_type="wording", doc_version="v5", authority=5, effective_from="2026-12-15")
    elif base.startswith("03_"):
        m.update(doc_type="addon_wording", doc_version="AO2", authority=5, effective_from="2025-04-01")
    elif base.startswith("04_"):
        m.update(doc_type="sop", doc_version="2.3", authority=3, note="Issued SOP.")
    elif base.startswith("25_"):
        m.update(doc_type="sop", doc_version="2.4", status="proposed", authority=0, retrievable=False,
                 note="Tracked changes are proposals (Manual 2.4). Use SOP 2.3.")
    elif base.startswith("05_"):
        m.update(doc_type="surveyor_guideline", doc_version="5", authority=3, effective_from="2026-08-01")
    elif base.startswith("06_"):
        m.update(doc_type="rate_tables", authority=4)
    elif base.startswith("07_"):
        m.update(doc_type="garage_register", authority=2, effective_from="2026-11-01", note="Snapshot as of 1 Nov 2026. Later bulletins change it.")
    elif base.startswith("08_"):
        m.update(doc_type="faq", status="outdated", authority=1, note="Out of date. The wording prevails (Wording A3).")
    elif base.startswith("09_"):
        m.update(doc_type="brochure", authority=1, note="Marketing summary. The wording prevails.")
    elif n.startswith("10_Circulars/"):
        m.update(doc_type="circular", authority=4)
    elif n.startswith("11_Weekly_Bulletins/"):
        m.update(doc_type="bulletin", authority=2, note="Bulletins report changes but do not change the wording (Manual 1.9).")
    elif base.startswith("12_"):
        m.update(doc_type="approval_emails", authority=2)
    elif base.startswith("13_"):
        m.update(doc_type="call_transcripts", authority=2)
    elif base.startswith("14_"):
        m.update(doc_type="grievance_policy", doc_version="3", authority=4, effective_from="2026-01-01")
    elif base.startswith("16_"):
        m.update(doc_type="manual", doc_version="1.2", authority=3, effective_from="2026-04-01")
    elif n.startswith("17_"):
        m.update(doc_type="field_note", authority=2)
    elif n.startswith("18_"):
        m.update(doc_type="customer_letter", authority=2, access="claim_scoped")
    elif n.startswith("19_"):
        m.update(doc_type="call_recording", authority=2)
    elif base.startswith("20_"):
        m.update(doc_type="rate_addendum", authority=4, effective_from="2027-01-01",
                 note="Applies only to policies starting on or after 1 Jan 2027.")
    elif n.startswith("21_"):
        m.update(doc_type="other_insurer", owner="sahyadri", status="not_lanesure", authority=0, retrievable=False,
                 note="Another insurer's document. Never a source of LaneSure rules (Manual 2.7).")
    elif base.startswith("22_"):
        m.update(doc_type="audit_report")
    elif base.startswith("23_"):
        m.update(doc_type="siu_summary", access="claims_manager", status="restricted", authority=2,
                 note="Claims Managers and Head of Claims only (Manual 10.3).")
    elif base.startswith("24_"):
        m.update(doc_type="it_export", authority=0, retrievable=False, status="irrelevant", note="IT tickets. Contains an access credential: never index.")
    elif base.startswith("26_"):
        m.update(doc_type="labour_rates", authority=4, effective_from="2026-04-01")
    elif n.startswith("27_"):
        m.update(doc_type="fax")
    elif n.startswith("28_"):
        m.update(doc_type="customer_chat", authority=2)
    elif n.startswith("29_"):
        reg = "North-2" if "NR-2" in base else None
        m.update(doc_type="regional_memo", region=reg, authority=4, note="Applies only in the region that issued it (Manual 2.6).")
    elif base.startswith("30_"):
        m.update(doc_type="facilities", status="irrelevant", authority=0, retrievable=False)
    return m


def circular_id(text: str, fname: str):
    m = re.search(r"LS/CL/(\d{4})/(\d+)", text) or re.search(r"LS-CL-(\d{4})-(\d+)", fname)
    return f"LS/CL/{m.group(1)}/{m.group(2)}" if m else None
