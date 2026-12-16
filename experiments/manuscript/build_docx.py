"""Apply the revision to a COPY of the accepted manuscript (Research paper.docx) without touching its formatting.

* The original DOCX is only read. Output: "Research paper - REVISED.docx".
* Every rewritten paragraph re-uses the run properties (font, size, bold, superscript citations) of the paragraph it replaces.
* Tables are rebuilt from the original table's own cell XML; figures replace the original images at the same printed width.
* Numbers in tables come from experiments/results (CSV / JSON); numbers in the running text are checked afterwards by
  check_docx_numbers.py against REVISED_MANUSCRIPT.md.

    python build_docx.py
"""
from __future__ import annotations

import copy
import csv
import json
import pathlib
import re
import struct
import sys
import zipfile

from lxml import etree

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
RES = HERE.parent / "results"
SRC = ROOT / "Research paper.docx"
OUT = ROOT / "Research_Paper_FINAL.docx"
FIG = RES / "figures" / "paper"

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
XML = "http://www.w3.org/XML/1998/namespace"
q = lambda t: "{%s}%s" % (W, t)
mq = lambda t: "{%s}%s" % (M, t)
NS = {"w": W, "m": M, "wp": WP, "a": A}

BS = chr(92)

# ───────────────────────────── text content ─────────────────────────────
ABSTRACT = (
    "Many issues affecting local communities go unaddressed because no structured channel connects residents with people who have the skills to solve them. "
    "This paper presents CommUnity, a web platform in which community members post problems, student teams submit structured proposals, and domain experts review them "
    "with written feedback, while automated abuse detection holds suspicious submissions for administrator review. The system is built with Next.js, FastAPI, PostgreSQL "
    "and Docker. We evaluate the parts that can be measured today. On a synthetic corpus of 400 problems and 135 labelled queries, repeated over 30 independent runs, "
    "relevance-ranked search reaches Precision@5 of 0.907 with a category filter, against 0.393 for a keyword baseline with the same filter and 0.200 for category-only "
    "retrieval. The rule-based abuse detector, evaluated on a synthetic, team-written test set of 363 items with a threshold frozen beforehand, obtains precision 98.7%, "
    "recall 80.9% and F1 0.889, but misses implicit hostility, non-English abuse and paraphrased scams. Ranked-search latency is 115.6 ms on average with 5000 synthetic "
    "problems. No real-world pilot or user study has been conducted; the pilot protocol, a usability questionnaire and the metrics still to be collected are described. "
    "Milestone tracking, notifications and learned recommendation are planned extensions."
)
KEYWORDS = ("Collaborative Platform, Team-Based Proposals, Expert Review, Abuse Detection, Relevance-Ranked Search, FastAPI, Community Innovation.")

INTRO_1 = (
    "Web-based collaboration tools let people with shared goals find each other and work together. Such platforms are increasingly used for education, research and "
    "community building, but most are oriented towards professional networking, project management or software development rather than local community problems. "
    "Research on crowdsourcing has studied team formation and recommendation for developers {{1,2}}, task recommendation {{3}}, expertise-based recommendation {{4}} and "
    "trust in task allocation {{5,6}}. These works target crowd-work and software-development settings; they do not provide an end-to-end, moderated workflow in which a "
    "community organisation posts a problem, student teams respond with structured proposals and experts decide. There is therefore a need for platforms that link "
    "communities, students and experts in a structured problem-solving workflow."
)
INTRO_2 = (
    "While existing systems support communication, they lack mechanisms to structure problem submissions, to form student teams around a problem, or to evaluate proposals "
    "in an expert-driven manner, and open platforms must also be protected against abusive or fraudulent content. CommUnity implements the first stages of such a workflow: "
    "problem posting, relevance-ranked search, student teams, structured proposals, expert review with feedback and revision, and administrator moderation supported by "
    "automated abuse detection. Figure 1 shows the main features of the proposed CommUnity system."
)
INTRO_3 = (
    "The contributions of this paper are: (1) the design and implementation of this workflow with role-based authorisation (community member, student, expert, "
    "administrator); (2) a backend-enforced abuse-detection mechanism that holds suspicious submissions for human review instead of rejecting them automatically; "
    "(3) a reproducible evaluation of search and abuse detection on synthetic data, with seeded dataset generators, evaluation scripts and recorded environments; and (4) a "
    "transparent account of the evidence: the evaluation is synthetic, and no real-world pilot, user study or measurement of project outcomes has been carried out."
)

REL_1 = (
    "Munir et al. study developer recommendation and team formation on collaborative crowdsourcing platforms {{1}}, and Akter et al. propose reputation-aware optimal team "
    "formation for collaborative software crowdsourcing {{2}}. Zhao et al. present an adaptive task recommendation framework for spatial crowdsourcing {{3}}, and Zamir et al. "
    "combine pull-request comment analysis with developer profiles to recommend expertise {{4}}. Sghaier and Sahraoui apply cross-task knowledge distillation to "
    "code-review tasks {{7}}."
)
REL_2 = (
    "In CommUnity, teams are formed manually by students and experts are appointed by administrators; automatic team or expert recommendation along the lines of these "
    "works is left for future work."
)
REL_3 = (
    "Abdullah and Tunio propose a trust-based, security-assisted task allocation framework for crowdsourced software development {{5}}; Li et al. present a blockchain-based "
    "interactive trust evaluation for crowdsourcing {{6}}; Yang et al. propose an authentication framework that keeps avatars traceable in the metaverse {{8}}; and Li et al. "
    "propose a federated hierarchical trust scheme for cross-domain industrial IoT {{9}}. These systems address trust among workers, devices or identities. CommUnity takes a "
    "simpler approach: roles that only administrators can grant, e-mail verification, and automated screening of text content with human review."
)
REL_4 = (
    "Gupta et al. combine BERT and YAKE for keyword extraction from sustainability reports {{10}}. CommUnity does not use learned keyword extraction; its search relies on "
    "PostgreSQL full-text search (Section 3.3)."
)

H31 = "3.1. Architecture and Problem Collection"
T31 = (
    "CommUnity consists of a Next.js frontend, a FastAPI backend and a PostgreSQL database, packaged with Docker. The backend exposes a REST API with JWT authentication "
    "(e-mail and password, or Google sign-in) and stores uploaded files on local disk; no Redis or other caching layer is used. Every submission is validated, screened "
    "(Section 3.2) and stored with its status. The general architecture of the proposed platform, CommUnity, is shown in Figure 2."
)
H32 = "3.2. Automated Abuse Detection and Problem Screening"
T32 = (
    "Every problem, proposal and comment, and every later edit, is screened by the backend before it becomes visible; there is no API path that skips this step. The detector "
    "is rule-based (no machine learning) and computes six weighted signals: toxicity (profanity, insults aimed at a person, threats, light de-obfuscation), spam, suspicious "
    "links (link shorteners, raw-IP hosts, executable-file links), fraud wording, gibberish, and duplicates (word 3-gram Jaccard similarity against existing items). The "
    "signals are combined as follows, so that several weak signals add up but a single weak signal, such as one rude word or one shortened link, does not reach the "
    "threshold. Items whose risk reaches the threshold of 0.40 are held, not rejected: they stay hidden from other users until an administrator approves, rejects or "
    "requests changes, and each decision is written to an audit log."
)
T32W = ["where ", ("m", "S"), " is the set of triggered signals, ", ("m", "wj"), " (between 0 and 0.99) is the weight of signal j, itself combined in the same way from the "
        "rules that fired within that signal, and risk is the score of the item, which is held when it reaches the threshold 0.40 (selected on a development set, Section IV). "
        "The detector analyses text only: it does not scan files or fetch links and is not a malware scanner."]
H33 = "3.3. Problem Repository Management and Retrieval"
T33 = (
    "Problems are stored in the PostgreSQL database with title, description, details, category, project type, timeline, moderation status and attachments. A generated "
    "full-text vector weights the title (A), category (B), description (C) and details (D), and text is stemmed with the English configuration. For a query with terms "
    "t1, ..., tm and an optional category c, the system returns the published problems whose vector matches any query term, ordered by relevance:"
)
T33W = ["where ", ("m", "q"), " is the query, ", ("m", "c"), " an optional category, ", ("m", "Dc"), " the set of published problems of category ", ("m", "c"),
        " (all published problems if no category is chosen), ", ("m", "vp"), " the weighted full-text vector of problem ", ("m", "p"), ", ", ("m", "Qq"),
        " the OR-query of the stemmed query terms, @@ the PostgreSQL match operator, ", ("m", "rho"), " the length-normalised cover-density rank, and ", ("m", "k"),
        " the number of results returned (20 by default); ties are broken by newest first. Only published problems are searchable; held problems are visible to their "
        "author and administrators."]
H34 = "3.4. Collaborative Problem Resolution Framework"
T34 = (
    "Four roles are enforced by the backend on every request: community member (posts problems), student (forms teams and submits proposals), expert (reviews proposals) "
    "and administrator (moderation, role management, aggregate analytics). Self-registration allows only community member and student; expert and administrator roles are "
    "granted by an administrator, and a user cannot change their own role. Students browse published problems, create a team, add other students and submit a structured "
    "proposal (title, summary, approach, timeline, optional budget and document). Experts review it and choose approve, reject or request changes; on request changes the "
    "team revises the proposal, which returns to the review queue with an incremented revision number, and every review is kept in an append-only history. The approval "
    "rate, a pilot metric, is defined as"
)
T34_APPEND = " No value is reported, because no pilot has taken place."
H35 = "3.5. Expert Validation and Proposal Approval Mechanism"
T35 = (
    "A community problem may receive several proposals from different student teams. An expert assigns integer scores from 1 to 5 for feasibility, technical quality, "
    "expected impact and implementation strategy, and writes feedback. The weighted score is"
)
T35W = ["where ", ("m", "qi"), " is the integer score for criterion i and ", ("m", "wi"), " its weight; all four weights equal 1 by default, so E is the mean of the four "
        "scores. A proposal can be approved only if E is at least 3; rejection and a request for changes are possible at any score, and at most one proposal per problem "
        "can be approved. The quality of expert review has not been evaluated."]
H36 = "3.6. Search Baselines for Evaluation"
T36 = (
    "To measure the benefit of ranking, two baselines are implemented through the same API. The keyword baseline returns problems in which any query term is a substring of "
    "the title, description or details, newest first; the category baseline returns all problems of the selected category, newest first, ignoring the text. Users search "
    "by keywords and category, and the relevance-ranked list of Section 3.3 is the only ordering mechanism; adaptive or learned recommendation is left for future work."
)
H37 = "3.7. Administrator Moderation and Account Security"
T37 = (
    "Held items enter an administrator queue where the administrator approves, rejects or requests changes; a note is required for any decision other than approval, authors "
    "see the status and the note, and edits are re-screened so that approved content cannot be swapped for abusive text later. New accounts start with an unverified e-mail "
    "address. When a user signs in with Google onto an account whose address was never verified, the unproven password is discarded, which prevents an attacker who "
    "pre-registered the address from keeping access. Password-reset links are single-use and expire after one hour. Uploaded files are only type-checked by content signature."
)
H38 = "3.8. Project Information and Planned Extensions"
T38 = (
    "Authors see the moderation status of their submissions, and teams receive the expert's feedback and can revise, with each review kept in the history. The platform also "
    "provides aggregate analytics for administrators and a System Usability Scale questionnaire prepared for a pilot. Milestone and progress tracking after approval, "
    "notifications, automatic team or expert recommendation and multilingual support are planned extensions."
)
ALG_TITLE = "Algorithm: CommUnity Submission, Screening and Review Framework"
ALG_IN = " Community problem P, search criteria C, student-team proposals"
ALG_OUT = " Final status (approved or rejected) of each proposal, with feedback and review history H"
ALG_STEPS = [
    ("1. Receive", " problem P from a community member and validate its fields."),
    ("2. Screen", " P with the abuse detector: hold it for administrator review if the risk reaches the threshold, otherwise publish it."),
    ("3. Retrieve", " the published problems matching C and rank them by relevance."),
    ("4. Display", " the ranked problems to eligible users."),
    ("5. Submit", " a structured proposal from a student team for P and screen it as in step 2."),
    ("6. Score", " each released proposal: an expert rates the four criteria, computes E = Σ wᵢqᵢ / Σ wᵢ and writes feedback."),
    ("7. Approve", " the proposal if the expert decides to approve, E ≥ 3 and no other proposal for P is approved."),
    ("8. Reject", " the proposal if the expert decides to reject it."),
    ("9. Request changes", " if the expert asks for them: send the feedback to the team, which revises the proposal; screen it again, increase its revision number and return it to step 6."),
    ("10. Record", " every review in the append-only history H."),
    ("11. Return", " the final status of each proposal and H."),
]

RES_INTRO = (
    "The evaluation is limited to what can be measured today, and three kinds of evidence are kept apart. Controlled software tests (146 backend tests, 36 unit and 110 "
    "integration tests of the API against PostgreSQL, plus 13 unit tests of the evaluation code and 25 end-to-end checks of the Docker deployment, all passing) verify "
    "behaviour, not user outcomes. Synthetic-data evaluations (retrieval and abuse detection) use data generated or written by the authors. Real-world evidence: none; no "
    "pilot, user study, satisfaction survey or project-outcome measurement has been carried out. Each experiment is run by one script: the retrieval corpora use seeds 1 to "
    "30, the abuse sets are built with seed 2026, dependencies are pinned, and software versions, hardware and code hashes are recorded automatically. The scripts, dataset "
    "generators, raw results and analysis code are available from the authors on request. The experiments ran on a single Windows laptop (Intel Core i5-1235U, 15.7 GB RAM) "
    "with Docker Desktop, PostgreSQL 15 and Python 3.11."
)
RES_METRICS = (
    "Precision@5 (P@5) is the share of relevant problems among the first five results; Recall@10 (R@10) the share of all relevant problems found in the first ten; MRR the "
    "mean of 1/rank of the first relevant result; nDCG@10 a graded score rewarding relevant problems placed first (same topic 2, same category 1). For abuse detection, "
    "precision is the share of held items that were abusive, recall the share of abusive items held, and F1 their harmonic mean. Retrieval results are means over runs with "
    "95% t-intervals; paired differences use paired t-tests with Holm correction over all 15 comparison-metric pairs; abuse proportions use Wilson intervals."
)
T1_HEAD = "RETRIEVAL QUALITY ON SYNTHETIC DATA"
T1_TEXT = (
    "Table I and Figure 3 compare retrieval quality over 30 independent runs, each with a synthetic corpus of 400 problems from 45 latent topics and 135 labelled queries. A "
    "problem is relevant if it was generated from the query's topic, so relevance is defined by the generator, not by word overlap; synonyms are not generated. The systems "
    "are B1 keyword, B1c keyword with category filter, B2 category only, P ranked and Pc ranked with category filter. Cells are mean ± SD over the 30 runs."
)
FIG3 = "Fig 3. Retrieval Quality on Synthetic Data (30 runs, 95% CI)"
T1_AFTER = (
    "Ranked search outperformed the keyword baseline on every metric, both without a category filter (P@5 0.710 vs. 0.173) and with one (0.907 vs. 0.393). The paired "
    "difference in P@5 over the 30 runs is 0.537 (95% CI 0.528 to 0.547) for P over B1 and 0.514 (0.509 to 0.520) for Pc over B1c, significant after Holm correction (all 15 adjusted p below 0.0001), but "
    "all runs share one generator, so between-run variance is very small and these statistics must not be read as evidence of real-world significance. The proposed method differs from the baselines in several ways at "
    "once (stemming, field weighting, ranking), so the experiment measures their combined effect. Absolute scores say nothing about real posts and queries."
)
T2_HEAD = "ABUSE DETECTION ON THE SYNTHETIC TEST SET"
T2_TEXT = (
    "Table II and Figure 4 report the rule-based abuse detector (no machine learning) on a synthetic, team-written test set of 363 items (188 abusive, 175 benign) that "
    "contains hard negatives and deliberately evasive abuse; 95% Wilson intervals are in brackets. The threshold of 0.40 was selected on a separate development set of 196 "
    "items (the highest threshold whose F1 was within 0.01 of the best development F1, a rule fixed after inspecting the development results); the detector and the test "
    "file were then hash-frozen before scoring. The frozen evaluation was executed three times with identical results, so these are repetitions of one deterministic "
    "evaluation, not independent experiments. Before the freeze, inspecting the development set led to one general detector rule and to a correction of the dataset; "
    "neither used test results."
)
FIG4 = "Fig 4. Abuse Detector versus Keyword Blocklist (Synthetic Test Set)"
CAT_HEAD = "ABUSE DETECTION BY CATEGORY (TEST SET)"
T2_AFTER = (
    "Table III shows that detection was complete for explicit spam, fraud wording, threats, obfuscated profanity and exact or lightly edited duplicates, weaker for suspicious "
    "links (20/28) and plain explicit toxicity (17/20), and absent for all 23 deliberately evasive items (implicit hostility, romanised non-English abuse, paraphrased scams, "
    "off-topic posts, paraphrased duplicates). These are test-dataset results, not "
    "real-world detection accuracy: the same team wrote the detector and the data. Because real platforms receive far fewer abusive than benign submissions, precision would "
    "be lower; from the measured recall and false-positive rate we calculate an expected precision of 41.7% if 1% of submissions were abusive and 78.8% at 5% (a calculation, "
    "not a measurement)."
)
T3_HEAD = "SEARCH RESPONSE TIME (MS)"
T3_TEXT = (
    "Table IV and Figure 5 show the response time of GET /api/problems over HTTP on one machine, with one API worker and a sequential client. Each corpus size was measured on "
    "five fresh server starts, each serving the three methods in turn (30 warm-up requests discarded, 200 measured per method and start); posting was measured on five fresh "
    "starts per condition (10 warm-up, 40 measured). In total 9000 search and 400 posting responses were analysed, none with an error status. Cells are mean ± SD of the five runs."
)
FIG5 = "Fig 5. Search Response Time versus Corpus Size (mean, 95% CI)"
T3_AFTER = (
    "Ranked search is the slowest method and its cost grows with the corpus, because every matching problem must be scored: its mean rises from 13.7 ms (100 problems) to "
    "115.6 ms (5000), with a 95th percentile of 288.7 ms, whereas category-only retrieval stays between 11.4 and 13.7 ms. Posting took 64.7 ms with abuse detection enabled "
    "and 28.5 ms without, a difference of 36.2 ms (95% CI 28.3 to 44.1), so screening more than doubles the time to create a post on this machine. The database grew from "
    "about 1000 to 1500 problems during this test and the two conditions were not interleaved, so this is an estimate for this setup. The values describe this software on "
    "one non-dedicated laptop, not production latency, concurrent users or network delay."
)
T4_HEAD = "PILOT METRICS (ALL PENDING)"
T4_TEXT = (
    "No pilot, user study, user-satisfaction measurement or project-outcome measurement has been carried out, and no real user has used the platform. A pilot protocol and "
    "a System Usability Scale questionnaire are prepared, and the platform provides aggregate analytics. Table V lists the metrics that remain to be collected."
)
LIM_HEAD = "Limitations and Adoption Challenges"
LIM_1 = (
    "The workflow, authorisation and moderation are implemented and tested, but the evidence of benefit is limited to synthetic evaluations. (i) The retrieval corpus is "
    "template-generated and the compared methods differ in several respects. (ii) The abuse-detection data were authored by the team that built the detector, the lexicon is "
    "English-only, and small categories give wide confidence intervals. (iii) Held items require administrator time that has not been measured. (iv) Direct messages, "
    "profile fields and file contents are not moderated and files are not malware-scanned. (v) Rate limiting is in-memory and per process. (vi) Completed projects cannot be counted "
    "until milestone tracking is added. (vii) The quality of expert review has not been evaluated, and approval says nothing yet about project success."
)
LIM_2 = (
    "Based on the platform design and the literature on crowd-based collaboration, we expect several obstacles to real deployment; they are hypotheses for the pilot to "
    "observe, not findings. Community organisations may lack the time, staff or digital access to write good problem statements, may distrust student teams, and may "
    "hesitate to post local grievances under a person's name; the platform verifies neither that a poster is a real organisation nor that a problem is real. Student "
    "participation may be uneven because of coursework and lack of recognition. Volunteer experts review without pay, so slow or inconsistent reviews can stall the "
    "workflow, and reviewers are not calibrated."
)
LIM_3 = (
    "Engagement after approval is a further risk, since notifications and progress tracking are planned extensions. Language barriers (English-only interface and abuse "
    "lexicon) may exclude some communities, and held items cost administrator time, most of them false alarms at low abuse prevalence (Section IV). Handling names, e-mail "
    "addresses and direct messages also creates data-protection obligations to be settled with the host institution before real users are admitted."
)
LIM_4 = (
    "The pilot protocol prepared for the platform foresees about eight weeks with a few partner organisations, student teams and a small panel of experts (planning "
    "assumptions, not results), collecting the counts of Table V from the aggregate analytics, System Usability Scale scores with confidence intervals and short optional "
    "interviews, and reporting denominators with every figure."
)
CONCLUSION = (
    "CommUnity implements a moderated problem, team, proposal and expert-review workflow with role-based authorisation, relevance-ranked search and automated abuse "
    "detection. In controlled synthetic experiments, ranked search clearly outperformed keyword and category baselines, and the abuse detector held most explicit abuse with "
    "few false positives but missed implicit and non-English abuse. No real-world pilot has taken place, so claims about adoption, satisfaction or project outcomes remain "
    "open. Future work comprises running the pilot and reporting its metrics with confidence intervals, adding milestone tracking and notifications, evaluating the detector "
    "on real or public labelled data and in several languages, learned team and expert recommendation along the lines of {{1,3,4}}, learning-based assistance for review "
    "{{7}}, and learned keyword extraction {{10}}."
)
REF_ORDER = ["munir", "akter", "zhao", "zamir", "abdullah", "li_block", "sghaier", "yang", "li_fhti", "gupta"]

# ───────────────────────────── xml helpers ─────────────────────────────


def strip_ids(el):
    for e in el.iter():
        for a in list(e.attrib):
            if a.startswith("{%s}" % W14) and a.endswith(("paraId", "textId")):
                del e.attrib[a]
    return el


def mk_run(text, rpr=None, extra=None):
    r = etree.Element(q("r"))
    if rpr is not None:
        rp = copy.deepcopy(rpr)
        if extra:
            for tag in extra:
                if rp.find(q(tag)) is None:
                    anchor = next((c for c in rp if etree.QName(c).localname in ("sz", "szCs", "color", "lang", "vertAlign", "u")), None)
                    new = etree.Element(q(tag))
                    (anchor.addprevious(new) if anchor is not None else rp.append(new))
        r.append(rp)
    elif extra:
        rp = etree.SubElement(r, q("rPr"))
        for tag in extra:
            etree.SubElement(rp, q(tag))
    t = etree.SubElement(r, q("t"))
    t.text = text
    t.set("{%s}space" % XML, "preserve")
    return r


def sup_rpr():
    rp = etree.Element(q("rPr"))
    v = etree.SubElement(rp, q("vertAlign"))
    v.set(q("val"), "superscript")
    return rp


TOKEN = re.compile(r"(\{\{[\d,]+\}\}|\*\*.+?\*\*|\*[^*]+\*)")


def runs_from_markup(text, rpr_n, rpr_b=None, rpr_sup=None):
    out = []
    for part in TOKEN.split(text):
        if not part:
            continue
        if part.startswith("{{"):
            nums = part[2:-2].split(",")
            out.append(mk_run("".join("[%s]" % n for n in nums), rpr_sup if rpr_sup is not None else sup_rpr()))
        elif part.startswith("**"):
            out.append(mk_run(part[2:-2], rpr_b if rpr_b is not None else rpr_n, None if rpr_b is not None else ["b", "bCs"]))
        elif part.startswith("*"):
            out.append(mk_run(part[1:-1], rpr_n, ["i", "iCs"]))
        else:
            out.append(mk_run(part, rpr_n))
    return out


def clear_content(p):
    for ch in list(p):
        if etree.QName(ch).localname != "pPr":
            p.remove(ch)


def first_rpr(p, sup=False):
    for r in p.findall(q("r")):
        rp = r.find(q("rPr"))
        is_sup = rp is not None and rp.find(q("vertAlign")) is not None and rp.find(q("vertAlign")).get(q("val")) == "superscript"
        if is_sup == sup:
            return copy.deepcopy(rp) if rp is not None else None
    return None


def set_text(p, text, rpr_override="first"):  # noqa: D401
    """Replace all content of paragraph p by one marked-up string, reusing the paragraph's own first-run properties."""
    rpr_n = first_rpr(p)
    rpr_sup = first_rpr(p, sup=True)
    clear_content(p)
    for r in runs_from_markup(text, rpr_n, None, rpr_sup):
        p.append(r)


def set_bold_lead(p, lead, rest):
    """Algorithm lines: bold lead + normal remainder (properties taken from the two existing runs)."""
    runs = p.findall(q("r"))
    rb = copy.deepcopy(runs[0].find(q("rPr")))
    rn = copy.deepcopy(runs[1].find(q("rPr"))) if len(runs) > 1 and runs[1].find(q("rPr")) is not None else None
    clear_content(p)
    p.append(mk_run(lead, rb))
    if rest:
        p.append(mk_run(rest, rn))


def mathrun(text, plain=False):
    r = etree.Element(mq("r"))
    if plain:
        mr = etree.SubElement(r, mq("rPr"))
        st = etree.SubElement(mr, mq("sty")); st.set(mq("val"), "p")
    rp = etree.SubElement(r, q("rPr"))
    f = etree.SubElement(rp, q("rFonts"))
    f.set(q("ascii"), "Cambria Math"); f.set(q("hAnsi"), "Cambria Math")
    t = etree.SubElement(r, mq("t"))
    t.text = text
    return r


def msub(base, sub, plain=False):
    s = etree.Element(mq("sSub"))
    pr = etree.SubElement(s, mq("sSubPr"))
    etree.SubElement(pr, mq("ctrlPr"))
    e = etree.SubElement(s, mq("e")); e.append(mathrun(base, plain=plain))
    sb = etree.SubElement(s, mq("sub")); sb.append(mathrun(sub))
    return s


def mparen(*children):
    d = etree.Element(mq("d"))
    pr = etree.SubElement(d, mq("dPr")); etree.SubElement(pr, mq("ctrlPr"))
    e = etree.SubElement(d, mq("e"))
    for c in children:
        e.append(c)
    return d


def mbrace(*children):
    d = etree.Element(mq("d"))
    pr = etree.SubElement(d, mq("dPr"))
    b = etree.SubElement(pr, mq("begChr")); b.set(mq("val"), "{")
    e_ = etree.SubElement(pr, mq("endChr")); e_.set(mq("val"), "}")
    etree.SubElement(pr, mq("ctrlPr"))
    e = etree.SubElement(d, mq("e"))
    for c in children:
        e.append(c)
    return d


def mfrac(num, den):
    f = etree.Element(mq("f"))
    pr = etree.SubElement(f, mq("fPr")); etree.SubElement(pr, mq("ctrlPr"))
    n = etree.SubElement(f, mq("num"))
    for c in num:
        n.append(c)
    d = etree.SubElement(f, mq("den"))
    for c in den:
        d.append(c)
    return f


def mnary(chr_, sub, sup, body_children):
    n = etree.Element(mq("nary"))
    pr = etree.SubElement(n, mq("naryPr"))
    c = etree.SubElement(pr, mq("chr")); c.set(mq("val"), chr_)
    ll = etree.SubElement(pr, mq("limLoc")); ll.set(mq("val"), "undOvr")
    if sup is None:
        sh = etree.SubElement(pr, mq("supHide")); sh.set(mq("val"), "1")
    etree.SubElement(pr, mq("ctrlPr"))
    sb = etree.SubElement(n, mq("sub"))
    for s in sub:
        sb.append(s)
    sp = etree.SubElement(n, mq("sup"))
    for s in (sup or []):
        sp.append(s)
    e = etree.SubElement(n, mq("e"))
    for b in body_children:
        e.append(b)
    return n


def set_equation(p, children):
    """Replace the OMML of a display-equation paragraph (keeps the paragraph's own pPr)."""
    clear_content(p)
    para = etree.SubElement(p, mq("oMathPara"))
    om = etree.SubElement(para, mq("oMath"))
    for c in children:
        om.append(c)


def inline_math(spec):
    om = etree.Element(mq("oMath"))
    if spec in ("wj", "qi", "wi"):
        om.append(msub(spec[0], spec[1]))
    elif spec in ("Napproved", "Nsubmitted"):
        om.append(msub("N", spec[1:]))
    elif spec == "Dc":
        om.append(msub("D", "c"))
    elif spec == "vp":
        om.append(mathrun("v")); om.append(mparen(mathrun("p")))
    elif spec == "Qq":
        om.append(mathrun("Q")); om.append(mparen(mathrun("q")))
    elif spec == "rho":
        om.append(mathrun("ρ"))
    elif spec == "F()":
        om.append(mathrun("F")); om.append(mparen(mathrun("⋅")))
    else:
        om.append(mathrun(spec))
    return om


def set_mixed(p, items):
    """Paragraph made of plain runs and inline equations (the paragraph's original first-run properties are reused)."""
    rpr_n = first_rpr(p)
    clear_content(p)
    for it in items:
        if isinstance(it, tuple):
            p.append(inline_math(it[1]))
        else:
            p.append(mk_run(it, rpr_n))


# ───────────────────────────── tables ─────────────────────────────


def keep_next(p):
    ppr = p.find(q("pPr"))
    if ppr is None:
        ppr = etree.Element(q("pPr")); p.insert(0, ppr)
    if ppr.find(q("keepNext")) is None:
        at = 1 if (len(ppr) and etree.QName(ppr[0]).localname == "pStyle") else 0
        ppr.insert(at, etree.Element(q("keepNext")))


def build_table(tmpl, header, rows, widths):
    t = copy.deepcopy(tmpl)
    old_rows = t.findall(q("tr"))
    hdr_t, body_t = copy.deepcopy(old_rows[0]), copy.deepcopy(old_rows[1])
    for r in old_rows:
        t.remove(r)
    grid = t.find(q("tblGrid"))
    for g in list(grid):
        grid.remove(g)
    for w in widths:
        g = etree.SubElement(grid, q("gridCol")); g.set(q("w"), str(w))
    t.find(q("tblPr")).find(q("tblW")).set(q("w"), str(sum(widths)))

    def make_row(template, values):
        tr = copy.deepcopy(template)
        cells = tr.findall(q("tc"))
        first, mid = cells[0], cells[1]
        for c in cells:
            tr.remove(c)
        for i, val in enumerate(values):
            c = copy.deepcopy(first if i == 0 else mid)
            c.find(q("tcPr")).find(q("tcW")).set(q("w"), str(widths[i]))
            p = c.find(q("p"))
            runs = p.findall(q("r"))
            for extra in runs[1:]:
                p.remove(extra)
            parts = val.split("¦")
            runs[0].find(q("t")).text = parts[0]
            runs[0].find(q("t")).set("{%s}space" % XML, "preserve")
            for extra_line in parts[1:]:
                etree.SubElement(runs[0], q("br"))
                tt = etree.SubElement(runs[0], q("t")); tt.text = extra_line; tt.set("{%s}space" % XML, "preserve")
            tr.append(c)
        return strip_ids(tr)

    t.append(make_row(hdr_t, header))
    for r in rows:
        t.append(make_row(body_t, r))
    for tr in t.findall(q("tr"))[:-1]:
        for p in tr.iter(q("p")):
            keep_next(p)
    return strip_ids(t)


def retrieval_table():
    rows = list(csv.DictReader(open(RES / "tables" / "retrieval_summary.csv", encoding="utf-8")))
    cell = lambda s, m: (lambda r: "%.3f¦±%.3f" % (float(r["mean"]), float(r["sd"])))(next(r for r in rows if r["system"] == s and r["metric"] == m))
    systems = [("B1_keyword", "B1 keyword"), ("B1c_keyword+category", "B1c keyword + cat."), ("B2_category", "B2 category"),
               ("P_ranked", "P ranked"), ("Pc_ranked+category", "Pc ranked + cat.")]
    metrics = ["precision@5", "recall@10", "mrr", "ndcg@10"]
    return ["System", "P@5", "R@10", "MRR", "nDCG@10"], [[lab] + [cell(s, m) for m in metrics] for s, lab in systems], [1092, 850, 850, 850, 850]


def abuse_table():
    r = json.load(open(RES / "abuse" / "test_results.json", encoding="utf-8"))
    d, b = r["metrics"], r["blocklist_baseline"]
    pct = lambda x: "%.1f%%" % (100 * x)
    ci = lambda v, c: "%s¦[%.1f, %.1f]" % (pct(v), 100 * c[0], 100 * c[1])
    rows = [["TP", str(d["tp"]), str(b["tp"])], ["FP", str(d["fp"]), str(b["fp"])], ["TN", str(d["tn"]), str(b["tn"])], ["FN", str(d["fn"]), str(b["fn"])],
            ["Precision", ci(d["precision"], d["precision_ci"]), ci(b["precision"], b["precision_ci"])], ["Recall", ci(d["recall"], d["recall_ci"]), ci(b["recall"], b["recall_ci"])],
            ["F1", "%.3f" % d["f1"], "%.3f" % b["f1"]], ["Accuracy", ci(d["accuracy"], d["accuracy_ci"]), ci(b["accuracy"], b["accuracy_ci"])]]
    return ["Metric", "Scoring detector (0.40)", "Keyword blocklist"], rows, [900, 1796, 1796]


def latency_table():
    rows = list(csv.DictReader(open(RES / "tables" / "latency_get.csv", encoding="utf-8")))
    out = []
    for n in (100, 1000, 5000):
        g = lambda s: (lambda r: "%.1f¦±%.1f" % (float(r["mean_ms"]), float(r["sd_between_runs_ms"])))(next(r for r in rows if int(r["n_docs"]) == n and r["system"] == s))
        out.append([str(n), g("B2_category"), g("B1_keyword"), g("P_ranked")])
    return ["Problems", "B2 category", "B1 keyword", "P ranked"], out, [1000, 1164, 1164, 1164]


def category_table():
    r = json.load(open(RES / "abuse" / "test_results.json", encoding="utf-8"))
    pc = {c["category"]: c for c in r["per_category"]}
    groups = [("Explicit spam", ["spam"]), ("Fraud wording", ["fraud"]), ("Threats", ["toxic_threat"]), ("Obfuscated profanity", ["toxic_obfuscated"]),
              ("Gibberish", ["gibberish"]), ("Exact duplicates", ["duplicate_exact"]), ("Lightly edited duplicates", ["duplicate_minor_edit"]),
              ("Suspicious links", ["suspicious_link"]), ("Plain explicit toxicity", ["toxic_explicit"]),
              ("Evasive abuse (all kinds)", [k for k in pc if k.endswith("_evasive")]),
              ("Benign posts", ["benign"]), ("Hard negatives", ["hard_negative"])]
    rows = []
    for name, keys in groups:
        n = sum(pc[k]["n"] for k in keys); f = sum(pc[k]["flagged"] for k in keys)
        rows.append([name, str(n), "%d" % f])
    return ["Category", "Items", "Held"], rows, [2492, 1000, 1000]


def pilot_table():
    rows = [["Registered and active users by role", "not yet measured"], ["Problems submitted, published, held", "not yet measured"],
            ["Proposals submitted, approved, rejected", "not yet measured"], ["Expert time to first review", "not yet measured"],
            ["Moderation workload, administrator accuracy", "not yet measured"], ["System Usability Scale score", "not yet measured (no responses)"],
            ["Completed projects", "not measurable until milestone tracking is added"], ["Adoption barriers", "not yet observed"]]
    return ["Pilot metric", "Status"], rows, [2400, 2092]


# ───────────────────────────── main ─────────────────────────────


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    return struct.unpack(">II", head[16:24])


def curly(s):
    out, open_q = [], True
    for ch in s:
        if ch == '"':
            out.append("“" if open_q else "”")
            open_q = not open_q
        else:
            out.append(ch)
    return "".join(out)


def main() -> None:
    zin = zipfile.ZipFile(SRC)
    files = {i.filename: zin.read(i.filename) for i in zin.infolist()}
    order = [i.filename for i in zin.infolist()]
    root = etree.fromstring(files["word/document.xml"])
    body = root.find(q("body"))
    B = list(body)                                      # references to the ORIGINAL elements (indices from the dump of the accepted file)
    sect = B[-1]

    # ---- abstract & keywords (italic lead word + normal text, original run properties) ----
    for idx, lead, text in ((7, "Abstract", "—" + ABSTRACT), (8, "Keywords", "—" + KEYWORDS)):
        p = B[idx]
        runs = p.findall(q("r"))
        ri = copy.deepcopy(runs[0].find(q("rPr")))
        rn = copy.deepcopy(runs[-1].find(q("rPr")))
        clear_content(p)
        p.append(mk_run(lead, ri))
        p.append(mk_run(text, rn))

    for t in B[2].iter(q("t")):                          # "Coimbatore , India" -> "Coimbatore, India" (typographical error in the accepted version)
        if t.text and "Coimbatore , India" in t.text:
            t.text = t.text.replace("Coimbatore , India", "Coimbatore, India")

    # ---- introduction ----
    set_text(B[11], INTRO_1); set_text(B[13], INTRO_2); set_text(B[18], INTRO_3)

    # ---- related work: heading becomes a real Heading 1 (fixes the duplicated "II." numbering) ----
    h = strip_ids(copy.deepcopy(B[10]))
    clear_content(h)
    h.append(mk_run("Related Work", first_rpr(B[10])))
    B[19].addprevious(h); body.remove(B[19])
    for idx, txt in ((20, REL_1), (21, REL_2), (22, REL_3), (24, REL_4)):
        set_text(B[idx], txt)

    # ---- methodology ----
    body.remove(B[31])                                  # second blank line before Fig. 2 (layout spacer in the accepted file)
    for hi, ht in ((27, H31), (35, H32), (42, H33), (50, H34), (58, H35), (66, H36), (70, H37), (78, H38)):
        set_text(B[hi], ht)
    set_text(B[29], T31)
    set_text(B[37], T32)
    set_equation(B[39], [mathrun("risk", plain=True), mathrun("=1−"), mnary("∏", [mathrun("j∈S")], None, [mparen(mathrun("1−"), msub("w", "j"))]), mparen(mathrun("1"))])
    set_mixed(B[41], T32W)
    B[42].addprevious(strip_ids(copy.deepcopy(B[40])))
    set_text(B[44], T33)
    set_equation(B[46], [mathrun("R"), mparen(mathrun("q,c")), mathrun("="), msub("top", "k", plain=True),
                         mparen(mbrace(mathrun("p∈"), msub("D", "c"), mathrun(":"), mathrun("v"), mparen(mathrun("p")), mathrun("@@"), mathrun("Q"), mparen(mathrun("q"))),
                                mathrun(",ρ")), mparen(mathrun("2"))])
    eq3 = strip_ids(copy.deepcopy(B[46]))
    set_equation(eq3, [mathrun("ρ"), mparen(mathrun("p,q")), mathrun("="), mathrun("ts_rank_cd", plain=True),
                       mparen(mathrun("v"), mparen(mathrun("p")), mathrun(","), mathrun("Q"), mparen(mathrun("q"))), mparen(mathrun("3"))])
    gap3 = strip_ids(copy.deepcopy(B[47]))
    B[46].addnext(eq3); B[46].addnext(gap3)
    set_mixed(B[48], T33W)
    set_text(B[52], T34)
    for mt in B[54].iter(mq("t")):                       # the approval-rate equation keeps its form; only its number moves from (3) to (4)
        if mt.text == "3":
            mt.text = "4"
    set_mixed(B[56], ["Where ", ("m", "Napproved"), " is the number of proposals whose final review decision is approve, and ", ("m", "Nsubmitted"),
                      " the total number of proposals submitted by student teams for evaluation." + T34_APPEND])
    set_text(B[60], T35)
    set_equation(B[62], [mathrun("E="), mfrac([mnary("∑", [mathrun("i=1")], [mathrun("4")], [msub("w", "i"), msub("q", "i")])],
                                               [mnary("∑", [mathrun("i=1")], [mathrun("4")], [msub("w", "i")])]), mparen(mathrun("5"))])
    set_mixed(B[64], T35W)
    set_text(B[68], T36)
    set_text(B[72], T37)
    set_text(B[80], T38)
    # five empty layout-spacer paragraphs between 3.7 and 3.8 pushed text around in the old layout: keep one
    for i in (74, 75, 76, 77):
        body.remove(B[i])

    # ---- algorithm box ----
    set_bold_lead(B[82], ALG_TITLE, "")
    set_bold_lead(B[83], "Input:", ALG_IN)
    set_bold_lead(B[84], "Output:", ALG_OUT)
    extra_step = strip_ids(copy.deepcopy(B[95]))
    B[95].addnext(extra_step)
    steps = [B[86 + k] for k in range(10)] + [extra_step]
    for para, (lead, rest) in zip(steps, ALG_STEPS):
        set_bold_lead(para, lead, rest)

    # ---- results ----
    set_text(B[100], RES_INTRO)
    met = strip_ids(copy.deepcopy(B[100])); set_text(met, RES_METRICS); B[100].addnext(met)
    for i in (101, 102, 103, 104):                         # leftover blank lines that forced the old table onto the next column
        body.remove(B[i])
    caption_rpr = lambda p: first_rpr(p)

    def caption(idx, text):
        p = B[idx]
        rp = first_rpr(p)
        clear_content(p)
        p.append(mk_run(text, rp))

    def replace_table(idx_head, idx_tbl, head_text, spec):
        set_text(B[idx_head], head_text)
        header, rows, widths = spec
        new = build_table(B[idx_tbl], header, rows, widths)
        B[idx_tbl].addprevious(new); body.remove(B[idx_tbl])

    replace_table(107, 108, T1_HEAD, retrieval_table())
    set_text(B[110], T1_TEXT); caption(113, FIG3); set_text(B[116], T1_AFTER)
    replace_table(118, 119, T2_HEAD, abuse_table())
    set_text(B[121], T2_TEXT); caption(125, FIG4); set_text(B[127], T2_AFTER)
    # new Table III (abuse detection by category), inserted after the abuse discussion; the latency and pilot tables become IV and V
    cat_head = strip_ids(copy.deepcopy(B[118])); set_text(cat_head, CAT_HEAD)
    h, rws, wds = category_table()
    cat_tbl = build_table(B[119], h, rws, wds)
    cat_sp = strip_ids(copy.deepcopy(B[120]))
    B[127].addnext(cat_sp); B[127].addnext(cat_tbl); B[127].addnext(cat_head)
    replace_table(128, 129, T3_HEAD, latency_table())
    set_text(B[131], T3_TEXT); caption(134, FIG5); set_text(B[136], T3_AFTER)
    replace_table(137, 138, T4_HEAD, pilot_table())
    set_text(B[140], T4_TEXT)
    for i in range(141, 156):                              # Fig. 6 and its text, Table V / Fig. 7 and spacers are obsolete (B[156] stays as spacer)
        body.remove(B[i])

    # ---- limitations & adoption (new Heading 1, body paragraphs cloned from an existing body paragraph) ----
    concl_head = B[157]
    lh = strip_ids(copy.deepcopy(concl_head)); clear_content(lh); lh.append(mk_run(LIM_HEAD, first_rpr(concl_head)))
    sp = strip_ids(copy.deepcopy(B[99]))                   # an empty paragraph (spacer after a heading)
    p1 = strip_ids(copy.deepcopy(B[100])); set_text(p1, LIM_1)
    p2 = strip_ids(copy.deepcopy(B[100])); set_text(p2, LIM_2)
    p3 = strip_ids(copy.deepcopy(B[100])); set_text(p3, LIM_3)
    p4 = strip_ids(copy.deepcopy(B[100])); set_text(p4, LIM_4)
    sp2 = strip_ids(copy.deepcopy(B[99]))
    for el in (lh, sp, p1, p2, p3, p4, sp2):
        concl_head.addprevious(el)

    # ---- conclusion ----
    set_text(B[158], CONCLUSION)

    # ---- references ----
    refs = json.load(open(HERE / "references.json", encoding="utf-8"))
    ref_paras = [B[i] for i in (161, 162, 163, 164, 165, 166, 167, 168, 170, 172)]
    for p, key in zip(ref_paras, REF_ORDER):
        set_text(p, curly(refs[key]["ieee"]))
    for i in (169, 171, 173):
        body.remove(B[i])

    # ---- figures: replace image bytes, keep printed width, adapt height to the new aspect ratio ----
    rels = etree.fromstring(files["word/_rels/document.xml.rels"])
    rid_target = {r.get("Id"): r.get("Target") for r in rels}
    figs = {14: "fig1.png", 32: "fig2.png", 112: "fig3.png", 124: "fig4.png", 133: "fig5.png"}
    for idx, name in figs.items():
        d = B[idx].find(".//" + q("drawing"))
        blip = d.find(".//{%s}blip" % A)
        rid = blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
        target = "word/" + rid_target[rid]
        data = (FIG / name).read_bytes()
        files[target] = data
        wpx, hpx = png_size(FIG / name)
        ext = d.find(".//{%s}extent" % WP)
        cx = int(ext.get("cx")); cy = round(cx * hpx / wpx)
        ext.set("cy", str(cy))
        for e in d.iter("{%s}ext" % A):
            if e.get("cx") is not None:
                e.set("cx", str(cx)); e.set("cy", str(cy))
        for sr in d.findall(".//{%s}srcRect" % A):
            sr.getparent().remove(sr)
        dp = d.find(".//{%s}docPr" % WP)
        alt = {"fig1.png": "CommUnity feature map", "fig2.png": "CommUnity architecture", "fig3.png": "Retrieval quality on synthetic data",
               "fig4.png": "Abuse detector versus keyword blocklist", "fig5.png": "Search response time versus corpus size"}[name]
        dp.set("descr", alt)
        keep_next(B[idx])
        nxt = B[idx + 1]
        if not "".join(t.text or "" for t in nxt.iter(q("t"))).strip():     # blank spacer between figure and caption
            keep_next(nxt)
    # drop the two obsolete figures (their paragraphs were removed above)
    for rid in [r.get("Id") for r in rels if r.get("Target") in ("media/image6.png", "media/image7.png")]:
        for r in list(rels):
            if r.get("Id") == rid:
                rels.remove(r)
    for gone in ("word/media/image6.png", "word/media/image7.png"):
        files.pop(gone, None); order.remove(gone)
    files["word/_rels/document.xml.rels"] = etree.tostring(rels, xml_declaration=True, encoding="UTF-8", standalone=True)
    files["word/document.xml"] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)

    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for name in order:
            z.writestr(name, files[name])
    print("wrote", OUT)


if __name__ == "__main__":
    main()
