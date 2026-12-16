"""One-off patch of build_docx.py after the reviewer-comment audit (statistics in tables, reproducibility, adoption depth, typo).
Each replacement must match exactly once, otherwise nothing is written."""
import pathlib
import sys

p = pathlib.Path(__file__).resolve().parent / "build_docx.py"
s = p.read_text(encoding="utf-8")


def rep(old, new):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit(f"MISMATCH ({n}x): {old[:90]!r}")
    s = s.replace(old, new)


# ---- Comment 1: reproducibility wording (no unverifiable claim of a public release) ----
rep("with public code, datasets, raw results and statistics;", "with the code, datasets, raw results and statistics available in the project repository;")
rep('"experiments, datasets, raw results and statistics are in the project repository; they were run on a single Windows 11 laptop with Docker Desktop, PostgreSQL 15 and "\n    "Python 3.11."',
    '"experiments, datasets, raw results and statistics are in the project repository and can be regenerated with one script per experiment: the retrieval corpora use "\n    "seeds 1 to 30, the abuse sets are built with seed 2026, dependencies are pinned, and software versions, hardware and file hashes are recorded automatically. They "\n    "were run on a single Windows 11 laptop with Docker Desktop, PostgreSQL 15 and Python 3.11."')

# ---- Comment 2: variability in every table, paired-difference intervals, overhead interval ----
rep('"mean reciprocal rank (MRR) and nDCG@10. Cells are means over the 30 runs (SD at most 0.022)."', '"mean reciprocal rank (MRR) and nDCG@10. Cells are mean ± SD over the 30 runs."')
rep('"Ranked search outperformed the keyword baseline on every metric, both without a category filter (P@5 0.710 vs. 0.173) and with one (0.907 vs. 0.393). The 95% confidence "\n    "interval of Pc is narrow (P@5 0.902 to 0.912) and the paired differences remained significant after Holm correction, but all runs share one generator, so between-run "\n    "variance is very small and these statistics must not be read as evidence of real-world significance.',
    '"Ranked search outperformed the keyword baseline on every metric, both without a category filter (P@5 0.710 vs. 0.173) and with one (0.907 vs. 0.393). The paired "\n    "difference in P@5 over the 30 runs is 0.537 (95% CI 0.528 to 0.547) for P over B1 and 0.514 (0.509 to 0.520) for Pc over B1c, significant after Holm correction, but "\n    "all runs share one generator, so between-run variance is very small and these statistics must not be read as evidence of real-world significance.')
rep('"abuse. The threshold of 0.40 was selected', '"abuse; 95% Wilson intervals are given in brackets. The threshold of 0.40 was selected')
rep('"off-topic posts, paraphrased duplicates). The 95% Wilson intervals are 95.4 to 99.6% for precision and 74.6 to 85.8% for recall. These are test-dataset results, not "',
    '"off-topic posts, paraphrased duplicates). These are test-dataset results, not "')
rep('"Cells are means of the five runs."', '"Cells are mean ± SD of the five runs."')
rep('"and 28.5 ms without, a difference of 36.2 ms, so screening more than doubles', '"and 28.5 ms without, a difference of 36.2 ms (95% CI 28.3 to 44.1), so screening more than doubles')

# ---- Comment 3: adoption challenges in depth + the prepared pilot protocol (plan, not result) ----
a = s.index("LIM_2 = (")
b = s.index("CONCLUSION = (")
s = s[:a] + '''LIM_2 = (
    "Based on the design of the platform and the literature on crowd-based collaboration, we expect the following obstacles to a real deployment; they are hypotheses that "
    "the pilot is designed to observe, not findings. Community organisations may lack the time, staff or digital access to write a good problem statement, may distrust "
    "student teams, and may hesitate to expose local grievances under a person's name; the platform verifies neither that a poster is a real organisation nor that a problem "
    "is real, because moderation looks for abuse, not truth. Student participation may be limited and uneven because of competing coursework, lack of credit or recognition "
    "and uncertainty about being chosen, and teams may dissolve once a proposal is approved. Volunteer experts review without pay, so slow or inconsistent reviews can "
    "stall the whole workflow, and no calibration of reviewers exists yet."
)
LIM_3 = (
    "Engagement after approval is a further risk: without notifications or progress tracking the workflow ends at the approval decision. Digital literacy and language "
    "barriers (an English-only interface and abuse lexicon) may exclude communities with limited devices or connectivity, and the detector is weaker for non-English text. "
    "Held items cost administrator time, and at low abuse prevalence most of them would be false alarms (Section IV). Finally, handling names, e-mail addresses and direct "
    "messages creates privacy and data-protection obligations that must be settled with the host institution before real users are admitted."
)
LIM_4 = (
    "The pilot protocol prepared for the platform foresees about eight weeks with a few partner organisations, student teams and a small panel of experts (planning "
    "assumptions, not results). It would collect the counts of Table V from the aggregate analytics, System Usability Scale scores with confidence intervals, and short "
    "optional interviews on drop-out and adoption barriers, and would report denominators with every figure. A pilot of roughly thirty users supports descriptive "
    "reporting, not claims of general effectiveness."
)
''' + s[b:]
rep("    p2 = strip_ids(copy.deepcopy(B[100])); set_text(p2, LIM_2)\n    sp2 = strip_ids(copy.deepcopy(B[99]))\n    for el in (lh, sp, p1, p2, sp2):",
    "    p2 = strip_ids(copy.deepcopy(B[100])); set_text(p2, LIM_2)\n    p3 = strip_ids(copy.deepcopy(B[100])); set_text(p3, LIM_3)\n    p4 = strip_ids(copy.deepcopy(B[100])); set_text(p4, LIM_4)\n    sp2 = strip_ids(copy.deepcopy(B[99]))\n    for el in (lh, sp, p1, p2, p3, p4, sp2):")

# ---- tables: mean ± SD / confidence intervals on two lines inside the cell ----
rep('            runs[0].find(q("t")).text = val\n            runs[0].find(q("t")).set("{%s}space" % XML, "preserve")',
    '            parts = val.split("¦")\n            runs[0].find(q("t")).text = parts[0]\n            runs[0].find(q("t")).set("{%s}space" % XML, "preserve")\n            for extra_line in parts[1:]:\n                etree.SubElement(runs[0], q("br"))\n                tt = etree.SubElement(runs[0], q("t")); tt.text = extra_line; tt.set("{%s}space" % XML, "preserve")')
rep('    get = lambda s, m: float(next(r for r in rows if r["system"] == s and r["metric"] == m)["mean"])',
    '    cell = lambda s, m: (lambda r: "%.3f¦±%.3f" % (float(r["mean"]), float(r["sd"])))(next(r for r in rows if r["system"] == s and r["metric"] == m))')
rep('[[lab] + ["%.3f" % get(s, m) for m in metrics] for s, lab in systems], [1292, 800, 800, 800, 800]', '[[lab] + [cell(s, m) for m in metrics] for s, lab in systems], [1092, 850, 850, 850, 850]')
rep('''    pct = lambda x: "%.1f%%" % (100 * x)''', '''    pct = lambda x: "%.1f%%" % (100 * x)
    ci = lambda v, c: "%s¦[%.1f, %.1f]" % (pct(v), 100 * c[0], 100 * c[1])''')
rep('["Precision", pct(d["precision"]), pct(b["precision"])], ["Recall", pct(d["recall"]), pct(b["recall"])], ["F1", "%.3f" % d["f1"], "%.3f" % b["f1"]],\n            ["Accuracy", pct(d["accuracy"]), pct(b["accuracy"])]]',
    '["Precision", ci(d["precision"], d["precision_ci"]), ci(b["precision"], b["precision_ci"])], ["Recall", ci(d["recall"], d["recall_ci"]), ci(b["recall"], b["recall_ci"])],\n            ["F1", "%.3f" % d["f1"], "%.3f" % b["f1"]], ["Accuracy", ci(d["accuracy"], d["accuracy_ci"]), ci(b["accuracy"], b["accuracy_ci"])]]')
rep('["Metric", "Scoring detector (0.40)", "Keyword blocklist"], rows, [1092, 1800, 1600]', '["Metric", "Scoring detector (0.40)", "Keyword blocklist"], rows, [900, 1796, 1796]')
rep('        g = lambda s: "%.1f" % float(next(r for r in rows if int(r["n_docs"]) == n and r["system"] == s)["mean_ms"])',
    '        g = lambda s: (lambda r: "%.1f¦±%.1f" % (float(r["mean_ms"]), float(r["sd_between_runs_ms"])))(next(r for r in rows if int(r["n_docs"]) == n and r["system"] == s))')

# ---- typo in the author block (space before the comma); text only ----
rep("    # ---- introduction ----", '''    for t in B[2].iter(q("t")):                          # "Coimbatore , India" -> "Coimbatore, India" (typographical error in the accepted version)
        if t.text and "Coimbatore , India" in t.text:
            t.text = t.text.replace("Coimbatore , India", "Coimbatore, India")

    # ---- introduction ----''')
p.write_text(s, encoding="utf-8")
print("patched OK")
