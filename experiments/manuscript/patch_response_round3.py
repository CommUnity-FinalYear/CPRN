import pathlib, sys
f = pathlib.Path(__file__).resolve().parent.parent.parent / "REVIEWER_RESPONSE.md"
s = f.read_text(encoding="utf-8")
def rep(old, new):
    global s
    if s.count(old) != 1:
        sys.exit(f"MISMATCH {s.count(old)}x {old[:70]!r}")
    s = s.replace(old, new)
rep("**Holm correction** for three pre-specified comparisons,", "**Holm correction** over all 15 tests (three pre-specified comparisons × five metrics; every adjusted p < 0.0001),")
rep("**Evidence:** `experiments/README.md`, `retrieval/*`, `results/retrieval_results.md`, `results/raw/retrieval_per_query.csv` (20 250 observations), `latency/*`.",
    "**Evidence:** `experiments/README.md`, `retrieval/*`, `results/retrieval_results.md`, `results/raw/retrieval_per_query.csv` (20 250 observations), `latency/*`.\n**Availability:** the paper states that scripts, dataset generators, raw results and analysis code are available from the authors on request. **No public repository URL is cited**: the backend repository returned HTTP 404 to an anonymous visitor on 2026-11-19, the frontend repository is public but does not contain the evaluated changes, and `experiments/` is not tracked by either repository. A URL (or archive DOI) must be supplied by the authors before the wording can be changed.")
f.write_text(s, encoding="utf-8", newline="")
print("ok")
