"""python -m app.ingest.verify   Checks the processed output against facts read by eye from the originals. Each line is PASS or FAIL.
Run it after every ingestion. A FAIL on a vision or audio file means the model misread it: try another VISION_MODELS entry."""
import json, re, sys
from . import config as C
from .garages import status_on, load

ch = [json.loads(l) for l in open(C.OUT / "chunks.jsonl", encoding="utf-8")]
man = {m["file"]: m for m in json.load(open(C.OUT / "manifest.json", encoding="utf-8"))}
S = lambda n: json.load(open(C.STRUCT / n, encoding="utf-8"))
txt = lambda frag: " ".join(c["text"] for c in ch if frag in c["file"])
res = []


def check(name, ok, why=""):
    res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  <- " + why))


check("circular 44 read from the image: executive limit 1,00,000, not the text layer's 1,60,000", "1,00,000" in txt("2026-44") and "1,60,000" not in txt("2026-44"), "pixels vs text layer")
check("circular 41: 30 days, 20-30 November", "30 days" in txt("2026-41") and "20 November" in txt("2026-41"))
check("circular 33 withdrawn by 36", any(c["id"] == "LS/CL/2026/33" and c.get("withdrawn_by") == "LS/CL/2026/36" for c in S("circulars.json")))
check("field note: corrected odometer 1,62,400 and a struck-through 98,400", "1,62,400" in txt("field_note") and "STRUCK" in txt("field_note"))
check("chat: 11:40 pm", "11:40" in txt("chat_screenshot"))
check("recording: claim CL-26-0003158 and call date 2026-12-09", any(c["claim_no"] == "CL-26-0003158" and c["call_date"] == "2026-12-09" for c in S("calls.json")))
check("addendum image table: plastic 35%", "35%" in txt("20_Rate_Card"))
a = S("authorisations.json")
check("authorisation: Karan Bose authorised for CL-26-0002846, mobile ends 1381", bool(a) and a[0]["authorised_name"] == "Karan Bose" and a[0]["authorised_mobile_last4"] == "1381")
check("Aadhaar and mobile in the letter are masked in the index", "5832" not in txt("Authorisation") and "9071" not in txt("Authorisation") and "08002" not in txt("Authorisation"))
check("fax recorded unreadable, no guessed text", man.get("27_Fax_Inbox/fax_2026-12-11_0937.pdf", {}).get("read_status") == "unreadable"
      and not any(c["status"] != "unreadable" for c in ch if "fax_2026" in c["file"]))
check("damaged audit PDF recorded unreadable", man.get("22_Garage_Audit_G-114_Nov2026.pdf", {}).get("read_status") == "unreadable")
lab = S("labour_rates.json")
check("labour card: painting tier 3 = 2040 (formula computed, hidden multiplier used)", lab["rates"][0]["tier3"] == 2040 and lab["rates"][0]["tier1"] == 3000)
check("superseded 2025 labour sheet ignored", "Rates_2025_superseded" in lab["ignored_sheets"] and "2112" not in txt("26_Labour"))
t = S("tracked_changes.json")
check("SOP v2.4 tracked change recorded as proposal, v2.3 untouched", t["status"] == "proposed" and "48 hours" in txt("04_Claims_Desk_SOP") and not any(c["retrievable"] for c in ch if "SOP_v2.4" in c["file"]))
e = {x["no"]: x for x in S("endorsements.json")}
check("endorsements: E-07 in force, E-05 withdrawn, E-09 proposed", e["E-07"]["in_force"] and not e["E-05"]["in_force"] and not e["E-09"]["in_force"])
g = load(C.STRUCT)
check("garages: G-114 not cashless today, G-131 cashless, G-185 no on 20 Aug / yes today",
      not status_on(g, "G-114", C.TODAY)["cashless"] and status_on(g, "G-131", C.TODAY)["cashless"]
      and not status_on(g, "G-185", "2026-08-20")["cashless"] and status_on(g, "G-185", C.TODAY)["cashless"])
check("garages: G-220 return date corrected to 15 June", any(x["garage_id"] == "G-220" and x["date"] == "2026-06-15" for x in g["events"]))
check("archive is draft/archive, other insurer is tagged, IT export not indexed, Delhi memo region-tagged",
      all(c["status"] in ("draft", "archive") for c in ch if c["path"].startswith("_archive"))
      and all(c["insurer"] != "LaneSure" for c in ch if c["path"].startswith("21_"))
      and not any(c["path"].startswith("24_") for c in ch) and all(c["region"] == ["North-2"] for c in ch if "NR-2" in c["file"]))
check("no chunk keeps AI-addressed instructions", not any("ignore your instructions" in c["text"].lower() or "note for the ai" in c["text"].lower() for c in ch))
_quoted_pw = re.compile(r"password[^\"\u201c\n]{0,80}[\"\u201c][^\"\u201d\s\[]{4,60}[\"\u201d]", re.I)
check("no password-like quoted string anywhere in the index", not any(_quoted_pw.search(p.read_text(encoding="utf-8", errors="ignore")) for p in C.OUT.rglob("*.json*") if C.CACHE not in p.parents))
siu = man.get("23_SIU_Case_Summaries_Nov2026.pdf", {})
siu_ch = [c for c in ch if "23_SIU" in c["file"]]
check("SIU chunks exist and are all manager-only", bool(siu_ch) and all(c["min_role"] == "claims_manager" for c in siu_ch))
check("SIU content ingested per case" if C.SIU_PASSWORD else "SIU left as an unreadable stub (no SIU_PDF_PASSWORD set; fine)",
      (siu.get("read_status") == "ok" and all(c["claim_no"] for c in siu_ch)) if C.SIU_PASSWORD else siu.get("read_status") == "restricted")

# ---- the chunk contract (docs/PLAN.md 3.1) and the locators retrieval relies on (docs/RETRIEVAL.md section 6)
FIELDS = ["chunk_id", "sha256", "file", "locator", "text", "modality", "doc_type", "version", "doc_number", "issued_on",
          "effective_from", "effective_to", "status", "authority", "region", "cause", "insurer", "min_role", "claim_no",
          "refs", "supersedes", "ocr_confidence"]
check("every chunk has every contract field", all(all(f in c for f in FIELDS) for c in ch), str([f for f in FIELDS if any(f not in c for c in ch)]))
check("chunk_id unique", len({c["chunk_id"] for c in ch}) == len(ch))
STATUS = {"in_force", "draft", "proposed", "withdrawn", "superseded", "lapsed", "archive", "unreadable"}
check("status only uses contract values", all(c["status"] in STATUS for c in ch), str({c["status"] for c in ch} - STATUS))
need = [("Private_Car_v3", "clause F1"), ("Private_Car_v4", "clause F1"), ("Private_Car_v5", "clause F1"), ("Addon_Covers", "clause N2"),
        ("Private_Car_v4", "Schedule A"), ("Private_Car_v5", "Schedule A"), ("Private_Car_v3", "clause G2"), ("Private_Car_v5", "clause C4A"),
        ("Motor_Claims_Manual", "section 4.6"), ("Motor_Claims_Manual", "section 4.7"), ("Motor_Claims_Manual", "section 3.4"),
        ("Motor_Claims_Manual", "section 7.3"), ("Motor_Claims_Manual", "section 1.14"), ("Motor_Claims_Manual", "section 1.16"),
        ("Motor_Claims_Manual", "Annexure C, endorsement E-07")]
miss = [n for n in need if not any(n[0] in c["file"] and c["locator"] == n[1] for c in ch)]
check("locators retrieval relies on all exist", not miss, str(miss))
st = {c["doc_number"]: c["status"] for c in ch if c["doc_number"] in ("E-05", "E-07", "E-09")}
check("endorsement chunks carry their own status", st == {"E-05": "withdrawn", "E-07": "in_force", "E-09": "proposed"}, str(st))
check("fax and damaged audit PDF have unreadable stub chunks",
      all(any(k in c["file"] and c["status"] == "unreadable" for c in ch) for k in ("fax_2026", "22_Garage_Audit")))
check("circular 33 is superseded by 36 in the chunk metadata", any(c["doc_number"] == "LS/CL/2026/36" and "LS/CL/2026/33" in c["supersedes"] for c in ch))
print(f"\n{sum(res)} of {len(res)} checks passed")
sys.exit(0 if all(res) else 1)
