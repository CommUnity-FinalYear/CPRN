"""Draw the five figures of the final DOCX manuscript at the exact printed width of the figures they replace.

Data come ONLY from experiments/results (tables/*.csv, abuse/test_results.json); nothing is typed in by hand.
Fig. 1 and Fig. 2 are diagrams of the implemented system only (every box corresponds to code that exists and is tested).

    python make_paper_figures.py            # -> experiments/results/figures/paper/fig{1..5}.png
"""
from __future__ import annotations

import csv
import json
import pathlib
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
RES = HERE.parent / "results"
OUT = RES / "figures" / "paper"
OUT.mkdir(parents=True, exist_ok=True)

INK, INK2, GRID = "#0b0b0b", "#52514e", "#d9d8d3"
BLUE, ORANGE, AQUA, VIOLET, GREEN = "#2a78d6", "#eb6834", "#1baf7a", "#6250d6", "#008300"
DPI = 400
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 6.5, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.linewidth": 0.5, "xtick.major.width": 0.5, "ytick.major.width": 0.5})


def box(ax, x, y, w, h, text, fc, tc="white", fs=4.6, bold=False, ec="none", lw=0.4, r=1.0, wrap=0):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}", fc=fc, ec=ec, lw=lw))
    if wrap:
        text = "\n".join(textwrap.wrap(text, wrap))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", color=tc, fontsize=fs, fontweight="bold" if bold else "normal", linespacing=1.05)


def arrow(ax, x0, y0, x1, y1, color=INK2):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="-|>", color=color, lw=0.7, mutation_scale=4.5, shrinkA=0, shrinkB=0))


# ───────────────── Fig. 1 : feature map (2.49 x 1.30 in) ─────────────────
def fig1() -> None:
    fig = plt.figure(figsize=(2.49, 1.30))
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 100); ax.set_ylim(0, 52.2); ax.axis("off")
    cx, cy = 50, 26
    nodes = [("Problem Posting\n(screened)", 50, 45.0, BLUE, "white"), ("Student Teams\n& Proposals", 17, 33, "#bfe0f5", INK),
             ("Relevance-Ranked\nSearch", 17, 8.0, "#f6c945", INK), ("Expert Review\n& Feedback", 83, 33, "#4aa02c", "white"),
             ("Abuse Detection\n& Moderation", 83, 8.0, VIOLET, "white")]
    for text, x, y, fc, tc in nodes:
        ax.plot([cx, x], [cy, y], color=fc if fc != "#bfe0f5" else "#8ec5e8", lw=1.1, zorder=1, solid_capstyle="round")
    for text, x, y, fc, tc in nodes:
        box(ax, x - 17, y - 5.6, 34, 11.2, text, fc, tc, fs=5.6, r=1.6)
    box(ax, cx - 14, cy - 7.5, 28, 15, "CommUnity\nFeatures", "#ff7f0e", INK, fs=7.2, bold=True, r=1.8)
    fig.savefig(OUT / "fig1.png", dpi=DPI, facecolor="white")
    plt.close(fig)


# ───────────────── Fig. 2 : architecture (3.38 x 2.03 in) ─────────────────
def fig2() -> None:
    fig = plt.figure(figsize=(3.38, 2.03))
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 100); ax.set_ylim(0, 60.1); ax.axis("off")
    box(ax, 12, 51.0, 76, 8.6, "", "#f2f2f0", ec="#bdbcb6")
    ax.text(50, 55.3, "PostgreSQL database: problems, proposals, reviews,\nmoderation log, full-text search index", ha="center", va="center", fontsize=4.9, color=INK, linespacing=1.1)
    cols = [("User Input", ["Community member", "Student, expert, admin", "Register & login"], "#f3f1fb"),
            ("Problem Management", ["Problem submission", "Abuse screening", "Ranked search"], "#eaf1fb"),
            ("Teams & Proposals", ["Team creation", "Structured proposal", "Revision"], "#f1eef8"),
            ("Expert Review", ["Scoring (4 criteria)", "Written feedback", "Review decision"], "#fdf3e4"),
            ("Response Output", ["Problem feed", "Review queue", "Admin console"], "#eef3ee")]
    x0, w, gap = 0.8, 16.4, 4.2
    ytop, ybot = 48.2, 12.0
    bh = 7.7
    for i, (head, items, bg) in enumerate(cols):
        x = x0 + i * (w + gap)
        box(ax, x, ybot, w, ytop - ybot, "", bg, ec="#c9c8c2", r=1.4)
        ax.text(x + w / 2, ytop - 3.4, "\n".join(textwrap.wrap(head, 13)), ha="center", va="center", fontsize=4.8, fontweight="bold", color=INK, linespacing=1.05)
        fills = [[VIOLET, ORANGE, GREEN], [GREEN, BLUE, ORANGE], [BLUE, ORANGE, GREEN], [ORANGE, GREEN, BLUE], [GREEN, BLUE, ORANGE]][i]
        for j, it in enumerate(items):
            by = ytop - 10.8 - bh - j * (bh + 0.9)
            box(ax, x + 1.0, by, w - 2.0, bh, it, fills[j], fs=4.5, wrap=14, r=0.7)
        if i < len(cols) - 1:
            arrow(ax, x + w + 0.3, 28.5, x + w + gap - 0.3, 28.5)
    arrow(ax, 29.6, 51.0, 29.6, ytop + 0.3)                  # database -> problem management
    box(ax, 22, 0.8, 56, 9.8, "", "#eaf5ee", ec="#9fcfb0", r=1.4)
    ax.text(50, 8.3, "Moderation & Administration", ha="center", va="center", fontsize=5.1, fontweight="bold", color=INK)
    for k, t in enumerate(["Held, not rejected", "Admin queue", "Audit log"]):
        box(ax, 23.6 + k * 17.9, 1.6, 17.0, 4.8, t, [VIOLET, BLUE, GREEN][k], fs=4.5, r=0.7)
    arrow(ax, 29.6, ybot - 0.2, 29.6, 10.8)                  # problem management -> moderation
    arrow(ax, 78.3, 5.7, 91.4, ybot - 0.2)                   # moderation -> output
    ax.text(90.5, 6.2, "decisions &\nstatus", ha="center", va="center", fontsize=4.3, color=INK2, linespacing=1.05)
    fig.savefig(OUT / "fig2.png", dpi=DPI, facecolor="white")
    plt.close(fig)


def style(ax, ylabel):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_ylabel(ylabel, fontsize=6.6)
    ax.yaxis.grid(True, color=GRID, lw=0.4); ax.set_axisbelow(True)
    ax.tick_params(labelsize=6.0, length=2)


# ───────────────── Fig. 3 : retrieval (3.38 x 2.16 in) ─────────────────
def fig3() -> None:
    rows = list(csv.DictReader(open(RES / "tables" / "retrieval_summary.csv", encoding="utf-8")))
    get = lambda s, m: next(r for r in rows if r["system"] == s and r["metric"] == m)
    resolved = [("B1_keyword", "B1\nkeyword"), ("B1c_keyword+category", "B1c\nkeyword\n+ cat."), ("B2_category", "B2\ncategory"),
                ("P_ranked", "P\nranked"), ("Pc_ranked+category", "Pc\nranked\n+ cat.")]
    fig, ax = plt.subplots(figsize=(3.38, 2.16))
    fig.subplots_adjust(left=0.14, right=0.99, top=0.86, bottom=0.26)
    xs = range(len(resolved)); bw = 0.36
    for k, (metric, color, hatch, lab) in enumerate((("precision@5", BLUE, "", "Precision@5"), ("ndcg@10", ORANGE, "////", "nDCG@10"))):
        vals = [float(get(s, metric)["mean"]) for s, _ in resolved]
        lo = [float(get(s, metric)["ci_low"]) for s, _ in resolved]; hi = [float(get(s, metric)["ci_high"]) for s, _ in resolved]
        pos = [x + (k - 0.5) * bw for x in xs]
        ax.bar(pos, vals, bw - 0.03, color=color, hatch=hatch, edgecolor="white" if not hatch else "#fbe3d8", lw=0.3, label=lab, zorder=2)
        ax.errorbar(pos, vals, yerr=[[v - l for v, l in zip(vals, lo)], [h - v for v, h in zip(vals, hi)]], fmt="none", ecolor=INK, elinewidth=0.5, capsize=1.2, zorder=3)
        if k == 0:
            for p, v in zip(pos, vals):
                ax.text(p, v + 0.035, f"{v:.2f}", ha="center", va="bottom", fontsize=5.6, color=INK)
    ax.set_xticks(list(xs)); ax.set_xticklabels([l for _, l in resolved], fontsize=5.6)
    ax.set_ylim(0, 1.05); style(ax, "score (mean of 30 runs)")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, frameon=False, fontsize=6.2, handlelength=1.2, columnspacing=1.5)
    fig.savefig(OUT / "fig3.png", dpi=DPI, facecolor="white")
    plt.close(fig)


# ───────────────── Fig. 4 : abuse detection (3.38 x 2.32 in) ─────────────────
def fig4() -> None:
    r = json.load(open(RES / "abuse" / "test_results.json", encoding="utf-8"))
    det, bl = r["metrics"], r["blocklist_baseline"]
    metrics = [("precision", "Precision"), ("recall", "Recall"), ("f1", "F1"), ("accuracy", "Accuracy")]
    fig, ax = plt.subplots(figsize=(3.38, 2.32))
    fig.subplots_adjust(left=0.14, right=0.99, top=0.87, bottom=0.12)
    bw = 0.36
    for k, (src, color, hatch, lab) in enumerate(((det, BLUE, "", "Scoring detector (0.40)"), (bl, ORANGE, "////", "Any-keyword blocklist"))):
        vals = [src[m] for m, _ in metrics]
        pos = [i + (k - 0.5) * bw for i in range(len(metrics))]
        ax.bar(pos, vals, bw - 0.03, color=color, hatch=hatch, edgecolor="white" if not hatch else "#fbe3d8", lw=0.3, label=lab, zorder=2)
        for p, v in zip(pos, vals):
            ax.text(p, v + 0.015, f"{v:.3f}", ha="center", va="bottom", fontsize=5.4, color=INK)
    ax.set_xticks(range(len(metrics))); ax.set_xticklabels([n for _, n in metrics], fontsize=6.2)
    ax.set_ylim(0, 1.1); style(ax, "score on the synthetic test set (n = 363)")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, frameon=False, fontsize=6.0, handlelength=1.2, columnspacing=1.0)
    fig.savefig(OUT / "fig4.png", dpi=DPI, facecolor="white")
    plt.close(fig)


# ───────────────── Fig. 5 : latency (3.38 x 2.14 in) ─────────────────
def fig5() -> None:
    rows = list(csv.DictReader(open(RES / "tables" / "latency_get.csv", encoding="utf-8")))
    fig, ax = plt.subplots(figsize=(3.38, 2.14))
    fig.subplots_adjust(left=0.14, right=0.78, top=0.96, bottom=0.18)
    series = (("P_ranked", "P ranked", BLUE, "o", "-"), ("B1_keyword", "B1 keyword", ORANGE, "s", "--"), ("B2_category", "B2 category", AQUA, "^", ":"))
    for sid, lab, color, mk, ls in series:
        pts = sorted((r for r in rows if r["system"] == sid), key=lambda r: int(r["n_docs"]))
        x = [int(p["n_docs"]) for p in pts]; y = [float(p["mean_ms"]) for p in pts]
        lo = [float(p["ci_low"]) for p in pts]; hi = [float(p["ci_high"]) for p in pts]
        ax.errorbar(x, y, yerr=[[a - b for a, b in zip(y, lo)], [b - a for a, b in zip(y, hi)]], color=color, marker=mk, ms=3.4, lw=1.0, ls=ls, capsize=1.5, elinewidth=0.6, label=lab, zorder=3)
        ax.text(x[-1] * 1.12, y[-1], f"{lab}\n{y[-1]:.1f} ms", va="center", ha="left", fontsize=5.6, color=INK)
    ax.set_ylim(0, 130); ax.set_xscale("log"); ax.set_xticks([100, 1000, 5000]); ax.set_xticklabels(["100", "1000", "5000"])
    ax.minorticks_off(); ax.set_xlim(70, 6500)
    ax.set_xlabel("problems in the database", fontsize=6.6); style(ax, "mean response time (ms)")
    fig.savefig(OUT / "fig5.png", dpi=DPI, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    fig1(); fig2(); fig3(); fig4(); fig5()
    print("wrote", sorted(p.name for p in OUT.glob("fig*.png")))
