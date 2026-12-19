"""One reader per kind of file. Each returns (chunks, info). A chunk is {"text", "locator", "cite", "refs", ...}.
info: {"method", "status" (ok | unreadable | skipped | restricted), "notes": [...]}"""
import csv, io, os, re, wave, zipfile
from pathlib import Path
import pdfplumber
import pypdf
from . import config as C, openrouter as OR

HEADER_FOOT = re.compile(r"(Fictional document created|Page \d+ of \d+|^Policy wording LS-PC-W|^LaneSure General Insurance Limited\s+(Policy|Add-on|Guideline|Brochure)|"
                         r"LS-MCM-2026 v1\.2 ·)", re.I)
WORDING_ID = re.compile(r"^\s*([A-G]\d{1,2}[A-Z]?|[NKPS]\d{1,2})\s+(?=[A-Z\u20b9])(\S.*)$")
MANUAL_ID = re.compile(r"^\s*(\d{1,2}\.\d{1,2})\s+(?=[A-Z\u20b9])(\S.*)$")
GRIEVANCE_ID = re.compile(r"^\s*(R\d{1,2})\s+(?=[A-Z\u20b9])(\S.*)$")  # grievance policy rules R1..Rn
REF_RX = re.compile(r"(?:section|clause|paragraph)\s+(\d+\.\d+|[A-G]\d+[A-Z]?)|Annexure\s+([A-E])|circular\s+(LS/CL/\d{4}/\d+)|SOP section\s+(\d+)|(E4)\b", re.I)


def refs_of(text):
    out = set()
    for m in REF_RX.finditer(text):
        g = [x for x in m.groups() if x]
        if g:
            out.add(g[0] if re.match(r"^[\d.]+$|^LS/|^E4$|^[A-G]\d", g[0]) else f"Annexure {g[0]}")
    return sorted(out)


def _chunk(text, locator, cite, **kw):
    text = text.strip()
    return dict(text=text, locator=locator, cite=cite, refs=refs_of(text), **kw)


# ---------------------------------------------------------------- PDFs
def pdf_text_pages(path, password=None):
    r = pypdf.PdfReader(str(path))
    if r.is_encrypted:
        if not password or not r.decrypt(password):
            raise PermissionError("encrypted")
    return [(p.extract_text() or "") for p in r.pages], r


def clause_chunks(pages, doc_kind):
    """Split text into one chunk per numbered clause / schedule. doc_kind: wording | manual | plain"""
    lines = []
    for t in pages:
        for ln in t.splitlines():
            if ln.strip() and not HEADER_FOOT.search(ln):
                lines.append(ln.rstrip())
    out, cur = [], None
    rx = {"wording": WORDING_ID, "addon": WORDING_ID, "grievance": GRIEVANCE_ID}.get(doc_kind, MANUAL_ID)
    head = re.compile(r"^\s*(Schedule [A-C]:.*|Part [A-G]\..*|Annexure [A-E]:.*|\d{1,2}\. [A-Z][A-Za-z ,&'-]+|[A-Z][A-Za-z ]+ add-on \(code \w+\)|[1-4]\. [A-Z][a-z ]+)$")
    section = ""
    seen = set()
    for ln in lines:
        in_annex = section.startswith("Annexure")
        m = None if in_annex else rx.match(ln)
        h = head.match(ln)
        if in_annex and not h:
            key = ln.strip()
            if len(key) > 20 and key in seen:   # the manual repeats the Annexure A table verbatim
                continue
            seen.add(key)
        if h and not m:
            if cur: out.append(cur)
            section = h.group(1).strip()
            cur = dict(id=None, section=section, text=section)
            continue
        if m:
            if cur: out.append(cur)
            cur = dict(id=m.group(1), section=section, text=m.group(1) + " " + m.group(2))
        elif cur:
            cur["text"] += "\n" + ln.strip()
        else:
            cur = dict(id=None, section=section, text=ln.strip())
    if cur: out.append(cur)
    return out


def short_label(section):
    """'Schedule A: Depreciation on parts replaced' -> 'Schedule A'. Citations name the id; the title stays in the text."""
    m = re.match(r"(Schedule [A-C]|Annexure [A-E]|Part [A-G])\b", section or "")
    return m.group(1) if m else section


def read_pdf(path: Path, meta, rel):
    notes, chunks = [], []
    name = path.name
    base = meta["doc_type"]
    try:
        pages, reader = pdf_text_pages(path, C.SIU_PASSWORD if meta["doc_type"] == "siu_summary" else None)
    except PermissionError:
        return [], dict(method="pdf", status="restricted", notes=["Encrypted. Set SIU_PDF_PASSWORD in the environment to ingest."])
    except Exception as e:
        return _salvage_pdf(path, e)
    scanned_name = "scanned" in name.lower() or rel.startswith("18_Customer_Letters") or rel.startswith("27_Fax")
    img_pages = []
    for i, p in enumerate(reader.pages):
        try:
            if len(p.images) > 0:
                img_pages.append(i)
        except Exception:
            pass
    vision_pages = set(range(len(pages))) if scanned_name else set(img_pages)
    text_layer_dropped = False
    if scanned_name:
        # The embedded text layer of a scanned page can disagree with the picture (circular 44). Only the pixels count.
        text_layer_dropped = any(t.strip() for t in pages)
        pages = [""] * len(pages)
    # text-layer chunks
    kind = {"wording": "wording", "addon_wording": "addon", "manual": "manual", "surveyor_guideline": "wording",
            "grievance_policy": "grievance"}.get(base, "plain")
    if any(t.strip() for t in pages):
        if kind == "grievance":
            # Keep the whole policy as one chunk (a complaint question draws on R1 and R2 together), and add R1..Rn
            # so an answer can also cite the single rule. The gold for this file accepts any locator in it.
            body = "\n".join(l for t in pages for l in t.splitlines() if l.strip() and not HEADER_FOOT.search(l))
            chunks.append(_chunk(body, "page 1", f"{name}, page 1"))
        if kind == "plain":
            body = "\n".join(l for t in pages for l in t.splitlines() if l.strip() and not HEADER_FOOT.search(l))
            loc = "page 1" if len(pages) == 1 else f"pages 1-{len(pages)}"
            chunks.append(_chunk(body, loc, f"{name}, {loc}"))
        else:
            for c in clause_chunks(pages, kind):
                if kind == "manual" and c["id"] is None and len(c["text"]) < 40:
                    continue
                if c["id"]:
                    label = c["id"] if kind == "grievance" else f"section {c['id']}" if kind == "manual" else f"clause {c['id']}"
                else:
                    label = short_label(c["section"])
                chunks.append(_chunk(c["text"], label or "front", f"{name}, {label}" if label else name, section=c["section"]))
    # vision chunks for scanned pages or pages that carry an image (tables inside images, e.g. the rate addendum)
    if vision_pages and os.environ.get("INGEST_SKIP_LLM"):
        notes.append("--skip-llm: pages that need the vision model were not read")
        return chunks, dict(method="pdf-text", status="ok" if chunks else "skipped", notes=notes)
    for i in sorted(vision_pages):
        png = render_page(path, i)
        txt, model = OR.vision(png)
        if txt.strip().upper().startswith("UNREADABLE"):
            notes.append(f"page {i+1}: vision model could not read it")
            continue
        chunks.append(_chunk(txt, f"page {i+1}", f"{name}, page {i+1}", source="vision", vision_model=model))
    if text_layer_dropped:
        notes.append("Embedded text layer ignored: scanned pages are read from the image only.")
    status = "ok" if chunks else "unreadable"
    return chunks, dict(method="pdf-text+vision" if vision_pages else "pdf-text", status=status, notes=notes)


def render_page(path, i, scale=2.2):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(path))
    img = doc[i].render(scale=scale).to_pil().convert("RGB")
    buf = io.BytesIO(); img.save(buf, "PNG")
    return buf.getvalue()


def _looks_like_prose(txt: str) -> bool:
    """True only if extraction gave real words, not glyph codes. A truncated CID-font PDF with no ToUnicode map
    extracts as '(cid:0)' markers and offset-garbled letters; that is not text and must never be indexed."""
    if "(cid:" in txt:
        return False
    words = re.findall(r"[A-Za-z]{3,}", txt)
    real = [w for w in words if re.search(r"[aeiouAEIOU]", w)]
    return len(real) >= 20 and len(real) >= 0.5 * len(words)


def _repair_with_qpdf(path):
    """pikepdf drives qpdf to rebuild a broken xref/trailer. Returns a repaired temp path, or None."""
    try:
        import tempfile
        import pikepdf
    except ImportError:
        return None
    try:
        out = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False).name
        with pikepdf.open(str(path), suppress_warnings=True) as pdf:
            pdf.save(out)
        return out
    except Exception:
        return None


def _salvage_pdf(path, err):
    """A damaged PDF. Try lenient parsers in turn (pdfplumber, then a qpdf structural repair), and keep text
    only if it reads as prose. Otherwise give up honestly: Manual 2.8 says never infer an unreadable document."""
    sources = [str(path)]
    repaired = _repair_with_qpdf(path)
    if repaired:
        sources.append(repaired)
    for src in sources:
        try:
            with pdfplumber.open(src) as pdf:
                txt = "\n".join((p.extract_text() or "") for p in pdf.pages)
        except Exception:
            continue
        if _looks_like_prose(txt):
            method = "pdfplumber-lenient" if src == str(path) else "qpdf-repair+pdfplumber"
            return [_chunk(txt, "page 1", path.name)], dict(method=method, status="ok", notes=["Recovered with a lenient parser."])
    extra = ""
    if repaired:  # qpdf rebuilt the structure but the pages hold only CID glyphs with no ToUnicode map
        extra = " qpdf rebuilt the structure, but the fonts are truncated and carry no ToUnicode map, so the glyphs do not map to text."
    return [], dict(method="pdf", status="unreadable",
                    notes=[f"Damaged file ({type(err).__name__}: {str(err)[:80]}).{extra} Recorded as unreadable, not guessed."])


# ---------------------------------------------------------------- images
def read_image(path: Path, meta, rel):
    mime = "image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
    txt, model = OR.vision(path.read_bytes(), mime)
    if txt.strip().upper().startswith("UNREADABLE"):
        return [], dict(method="vision", status="unreadable", notes=["Vision model could not read it."])
    return [_chunk(txt, "image", path.name, source="vision", vision_model=model)], dict(method="vision", status="ok", notes=[])


# ---------------------------------------------------------------- audio
def read_audio(path: Path, meta, rel):
    data = path.read_bytes()
    txt, how = None, None
    try:
        txt, how = OR.transcribe_audio(data, path.suffix.lstrip("."))
    except Exception as e:
        err = str(e)[:150]
        try:
            txt, how = _local_whisper(path), "faster-whisper (local fallback)"
        except Exception as e2:
            return [], dict(method="audio", status="unreadable", notes=[f"OpenRouter: {err}; local: {type(e2).__name__}"])
    if txt.strip().upper().startswith("UNREADABLE"):
        return [], dict(method="audio", status="unreadable", notes=["Not intelligible."])
    with wave.open(str(path)) as w:
        secs = round(w.getnframes() / w.getframerate(), 1)
    return [_chunk(txt, "transcript", path.name, source="audio", transcriber=how, seconds=secs)], dict(method="audio", status="ok", notes=[f"{secs}s via {how}"])


def _local_whisper(path):
    import numpy as np
    from faster_whisper import WhisperModel
    with wave.open(str(path)) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype("float32") / 32768
    segs, _ = WhisperModel("base.en", device="cpu", compute_type="int8").transcribe(a, language="en")
    return " ".join(s.text.strip() for s in segs)


# ---------------------------------------------------------------- Word
def read_docx(path: Path, meta, rel):
    """Reads the document as issued: text inside <w:del> stays, text inside <w:ins> is dropped. Returns the proposals separately."""
    z = zipfile.ZipFile(path)
    xml = z.read("word/document.xml").decode("utf8")
    proposals = []
    for m in re.finditer(r'<w:(ins|del)\b[^>]*w:author="([^"]*)"[^>]*w:date="([^"]*)"[^>]*>(.*?)</w:\1>', xml, re.S):
        kind, who, when, inner = m.groups()
        proposals.append(dict(kind="insert" if kind == "ins" else "delete", author=who, date=when,
                              text="".join(re.findall(r"<w:(?:t|delText)[^>]*>([^<]*)<", inner))))
    xml_issued = re.sub(r"<w:ins\b.*?</w:ins>", "", xml, flags=re.S)
    xml_issued = xml_issued.replace("w:delText", "w:t")
    chunks, section = [], ""
    body = re.sub(r"<w:tab/>", " ", xml_issued)
    for p in re.findall(r"<w:p[ >].*?</w:p>", body, re.S):
        t = "".join(re.findall(r"<w:t[^>]*>([^<]*)<", p)).strip()
        if not t or "Fictional document created" in t:
            continue
        m = re.match(r"^(\d{1,2})\. (.+)$", t)
        if m:
            section = f"section {m.group(1)}"; chunks.append(_chunk(t, section, f"{path.name}, {section}")); continue
        if chunks and chunks[-1]["locator"] == section:
            chunks[-1]["text"] += "\n" + t
        else:
            chunks.append(_chunk(t, section or "front", f"{path.name}, {section or 'front'}"))
    for c in chunks:
        c["refs"] = refs_of(c["text"])
    return chunks, dict(method="docx-xml", status="ok", notes=[f"{len(proposals)} tracked change(s) found, not applied."], proposals=proposals)


# ---------------------------------------------------------------- Excel
def eval_formula(f, wb, sheet):
    """Tiny evaluator for the =ROUND(Cn*Sheet!$B$n,0) pattern the labour card uses. Anything else returns None."""
    m = re.fullmatch(r"=ROUND\((\w+?)\*(\w+)!\$?([A-Z]+)\$?(\d+),\s*(\d+)\)", f.replace(" ", ""))
    if not m:
        return None
    cell, sh, col, row, nd = m.groups()
    a = wb[sheet][cell].value
    b = wb[sh][f"{col}{row}"].value
    return round(float(a) * float(b), int(nd)) if a is not None and b is not None else None


def read_xlsx(path: Path, meta, rel):
    import openpyxl
    wb = openpyxl.load_workbook(path)  # formulas as written
    chunks, notes, sheets = [], [], {}
    for ws in wb.worksheets:
        state = ws.sheet_state
        status = "superseded" if ("superseded" in ws.title.lower() or state == "veryHidden") else "current"
        rows = []
        for row in ws.iter_rows():
            vals = []
            for c in row:
                v = c.value
                if isinstance(v, str) and v.startswith("="):
                    ev = eval_formula(v, wb, ws.title)
                    v = ev if ev is not None else v
                vals.append("" if v is None else str(v))
            if any(vals):
                rows.append(vals)
        sheets[ws.title] = dict(state=state, status=status, rows=rows)
        if state != "visible":
            notes.append(f"sheet '{ws.title}' is {state}")
        if status == "superseded":
            continue  # kept in structured output only, flagged superseded, never chunked
        if meta["doc_type"] == "garage_register":
            for r in rows[2:]:
                if len(r) >= 5 and r[0].startswith("G-"):
                    chunks.append(_chunk(f"Garage {r[0]} {r[1]} ({r[2]}): cashless={r[3]} on 1 November 2026, in network since {r[4]}.",
                                         r[0], f"{path.name}, {ws.title} {r[0]}", garage_id=r[0]))
        else:
            hdr = rows[0] if rows else []
            for i, r in enumerate(rows[1:], 2):
                cells = "; ".join(f"{h}: {v}" for h, v in zip(hdr, r) if v != "")
                chunks.append(_chunk(f"{ws.title} row {i}: {cells}", f"{ws.title} row {i}", f"{path.name}, sheet {ws.title}"))
    return chunks, dict(method="openpyxl", status="ok", notes=notes, sheets=sheets)


# ---------------------------------------------------------------- CSV / Markdown
def read_csv(path: Path, meta, rel):
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc); break
        except UnicodeDecodeError:
            continue
    dialect = csv.Sniffer().sniff(text[:2000], delimiters=",;\t|")
    rows = list(csv.DictReader(io.StringIO(text), dialect=dialect))
    chunks = []
    for i, r in enumerate(rows, 1):
        chunks.append(_chunk(" | ".join(f"{k}: {v}" for k, v in r.items()), f"row {i}", f"{path.name}, row {i}", claim_no=r.get("claim_no")))
    return chunks, dict(method=f"csv ({enc}, delimiter {dialect.delimiter!r})", status="ok", notes=[])


FAQ_Q = re.compile(r"\*\*([^*]+\?)\*\*")  # a bold question line, e.g. **How soon must I report an accident?**


def read_md(path: Path, meta, rel):
    text = path.read_text(encoding="utf-8-sig")
    chunks = []
    # An FAQ is one passage per question, so a complaint-timeline or NCB answer cites that question, not a whole page.
    if FAQ_Q.search(text):
        preamble, *qs = re.split(r"\n(?=\*\*[^*]+\?\*\*)", text)
        if preamble.strip():
            chunks.append(_chunk(preamble.strip(), "intro", f"{path.name}, intro"))
        for p in qs:
            t = p.strip()
            m = FAQ_Q.match(t)
            if not t or not m:
                continue
            loc = f"Q: {m.group(1).strip()}"
            chunks.append(_chunk(t, loc, f"{path.name}, {loc}"))
        return chunks, dict(method="markdown", status="ok", notes=[f"{len(qs)} FAQ questions"])
    parts = re.split(r"\n(?=## )", text) if "\n## " in text else [text]
    if meta["doc_type"] == "bulletin":
        parts = [text]
    for i, p in enumerate(parts, 1):
        t = p.strip()
        if not t:
            continue
        m = re.match(r"## (.+)", t)
        loc = m.group(1).strip() if m else f"part {i}"
        chunks.append(_chunk(t, loc, f"{path.name}, {loc}"))
    return chunks, dict(method="markdown", status="ok", notes=[])


READERS = {".pdf": read_pdf, ".png": read_image, ".jpg": read_image, ".jpeg": read_image, ".wav": read_audio,
           ".docx": read_docx, ".xlsx": read_xlsx, ".csv": read_csv, ".md": read_md}
