"""Final consistency audit of Research_Paper_FINAL.docx and its exported PDF (Task 10 + PDF/DOCX agreement).

    python audit_final.py        # exit code 1 if a hard check fails; prints every contextual hit for human review
"""
from __future__ import annotations

import pathlib
import re
import sys
import zipfile

import fitz
from lxml import etree

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
DOCX, PDF = ROOT / "Research_Paper_FINAL.docx", ROOT / "Research_Paper_FINAL.pdf"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
root = etree.fromstring(zipfile.ZipFile(DOCX).read("word/document.xml"))
text = "\n".join("".join(t.text or "" for t in p.iter("{%s}t" % W, "{%s}t" % M)) for p in root.iter("{%s}p" % W))
hard_fail: list[str] = []


def ctx(pat, flags=0, width=70):
    return [text[max(0, m.start() - width):m.end() + width].replace("\n", " | ") for m in re.finditer(pat, text, flags)]


print("== 1. Equations ==")
maths = list(root.iter("{%s}oMathPara" % M))
print("display equations:", len(maths))
for i, mp in enumerate(maths, 1):
    s = "".join(t.text or "" for t in mp.iter("{%s}t" % M))
    print(f"  eq {i}: {s}")
    if len(s) < 8 or s.strip() == "":
        hard_fail.append(f"equation {i} looks empty")
if len(maths) != 5:
    hard_fail.append(f"expected 5 display equations, found {len(maths)}")

print("\n== 2. Cross-references (tables, figures, sections) ==")
cap_tables = len(re.findall(r"<w:pStyle w:val=\"tablehead\"/>", zipfile.ZipFile(DOCX).read("word/document.xml").decode("utf-8")))
cap_figs = sorted(set(int(n) for n in re.findall(r"Fig (\d)\.", text)))
print("table captions:", cap_tables, "| figure captions:", cap_figs)
for ref in sorted(set(re.findall(r"Table ([IVX]+)", text))):
    n = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}[ref]
    if n > cap_tables:
        hard_fail.append(f"Table {ref} referenced but not present")
for ref in sorted(set(int(n) for n in re.findall(r"Figure (\d)", text))):
    if ref not in cap_figs and ref != 1 and ref != 2:
        hard_fail.append(f"Figure {ref} referenced but not present")
print("section references:", sorted(set(re.findall(r"Section ([0-9.]+|[IVX]+)", text))))

print("\n== 3. Claims that must NOT be made (hits need to be limitations / future work / negations) ==")
for label, pat in (("AI", r"\bAI\b(?!\s*\()"), ("recommend", r"recommend"), ("RAG / retrieval-augmented", r"RAG|[Rr]etrieval-augmented"), ("milestone", r"[Mm]ilestone"),
                   ("notification", r"[Nn]otification"), ("multilingual / non-English", r"[Mm]ultilingual|non-English"), ("Redis", r"Redis"),
                   ("user validation / satisfaction", r"satisf|user study|real user|real-world")):
    hits = ctx(pat)
    print(f"-- {label}: {len(hits)}")
    for h in hits:
        print("     ...", h)

print("\n== 4. Process / meta language that must not appear in the paper ==")
for pat in (r"not implemented", r"AI[- ]generated", r"earlier version", r"withdrawn", r"previous version", r"the reviewers?", r"revision", r"as requested", r"public code", r"project repository"):
    hits = ctx(pat, re.I)
    print(f"-- {pat!r}: {len(hits)}", hits[:3])
    if hits and pat in (r"not implemented", r"AI[- ]generated", r"earlier version", r"withdrawn", r"public code", r"project repository", r"the reviewers?"):
        hard_fail.append(f"unwanted phrase present: {pat}")

print("\n== 5. PDF vs DOCX ==")
pdf = fitz.open(PDF)
ptext = "\n".join(p.get_text() for p in pdf)
norm = lambda s: re.sub(r"[^a-z0-9]+", " ", s.lower())
dw = norm(text).split(); pw = norm(ptext).split()
dset, pset = set(dw), set(pw)
missing = sorted(w for w in dset if w not in pset and len(w) > 3)
print(f"PDF pages: {len(pdf)} | DOCX words (alnum tokens): {len(dw)} | PDF: {len(pw)} | DOCX tokens absent from PDF: {len(missing)}", missing[:15])
for key in ("ts_rank_cd", "risk", "Approve", "Request changes", "approved", "Table V", "Fig 5"):
    present = key.lower().replace("_", "") in ptext.lower().replace("_", "")
    print(f"  PDF contains {key!r}: {present}")
    if not present:
        hard_fail.append(f"{key!r} missing from PDF")
for n, p in enumerate(pdf, 1):
    imgs = len(p.get_images())
    print(f"  page {n}: {len(p.get_text().split())} words, {imgs} image(s)")

print("\nHARD FAILURES:", hard_fail or "none")
sys.exit(1 if hard_fail else 0)
