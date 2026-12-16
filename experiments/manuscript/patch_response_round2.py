"""Align REVIEWER_RESPONSE.md / REFERENCES_VERIFICATION.md with the final DOCX (section numbers, new evidence for reference [2])."""
import pathlib
import sys

root = pathlib.Path(__file__).resolve().parent.parent.parent


def rep(path, old, new):
    f = root / path
    s = f.read_text(encoding="utf-8")
    if s.count(old) != 1:
        sys.exit(f"MISMATCH {s.count(old)}x in {path}: {old[:80]!r}")
    f.write_text(s.replace(old, new), encoding="utf-8", newline="")


R = "REVIEWER_RESPONSE.md"
rep(R, "**Manuscript sections:** Abstract, III-C (retrieval and ranking), IV-A (evidence types), IV-B (Table I, replaced), IV-D (Table III, latency).",
    "**Manuscript sections (revised DOCX):** Abstract; Sections 3.3 and 3.6 (retrieval, ranking, baselines); Section IV introduction (evidence types, reproducibility statement: seeds, pinned dependencies, recorded environment, one script per experiment); Table I and Fig. 3 (retrieval, replaced); Table IV and Fig. 5 (latency).")
rep(R, "**Manuscript sections:** IV-B, IV-C, IV-D, Tables I–IV; supplementary `experiments/results/`.",
    "**Manuscript sections (revised DOCX):** Section IV (metric-definition paragraph; Tables I–IV report mean ± SD over runs or 95 % Wilson intervals; paired-difference intervals and the posting-overhead interval in the text); supplementary `experiments/results/`.")
rep(R, "**Manuscript sections:** Abstract, IV-A, IV-E (Table IV), VI, VII.",
    "**Manuscript sections (revised DOCX):** Abstract; Section IV introduction and Table V (pilot metrics, all not yet measured); Section V (limitations; adoption challenges by stakeholder with the prepared pilot protocol, explicitly planning assumptions and not results); Section VI.")
rep(R, "**Manuscript sections:** III-E, IV-C (Table II), V.",
    "**Manuscript sections (revised DOCX):** Sections 3.2 and 3.7 (what is screened, how items are held, what administrators and authors see); Section IV, Tables II–III and Fig. 4; Section V.")
rep(R, "**Manuscript sections:** all citations, References.",
    "**Manuscript sections (revised DOCX):** all citations, References (ten unique entries, numbered in order of first appearance; every entry is cited). Also corrected: the typographical error \"Coimbatore , India\" in the author block.")
rep(R, "confirm the name in [2] and the article number of [4] on the publisher pages,",
    "confirm the name in [2] (Crossref deposits it as given name \"Tian\", family name \"Youliang\"; the raw string \"Tian Youliang\" and an OpenAlex author profile \"Youliang Tian\" suggest the IEEE form should be \"Y. Tian\", but this was not changed without the IEEE Xplore page) and the article number of [4] on the publisher pages,")

V = "REFERENCES_VERIFICATION.md"
f = root / V
s = f.read_text(encoding="utf-8")
s = s.rstrip("\n") + """

**Addendum (2026-11-19) – reference [2].** IEEE Xplore (document 10159439) could not be read automatically (empty response). OpenAlex, an index built from publisher metadata, lists the third author's raw name string as \"Tian Youliang\" (family name first) and the disambiguated author profile as \"Youliang Tian\". Together with the Crossref deposit (given \"Tian\", family \"Youliang\") this makes an inversion in the accepted paper's \"T. Youliang\" likely; the IEEE-style form would then be \"Y. Tian\". **The entry was left unchanged**, per the rule not to change an author's name without a publisher record: the authors should open the IEEE Xplore page of DOI 10.1109/TIFS.2023.3288689, and if it shows \"Youliang Tian\", change `references.json` (key `yang`) to \"Y. Tian\" and rebuild.
"""
f.write_text(s, encoding="utf-8", newline="")
print("ok")
