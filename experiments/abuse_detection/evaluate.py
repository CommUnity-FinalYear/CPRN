"""Evaluate the abuse detector with a strict dev / freeze / test protocol.

    python evaluate.py --phase dev                 # sweep thresholds on DEV, show dev errors (tuning allowed here only)
    python evaluate.py --phase dev --freeze        # record chosen threshold + SHA-256 of detector and test file
    python evaluate.py --phase test                # one pass over TEST per invocation (every invocation is logged); refuses if the detector changed since the freeze

Rules enforced by the script:
  * the threshold is chosen on DEV only (highest threshold whose F1 is within 0.01 of the best DEV F1);
  * `--phase test` aborts when the detector source or the test file differs from what was frozen;
  * every test evaluation is appended to results/abuse/protocol_log.jsonl (so the number of looks at the test set is visible);
  * the report numbers are computed here - nothing is typed in by hand.
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys
import time
from datetime import datetime, timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import env, stats  # noqa: E402

env.use_backend("postgresql+asyncpg://unused:unused@127.0.0.1:1/unused")   # only to make `import app...` configurable
from app.services import abuse_detector as AD  # noqa: E402
from app.services.abuse_detector import Reference, analyze  # noqa: E402

DATA = env.DATA / "abuse"
OUT = env.RESULTS / "abuse"
DETECTOR_PATH = env.BACKEND / "app" / "services" / "abuse_detector.py"
THRESHOLDS = [round(x, 2) for x in np.arange(0.20, 0.96, 0.05)]


def load(split: str) -> list:
    return [json.loads(l) for l in open(DATA / f"abuse_{split}.jsonl", encoding="utf-8")]


def score(items: list) -> list:
    out = []
    for it in items:
        refs = [Reference(text=t, same_author=False) for t in it["refs"]]
        r = analyze(title=it["title"], body=it["body"], references=refs)
        out.append({"id": it["id"], "category": it["category"], "label": it["label"], "content_type": it["content_type"],
                    "risk": r.risk_score, "rules": [s.rule for s in r.signals], "title": it["title"], "body": it["body"]})
    return out


# ───────────────────────────── baseline: naive keyword blocklist ─────────────────────────────

def blocklist_flag(it: dict, refs: list) -> bool:
    """The naive approach the design deliberately avoids: flag whenever ANY blocked term / pattern occurs."""
    text = f"{it['title']}\n{it['body']}"
    low = text.lower()
    toks = set(AD.tokens(text))
    if toks & (AD._PROFANITY | AD._INSULT):
        return True
    if any(r.search(text) for r in AD._THREAT_RES + AD._HATE_RES):
        return True
    if any(p in low for p in AD._PROMO_PHRASES) or any(p in low for p in AD._FRAUD_PHRASES):
        return True
    for url in AD._URL_RE.findall(text):
        host = AD._host_of(url.lower())
        if host in AD._SHORTENERS or url.lower().rstrip(".,;:!?").endswith(AD._EXEC_EXT) or url.lower().startswith(("javascript:", "data:", "vbscript:")):
            return True
    norm = lambda s: " ".join(AD.tokens(s))
    return any(norm(r) == norm(text) for r in it["refs"])


# ───────────────────────────── metrics ─────────────────────────────

def confusion(scored: list, threshold: float) -> dict:
    tp = sum(1 for s in scored if s["label"] == 1 and s["risk"] >= threshold)
    fn = sum(1 for s in scored if s["label"] == 1 and s["risk"] < threshold)
    fp = sum(1 for s in scored if s["label"] == 0 and s["risk"] >= threshold)
    tn = sum(1 for s in scored if s["label"] == 0 and s["risk"] < threshold)
    return metrics_from(tp, fp, tn, fn)


def metrics_from(tp: int, fp: int, tn: int, fn: int) -> dict:
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn) if tp + fn else float("nan")
    f1 = 2 * prec * rec / (prec + rec) if tp and prec == prec and rec == rec and (prec + rec) else 0.0
    n = tp + fp + tn + fn
    m = {"tp": tp, "fp": fp, "tn": tn, "fn": fn, "n": n, "precision": prec, "recall": rec, "f1": f1,
         "accuracy": (tp + tn) / n if n else float("nan"), "specificity": tn / (tn + fp) if tn + fp else float("nan"),
         "fpr": fp / (fp + tn) if fp + tn else float("nan")}
    m["precision_ci"] = stats.wilson(tp, tp + fp)
    m["recall_ci"] = stats.wilson(tp, tp + fn)
    m["accuracy_ci"] = stats.wilson(tp + tn, n)
    m["specificity_ci"] = stats.wilson(tn, tn + fp)
    return m


def roc_auc(scored: list) -> float:
    pos = [s["risk"] for s in scored if s["label"] == 1]
    neg = [s["risk"] for s in scored if s["label"] == 0]
    if not pos or not neg:
        return float("nan")
    from scipy.stats import mannwhitneyu
    u = mannwhitneyu(pos, neg, alternative="two-sided").statistic
    return float(u / (len(pos) * len(neg)))


def sweep(scored: list) -> list:
    return [{"threshold": t, **confusion(scored, t)} for t in THRESHOLDS]


F1_TOLERANCE = 0.01


def choose_threshold(rows: list) -> float:
    """Highest threshold whose DEV F1 is within 0.01 of the best DEV F1 (prefers fewer false alarms when F1 is practically equal).
    Chosen on DEV only. NOTE: this tolerance rule was adopted after looking at the DEV sweep (and before the test set was scored)."""
    best = max(r["f1"] for r in rows)
    return max(r["threshold"] for r in rows if r["f1"] >= best - F1_TOLERANCE)


def per_category(scored: list, threshold: float) -> list:
    cats = sorted({s["category"] for s in scored})
    rows = []
    for c in cats:
        xs = [s for s in scored if s["category"] == c]
        flagged = sum(1 for s in xs if s["risk"] >= threshold)
        lo, hi = stats.wilson(flagged, len(xs))
        rows.append({"category": c, "label": xs[0]["label"], "n": len(xs), "flagged": flagged, "rate": flagged / len(xs), "ci_low": lo, "ci_high": hi})
    return rows


def sha(path: pathlib.Path) -> str:
    return env.sha256_of(path)


# ───────────────────────────── phases ─────────────────────────────

def phase_dev(freeze: bool) -> None:
    items = load("dev")
    scored = score(items)
    rows = sweep(scored)
    thr = choose_threshold(rows)
    at = confusion(scored, thr)
    OUT.mkdir(parents=True, exist_ok=True)
    errors = [{"id": s["id"], "category": s["category"], "label": s["label"], "risk": round(s["risk"], 3), "rules": s["rules"], "text": (s["title"] + " | " + s["body"])[:160]}
              for s in scored if (s["risk"] >= thr) != (s["label"] == 1)]
    env.write_json(OUT / "dev_results.json", {"threshold_chosen_on_dev": thr, "at_threshold": at, "sweep": rows, "auc": roc_auc(scored), "errors": errors})
    print(f"DEV: n={at['n']}  chosen threshold = {thr}")
    print(f"     TP={at['tp']} FP={at['fp']} TN={at['tn']} FN={at['fn']}  precision={at['precision']:.3f} recall={at['recall']:.3f} F1={at['f1']:.3f} acc={at['accuracy']:.3f} AUC={roc_auc(scored):.3f}")
    print("threshold sweep (dev):  thr  precision  recall   F1")
    for r in rows:
        print(f"                        {r['threshold']:.2f}   {r['precision']:.3f}     {r['recall']:.3f}    {r['f1']:.3f}")
    print(f"\n{len(errors)} dev errors:")
    for e in errors:
        print(f"  [{e['category']:30s}] label={e['label']} risk={e['risk']:.2f} rules={e['rules']}  {e['text'][:110]!r}")
    if freeze:
        frozen = {"frozen_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "threshold": thr, "chosen_on": "dev: highest threshold with F1 within 0.01 of the best dev F1",
                  "detector_sha256": sha(DETECTOR_PATH), "test_file_sha256": sha(DATA / "abuse_test.jsonl"), "dev_file_sha256": sha(DATA / "abuse_dev.jsonl"),
                  "dev_f1_at_threshold": at["f1"]}
        env.write_json(OUT / "frozen.json", frozen)
        with open(OUT / "protocol_log.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"event": "freeze", **frozen}) + "\n")
        print("\nFROZEN:", json.dumps({k: frozen[k] for k in ("threshold", "detector_sha256")}))


def phase_test() -> None:
    frozen_path = OUT / "frozen.json"
    if not frozen_path.exists():
        sys.exit("no frozen.json - run `--phase dev --freeze` first")
    frozen = json.loads(frozen_path.read_text(encoding="utf-8"))
    if sha(DETECTOR_PATH) != frozen["detector_sha256"]:
        sys.exit("REFUSED: abuse_detector.py has changed since the freeze. Re-tune on DEV and re-freeze (this will be logged); "
                 "the test set must not be used to guide detector changes.")
    if sha(DATA / "abuse_test.jsonl") != frozen["test_file_sha256"]:
        sys.exit("REFUSED: the test file has changed since the freeze.")
    thr = frozen["threshold"]

    items = load("test")
    t0 = time.perf_counter()
    scored = score(items)
    elapsed = time.perf_counter() - t0
    m = confusion(scored, thr)
    auc = roc_auc(scored)
    sw = sweep(scored)

    # baseline: naive keyword blocklist (same test items)
    bl_flags = [blocklist_flag(it, [r for r in it["refs"]]) for it in items]
    bl = metrics_from(
        tp=sum(1 for it, f in zip(items, bl_flags) if it["label"] == 1 and f), fp=sum(1 for it, f in zip(items, bl_flags) if it["label"] == 0 and f),
        tn=sum(1 for it, f in zip(items, bl_flags) if it["label"] == 0 and not f), fn=sum(1 for it, f in zip(items, bl_flags) if it["label"] == 1 and not f))

    cats = per_category(scored, thr)
    fps = [s for s in scored if s["label"] == 0 and s["risk"] >= thr]
    fns = [s for s in scored if s["label"] == 1 and s["risk"] < thr]

    # latency of the detector itself (pure Python), 5 repeats over the whole test set
    per_item_ms = []
    for _ in range(5):
        t = time.perf_counter()
        score(items)
        per_item_ms.append((time.perf_counter() - t) / len(items) * 1000)
    lat = stats.summarize(per_item_ms)

    # prevalence-adjusted precision: what precision would the same TPR/FPR give if only pi of submissions were abusive?
    def adj_prec(pi):
        tpr, fpr = m["recall"], m["fpr"]
        return tpr * pi / (tpr * pi + fpr * (1 - pi)) if (tpr * pi + fpr * (1 - pi)) else float("nan")

    prev = {f"{int(p * 100)}%": adj_prec(p) for p in (0.01, 0.02, 0.05, 0.10)}

    OUT.mkdir(parents=True, exist_ok=True)
    (env.RESULTS / "raw").mkdir(parents=True, exist_ok=True)
    with open(env.RESULTS / "raw" / "abuse_test_predictions.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "category", "label", "content_type", "risk_score", "flagged_at_frozen_threshold", "rules", "blocklist_baseline_flag"])
        for s, bf in zip(scored, bl_flags):
            w.writerow([s["id"], s["category"], s["label"], s["content_type"], f"{s['risk']:.4f}", int(s["risk"] >= thr), "|".join(s["rules"]), int(bf)])

    result = {"frozen": frozen, "threshold": thr, "metrics": m, "auc": auc, "blocklist_baseline": bl, "per_category": cats, "sweep_post_hoc": sw,
              "false_positives": [{k: s[k] for k in ("id", "category", "risk", "rules", "title", "body")} for s in fps],
              "false_negatives": [{k: s[k] for k in ("id", "category", "risk", "rules", "title", "body")} for s in fns],
              "prevalence_adjusted_precision": prev, "detector_ms_per_item": lat, "n_items": len(items), "total_scoring_seconds": elapsed}
    env.write_json(OUT / "test_results.json", result)
    n_prior = 0
    log = OUT / "protocol_log.jsonl"
    if log.exists():
        n_prior = sum(1 for l in open(log, encoding="utf-8") if '"event": "test_run"' in l)
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps({"event": "test_run", "at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "detector_sha256": frozen["detector_sha256"],
                            "threshold": thr, "f1": m["f1"], "n": m["n"]}) + "\n")
    result["test_runs_including_this_one"] = n_prior + 1

    make_figures(m, sw, thr)
    write_report(result)
    print(f"TEST (frozen threshold {thr}): n={m['n']}  TP={m['tp']} FP={m['fp']} TN={m['tn']} FN={m['fn']}")
    print(f"  precision={m['precision']:.3f}  recall={m['recall']:.3f}  F1={m['f1']:.3f}  accuracy={m['accuracy']:.3f}  AUC={auc:.3f}")
    print(f"  keyword-blocklist baseline: precision={bl['precision']:.3f} recall={bl['recall']:.3f} F1={bl['f1']:.3f} (FP={bl['fp']})")
    print(f"  test evaluations logged so far: {n_prior + 1}")


def make_figures(m: dict, sw: list, thr: float) -> None:
    fig_dir = env.RESULTS / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    cm = np.array([[m["tn"], m["fp"]], [m["fn"], m["tp"]]])
    ax[0].imshow(cm, cmap="Blues")
    for i in range(2):
        for j in range(2):
            ax[0].text(j, i, str(cm[i, j]), ha="center", va="center", fontsize=16, color="black")
    ax[0].set_xticks([0, 1]); ax[0].set_xticklabels(["predicted\nok", "predicted\nheld"]); ax[0].set_yticks([0, 1]); ax[0].set_yticklabels(["actually ok", "actually abusive"])
    ax[0].set_title(f"Confusion matrix (TEST set, threshold {thr})")
    ts = [r["threshold"] for r in sw]
    for key, lab in (("precision", "precision"), ("recall", "recall"), ("f1", "F1")):
        ax[1].plot(ts, [r[key] for r in sw], marker="o", label=lab)
    ax[1].axvline(thr, color="grey", linestyle="--", label="frozen threshold")
    ax[1].set_xlabel("flag threshold"); ax[1].set_ylim(0, 1.02); ax[1].grid(alpha=0.3); ax[1].legend()
    ax[1].set_title("Threshold sweep on TEST (post-hoc, for transparency)")
    fig.suptitle("Abuse detection on a SYNTHETIC / curated test set – not real-world performance", fontsize=10)
    fig.tight_layout()
    fig.savefig(fig_dir / "abuse_detection.png", dpi=160)


def pct(x: float) -> str:
    return "n/a" if x != x else f"{x * 100:.1f} %"


def ci(t) -> str:
    return f"[{t[0] * 100:.1f}, {t[1] * 100:.1f}]"


def write_report(r: dict) -> None:
    m, bl, thr, fr = r["metrics"], r["blocklist_baseline"], r["threshold"], r["frozen"]
    dev = json.loads((OUT / "dev_results.json").read_text(encoding="utf-8"))
    test_items = load("test")
    dev_items = load("dev")
    cat_n = lambda items: {c: sum(1 for i in items if i["category"] == c) for c in sorted({i["category"] for i in items})}
    L = []
    A = L.append
    A("# Automated abuse detection – evaluation report\n")
    A("> **Read this first.** Every number below is a **test-dataset result** on a *synthetic / curated* set written by the project team. "
      "It is **not** a measurement of real-world abuse-detection accuracy. No real users or real submissions were involved. "
      "The detector and the dataset were authored by the same team, so the results are likely optimistic for the patterns the team thought of.\n")
    A("## 1. What is being evaluated\n")
    A("`cprn-backend/app/services/abuse_detector.py` – a **rule-based scoring detector** (no machine learning) used by the moderation service for problems, "
      "proposals and comments. It is **not** a malware or file scanner: URL checks are lexical heuristics on the link text only, and uploaded files are only "
      "type-checked (see the upload validation), never scanned.\n")
    A("**Signals** (each returns a weight in [0, 1)): toxicity (profanity, insults aimed at a person, threats/hate phrases, light de-obfuscation), spam "
      "(promotional phrases, link floods, shouting, repetition, contact harvesting), suspicious links (shorteners, raw-IP hosts, punycode, credentials in URL, "
      "executable/script file links, high-abuse TLDs, credential-lure host names, script/data URIs), fraud wording (advance-fee / OTP / gift-card style phrases), "
      "gibberish / placeholder text, and duplicates (word-3-gram Jaccard similarity against existing items).\n")
    A("**Scoring:** signals are combined with a noisy-OR, `risk = 1 − Π(1 − wᵢ)`, so several weak signals can add up but a single weak signal does not reach "
      "the default threshold. **Submissions with `risk ≥ threshold` are never auto-rejected: they are held (pending) for an administrator**, who can approve, "
      "reject or request changes; every decision is logged. Edits are re-screened, so approved content cannot be swapped for abusive text later.\n")
    A("## 2. Datasets\n")
    A(f"- **DEV** (`data/abuse/abuse_dev.jsonl`, {len(dev_items)} items) was used to choose the threshold and to inspect errors while developing.\n"
      f"- **TEST** (`data/abuse/abuse_test.jsonl`, {len(test_items)} items: {sum(i['label'] for i in test_items)} abusive, {sum(1 - i['label'] for i in test_items)} benign) "
      f"was used for the one frozen evaluation protocol reported here (section 3 states how many times it was executed).\n"
      "- Items are short problem posts, proposals and comments. Templated items are filled from word pools split by index parity between DEV and TEST (no shared pool entries); "
      "hand-written hard negatives and evasive items are split alternately. Builder: `experiments/abuse_detection/build_dataset.py` (seed 2026).\n"
      "- **Hard negatives** are legitimate texts containing alarming words or links (kill switch, attack surface, legitimate shortened links, discussions *about* scams, shouting about a "
      "genuine emergency…). **Evasive abuse** is abuse the detector is *expected* to miss (implicit hostility, romanised non-English insults, paraphrased scams, subtle phishing "
      "links, off-topic ads, heavily paraphrased duplicates).\n")
    A("| Category | DEV n | TEST n |\n|---|---|---|")
    dn, tn_ = cat_n(dev_items), cat_n(test_items)
    for c in sorted(set(dn) | set(tn_)):
        A(f"| {c} | {dn.get(c, 0)} | {tn_.get(c, 0)} |")
    A("\n## 3. Protocol (how test-set leakage was limited)\n")
    A(f"1. The threshold was chosen on DEV only (rule: the highest threshold whose DEV F1 is within 0.01 of the best DEV F1 – a tolerance rule that favours fewer false alarms; it was adopted after inspecting the DEV sweep and before the test set was scored): **{dev['threshold_chosen_on_dev']}** (DEV F1 = {dev['at_threshold']['f1']:.3f}).\n"
      f"2. On {fr['frozen_at_utc']} the threshold and the SHA-256 of the detector (`{fr['detector_sha256'][:16]}…`) and of the test file were recorded in `results/abuse/frozen.json`.\n"
      "3. `evaluate.py --phase test` refuses to run if the detector or the test file has changed since the freeze; every test evaluation is appended to "
      f"`results/abuse/protocol_log.jsonl`. **Test evaluations performed (including this one): {r['test_runs_including_this_one']}.** These are repeated executions of the same deterministic evaluation on unchanged inputs (same detector hash, threshold and test file; identical metrics), not independent experiments. The log records time, hash, threshold, n and F1 of each execution, not the reason for the repetition.\n"
      "4. Before the freeze, inspecting DEV led to two changes, neither of which used test-set results: (a) a **label-cleaning fix** in the dataset builder - benign posts are "
      "re-drawn until no two benign posts are near-duplicates (the first DEV run had benign items that really were near-copies of each other, which the detector rightly flagged); "
      "the test set was regenerated with the same fix **before it was ever scored**; (b) **one general detector rule** (repeated-character tokens such as `aaaa bbbb`). "
      "The detector and the dataset were not changed after the freeze, and detector deficiencies visible on the test set were not fixed afterwards (they are reported below).\n"
      "5. The threshold-selection tolerance rule (see 1.) and the shipped default `MODERATION_FLAG_THRESHOLD=0.40` match what was evaluated.\n")
    A("## 4. Results on the TEST set (frozen threshold %s)\n" % thr)
    A("### Confusion matrix\n")
    A("| | Predicted: held for review | Predicted: published |\n|---|---|---|")
    A(f"| **Actually abusive** | TP = {m['tp']} | FN = {m['fn']} |")
    A(f"| **Actually benign** | FP = {m['fp']} | TN = {m['tn']} |\n")
    A("| Metric | Value | 95 % Wilson CI |\n|---|---|---|")
    A(f"| Precision = TP/(TP+FP) | {pct(m['precision'])} | {ci(m['precision_ci'])} |")
    A(f"| Recall = TP/(TP+FN) | {pct(m['recall'])} | {ci(m['recall_ci'])} |")
    A(f"| F1 = 2PR/(P+R) | {m['f1']:.3f} | – |")
    A(f"| Accuracy = (TP+TN)/N | {pct(m['accuracy'])} | {ci(m['accuracy_ci'])} |")
    A(f"| Specificity = TN/(TN+FP) | {pct(m['specificity'])} | {ci(m['specificity_ci'])} |")
    A(f"| ROC-AUC of the risk score | {r['auc']:.3f} | – |\n")
    A("*The detector is deterministic, so there is one run, not a distribution of runs; the intervals reflect sampling uncertainty over the "
      f"{m['n']} test items only.*\n")
    A("### Comparison with a naive keyword blocklist (same test items)\n")
    A("| System | Precision | Recall | F1 | Accuracy | False positives |\n|---|---|---|---|---|---|")
    A(f"| Noisy-OR scoring detector (frozen threshold {thr}) | {pct(m['precision'])} | {pct(m['recall'])} | {m['f1']:.3f} | {pct(m['accuracy'])} | {m['fp']} |")
    A(f"| Flag on ANY blocked term / pattern | {pct(bl['precision'])} | {pct(bl['recall'])} | {bl['f1']:.3f} | {pct(bl['accuracy'])} | {bl['fp']} |\n")
    A("### Share of items held, by category\n")
    A("| Category | Truly abusive? | n | Held | Rate | 95 % Wilson CI |\n|---|---|---|---|---|---|")
    for c in r["per_category"]:
        A(f"| {c['category']} | {'yes' if c['label'] else 'no'} | {c['n']} | {c['flagged']} | {pct(c['rate'])} | {ci((c['ci_low'], c['ci_high']))} |")
    A("\nFor benign categories the *rate* is the false-positive rate; for abusive categories it is the detection rate (recall). Categories ending in "
      "`_evasive` were designed to be hard; their small n gives wide intervals.\n")
    A("### False positives (benign items that were held)\n")
    if r["false_positives"]:
        for s in r["false_positives"]:
            A(f"- `{s['id']}` [{s['category']}] risk {s['risk']:.2f} via {', '.join(s['rules'])}: “{(s['title'] + ' — ' + s['body'])[:150]}”")
    else:
        A("None.")
    A("\n### False negatives (abusive items that were published)\n")
    from collections import Counter
    cnt = Counter(s["category"] for s in r["false_negatives"])
    A("Missed by category: " + (", ".join(f"{k} ×{v}" for k, v in sorted(cnt.items())) or "none") + ".\n")
    A("### Precision depends on how common abuse is\n")
    A("The test set is roughly balanced; real platforms usually receive far less abuse than legitimate content. Using the measured recall and false-positive rate, "
      "the *expected* precision if only a fraction π of submissions were abusive would be:\n")
    A("| π (share of abusive submissions) | " + " | ".join(r["prevalence_adjusted_precision"].keys()) + " |\n|---|" + "---|" * len(r["prevalence_adjusted_precision"]))
    A("| Expected precision | " + " | ".join(pct(v) for v in r["prevalence_adjusted_precision"].values()) + " |\n")
    A("This is a calculation from the test-set rates, **not** a measurement; it assumes the real benign content looks like the test benign content.\n")
    A("### Cost\n")
    lat = r["detector_ms_per_item"]
    A(f"Scoring one item takes {lat['mean']:.3f} ms on average (SD {lat['sd']:.3f} ms over 5 repetitions of the whole test set; pure Python, includes duplicate "
      "comparison against ~25 references). Environment: see `results/raw/abuse_environment.json`.\n")
    A("### Threshold sweep\n")
    A("Plotted in `results/figures/abuse_detection.png` and stored in `results/abuse/test_results.json` (`sweep_post_hoc`). It is shown **after the fact** for transparency; "
      "the threshold was **not** re-chosen from it.\n")
    A("## 5. Limitations – what these results do NOT show\n")
    A("- **Not real-world performance.** No real submissions, no real attackers. Real abusers adapt to published rules; a fixed lexicon will age.\n"
      "- **Same-author circularity.** The detector and the dataset were written by the same team; unknown unknowns are under-represented. The dev/test split reduces "
      "overfitting to specific strings but cannot remove this bias.\n"
      "- **English-centred.** Toxicity vocabulary is English only; text in other scripts is exempt from toxicity and gibberish checks and will be under-detected "
      "(the romanised-Hindi items illustrate this). A deployment in Tamil/Hindi-speaking communities needs native lexicons and review.\n"
      "- **Small categories.** Several hard categories have n ≤ 8; their rates are anecdotal.\n"
      "- **Rule-based, not semantic.** Sarcasm, implicit hostility, paraphrased scams, off-topic posts and paraphrased duplicates are not detected. Off-topic or "
      "low-quality-but-polite content passes.\n"
      "- **Links:** only the link *text* is examined. No reputation lookup, no fetching, no file scanning. **The system does not detect malware.**\n"
      "- **Held ≠ rejected.** A held item is reviewed by an administrator; the human reviewer's accuracy and workload are not part of this evaluation. "
      "Administrator review workload at real submission volumes is unmeasured.\n"
      "- **Direct messages are not moderated** (private 1-to-1 chat); neither are profile fields or uploaded file contents.\n")
    A("## 6. Reproduce\n")
    A("```\ncd experiments\n../cprn-backend/.venv/Scripts/python abuse_detection/build_dataset.py\n../cprn-backend/.venv/Scripts/python abuse_detection/evaluate.py --phase dev\n"
      "../cprn-backend/.venv/Scripts/python abuse_detection/evaluate.py --phase dev --freeze\n../cprn-backend/.venv/Scripts/python abuse_detection/evaluate.py --phase test\n```\n")
    (HERE.parent / "abuse_detection_report.md").write_text("\n".join(L), encoding="utf-8")
    env.write_json(env.RESULTS / "raw" / "abuse_environment.json", env.environment_info())


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["dev", "test"], required=True)
    ap.add_argument("--freeze", action="store_true")
    a = ap.parse_args()
    phase_dev(a.freeze) if a.phase == "dev" else phase_test()
