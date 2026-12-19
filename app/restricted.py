"""Protected files: opened in memory at start-up, never written to disk or to the index (docs/PLAN.md, SIU decision).

A password-protected PDF arrives as an "unreadable" stub. The data room's own records may say where its password
was issued (an IT service desk export does). Candidate strings quoted after the word "password" in text files are
tried; the first that opens the file wins. The text becomes chunks that keep the stub's role (claims manager
only), one per claim the file discusses. The password is never logged, returned or stored.
"""
from __future__ import annotations

import re
from pathlib import Path

from pypdf import PdfReader

QUOTED = re.compile(r"password[^\"\u201c\n]{0,80}[\"\u201c]([^\"\u201d\s]{4,60})[\"\u201d]", re.I)
CLAIM = re.compile(r"\bCL-\d{2}-\d{7}\b")


def _texts(docs: Path):
    for p in docs.rglob("*"):
        if p.is_file() and p.suffix.lower() in (".csv", ".md", ".txt"):
            raw = p.read_bytes()
            for enc in ("utf-8", "cp1252", "latin-1"):
                try:
                    yield raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue


def candidates(docs: Path) -> list[str]:
    out = []
    for t in _texts(docs):
        for m in QUOTED.finditer(t):
            if m.group(1) not in out:
                out.append(m.group(1))
    return out


def open_protected(stubs: list[dict], data_dir: Path) -> list[dict]:
    """Return in-memory chunks for every protected stub that one of the candidate passwords opens."""
    docs = data_dir / "documents"
    found, pw = [], None
    for stub in stubs:
        path = docs / stub["path"]
        if not path.exists():
            continue
        try:
            reader = PdfReader(str(path))
        except Exception:  # noqa: BLE001
            continue
        if not reader.is_encrypted:
            continue
        for cand in candidates(docs):
            try:
                if reader.decrypt(cand):
                    pw = cand
                    break
            except Exception:  # noqa: BLE001
                continue
        if pw is None:
            continue
        for n, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ""
            if not text.strip():
                continue
            starts = [m for m in CLAIM.finditer(text)]
            pieces = []
            if len(starts) > 1:
                cut = [m.start() for m in starts] + [len(text)]
                head = text[:cut[0]]
                for i, m in enumerate(starts):
                    if i + 1 < len(cut) and m.group(0) not in [p[0] for p in pieces]:
                        pieces.append((m.group(0), (head if i == 0 else "") + text[cut[i]:cut[i + 1]]))
            else:
                pieces = [(starts[0].group(0) if starts else None, text)]
            for claim_no, body in pieces:
                found.append({**{k: stub.get(k) for k in ("sha256", "file", "path", "doc_type", "min_role", "insurer", "authority")},
                              "chunk_id": f"{stub['sha256'][:12]}:p{n}:{claim_no or 'all'}", "locator": f"page {n}",
                              "cite": f"{stub['file']}, page {n}", "text": body.strip(), "status": "in_force",
                              "retrievable": True, "claim_no": claim_no, "modality": "text_pdf", "refs": [],
                              "effective_from": None, "effective_to": None, "version": None, "doc_number": None})
        pw = None
    return found
