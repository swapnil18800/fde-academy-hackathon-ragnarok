"""Turns the ingest tool's internal records into the frozen chunk contract (docs/PLAN.md section 3.1).

The readers keep their own detailed doc types; this module maps them to the contract vocabulary, and keeps the
detailed one in `doc_subtype` so nothing is lost. Everything here is derived from the file, its name or its text:
no business numbers.
"""
import json
import re

DOC_TYPE = {
    "wording": "wording", "addon_wording": "addon_wording", "manual": "manual", "sop": "sop",
    "circular": "circular", "bulletin": "bulletin", "regional_memo": "memo",
    "rate_tables": "rate_table", "labour_rates": "rate_table", "rate_addendum": "rate_table",
    "faq": "faq", "brochure": "brochure", "customer_letter": "letter", "field_note": "field_note",
    "call_recording": "call", "call_transcripts": "call", "customer_chat": "chat", "fax": "fax",
    "siu_summary": "siu", "audit_report": "audit",
}
# 1 wording, 2 circular, 3 manual and SOP, 4 bulletin and memo, 5 FAQ and brochure, 9 not a rule (PLAN 3.1)
AUTHORITY = {"wording": 1, "addon_wording": 1, "circular": 2, "rate_addendum": 2, "manual": 3, "sop": 3,
             "surveyor_guideline": 3, "grievance_policy": 3, "rate_tables": 3, "labour_rates": 3,
             "bulletin": 4, "regional_memo": 4, "faq": 5, "brochure": 5}
STATUS = {"in_force": "in_force", "proposed": "proposed", "draft": "draft", "archived": "archive",
          "outdated": "in_force", "unreadable": "unreadable", "restricted": "unreadable",
          "not_lanesure": "in_force", "irrelevant": "in_force"}
MIN_ROLE = {"all": "customer", "claim_scoped": "customer", "claims_manager": "claims_manager"}
INTERNAL = {"approval_emails", "audit_report", "it_export"}  # staff records, never shown to a customer
EXT_MODALITY = {".png": "image", ".jpg": "image", ".jpeg": "image", ".wav": "audio", ".xlsx": "xlsx",
                ".docx": "docx", ".csv": "csv", ".md": "md"}


def modality(path_rel, source):
    ext = "." + path_rel.rsplit(".", 1)[-1].lower()
    if ext == ".pdf":
        return "scan" if source == "vision" else "text_pdf"
    return EXT_MODALITY.get(ext, "text_pdf")


def insurer(meta, text):
    if meta["owner"] == "lanesure":
        return "LaneSure"
    m = re.search(r"(Sahyadri [A-Z][a-z]+)", text)
    return m.group(1) if m else meta["owner"]


def doc_number(meta, path_rel, text, c):
    if c.get("endorsement"):
        return c["endorsement"]
    if meta["doc_type"] == "circular":
        m = re.search(r"LS/CL/(\d{4})/(\d+)", text) or re.search(r"LS-CL-(\d{4})-(\d+)", path_rel)
        return f"LS/CL/{m.group(1)}/{m.group(2)}" if m else None
    m = re.search(r"\b(RC-\d{4}-\d{2})\b", path_rel) or re.search(r"Memo_([A-Z]{1,3}-\d)_(\d{4})-(\d+)", path_rel)
    if m and m.re.pattern.startswith("Memo"):
        return f"{m.group(1)}/{m.group(2)}/{m.group(3)}"
    return m.group(1) if m else None


def version(meta):
    v = meta.get("doc_version")
    if meta["doc_type"] == "wording" and v:
        return v.lstrip("v")  # "v4" -> "4", "v6-draft" -> "6-draft"
    return v


class Lookup:
    """Facts that live in the structured outputs: circular dates and chains, bulletin corrections."""

    def __init__(self, struct_dir):
        def load(n):
            f = struct_dir / n
            return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
        self.circ = {c["id"]: c for c in (load("circulars.json") or [])}
        self.supersedes = {}
        for c in self.circ.values():
            if c.get("withdrawn_by"):
                self.supersedes.setdefault(c["withdrawn_by"], []).append(c["id"])
            for ref in re.findall(r"(?:replaces|withdraws|supersedes)[^.]{0,80}?(LS/CL/\d{4}/\d+)", c.get("text", ""), re.I):
                if ref != c["id"]:
                    self.supersedes.setdefault(c["id"], []).append(ref)
        g = load("garage_events.json") or {}
        self.corrects = {}
        for e in g.get("events", []):
            if e.get("corrected_by"):
                self.corrects.setdefault(e["corrected_by"], []).append(e["source"])


def to_contract(rec, meta, path_rel, file_sha, c, look):
    """rec: the internal record already built by run.py. Returns the contract record (plus a few extra fields)."""
    text = rec["text"]
    num = doc_number(meta, path_rel, text, c)
    circ = look.circ.get(num) if meta["doc_type"] == "circular" else None
    base = path_rel.split("/")[-1]
    issued = circ["date"] if circ else None
    m = re.match(r"bulletin_(\d{4}-\d{2}-\d{2})", base)
    if m:
        issued = m.group(1)
    eff_from = (circ or {}).get("effective_from") or rec.get("effective_from")
    eff_to = (circ or {}).get("lapses_on") or rec.get("effective_to")
    status = STATUS.get(rec["status"], rec["status"])
    if circ and circ.get("status") in ("lapsed", "withdrawn"):
        status = circ["status"]
    if c.get("endorsement"):
        eff_from = c.get("endorsement_effective") or eff_from
        es = (c.get("endorsement_status") or "").lower()
        status = "in_force" if c.get("endorsement_in_force") else ("withdrawn" if "withdrawn" in es else "proposed")
    sup = list(look.supersedes.get(num, [])) if num else []
    sup += look.corrects.get(base, [])
    region = meta.get("region") or (circ or {}).get("region")
    role = MIN_ROLE.get(meta["access"], meta["access"])
    if meta["doc_type"] in INTERNAL and role == "customer":
        role = "claims_executive"
    return dict(
        chunk_id=None,  # filled by the caller, which can see every locator of the file
        sha256=file_sha,
        file=base,
        path=path_rel,
        locator=rec["locator"],
        text=text,
        modality=modality(path_rel, rec.get("source")),
        doc_type=DOC_TYPE.get(meta["doc_type"], "other"),
        doc_subtype=meta["doc_type"],
        version=version(meta),
        doc_number=num,
        issued_on=issued,
        effective_from=eff_from,
        effective_to=eff_to,
        status=status,
        authority=AUTHORITY.get(meta["doc_type"], 9),
        region=[region] if region else [],
        cause=[],  # not derived yet: the composer reads the text. See INGESTION_NOTES.md
        insurer=insurer(meta, text),
        min_role=role,
        claim_no=rec.get("claim_no") or (re.search(r"CL-\d{2}-\d{7}", base).group(0) if re.search(r"CL-\d{2}-\d{7}", base) else None),
        refs=rec.get("refs", []),
        supersedes=sup,
        ocr_confidence=None,  # vision models give no confidence; null rather than an invented number
        reader=c.get("vision_model") or c.get("transcriber"),
        cite=rec["cite"],
        flags=rec.get("flags", []),
        retrievable=rec.get("retrievable", True),
    )


def stub(meta, path_rel, file_sha, reason):
    """PLAN 3.1: an unreadable file still gets one chunk that says only that it exists and cannot be read."""
    base = path_rel.split("/")[-1]
    role = MIN_ROLE.get(meta["access"], meta["access"])
    return dict(chunk_id=f"{file_sha[:12]}:file", sha256=file_sha, file=base, path=path_rel, locator="file",
                text=f"The file {base} is in the data room but cannot be read ({reason}). Its contents are unknown; nothing may be inferred from it.",
                modality=modality(path_rel, None), doc_type=DOC_TYPE.get(meta["doc_type"], "other"), doc_subtype=meta["doc_type"],
                version=None, doc_number=None, issued_on=None, effective_from=None, effective_to=None, status="unreadable",
                authority=9, region=[], cause=[], insurer="LaneSure", min_role=role,
                claim_no=(re.search(r"CL-\d{2}-\d{7}", base).group(0) if re.search(r"CL-\d{2}-\d{7}", base) else None),
                refs=[], supersedes=[], ocr_confidence=None, reader=None, cite=base, flags=[], retrievable=True)
