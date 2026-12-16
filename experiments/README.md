# CommUnity – reproducible experiments

This directory replaces the unsupported "Tables I–V" of the original manuscript with **measurements that can be repeated**. Three kinds of evidence exist, and they are never mixed:

| Evidence type | What it is | Where |
|---|---|---|
| **Controlled software test results** | Real code run against a real PostgreSQL, with checks of correctness (146 backend tests = 36 unit + 110 integration; 13 unit tests of the evaluation code; 25 end-to-end HTTP checks) | `cprn-backend/tests`, `experiments/tests`, `cprn-backend/scripts/e2e_smoke.py` |
| **Synthetic-dataset results** | Retrieval quality and abuse-detection accuracy on data **generated or written by the project team** (seeded, documented, public in this folder) | `retrieval/`, `abuse_detection/`, `results/` |
| **Real-world pilot results** | **None exist.** No pilot has taken place and no real user has used the system. Infrastructure for one is in `../PILOT_DEPLOYMENT.md`. | – |

## 1. What replaced which table

| Original table | Problem found | Replacement (all measured) |
|---|---|---|
| I – "Semantic retrieval" (accuracy 88→97 %) | No relevance labels, no ranking, no semantic component existed; nothing in the repository produced the numbers | `results/retrieval_results.md` – Precision@5, Recall@10, MRR, MAP@10, nDCG@10 for 5 systems, 30 independent runs |
| II – "Expert validation" (accuracy vs number of experts) | There was no expert workflow and "validation accuracy" had no ground truth | **Not replaced by a performance number.** The workflow now exists (correctness tests only). Expert-review *quality* needs real experts; marked pending |
| III – "Adaptive recommendation" (3–12 results) | No adaptive mechanism exists; "completeness/accuracy" undefined | Removed. Recommendation is future work |
| IV – "Response time" (retrieval + "generation") | "Generation" does not exist | `results/latency_results.md` – retrieval latency over HTTP at three corpus sizes, and the cost of abuse detection |
| V – "Interaction performance" incl. user satisfaction | No users; no questionnaire | Removed. A SUS questionnaire is built and ready; **no responses exist** |
| (new) | Reviewer comment 4 | `abuse_detection_report.md` – confusion matrix, precision, recall, F1, accuracy |

## 2. Reproduce everything

Prerequisites: Docker Desktop, Python 3.11, the isolated test database (never any other database):

```bash
cd cprn-backend
python scripts/make_test_env.py                       # random credentials -> .env.community_test (git-ignored)
bash scripts/ct-docker.sh up -d db                    # Postgres 15 on 127.0.0.1:15444, project name community_test
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements-dev.txt -r ../experiments/requirements.txt
```

The experiment scripts refuse to connect to anything except `127.0.0.1:15444` and create their own scratch databases named `community_exp_*`.

```bash
cd ../experiments
PY=../cprn-backend/.venv/Scripts/python

$PY -m pytest tests -q                                # correctness of metric + statistics code (13 known-answer tests)

# Retrieval (≈3 min): 30 seeds -> data/retrieval/seed_XX.json, results/raw/retrieval_per_query.csv
$PY retrieval/run_retrieval.py --runs 30
$PY retrieval/analyze_retrieval.py                    # -> results/retrieval_results.md, tables/, figures/

# Abuse detection: dev -> freeze -> frozen test evaluation (deterministic; every execution is appended to the protocol log)
$PY abuse_detection/build_dataset.py
$PY abuse_detection/evaluate.py --phase dev
$PY abuse_detection/evaluate.py --phase dev --freeze
$PY abuse_detection/evaluate.py --phase test          # -> abuse_detection_report.md

# Latency (≈7 min): starts/stops its own API process on port 18010
$PY latency/run_latency.py --sizes 100,1000,5000 --runs 5
$PY latency/analyze_latency.py                        # -> results/latency_results.md
```

## 3. Datasets

### 3.1 Retrieval – synthetic (`retrieval/generate_dataset.py`)
* 400 problems per run, 45 latent topics (5 per category × 9 categories), 8 vocabulary terms per topic, 135 labelled queries (3 per topic: keywords / question / need-statement).
* **Relevance is the generator's latent topic, not word overlap.** Topics deliberately share vocabulary; documents and queries sample different term subsets; generic filler words, cross-topic distractors (30 % of documents) and independent plural/singular inflections are injected. No synonyms are generated, so no method is credited for semantic understanding it lacks.
* **Real vs synthetic:** 100 % synthetic. There is no real CommUnity corpus or search log.
* **Runs:** 30 independent runs = seeds 1…30 (a fresh corpus each time).

### 3.2 Abuse detection – curated/synthetic (`abuse_detection/build_dataset.py`)
* DEV 196 items (99 abusive / 97 benign) and TEST 363 items (188 abusive / 175 benign), written by the project team; templated parts use pools split by index parity between DEV and TEST. Includes **hard negatives** (legitimate text with alarming words/links) and **evasive abuse** (implicit hostility, romanised non-English insults, paraphrased scams/duplicates, off-topic ads) that the detector is expected to miss.
* Benign posts are rejection-sampled so no two are near-duplicates (clean labels).

### 3.3 Latency – synthetic workload
* Corpora of 100 / 1 000 / 5 000 generated problems. GET: for each corpus size, 5 fresh server starts; each start serves the three systems one after another (P ranked, B1 keyword, B2 category only), with 30 warm-up requests discarded and then 200 measured requests per system (queries drawn at random from a pool of 135). POST (abuse detection ON vs OFF): 5 fresh server starts per condition, 10 warm-up requests discarded (the script uses `WARMUP // 3`) and then 40 measured requests per start. Totals: 25 server starts, 9 000 GET + 400 POST measurements, none with an error status.
* **Overhead of abuse detection** = mean over the 5 runs of (per-run mean POST time with detection ON − per-run mean with detection OFF), with a t-interval (df = 4). Limits: ON always ran before OFF within a run, and the database grew from 1 000 to about 1 500 problems during the POST experiment (about 50 posts per start), so order and growth effects are not separated from the overhead.

## 4. Baselines and systems

| ID | System | Notes |
|---|---|---|
| B1 | keyword | any query word is a case-insensitive substring of title/description/details; newest first |
| B1c | keyword + category | B1 restricted to the selected category |
| B2 | category only | everything in the selected category, newest first; ignores the text |
| P | ranked (proposed) | PostgreSQL full-text search, English stemming, weighted fields (title > category > description > details), OR-of-terms, `ts_rank_cd` order |
| Pc | ranked + category | P restricted to the selected category |

All five run through the **same service function the API uses** (`problem_service.get_problems`), on the same database, with the same data.
For abuse detection the baseline is a **naive keyword blocklist** (flag if any blocked term/pattern occurs).

## 5. Metric definitions

Let a query have R relevant problems (same latent topic) in the corpus and let rel_i ∈ {0,1} mark the relevance of the problem at rank i of the top-K list (K = 10; the position of the first K results).

| Metric | Definition | Input → output |
|---|---|---|
| Precision@k | Σ_{i≤k} rel_i / k (k = 5) | ranked list + labels → [0,1] |
| Recall@10 | Σ_{i≤10} rel_i / R | → [0,1] |
| MRR | 1 / rank of the first relevant result (0 if none in top 10) | → [0,1] |
| MAP@10 | (Σ_{i≤10} P@i · rel_i) / min(R, 10) | → [0,1] |
| nDCG@10 | DCG / ideal DCG, gain 2^g − 1, g = 2 (same topic), 1 (same category, other topic), 0 | → [0,1] |
| Zero-result rate | share of queries returning no problem | → [0,1] |
| Latency (ms) | wall-clock time from sending one HTTP request until the complete response body has been received (JSON parsing happens after the timer stops and is not included) | – |
| TP/FP/TN/FN | held-for-review (risk ≥ threshold) vs actually abusive/benign | – |
| Precision, Recall, F1, Accuracy, Specificity | TP/(TP+FP); TP/(TP+FN); 2PR/(P+R); (TP+TN)/N; TN/(TN+FP) | – |

The first five are verified by hand-computed known-answer unit tests (`tests/test_metrics_and_stats.py`).

## 6. Statistical methodology

* **Unit of independence = one run** (a freshly generated corpus; a freshly started server for latency). Per-query values are averaged within a run first.
* Reported: **mean ± SD across runs** and a **95 % t-interval of the mean** (df = runs − 1; 29 for retrieval, 4 for latency).
* **Paired comparisons** (same seed): paired t-test, Wilcoxon signed-rank, Cohen's d_z, 95 % CI of the difference. Three comparisons were pre-specified (P vs B1, Pc vs B1c, Pc vs B2); **Holm correction** across all comparison × metric tests.
* Abuse detection is **deterministic**: there is one evaluation (executed 3 times with identical output, see §7); uncertainty is the **Wilson 95 % interval** over test items (also per category). No significance tests are claimed.
* **Caution:** because every retrieval run uses the same generator, between-run variance is tiny and d_z values in the tens are artefacts; the meaningful quantity is the mean difference on this controlled data.
* No statistic in these results describes real users.

## 7. Number of runs

| Experiment | Independent runs | Items per run |
|---|---|---|
| Retrieval | 30 (seeds 1–30) | 400 problems, 135 queries, 5 systems |
| Latency | 25 server starts: 5 per corpus size for GET (3 sizes; each start serves the 3 systems in turn) + 5 per condition for POST (ON/OFF) | GET: 30 warm-up discarded + 200 measured per system and start; POST: 10 warm-up discarded + 40 measured per start |
| Abuse detection | 1 deterministic evaluation, executed **3 times** (3 `test_run` entries in `results/abuse/protocol_log.jsonl`, same detector hash/threshold/data, identical metrics) - repetitions, not independent runs | 363 test items |

## 8. Test environment

Recorded automatically in `results/raw/*_environment.json`: CPU model, logical CPUs, RAM, OS, Python and package versions, Docker and PostgreSQL versions, and SHA-256 hashes of the code under test. Dependencies are pinned (`cprn-backend/requirements.txt` is a full lock).

## 9. Integrity safeguards

* The abuse detector's threshold was chosen on DEV only; the detector and the test file were **hash-frozen** before the test set was scored, and `evaluate.py --phase test` refuses to run if they change (`results/abuse/frozen.json`, `protocol_log.jsonl`).
* No result is typed by hand; the Markdown reports are produced by the analysis scripts from raw CSV files.
* Every report starts by stating that the data are synthetic.

## 10. Known limits (see the individual reports)

Synthetic text; English-only toxicity lexicon; same-author circularity for the abuse dataset; one machine; no concurrent load; no real users; no real submissions.
