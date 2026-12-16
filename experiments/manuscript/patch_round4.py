"""Round-4 patch: remove duplicated statements to keep the paper close to its original length (no result or caveat is dropped)."""
import pathlib
import sys

P = pathlib.Path(__file__).resolve().parent / "build_docx.py"
s = P.read_text(encoding="utf-8")


def set_const(name, source):
    global s
    start = s.index(f"\n{name} = ") + 1
    after = s[start + len(name) + 3:start + len(name) + 4]
    if after == "(":
        end = s.index("\n)\n", start) + 3
    elif after == "[":
        end = s.index(']\n', start) + 2
    else:
        end = s.index("\n", start) + 1
    s = s[:start] + source.rstrip("\n") + "\n" + s[end:]


set_const("T31", '''T31 = (
    "CommUnity consists of a Next.js frontend, a FastAPI backend and a PostgreSQL database, packaged with Docker. The backend exposes a REST API with JWT authentication "
    "(e-mail and password, or Google sign-in) and stores uploaded files on local disk; no Redis or other caching layer is used. Every submission is validated, screened "
    "(Section 3.2) and stored with its status. The general architecture of the proposed platform, CommUnity, is shown in Figure 2."
)''')
set_const("T38", '''T38 = (
    "Authors see the moderation status of their submissions, and teams receive the expert's feedback and can revise, with each review kept in the history. The platform also "
    "provides aggregate analytics for administrators and a System Usability Scale questionnaire prepared for a pilot. Milestone and progress tracking after approval, "
    "notifications, automatic team or expert recommendation and multilingual support are planned extensions."
)''')
set_const("RES_INTRO", '''RES_INTRO = (
    "The evaluation is limited to what can be measured today, and three kinds of evidence are kept apart. Controlled software tests (146 backend tests, 36 unit and 110 "
    "integration tests of the API against PostgreSQL, plus 13 unit tests of the evaluation code and 25 end-to-end checks of the Docker deployment, all passing) verify "
    "behaviour, not user outcomes. Synthetic-data evaluations (retrieval and abuse detection) use data generated or written by the authors. Real-world evidence: none; no "
    "pilot, user study, satisfaction survey or project-outcome measurement has been carried out. Each experiment is run by one script: the retrieval corpora use seeds 1 to "
    "30, the abuse sets are built with seed 2026, dependencies are pinned, and software versions, hardware and code hashes are recorded automatically. The scripts, dataset "
    "generators, raw results and analysis code are available from the authors on request. The experiments ran on a single Windows laptop (Intel Core i5-1235U, 15.7 GB RAM) "
    "with Docker Desktop, PostgreSQL 15 and Python 3.11."
)''')
set_const("RES_METRICS", '''RES_METRICS = (
    "Precision@5 (P@5) is the share of relevant problems among the first five results; Recall@10 (R@10) the share of all relevant problems found in the first ten; MRR the "
    "mean of 1/rank of the first relevant result; nDCG@10 a graded score rewarding relevant problems placed first (same topic 2, same category 1). For abuse detection, "
    "precision is the share of held items that were abusive, recall the share of abusive items held, and F1 their harmonic mean. Retrieval results are means over runs with "
    "95% t-intervals; paired differences use paired t-tests with Holm correction over all 15 comparison-metric pairs; abuse proportions use Wilson intervals."
)''')
set_const("T1_TEXT", '''T1_TEXT = (
    "Table I and Figure 3 compare retrieval quality over 30 independent runs, each with a synthetic corpus of 400 problems from 45 latent topics and 135 labelled queries. A "
    "problem is relevant if it was generated from the query's topic, so relevance is defined by the generator, not by word overlap; synonyms are not generated. The systems "
    "are B1 keyword, B1c keyword with category filter, B2 category only, P ranked and Pc ranked with category filter. Cells are mean ± SD over the 30 runs."
)''')
set_const("T3_TEXT", '''T3_TEXT = (
    "Table IV and Figure 5 show the response time of GET /api/problems over HTTP on one machine, with one API worker and a sequential client. Each corpus size was measured on "
    "five fresh server starts, each serving the three methods in turn (30 warm-up requests discarded, 200 measured per method and start); posting was measured on five fresh "
    "starts per condition (10 warm-up, 40 measured). In total 9000 search and 400 posting responses were analysed, none with an error status. Cells are mean ± SD of the five runs."
)''')
set_const("LIM_2", '''LIM_2 = (
    "Based on the platform design and the literature on crowd-based collaboration, we expect several obstacles to real deployment; they are hypotheses for the pilot to "
    "observe, not findings. Community organisations may lack the time, staff or digital access to write good problem statements, may distrust student teams, and may "
    "hesitate to post local grievances under a person's name; the platform verifies neither that a poster is a real organisation nor that a problem is real. Student "
    "participation may be uneven because of coursework and lack of recognition. Volunteer experts review without pay, so slow or inconsistent reviews can stall the "
    "workflow, and reviewers are not calibrated."
)''')
set_const("LIM_3", '''LIM_3 = (
    "Engagement after approval is a further risk, since notifications and progress tracking are planned extensions. Language barriers (English-only interface and abuse "
    "lexicon) may exclude some communities, and held items cost administrator time, most of them false alarms at low abuse prevalence (Section IV). Handling names, e-mail "
    "addresses and direct messages also creates data-protection obligations to be settled with the host institution before real users are admitted."
)''')
P.write_text(s, encoding="utf-8")
print("patched OK")
