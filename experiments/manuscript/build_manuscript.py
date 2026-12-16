"""Build REVISED_MANUSCRIPT.md from manuscript_template.md.

* every number in the paper's tables/text is read from experiments/results (no hand-typed results);
* citations written as [@key] are numbered by ORDER OF FIRST APPEARANCE (IEEE rule) and the reference list is generated
  from references.json, containing only verified metadata (see REFERENCES_VERIFICATION.md);
* the script fails if a cited key is missing, or a listed reference is never cited.
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import env  # noqa: E402

R = env.RESULTS
LABEL = {"B1_keyword": "B1 keyword", "B1c_keyword+category": "B1c keyword + category", "B2_category": "B2 category only",
         "P_ranked": "P ranked (proposed)", "Pc_ranked+category": "Pc ranked + category (proposed)"}


def retrieval_summary() -> dict:
    out = {}
    for r in csv.DictReader(open(R / "tables" / "retrieval_summary.csv", encoding="utf-8")):
        out[(r["system"], r["metric"])] = {k: float(r[k]) for k in ("mean", "sd", "ci_low", "ci_high")}
    return out


def build_tokens() -> dict:
    t = {}
    rs = retrieval_summary()
    for (s, m), v in rs.items():
        key = s.split("_")[0].replace("+", "")
        for k, x in v.items():
            t[f"ret.{key}.{m.replace('@', '')}.{k}"] = f"{x:.3f}"
    ab = json.loads((R / "abuse" / "test_results.json").read_text(encoding="utf-8"))
    m, bl = ab["metrics"], ab["blocklist_baseline"]
    pct = lambda x: f"{x * 100:.1f}"
    t.update({
        "abuse.n": str(m["n"]), "abuse.tp": str(m["tp"]), "abuse.fp": str(m["fp"]), "abuse.tn": str(m["tn"]), "abuse.fn": str(m["fn"]),
        "abuse.precision": pct(m["precision"]), "abuse.recall": pct(m["recall"]), "abuse.f1": f"{m['f1']:.3f}", "abuse.accuracy": pct(m["accuracy"]),
        "abuse.precision_lo": pct(m["precision_ci"][0]), "abuse.precision_hi": pct(m["precision_ci"][1]),
        "abuse.recall_lo": pct(m["recall_ci"][0]), "abuse.recall_hi": pct(m["recall_ci"][1]),
        "abuse.acc_lo": pct(m["accuracy_ci"][0]), "abuse.acc_hi": pct(m["accuracy_ci"][1]),
        "abuse.auc": f"{ab['auc']:.3f}", "abuse.threshold": f"{ab['threshold']:.2f}",
        "abuse.bl_precision": pct(bl["precision"]), "abuse.bl_recall": pct(bl["recall"]), "abuse.bl_f1": f"{bl['f1']:.3f}", "abuse.bl_fp": str(bl["fp"]),
        "abuse.prec_1pct": pct(ab["prevalence_adjusted_precision"]["1%"]), "abuse.prec_5pct": pct(ab["prevalence_adjusted_precision"]["5%"]),
        "abuse.ms": f"{ab['detector_ms_per_item']['mean']:.1f}",
    })
    # per-category detection rates
    for c in ab["per_category"]:
        t[f"abuse.cat.{c['category']}"] = f"{c['flagged']}/{c['n']}"
    # latency
    lat = {}
    for r in csv.DictReader(open(R / "tables" / "latency_get.csv", encoding="utf-8")):
        lat[(int(r["n_docs"]), r["system"])] = r
    for (n, s), r in lat.items():
        key = s.split("_")[0]
        t[f"lat.{key}.{n}.mean"] = f"{float(r['mean_ms']):.1f}"
        t[f"lat.{key}.{n}.p95"] = f"{float(r['p95']):.1f}"
    post = {r["system"]: r for r in csv.DictReader(open(R / "tables" / "latency_post.csv", encoding="utf-8"))}
    t["lat.post.on"], t["lat.post.off"] = f"{float(post['moderation_on']['mean_ms']):.1f}", f"{float(post['moderation_off']['mean_ms']):.1f}"
    t["lat.post.diff"] = f"{float(post['moderation_on']['mean_ms']) - float(post['moderation_off']['mean_ms']):.1f}"
    return t, rs, ab, lat, post


def table_retrieval(rs) -> str:
    cols = [("precision@5", "P@5"), ("recall@10", "R@10"), ("mrr", "MRR"), ("map@10", "MAP@10"), ("ndcg@10", "nDCG@10")]
    lines = ["| System | " + " | ".join(c[1] for c in cols) + " |", "|---|" + "---|" * len(cols)]
    for s in LABEL:
        lines.append(f"| {LABEL[s]} | " + " | ".join(f"{rs[(s, m)]['mean']:.3f} ± {rs[(s, m)]['sd']:.3f}" for m, _ in cols) + " |")
    return "\n".join(lines)


def table_abuse(ab) -> str:
    m, bl = ab["metrics"], ab["blocklist_baseline"]
    pct = lambda x: f"{x * 100:.1f} %"
    ci = lambda t: f"[{t[0] * 100:.1f}, {t[1] * 100:.1f}]"
    rows = ["| System | TP | FP | TN | FN | Precision [95 % CI] | Recall [95 % CI] | F1 | Accuracy |", "|---|---|---|---|---|---|---|---|---|",
            f"| Scoring detector (threshold {ab['threshold']:.2f}) | {m['tp']} | {m['fp']} | {m['tn']} | {m['fn']} | {pct(m['precision'])} {ci(m['precision_ci'])} | {pct(m['recall'])} {ci(m['recall_ci'])} | {m['f1']:.3f} | {pct(m['accuracy'])} |",
            f"| Any-keyword blocklist (baseline) | {bl['tp']} | {bl['fp']} | {bl['tn']} | {bl['fn']} | {pct(bl['precision'])} {ci(bl['precision_ci'])} | {pct(bl['recall'])} {ci(bl['recall_ci'])} | {bl['f1']:.3f} | {pct(bl['accuracy'])} |"]
    return "\n".join(rows)


def table_latency(lat, post) -> str:
    sizes = sorted({n for n, _ in lat})
    lines = ["| Problems in database | B2 category only | B1 keyword | P ranked (proposed) |", "|---|---|---|---|"]
    for n in sizes:
        cells = []
        for s in ("B2_category", "B1_keyword", "P_ranked"):
            r = lat[(n, s)]
            cells.append(f"{float(r['mean_ms']):.1f} ± {float(r['sd_between_runs_ms']):.1f} (p95 {float(r['p95']):.1f})")
        lines.append(f"| {n} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


PENDING = """| Pilot metric | Status |
|---|---|
| Registered users, active users (by role) | **not yet measured** – no pilot |
| Problems submitted / published / held | **not yet measured** |
| Proposals submitted / approved / rejected | **not yet measured** |
| Expert time-to-first-review | **not yet measured** |
| Moderation workload and administrator accuracy | **not yet measured** |
| System Usability Scale (SUS) score | **not yet measured** – questionnaire built, no responses |
| Completed projects | **cannot be measured** – milestone tracking not implemented |
| Adoption barriers (organisations, students, experts) | **not yet observed** – qualitative study planned |"""


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    tokens, rs, ab, lat, post = build_tokens()
    tokens["TABLE_RETRIEVAL"] = table_retrieval(rs)
    tokens["TABLE_ABUSE"] = table_abuse(ab)
    tokens["TABLE_LATENCY"] = table_latency(lat, post)
    tokens["TABLE_PENDING"] = PENDING
    refs = json.loads((HERE / "references.json").read_text(encoding="utf-8"))
    text = (HERE / "manuscript_template.md").read_text(encoding="utf-8")

    # 1) citations numbered by first appearance
    order: list = []

    def cite(m: re.Match) -> str:
        keys = [k.strip().lstrip("@") for k in m.group(1).split(";")]
        nums = []
        for k in keys:
            if k not in refs:
                raise SystemExit(f"unknown citation key: {k}")
            if k not in order:
                order.append(k)
            nums.append(order.index(k) + 1)
        return ", ".join(f"[{n}]" for n in sorted(nums))

    # the reference list itself is not in the template, so scanning the body is enough
    body = re.sub(r"\[(@[A-Za-z0-9_;@ ]+)\]", cite, text)
    uncited = [k for k in refs if k not in order]
    if uncited:
        raise SystemExit(f"references never cited: {uncited}")

    # 2) tokens
    def sub_tok(m: re.Match) -> str:
        k = m.group(1)
        if k not in tokens:
            raise SystemExit(f"unknown token {{{{{k}}}}}")
        return tokens[k]

    body = re.sub(r"\{\{([A-Za-z0-9_.+%@ -]+)\}\}", sub_tok, body)

    ref_lines = [f"[{i + 1}] {refs[k]['ieee']}" for i, k in enumerate(order)]
    out = body.rstrip() + "\n\n## References\n\n" + "\n\n".join(ref_lines) + "\n"
    (env.ROOT / "REVISED_MANUSCRIPT.md").write_text(out, encoding="utf-8")
    (HERE / "citation_order.json").write_text(json.dumps({k: i + 1 for i, k in enumerate(order)}, indent=2), encoding="utf-8")
    print("wrote REVISED_MANUSCRIPT.md; citation order:", {k: i + 1 for i, k in enumerate(order)})


if __name__ == "__main__":
    main()
