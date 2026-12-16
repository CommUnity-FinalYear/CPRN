"""INDEPENDENT recomputation of every statistic printed in the final DOCX, straight from the raw observation files.

It deliberately does NOT import experiments/common/stats.py: means, SDs, t-intervals, paired tests, Holm, Wilson intervals,
confusion matrices and latency percentiles are re-implemented here, and the DOCX table cells are then compared with the result.

    python verify_paper_numbers.py        # exit code 1 if any table cell or quoted statistic disagrees
"""
from __future__ import annotations

import ast
import csv
import json
import math
import pathlib
import re
import sys
import zipfile
from collections import defaultdict

import numpy as np
from lxml import etree
from scipy import stats as sp

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
RAW = HERE.parent / "results" / "raw"
DOCX = ROOT / "Research_Paper_FINAL.docx"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
fails: list[str] = []
checks = 0


def check(label: str, got: str, want: str) -> None:
    global checks
    checks += 1
    if got != want:
        fails.append(f"{label}: DOCX shows {got!r}, recomputed {want!r}")


# ───────── read the DOCX tables / text ─────────
root = etree.fromstring(zipfile.ZipFile(DOCX).read("word/document.xml"))
body = root.find("{%s}body" % W)


def cell_text(tc) -> str:
    parts = []
    for p in tc.iter("{%s}p" % W):
        s = ""
        for el in p.iter("{%s}t" % W, "{%s}br" % W):
            s += (el.text or "") if el.tag.endswith("}t") else "|"
        parts.append(s)
    return "".join(parts)


tables = []
for tbl in body.iter("{%s}tbl" % W):
    rows = [[cell_text(tc) for tc in tr.findall("{%s}tc" % W)] for tr in tbl.findall("{%s}tr" % W)]
    tables.append(rows)
text = "\n".join("".join(t.text or "" for t in p.iter("{%s}t" % W, "{%s}t" % M)) for p in root.iter("{%s}p" % W))
tables = [t for t in tables if not any("@gmail" in c for row in t for c in row)]       # drop the author-block table
T_RET, T_ABUSE, T_CAT, T_LAT, T_PILOT = tables[:5]

# ───────── retrieval (raw per-query rows -> per-run means -> mean/SD/CI, paired tests) ─────────
METRICS = ["precision@5", "recall@10", "mrr", "ndcg@10"]
ALL5 = ["precision@5", "recall@10", "mrr", "map@10", "ndcg@10"]
per_run: dict = defaultdict(lambda: defaultdict(list))     # (system, metric) -> seed -> [values]
with open(RAW / "retrieval_per_query.csv", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        for m in ALL5:
            per_run[(r["system"], m)][int(r["seed"])].append(float(r[m]))
seeds = sorted({s for d in per_run.values() for s in d})
assert seeds == list(range(1, 31)), seeds
run_means = {k: np.array([np.mean(v[s]) for s in seeds]) for k, v in per_run.items()}
queries_per_run = {len(v[1]) for v in per_run.values()}
assert queries_per_run == {135}, queries_per_run

order = [("B1_keyword", "B1 keyword"), ("B1c_keyword+category", "B1c keyword + cat."), ("B2_category", "B2 category"), ("P_ranked", "P ranked"), ("Pc_ranked+category", "Pc ranked + cat.")]
for i, (sid, label) in enumerate(order, start=1):
    row = T_RET[i]
    check(f"Table I row label {sid}", row[0].replace("|", " ").strip(), label)
    for j, m in enumerate(METRICS, start=1):
        x = run_means[(sid, m)]
        check(f"Table I {sid} {m}", row[j], "%.3f|±%.3f" % (x.mean(), x.std(ddof=1)))


def paired(a, b):
    d = run_means[a] - run_means[b]
    n = len(d)
    se = d.std(ddof=1) / math.sqrt(n)
    h = sp.t.ppf(0.975, n - 1) * se
    t = d.mean() / se
    return d.mean(), d.mean() - h, d.mean() + h, 2 * sp.t.sf(abs(t), n - 1)


comps = [("P_ranked", "B1_keyword"), ("Pc_ranked+category", "B1c_keyword+category"), ("Pc_ranked+category", "B2_category")]
tests = [(a, b, m) for a, b in comps for m in ALL5]
raw_p = [paired((a, m), (b, m))[3] for a, b, m in tests]
order_idx = sorted(range(len(raw_p)), key=lambda i: raw_p[i])
holm = [0.0] * len(raw_p); run = 0.0
for rank, i in enumerate(order_idx):
    run = max(run, (len(raw_p) - rank) * raw_p[i]); holm[i] = min(1.0, run)
print(f"Holm family size: {len(tests)} tests (3 comparisons x 5 metrics); max Holm-adjusted p = {max(holm):.2e}")
d1 = paired(("P_ranked", "precision@5"), ("B1_keyword", "precision@5"))
d2 = paired(("Pc_ranked+category", "precision@5"), ("B1c_keyword+category", "precision@5"))
for tag, d, want in (("P over B1", d1, "0.537 (95% CI 0.528 to 0.547)"), ("Pc over B1c", d2, "0.514 (0.509 to 0.520)")):
    got = "%.3f (95%% CI %.3f to %.3f)" % d[:3] if tag.startswith("P over") else "%.3f (%.3f to %.3f)" % d[:3]
    check(f"paired difference {tag}", got, want)
    check(f"text contains paired difference {tag}", str(want in text), "True")
check("all Holm-adjusted p < 0.0001", str(max(holm) < 1e-4), "True")
pc = run_means[("Pc_ranked+category", "precision@5")]
check("Pc P@5 95% CI quoted in Fig. 3 caption basis", "%.3f to %.3f" % (pc.mean() - sp.t.ppf(.975, 29) * pc.std(ddof=1) / math.sqrt(30), pc.mean() + sp.t.ppf(.975, 29) * pc.std(ddof=1) / math.sqrt(30)), "0.902 to 0.912")

# ───────── latency (raw per-request rows) ─────────
lat: dict = defaultdict(lambda: defaultdict(list))
with open(RAW / "latency_requests.csv", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        assert r["status"] in ("200", "201"), r
        lat[(r["experiment"], int(r["n_docs"]), r["system"])][int(r["run"])].append(float(r["ms"]))
check("number of GET responses", str(sum(len(v) for k, d in lat.items() if k[0] == "GET" for v in d.values())), "9000")
check("number of POST responses", str(sum(len(v) for k, d in lat.items() if k[0] == "POST" for v in d.values())), "400")
for i, n in enumerate((100, 1000, 5000), start=1):
    row = T_LAT[i]
    check(f"Table IV row {n}", row[0], str(n))
    for j, sid in enumerate(("B2_category", "B1_keyword", "P_ranked"), start=1):
        rm = np.array([np.mean(v) for _, v in sorted(lat[("GET", n, sid)].items())])
        check(f"Table IV {n} {sid}", row[j], "%.1f|±%.1f" % (rm.mean(), rm.std(ddof=1)))
pr = [x for v in lat[("GET", 5000, "P_ranked")].values() for x in v]
check("P ranked p95 at 5000", "%.1f" % np.percentile(pr, 95), "288.7")
on = np.array([np.mean(v) for _, v in sorted(lat[("POST", 1000, "moderation_on")].items())])
off = np.array([np.mean(v) for _, v in sorted(lat[("POST", 1000, "moderation_off")].items())])
d = on - off
h = sp.t.ppf(0.975, 4) * d.std(ddof=1) / math.sqrt(5)
check("POST on / off means", "%.1f / %.1f" % (on.mean(), off.mean()), "64.7 / 28.5")
check("overhead and CI", "%.1f (95%% CI %.1f to %.1f)" % (d.mean(), d.mean() - h, d.mean() + h), "36.2 (95% CI 28.3 to 44.1)")
check("text quotes the overhead interval", str("36.2 ms (95% CI 28.3 to 44.1)" in text), "True")

# ───────── abuse detection (raw predictions at the frozen threshold) ─────────
rows = list(csv.DictReader(open(RAW / "abuse_test_predictions.csv", encoding="utf-8")))
frozen = json.load(open(HERE.parent / "results" / "abuse" / "frozen.json", encoding="utf-8"))
thr = frozen["threshold"]
assert thr == 0.4


def conf(flag):
    tp = sum(1 for r in rows if r["label"] == "1" and flag(r)); fp = sum(1 for r in rows if r["label"] == "0" and flag(r))
    tn = sum(1 for r in rows if r["label"] == "0" and not flag(r)); fn = sum(1 for r in rows if r["label"] == "1" and not flag(r))
    return tp, fp, tn, fn


def wilson(k, n):
    z = sp.norm.ppf(0.975); p = k / n; dn = 1 + z * z / n
    c = (p + z * z / (2 * n)) / dn; hh = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / dn
    return c - hh, c + hh


det = conf(lambda r: float(r["risk_score"]) >= thr)           # same rule as the shipped detector: risk >= threshold
blk = conf(lambda r: r["blocklist_baseline_flag"] == "1")
assert len(rows) == 363 and sum(1 for r in rows if r["label"] == "1") == 188
for col, (tp, fp, tn, fn) in ((1, det), (2, blk)):
    n = tp + fp + tn + fn
    p, rec = tp / (tp + fp), tp / (tp + fn); f1 = 2 * p * rec / (p + rec); acc = (tp + tn) / n
    ci = lambda k, m: "%.1f%%|[%.1f, %.1f]" % (100 * k / m, 100 * wilson(k, m)[0], 100 * wilson(k, m)[1])
    exp = {1: ["TP", str(tp)], 2: ["FP", str(fp)], 3: ["TN", str(tn)], 4: ["FN", str(fn)]}
    for r_i, (lab, val) in exp.items():
        check(f"Table II {lab} col{col}", T_ABUSE[r_i][col], val)
    check(f"Table II precision col{col}", T_ABUSE[5][col], ci(tp, tp + fp))
    check(f"Table II recall col{col}", T_ABUSE[6][col], ci(tp, tp + fn))
    check(f"Table II F1 col{col}", T_ABUSE[7][col], "%.3f" % f1)
    check(f"Table II accuracy col{col}", T_ABUSE[8][col], ci(tp + tn, n))
tpr, fpr = det[0] / (det[0] + det[3]), det[1] / (det[1] + det[2])
for pi, want in ((0.01, "41.7%"), (0.05, "78.8%")):
    got = "%.1f%%" % (100 * tpr * pi / (tpr * pi + fpr * (1 - pi)))
    check(f"expected precision at prevalence {pi}", got, want)
    check(f"text quotes {want}", str(want in text), "True")
cat = defaultdict(lambda: [0, 0])
for r in rows:
    cat[r["category"]][0] += 1; cat[r["category"]][1] += int(float(r["risk_score"]) >= thr)
groups = [("Explicit spam", ["spam"]), ("Fraud wording", ["fraud"]), ("Threats", ["toxic_threat"]), ("Obfuscated profanity", ["toxic_obfuscated"]), ("Gibberish", ["gibberish"]),
          ("Exact duplicates", ["duplicate_exact"]), ("Lightly edited duplicates", ["duplicate_minor_edit"]), ("Suspicious links", ["suspicious_link"]),
          ("Plain explicit toxicity", ["toxic_explicit"]), ("Evasive abuse (all kinds)", [k for k in cat if k.endswith("_evasive")]), ("Benign posts", ["benign"]), ("Hard negatives", ["hard_negative"])]
for i, (name, keys) in enumerate(groups, start=1):
    check(f"Table III {name}", "|".join(T_CAT[i]), "|".join([name, str(sum(cat[k][0] for k in keys)), str(sum(cat[k][1] for k in keys))]))
check("20/28 suspicious links and 17/20 toxicity in text", str("(20/28)" in text and "(17/20)" in text), "True")
check("pilot table is all pending", str(all(("not yet" in r[1] or "not measurable" in r[1]) for r in T_PILOT[1:])), "True")

print(f"{checks} checks run")
if fails:
    print("DISAGREEMENTS:")
    for f_ in fails:
        print(" -", f_)
    sys.exit(1)
print("ALL TABLE CELLS AND QUOTED STATISTICS AGREE WITH AN INDEPENDENT RECOMPUTATION FROM THE RAW FILES")
