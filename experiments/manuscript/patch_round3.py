"""Round-3 patch of build_docx.py (final correction pass): equations that match the code, corrected algorithm, reproducibility wording,
pilot-status wording, neutral scope wording (no 'not implemented' / revision-history language inside the paper), layout fix.
Every replacement must match exactly once, otherwise nothing is written."""
import pathlib
import sys

P = pathlib.Path(__file__).resolve().parent / "build_docx.py"
s = P.read_text(encoding="utf-8")


def rep(old, new):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit(f"MISMATCH ({n}x): {old[:100]!r}")
    s = s.replace(old, new)


def set_const(name, source):
    """Replace a top-level constant (parenthesised string, list, or one-line value) by new source text."""
    global s
    start = s.index(f"\n{name} = ") + 1
    head = s[start:start + len(name) + 4]
    after = s[start + len(name) + 3:start + len(name) + 4]
    if after == "(":
        end = s.index("\n)\n", start) + 3
    elif after == "[":
        end = s.index(']\n', start) + 2
    else:
        end = s.index("\n", start) + 1
    s = s[:start] + source.rstrip("\n") + "\n" + s[end:]


# ───────── output name ─────────
rep('OUT = ROOT / "Research paper - REVISED.docx"', 'OUT = ROOT / "Research_Paper_FINAL.docx"')

# ───────── abstract / contributions / related work ─────────
set_const("ABSTRACT", '''ABSTRACT = (
    "Many issues affecting local communities go unaddressed because no structured channel connects residents with people who have the skills to solve them. "
    "This paper presents CommUnity, a web platform in which community members post problems, student teams submit structured proposals, and domain experts review them "
    "with written feedback, while automated abuse detection holds suspicious submissions for administrator review. The system is built with Next.js, FastAPI, PostgreSQL "
    "and Docker. We evaluate the parts that can be measured today. On a synthetic corpus of 400 problems and 135 labelled queries, repeated over 30 independent runs, "
    "relevance-ranked search reaches Precision@5 of 0.907 with a category filter, against 0.393 for a keyword baseline with the same filter and 0.200 for category-only "
    "retrieval. The rule-based abuse detector, evaluated on a synthetic, team-written test set of 363 items with a threshold frozen beforehand, obtains precision 98.7%, "
    "recall 80.9% and F1 0.889, but misses implicit hostility, non-English abuse and paraphrased scams. Ranked-search latency is 115.6 ms on average with 5000 synthetic "
    "problems. No real-world pilot or user study has been conducted; the pilot protocol, a usability questionnaire and the metrics still to be collected are described. "
    "Milestone tracking, notifications and learned recommendation are planned extensions."
)''')
set_const("INTRO_3", '''INTRO_3 = (
    "The contributions of this paper are: (1) the design and implementation of this workflow with role-based authorisation (community member, student, expert, "
    "administrator); (2) a backend-enforced abuse-detection mechanism that holds suspicious submissions for human review instead of rejecting them automatically; "
    "(3) a reproducible evaluation of search and abuse detection on synthetic data, with seeded dataset generators, evaluation scripts and recorded environments; and (4) a "
    "transparent account of the evidence: the evaluation is synthetic, and no real-world pilot, user study or measurement of project outcomes has been carried out."
)''')
set_const("REL_2", '''REL_2 = (
    "In CommUnity, teams are formed manually by students and experts are appointed by administrators; automatic team or expert recommendation along the lines of these "
    "works is left for future work."
)''')

# ───────── methodology: abuse risk (Eq. 1) ─────────
set_const("T32W", '''T32W = ["where ", ("m", "S"), " is the set of triggered signals, ", ("m", "wj"), " (between 0 and 0.99) is the weight of signal j, itself combined in the same way from the "
        "rules that fired within that signal, and risk is the score of the item, which is held when it reaches the threshold 0.40 (selected on a development set, Section IV). "
        "The detector analyses text only: it does not scan files or fetch links and is not a malware scanner."]''')

# ───────── methodology: retrieval (Eqs. 2-3) ─────────
set_const("T33", '''T33 = (
    "Problems are stored in the PostgreSQL database with title, description, details, category, project type, timeline, moderation status and attachments. A generated "
    "full-text vector weights the title (A), category (B), description (C) and details (D), and text is stemmed with the English configuration. For a query with terms "
    "t1, ..., tm and an optional category c, the system returns the published problems whose vector matches any query term, ordered by relevance:"
)''')
set_const("T33W", '''T33W = ["where ", ("m", "q"), " is the query, ", ("m", "c"), " an optional category, ", ("m", "Dc"), " the set of published problems of category ", ("m", "c"),
        " (all published problems if no category is chosen), ", ("m", "vp"), " the weighted full-text vector of problem ", ("m", "p"), ", ", ("m", "Qq"),
        " the OR-query of the stemmed query terms, @@ the PostgreSQL match operator, ", ("m", "rho"), " the length-normalised cover-density rank, and ", ("m", "k"),
        " the number of results returned (20 by default); ties are broken by newest first. Only published problems are searchable; held problems are visible to their "
        "author and administrators."]''')

# ───────── methodology: roles, approval rate (Eq. 4), expert score (Eq. 5) ─────────
rep('"rate is defined as"', '"rate, a pilot metric, is defined as"')
rep('T34_APPEND = " The approval rate is a pilot metric; no value is reported because no pilot has taken place."', 'T34_APPEND = " No value is reported, because no pilot has taken place."')
set_const("T35", '''T35 = (
    "A community problem may receive several proposals from different student teams. An expert assigns integer scores from 1 to 5 for feasibility, technical quality, "
    "expected impact and implementation strategy, and writes feedback. The weighted score is"
)''')
set_const("T35W", '''T35W = ["where ", ("m", "qi"), " is the integer score for criterion i and ", ("m", "wi"), " its weight; all four weights equal 1 by default, so E is the mean of the four "
        "scores. A proposal can be approved only if E is at least 3; rejection and a request for changes are possible at any score, and at most one proposal per problem "
        "can be approved. The quality of expert review has not been evaluated."]''')
set_const("T36", '''T36 = (
    "To measure the benefit of ranking, two baselines are implemented through the same API. The keyword baseline returns problems in which any query term is a substring of "
    "the title, description or details, newest first; the category baseline returns all problems of the selected category, newest first, ignoring the text. Users search "
    "by keywords and category, and the relevance-ranked list of Section 3.3 is the only ordering mechanism; adaptive or learned recommendation is left for future work."
)''')
rep('H38 = "3.8. Project Information and Features Not Implemented"', 'H38 = "3.8. Project Information and Planned Extensions"')
set_const("T38", '''T38 = (
    "Authors see the moderation status of their submissions, and teams receive the expert's feedback and can revise, with each review kept in the history. The platform also "
    "provides aggregate analytics for administrators (counts only, no personal data) and a System Usability Scale questionnaire prepared for a pilot. Milestone and progress "
    "tracking after approval, notifications, automatic team or expert recommendation and multilingual support are planned extensions."
)''')

# ───────── algorithm (complete implemented workflow, three review decisions, revision loop) ─────────
set_const("ALG_IN", 'ALG_IN = " Community problem P, search criteria C, student-team proposals"')
set_const("ALG_OUT", 'ALG_OUT = " Final status (approved or rejected) of each proposal, with feedback and review history H"')
a = s.index("ALG_STEPS = [")
b = s.index("RES_INTRO = (")
s = s[:a] + '''ALG_STEPS = [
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

''' + s[b:]

# ───────── evaluation text ─────────
set_const("RES_INTRO", '''RES_INTRO = (
    "The evaluation is limited to what can be measured today, and three kinds of evidence are kept apart. Controlled software tests (146 backend tests, of which 36 are unit "
    "tests and 110 integration tests of the API against PostgreSQL, plus 13 unit tests of the evaluation code and 25 end-to-end HTTP checks of the Docker deployment, all "
    "passing) verify behaviour, not user outcomes. Synthetic-data evaluations (retrieval and abuse detection) use data generated or written by the authors. Real-world "
    "evidence: none; no pilot, user study, satisfaction survey or project-outcome measurement has been carried out. Each experiment is run by one script: the retrieval "
    "corpora use seeds 1 to 30, the abuse sets are built with seed 2026, dependencies are pinned, and software versions, hardware and code hashes are recorded "
    "automatically. The scripts, dataset generators, raw results and analysis code are available from the authors on request. The experiments ran on a single Windows laptop "
    "(Intel Core i5-1235U, 15.7 GB RAM) with Docker Desktop, PostgreSQL 15 and Python 3.11."
)''')
set_const("RES_METRICS", '''RES_METRICS = (
    "Precision@5 is the share of relevant problems among the first five results; Recall@10 the share of all relevant problems found in the first ten; MRR the mean of "
    "1/rank of the first relevant result; nDCG@10 a graded score that rewards placing relevant problems first (same topic counts 2, same category 1). For abuse detection, "
    "precision is the share of held items that were really abusive, recall the share of abusive items that were held, and F1 their harmonic mean. Retrieval results are means "
    "over independent runs with 95% t-intervals; paired differences use paired t-tests with Holm correction over all 15 comparison-metric pairs; abuse proportions use Wilson intervals."
)''')
rep("significant after Holm correction, but", "significant after Holm correction (all 15 adjusted p below 0.0001), but")
set_const("T2_TEXT", '''T2_TEXT = (
    "Table II and Figure 4 report the rule-based abuse detector (no machine learning) on a synthetic, team-written test set of 363 items (188 abusive, 175 benign) that "
    "contains hard negatives and deliberately evasive abuse; 95% Wilson intervals are in brackets. The threshold of 0.40 was selected on a separate development set of 196 "
    "items (the highest threshold whose F1 was within 0.01 of the best development F1, a rule fixed after inspecting the development results); the detector and the test "
    "file were then hash-frozen before scoring. The frozen evaluation was executed three times with identical results, so these are repetitions of one deterministic "
    "evaluation, not independent experiments. Before the freeze, inspecting the development set led to one general detector rule and to a correction of the dataset; "
    "neither used test results."
)''')
set_const("T3_AFTER", '''T3_AFTER = (
    "Ranked search is the slowest method and its cost grows with the corpus, because every matching problem must be scored: its mean rises from 13.7 ms (100 problems) to "
    "115.6 ms (5000), with a 95th percentile of 288.7 ms, whereas category-only retrieval stays between 11.4 and 13.7 ms. Posting took 64.7 ms with abuse detection enabled "
    "and 28.5 ms without, a difference of 36.2 ms (95% CI 28.3 to 44.1), so screening more than doubles the time to create a post on this machine. The database grew from "
    "about 1000 to 1500 problems during this test and the two conditions were not interleaved, so this is an estimate for this setup. The values describe this software on "
    "one non-dedicated laptop, not production latency, concurrent users or network delay."
)''')
set_const("T4_TEXT", '''T4_TEXT = (
    "No pilot, user study, user-satisfaction measurement or project-outcome measurement has been carried out, and no real user has used the platform. A pilot protocol and "
    "a System Usability Scale questionnaire are prepared, and the platform provides aggregate analytics. Table V lists the metrics that remain to be collected."
)''')
rep('["Completed projects", "cannot be measured (no milestone tracking)"]', '["Completed projects", "not measurable until milestone tracking is added"]')

# ───────── limitations and adoption (planning assumptions, not findings) ─────────
rep("(vi) Without milestone tracking, \"\n    \"completed projects cannot be counted.", "(vi) Completed projects cannot be counted \"\n    \"until milestone tracking is added.")
set_const("LIM_2", '''LIM_2 = (
    "Based on the platform design and the literature on crowd-based collaboration, we expect several obstacles to real deployment; they are hypotheses for the pilot to "
    "observe, not findings. Community organisations may lack the time, staff or digital access to write good problem statements, may distrust student teams, and may "
    "hesitate to post local grievances under a person's name; the platform verifies neither that a poster is a real organisation nor that a problem is real. Student "
    "participation may be uneven because of coursework, lack of recognition and uncertainty about being chosen. Volunteer experts review without pay, so slow or "
    "inconsistent reviews can stall the workflow, and reviewers are not calibrated."
)''')
set_const("LIM_3", '''LIM_3 = (
    "Engagement after approval is a further risk, since notifications and progress tracking are planned extensions. Digital literacy and language barriers (English-only "
    "interface and abuse lexicon) may exclude some communities, and held items cost administrator time, most of them false alarms at low abuse prevalence (Section IV). "
    "Handling names, e-mail addresses and direct messages also creates data-protection obligations to be settled with the host institution before real users are admitted."
)''')
set_const("LIM_4", '''LIM_4 = (
    "The pilot protocol prepared for the platform foresees about eight weeks with a few partner organisations, student teams and a small panel of experts (planning "
    "assumptions, not results), collecting the counts of Table V from the aggregate analytics, System Usability Scale scores with confidence intervals and short optional "
    "interviews, and reporting denominators with every figure."
)''')

# ───────── equations (all rendered as editable Word equations) ─────────
rep('''def msub(base, sub):
    s = etree.Element(mq("sSub"))
    pr = etree.SubElement(s, mq("sSubPr"))
    etree.SubElement(pr, mq("ctrlPr"))
    e = etree.SubElement(s, mq("e")); e.append(mathrun(base))''', '''def msub(base, sub, plain=False):
    s = etree.Element(mq("sSub"))
    pr = etree.SubElement(s, mq("sSubPr"))
    etree.SubElement(pr, mq("ctrlPr"))
    e = etree.SubElement(s, mq("e")); e.append(mathrun(base, plain=plain))''')
rep('''def mnary(chr_, sub, sup, body_children):''', '''def mbrace(*children):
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


def mnary(chr_, sub, sup, body_children):''')
rep('''    if spec in ("wj", "qi", "wi"):
        om.append(msub(spec[0], spec[1]))''', '''    if spec in ("wj", "qi", "wi"):
        om.append(msub(spec[0], spec[1]))
    elif spec == "Dc":
        om.append(msub("D", "c"))
    elif spec == "vp":
        om.append(mathrun("v")); om.append(mparen(mathrun("p")))
    elif spec == "Qq":
        om.append(mathrun("Q")); om.append(mparen(mathrun("q")))
    elif spec == "rho":
        om.append(mathrun("ρ"))''')
rep('''    set_equation(B[39], [mathrun("risk", plain=True), mathrun("=1−"), mnary("∏", [mathrun("j")], None, [mparen(mathrun("1−"), msub("w", "j"))]), mparen(mathrun("1"))])''',
    '''    set_equation(B[39], [mathrun("risk", plain=True), mathrun("=1−"), mnary("∏", [mathrun("j∈S")], None, [mparen(mathrun("1−"), msub("w", "j"))]), mparen(mathrun("1"))])''')
rep('''    set_equation(B[46], [mathrun("R=F"), mparen(mathrun("q,c")), mparen(mathrun("2"))])''',
    '''    set_equation(B[46], [mathrun("R"), mparen(mathrun("q,c")), mathrun("="), msub("top", "k", plain=True),
                         mparen(mbrace(mathrun("p∈"), msub("D", "c"), mathrun(":"), mathrun("v"), mparen(mathrun("p")), mathrun("@@"), mathrun("Q"), mparen(mathrun("q"))),
                                mathrun(",ρ")), mparen(mathrun("2"))])
    eq3 = strip_ids(copy.deepcopy(B[46]))
    set_equation(eq3, [mathrun("ρ"), mparen(mathrun("p,q")), mathrun("="), mathrun("ts_rank_cd", plain=True),
                       mparen(mathrun("v"), mparen(mathrun("p")), mathrun(","), mathrun("Q"), mparen(mathrun("q"))), mparen(mathrun("3"))])
    gap3 = strip_ids(copy.deepcopy(B[47]))
    B[46].addnext(eq3); B[46].addnext(gap3)''')
rep('''    runs = B[56].findall(q("r"))''', '''    for mt in B[54].iter(mq("t")):                       # the approval-rate equation keeps its form; only its number moves from (3) to (4)
        if mt.text == "3":
            mt.text = "4"
    runs = B[56].findall(q("r"))''')
rep('''    set_equation(B[62], [mathrun("E="), mnary("∑", [mathrun("i=1")], [mathrun("4")], [msub("w", "i"), msub("q", "i")]), mparen(mathrun("4"))])''',
    '''    set_equation(B[62], [mathrun("E="), mfrac([mnary("∑", [mathrun("i=1")], [mathrun("4")], [msub("w", "i"), msub("q", "i")])],
                                               [mnary("∑", [mathrun("i=1")], [mathrun("4")], [msub("w", "i")])]), mparen(mathrun("5"))])''')

# ───────── algorithm paragraphs: one extra line (11 steps) ─────────
rep('''    for k, (lead, rest) in enumerate(ALG_STEPS):
        set_bold_lead(B[86 + k], lead, rest)''', '''    extra_step = strip_ids(copy.deepcopy(B[95]))
    B[95].addnext(extra_step)
    steps = [B[86 + k] for k in range(10)] + [extra_step]
    for para, (lead, rest) in zip(steps, ALG_STEPS):
        set_bold_lead(para, lead, rest)''')

# ───────── layout: the only subsection heading that lacked a blank line above it ─────────
rep('''    set_text(B[44], T33)''', '''    B[42].addprevious(strip_ids(copy.deepcopy(B[40])))
    set_text(B[44], T33)''')

P.write_text(s, encoding="utf-8")
print("patched OK")
