"""Integrity check for the revised DOCX: every number in its text must appear in REVISED_MANUSCRIPT.md (which is generated from
experiments/results) or in a result file. Prints the numbers it cannot trace so a human can review them (section numbers, DOIs, years...).

    python check_docx_numbers.py
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import sys
import zipfile

from lxml import etree

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
RES = HERE.parent / "results"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def docx_text(path: pathlib.Path) -> str:
    root = etree.fromstring(zipfile.ZipFile(path).read("word/document.xml"))
    paras = []
    for p in root.iter("{%s}p" % W):
        paras.append("".join(t.text or "" for t in p.iter("{%s}t" % W, "{%s}t" % M)))
    return "\n".join(paras)


def norm(s: str) -> str:
    s = re.sub(r"(?<=\d) (?=\d{3}\b)", "", s)          # "5 000" -> "5000"
    s = re.sub(r"\s*%", "%", s)
    return s


def main() -> int:
    new = norm(docx_text(ROOT / "Research_Paper_FINAL.docx"))
    ref_text = norm((ROOT / "REVISED_MANUSCRIPT.md").read_text(encoding="utf-8"))
    # raw result files as a second source (tables are formatted differently from the prose)
    extra = []
    for f in (RES / "tables").glob("*.csv"):
        for row in csv.reader(open(f, encoding="utf-8")):
            for c in row:
                try:
                    v = float(c)
                    extra += ["%.1f" % v, "%.3f" % v, "%.2f" % v, "%d" % round(v)]
                except ValueError:
                    pass
    j = json.load(open(RES / "abuse" / "test_results.json", encoding="utf-8"))
    for k, v in j["metrics"].items():
        if isinstance(v, (int, float)):
            extra += ["%.3f" % v, "%.1f%%" % (100 * v), "%d" % v]
    extra_text = " ".join(extra)
    tokens = sorted(set(re.findall(r"\d+(?:\.\d+)?%?", new)), key=lambda t: (len(t), t))
    missing = [t for t in tokens if t not in ref_text and t not in extra_text]
    print(f"{len(tokens)} distinct numeric tokens in the DOCX; {len(missing)} not found in REVISED_MANUSCRIPT.md / result files:")
    print(", ".join(missing) or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
