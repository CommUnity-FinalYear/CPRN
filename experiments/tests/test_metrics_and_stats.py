"""Unit tests for the experiment code itself (metric definitions and statistics), run with:
    cprn-backend/.venv/Scripts/python -m pytest experiments/tests -q
Known-answer tests: if these pass, the numbers in the reports are computed with the documented formulas."""
import math
import pathlib
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "retrieval"))
sys.path.insert(0, str(HERE.parent / "abuse_detection"))

from common import stats  # noqa: E402
from run_retrieval import K, ideal_dcg, metrics  # noqa: E402
from generate_dataset import generate  # noqa: E402


# ───────────────────────────── retrieval metrics ─────────────────────────────

def test_perfect_ranking():
    m = metrics(["a"] * 5 + ["b"] * 5, ["c"] * 10, "a", "c", n_relevant=5)
    assert m["precision@5"] == 1.0 and m["recall@10"] == 1.0 and m["mrr"] == 1.0 and m["map@10"] == 1.0


def test_known_values_one_relevant_at_rank_3():
    m = metrics(["x", "x", "a", "x"], ["c"] * 4, "a", "c", n_relevant=4)
    assert m["mrr"] == pytest.approx(1 / 3)
    assert m["precision@5"] == pytest.approx(1 / 5)
    assert m["recall@10"] == pytest.approx(1 / 4)
    assert m["map@10"] == pytest.approx((1 / 3) / 4)          # AP = (precision at the hit) / min(R, K)
    assert m["returned"] == 4 and m["zero_result"] == 0


def test_empty_result_list():
    m = metrics([], [], "a", "c", n_relevant=5)
    assert m["mrr"] == 0 and m["recall@10"] == 0 and m["zero_result"] == 1 and m["returned"] == 0


def test_ndcg_is_one_for_the_ideal_ordering_and_lower_otherwise():
    n_topic, n_cat_other = 3, 20
    idcg = ideal_dcg(n_topic, n_cat_other)
    ideal = metrics(["a"] * 3 + ["o"] * 7, ["c"] * 10, "a", "c", n_topic)["ndcg@10"] / idcg
    worse = metrics(["o"] * 7 + ["a"] * 3, ["c"] * 10, "a", "c", n_topic)["ndcg@10"] / idcg
    assert ideal == pytest.approx(1.0) and 0 < worse < ideal


def test_ndcg_hand_computed():
    # grades [2, 0, 1]  -> DCG = 3/log2(2) + 0 + 1/log2(4) = 3.5 ; ideal [2,1,...]
    m = metrics(["a", "z", "o"], ["c", "q", "c"], "a", "c", n_relevant=1)
    assert m["ndcg@10"] == pytest.approx(3 / math.log2(2) + 1 / math.log2(4))


def test_precision_at_10_counts_only_top_10():
    m = metrics(["a"] * 10, ["c"] * 10, "a", "c", n_relevant=50)
    assert m["precision@10"] == 1.0 and m["recall@10"] == pytest.approx(10 / 50) and m["map@10"] == pytest.approx(1.0)


# ───────────────────────────── generator ─────────────────────────────

def test_generator_is_deterministic_and_seeds_differ():
    a, b, c = generate(7), generate(7), generate(8)
    assert a == b and a != c


def test_generator_shape():
    ds = generate(3)
    assert ds["n_docs"] == 400 and ds["n_queries"] == 135 and ds["n_topics"] == 45
    assert len({d["id"] for d in ds["docs"]}) == 400
    per_topic = {}
    for d in ds["docs"]:
        per_topic[d["topic"]] = per_topic.get(d["topic"], 0) + 1
    assert min(per_topic.values()) >= 8 and len(per_topic) == 45


# ───────────────────────────── statistics ─────────────────────────────

def test_summary_matches_textbook_t_interval():
    # n=5, mean=3, sd=sqrt(2.5)=1.5811 ; t(0.975, 4)=2.7764 -> half-width 1.9632
    s = stats.summarize([1, 2, 3, 4, 5])
    assert s["mean"] == 3 and s["sd"] == pytest.approx(math.sqrt(2.5))
    assert s["ci_low"] == pytest.approx(3 - 2.7764451 * math.sqrt(2.5) / math.sqrt(5), rel=1e-5)
    assert s["ci_high"] == pytest.approx(3 + 2.7764451 * math.sqrt(2.5) / math.sqrt(5), rel=1e-5)


def test_wilson_interval_known_value():
    lo, hi = stats.wilson(8, 10)                     # standard textbook example: (0.4902, 0.9433)
    assert lo == pytest.approx(0.4902, abs=1e-3) and hi == pytest.approx(0.9433, abs=1e-3)
    assert stats.wilson(0, 10)[0] == pytest.approx(0.0, abs=1e-12) and stats.wilson(10, 10)[1] == pytest.approx(1.0, abs=1e-12)


def test_holm_adjustment():
    adj = stats.holm([0.01, 0.04, 0.03])             # sorted: .01*3=.03, .03*2=.06, .04*1 -> max(.06,.04)=.06
    assert adj == pytest.approx([0.03, 0.06, 0.06])


def test_paired_comparison_detects_a_consistent_improvement_and_no_difference():
    a = [0.60, 0.62, 0.65, 0.61, 0.63, 0.64, 0.66, 0.62]
    b = [x - 0.05 - (i % 3) * 0.004 for i, x in enumerate(a)]
    r = stats.paired_comparison(a, b)
    assert r["mean_diff"] > 0.04 and r["p_t"] < 0.001 and r["ci_low"] > 0 and r["d_z"] > 1
    same = stats.paired_comparison(a, a)
    assert same["mean_diff"] == 0 and same["p_t"] == 1.0


def test_summary_handles_tiny_samples():
    assert stats.summarize([])["n"] == 0
    one = stats.summarize([0.5])
    assert one["mean"] == 0.5 and math.isnan(one["sd"])
