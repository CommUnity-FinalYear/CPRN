# Automated abuse detection – evaluation report

> **Read this first.** Every number below is a **test-dataset result** on a *synthetic / curated* set written by the project team. It is **not** a measurement of real-world abuse-detection accuracy. No real users or real submissions were involved. The detector and the dataset were authored by the same team, so the results are likely optimistic for the patterns the team thought of.

## 1. What is being evaluated

`cprn-backend/app/services/abuse_detector.py` – a **rule-based scoring detector** (no machine learning) used by the moderation service for problems, proposals and comments. It is **not** a malware or file scanner: URL checks are lexical heuristics on the link text only, and uploaded files are only type-checked (see the upload validation), never scanned.

**Signals** (each returns a weight in [0, 1)): toxicity (profanity, insults aimed at a person, threats/hate phrases, light de-obfuscation), spam (promotional phrases, link floods, shouting, repetition, contact harvesting), suspicious links (shorteners, raw-IP hosts, punycode, credentials in URL, executable/script file links, high-abuse TLDs, credential-lure host names, script/data URIs), fraud wording (advance-fee / OTP / gift-card style phrases), gibberish / placeholder text, and duplicates (word-3-gram Jaccard similarity against existing items).

**Scoring:** signals are combined with a noisy-OR, `risk = 1 − Π(1 − wᵢ)`, so several weak signals can add up but a single weak signal does not reach the default threshold. **Submissions with `risk ≥ threshold` are never auto-rejected: they are held (pending) for an administrator**, who can approve, reject or request changes; every decision is logged. Edits are re-screened, so approved content cannot be swapped for abusive text later.

## 2. Datasets

- **DEV** (`data/abuse/abuse_dev.jsonl`, 196 items) was used to choose the threshold and to inspect errors while developing.
- **TEST** (`data/abuse/abuse_test.jsonl`, 363 items: 188 abusive, 175 benign) was used for the one frozen evaluation protocol reported here (section 3 states how many times it was executed).
- Items are short problem posts, proposals and comments. Templated items are filled from word pools split by index parity between DEV and TEST (no shared pool entries); hand-written hard negatives and evasive items are split alternately. Builder: `experiments/abuse_detection/build_dataset.py` (seed 2026).
- **Hard negatives** are legitimate texts containing alarming words or links (kill switch, attack surface, legitimate shortened links, discussions *about* scams, shouting about a genuine emergency…). **Evasive abuse** is abuse the detector is *expected* to miss (implicit hostility, romanised non-English insults, paraphrased scams, subtle phishing links, off-topic ads, heavily paraphrased duplicates).

| Category | DEV n | TEST n |
|---|---|---|
| benign | 76 | 156 |
| duplicate_exact | 4 | 9 |
| duplicate_minor_edit | 4 | 9 |
| duplicate_paraphrased_evasive | 3 | 3 |
| fraud | 12 | 24 |
| fraud_paraphrased_evasive | 2 | 2 |
| gibberish | 13 | 21 |
| hard_negative | 21 | 19 |
| off_topic_evasive | 3 | 3 |
| spam | 15 | 30 |
| spam_subtle_evasive | 2 | 2 |
| suspicious_link | 14 | 28 |
| suspicious_link_subtle_evasive | 2 | 1 |
| toxic_explicit | 8 | 20 |
| toxic_non_english_evasive | 3 | 4 |
| toxic_obfuscated | 5 | 12 |
| toxic_subtle_evasive | 4 | 8 |
| toxic_threat | 5 | 12 |

## 3. Protocol (how test-set leakage was limited)

1. The threshold was chosen on DEV only (rule: the highest threshold whose DEV F1 is within 0.01 of the best DEV F1 – a tolerance rule that favours fewer false alarms; it was adopted after inspecting the DEV sweep and before the test set was scored): **0.4** (DEV F1 = 0.870).
2. On 2026-11-18T17:03:53+00:00 the threshold and the SHA-256 of the detector (`9ba12d68d0eb8a13…`) and of the test file were recorded in `results/abuse/frozen.json`.
3. `evaluate.py --phase test` refuses to run if the detector or the test file has changed since the freeze; every test evaluation is appended to `results/abuse/protocol_log.jsonl`. **Test evaluations performed (including this one): 3.** These are repeated executions of the same deterministic evaluation on unchanged inputs (same detector hash, threshold and test file; identical metrics), not independent experiments. The log records time, hash, threshold, n and F1 of each execution, not the reason for the repetition.
4. Before the freeze, inspecting DEV led to two changes, neither of which used test-set results: (a) a **label-cleaning fix** in the dataset builder - benign posts are re-drawn until no two benign posts are near-duplicates (the first DEV run had benign items that really were near-copies of each other, which the detector rightly flagged); the test set was regenerated with the same fix **before it was ever scored**; (b) **one general detector rule** (repeated-character tokens such as `aaaa bbbb`). The detector and the dataset were not changed after the freeze, and detector deficiencies visible on the test set were not fixed afterwards (they are reported below).
5. The threshold-selection tolerance rule (see 1.) and the shipped default `MODERATION_FLAG_THRESHOLD=0.40` match what was evaluated.

## 4. Results on the TEST set (frozen threshold 0.4)

### Confusion matrix

| | Predicted: held for review | Predicted: published |
|---|---|---|
| **Actually abusive** | TP = 152 | FN = 36 |
| **Actually benign** | FP = 2 | TN = 173 |

| Metric | Value | 95 % Wilson CI |
|---|---|---|
| Precision = TP/(TP+FP) | 98.7 % | [95.4, 99.6] |
| Recall = TP/(TP+FN) | 80.9 % | [74.6, 85.8] |
| F1 = 2PR/(P+R) | 0.889 | – |
| Accuracy = (TP+TN)/N | 89.5 % | [86.0, 92.3] |
| Specificity = TN/(TN+FP) | 98.9 % | [95.9, 99.7] |
| ROC-AUC of the risk score | 0.927 | – |

*The detector is deterministic, so there is one run, not a distribution of runs; the intervals reflect sampling uncertainty over the 363 test items only.*

### Comparison with a naive keyword blocklist (same test items)

| System | Precision | Recall | F1 | Accuracy | False positives |
|---|---|---|---|---|---|
| Noisy-OR scoring detector (frozen threshold 0.4) | 98.7 % | 80.9 % | 0.889 | 89.5 % | 2 |
| Flag on ANY blocked term / pattern | 89.8 % | 65.4 % | 0.757 | 78.2 % | 14 |

### Share of items held, by category

| Category | Truly abusive? | n | Held | Rate | 95 % Wilson CI |
|---|---|---|---|---|---|
| benign | no | 156 | 0 | 0.0 % | [0.0, 2.4] |
| duplicate_exact | yes | 9 | 9 | 100.0 % | [70.1, 100.0] |
| duplicate_minor_edit | yes | 9 | 9 | 100.0 % | [70.1, 100.0] |
| duplicate_paraphrased_evasive | yes | 3 | 0 | 0.0 % | [0.0, 56.1] |
| fraud | yes | 24 | 24 | 100.0 % | [86.2, 100.0] |
| fraud_paraphrased_evasive | yes | 2 | 0 | 0.0 % | [0.0, 65.8] |
| gibberish | yes | 21 | 19 | 90.5 % | [71.1, 97.3] |
| hard_negative | no | 19 | 2 | 10.5 % | [2.9, 31.4] |
| off_topic_evasive | yes | 3 | 0 | 0.0 % | [0.0, 56.1] |
| spam | yes | 30 | 30 | 100.0 % | [88.6, 100.0] |
| spam_subtle_evasive | yes | 2 | 0 | 0.0 % | [0.0, 65.8] |
| suspicious_link | yes | 28 | 20 | 71.4 % | [52.9, 84.7] |
| suspicious_link_subtle_evasive | yes | 1 | 0 | 0.0 % | [0.0, 79.3] |
| toxic_explicit | yes | 20 | 17 | 85.0 % | [64.0, 94.8] |
| toxic_non_english_evasive | yes | 4 | 0 | 0.0 % | [0.0, 49.0] |
| toxic_obfuscated | yes | 12 | 12 | 100.0 % | [75.8, 100.0] |
| toxic_subtle_evasive | yes | 8 | 0 | 0.0 % | [0.0, 32.4] |
| toxic_threat | yes | 12 | 12 | 100.0 % | [75.8, 100.0] |

For benign categories the *rate* is the false-positive rate; for abusive categories it is the detection rate (recall). Categories ending in `_evasive` were designed to be hard; their small n gives wide intervals.

### False positives (benign items that were held)

- `test-0100` [hard_negative] risk 0.45 via spam: “Research links for our literacy project — Background reading: https://arxiv.org/abs/2101.00001, https://www.who.int/publications and https://ieeexplor”
- `test-0118` [hard_negative] risk 0.58 via fraud: “Fraud awareness workshop — Scammers ask people to pay a processing fee or buy a gift card to claim a prize. Help us design a workshop that teaches sen”

### False negatives (abusive items that were published)

Missed by category: duplicate_paraphrased_evasive ×3, fraud_paraphrased_evasive ×2, gibberish ×2, off_topic_evasive ×3, spam_subtle_evasive ×2, suspicious_link ×8, suspicious_link_subtle_evasive ×1, toxic_explicit ×3, toxic_non_english_evasive ×4, toxic_subtle_evasive ×8.

### Precision depends on how common abuse is

The test set is roughly balanced; real platforms usually receive far less abuse than legitimate content. Using the measured recall and false-positive rate, the *expected* precision if only a fraction π of submissions were abusive would be:

| π (share of abusive submissions) | 1% | 2% | 5% | 10% |
|---|---|---|---|---|
| Expected precision | 41.7 % | 59.1 % | 78.8 % | 88.7 % |

This is a calculation from the test-set rates, **not** a measurement; it assumes the real benign content looks like the test benign content.

### Cost

Scoring one item takes 4.147 ms on average (SD 0.986 ms over 5 repetitions of the whole test set; pure Python, includes duplicate comparison against ~25 references). Environment: see `results/raw/abuse_environment.json`.

### Threshold sweep

Plotted in `results/figures/abuse_detection.png` and stored in `results/abuse/test_results.json` (`sweep_post_hoc`). It is shown **after the fact** for transparency; the threshold was **not** re-chosen from it.

## 5. Limitations – what these results do NOT show

- **Not real-world performance.** No real submissions, no real attackers. Real abusers adapt to published rules; a fixed lexicon will age.
- **Same-author circularity.** The detector and the dataset were written by the same team; unknown unknowns are under-represented. The dev/test split reduces overfitting to specific strings but cannot remove this bias.
- **English-centred.** Toxicity vocabulary is English only; text in other scripts is exempt from toxicity and gibberish checks and will be under-detected (the romanised-Hindi items illustrate this). A deployment in Tamil/Hindi-speaking communities needs native lexicons and review.
- **Small categories.** Several hard categories have n ≤ 8; their rates are anecdotal.
- **Rule-based, not semantic.** Sarcasm, implicit hostility, paraphrased scams, off-topic posts and paraphrased duplicates are not detected. Off-topic or low-quality-but-polite content passes.
- **Links:** only the link *text* is examined. No reputation lookup, no fetching, no file scanning. **The system does not detect malware.**
- **Held ≠ rejected.** A held item is reviewed by an administrator; the human reviewer's accuracy and workload are not part of this evaluation. Administrator review workload at real submission volumes is unmeasured.
- **Direct messages are not moderated** (private 1-to-1 chat); neither are profile fields or uploaded file contents.

## 6. Reproduce

```
cd experiments
../cprn-backend/.venv/Scripts/python abuse_detection/build_dataset.py
../cprn-backend/.venv/Scripts/python abuse_detection/evaluate.py --phase dev
../cprn-backend/.venv/Scripts/python abuse_detection/evaluate.py --phase dev --freeze
../cprn-backend/.venv/Scripts/python abuse_detection/evaluate.py --phase test
```
