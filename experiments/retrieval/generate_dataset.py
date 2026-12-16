"""Seeded SYNTHETIC corpus + labelled queries for the retrieval experiment.

WHY SYNTHETIC: no real CommUnity corpus or search log exists yet (the platform has not been piloted). The corpus is
generated from 45 latent topics (5 per category). Relevance is defined by the generator's latent topic - NOT by word
overlap - so no retrieval method is favoured by construction:

  * each topic has 8 vocabulary terms; documents sample ~4 of them, queries sample 2-3 (so a relevant document often
    shares only some, occasionally none, of a query's words);
  * topics deliberately share words ("village", "farmers", "monitoring", "volunteers", "health"...), producing
    keyword collisions across topics;
  * documents and queries contain generic filler words ("help", "system", "improve", ...);
  * plural/singular variants are injected independently in documents and queries (stemming helps; synonym handling is
    NOT simulated, so no method is rewarded for semantic understanding it does not have);
  * 30 % of documents also mention a term from another topic (distractor).

Limits: text is template-built, so absolute scores are NOT predictive of real-world performance - only the relative
behaviour of the compared methods on this controlled data is measured.
"""
from __future__ import annotations

import random
from typing import Dict, List

# category -> list of (topic_name, [8 terms])
TOPICS: Dict[str, List[tuple]] = {
    "healthcare": [
        ("hospital_queue", ["hospital", "queue", "token", "patient", "waiting", "outpatient", "registration", "clinic"]),
        ("rural_telemedicine", ["telemedicine", "rural", "doctor", "video", "consultation", "village", "health", "remote"]),
        ("medicine_stock", ["medicine", "stock", "pharmacy", "inventory", "shortage", "drug", "supply", "expiry"]),
        ("maternal_care", ["maternal", "pregnancy", "antenatal", "mother", "midwife", "newborn", "checkup", "reminder"]),
        ("mental_health", ["mental", "counselling", "anxiety", "stress", "therapist", "wellbeing", "helpline", "support"]),
    ],
    "education": [
        ("village_tutoring", ["tutoring", "village", "student", "mathematics", "tutor", "remote", "learning", "lesson"]),
        ("exam_prep", ["exam", "preparation", "question", "practice", "mock", "syllabus", "revision", "score"]),
        ("teacher_training", ["teacher", "training", "classroom", "pedagogy", "workshop", "skill", "curriculum", "mentoring"]),
        ("digital_literacy", ["digital", "literacy", "smartphone", "elder", "internet", "safety", "workshop", "basics"]),
        ("school_dropout", ["dropout", "school", "attendance", "child", "scholarship", "retention", "parent", "counselling"]),
    ],
    "fintech": [
        ("microloan", ["microloan", "self-help", "group", "repayment", "woman", "savings", "lending", "tracking"]),
        ("upi_payments", ["upi", "payment", "merchant", "small", "shop", "qr", "digital", "wallet"]),
        ("farm_credit", ["farmer", "credit", "crop", "loan", "insurance", "harvest", "subsidy", "bank"]),
        ("fraud_awareness", ["fraud", "scam", "awareness", "phishing", "elder", "bank", "alert", "safety"]),
        ("expense_tracking", ["expense", "budget", "tracking", "household", "savings", "income", "planner", "report"]),
    ],
    "b2b services": [
        ("supplier_onboarding", ["supplier", "onboarding", "vendor", "verification", "document", "procurement", "portal", "compliance"]),
        ("invoice_automation", ["invoice", "automation", "accounting", "billing", "reconciliation", "payment", "tax", "report"]),
        ("warehouse_inventory", ["warehouse", "inventory", "logistics", "stock", "barcode", "tracking", "shipment", "dispatch"]),
        ("sme_marketplace", ["marketplace", "small", "business", "exporter", "buyer", "catalogue", "listing", "trade"]),
        ("hr_recruitment", ["recruitment", "hiring", "candidate", "resume", "screening", "interview", "job", "skill"]),
    ],
    "technology": [
        ("open_data_portal", ["open", "data", "portal", "dataset", "municipal", "transparency", "publishing", "api"]),
        ("cybersecurity_smb", ["cybersecurity", "small", "business", "password", "backup", "phishing", "training", "audit"]),
        ("iot_water_monitor", ["sensor", "water", "monitoring", "iot", "tank", "level", "alert", "village"]),
        ("low_bandwidth_app", ["offline", "app", "low", "bandwidth", "sync", "mobile", "rural", "connectivity"]),
        ("accessibility_tools", ["accessibility", "screen", "reader", "blind", "caption", "assistive", "interface", "disability"]),
    ],
    "design": [
        ("wayfinding_signage", ["signage", "wayfinding", "hospital", "map", "navigation", "visitor", "icon", "multilingual"]),
        ("civic_forms", ["form", "government", "simplify", "citizen", "layout", "plain", "language", "application"]),
        ("packaging_artisans", ["packaging", "artisan", "handicraft", "branding", "label", "product", "export", "design"]),
        ("inclusive_playground", ["playground", "inclusive", "child", "disability", "park", "equipment", "safety", "community"]),
        ("transit_map", ["bus", "route", "map", "timetable", "commuter", "schedule", "stop", "transit"]),
    ],
    "science": [
        ("water_purification", ["water", "purification", "filter", "kiosk", "village", "drinking", "contamination", "affordable"]),
        ("soil_testing", ["soil", "testing", "fertiliser", "farmer", "nutrient", "sensor", "crop", "yield"]),
        ("air_quality", ["air", "quality", "pollution", "monitoring", "particulate", "school", "sensor", "health"]),
        ("solar_cooking", ["solar", "cooker", "energy", "kitchen", "smoke", "household", "cooking", "clean"]),
        ("waste_biogas", ["biogas", "waste", "organic", "compost", "market", "methane", "kitchen", "recycling"]),
    ],
    "marketing": [
        ("local_brands", ["local", "brand", "shop", "promotion", "customer", "campaign", "neighbourhood", "loyalty"]),
        ("social_media_ngo", ["social", "media", "ngo", "donor", "storytelling", "campaign", "volunteer", "audience"]),
        ("farmer_direct_sales", ["farmer", "direct", "sales", "consumer", "produce", "market", "pricing", "delivery"]),
        ("tourism_village", ["tourism", "village", "homestay", "visitor", "craft", "promotion", "guide", "heritage"]),
        ("event_outreach", ["event", "outreach", "flyer", "volunteer", "awareness", "poster", "attendance", "community"]),
    ],
    "lifestyle": [
        ("elder_companionship", ["elderly", "companionship", "loneliness", "volunteer", "visit", "call", "senior", "care"]),
        ("community_gardens", ["garden", "urban", "vegetable", "community", "plot", "seed", "composting", "neighbour"]),
        ("fitness_neighbourhood", ["fitness", "neighbourhood", "exercise", "group", "park", "yoga", "health", "walking"]),
        ("recycling_drive", ["recycling", "plastic", "collection", "household", "segregation", "drive", "neighbourhood", "bin"]),
        ("pet_adoption", ["pet", "adoption", "shelter", "stray", "animal", "vaccination", "volunteer", "fostering"]),
    ],
}

GENERIC = ["community", "system", "help", "people", "local", "need", "support", "solution", "project", "improve",
           "problem", "access", "better", "new", "service", "use"]
QUERY_GENERIC = ["improve", "help", "system", "support", "solution", "project", "local", "people"]
UNCOUNTABLE = {"data", "health", "safety", "water", "energy", "stock", "wellbeing", "transparency", "tracking", "api",
               "upi", "ngo", "iot", "qr", "yield", "supply", "internet", "literacy", "automation", "compliance", "basics",
               "mathematics", "retention", "attendance", "pollution", "care", "design", "export", "reminder"}

TITLE_PATTERNS = [
    "{a} {b} for {c}",
    "Improving {a} and {b} in {c}",
    "{a} {b} {c} support",
    "Need: {a} {b}",
    "{a} for {b} {c}",
    "Better {a} {b} for the {c}",
]
DESC_PATTERNS = [
    "Our {g1} struggles with {a} and {b}. We need a {g2} that covers {c} and {d}.",
    "Many {g1} face problems with {a}. A {g2} for {b}, {c} and {d} would {g3}.",
    "We are looking for a {g2} to {g3} {a} and {b}. It should also deal with {c}.",
    "The current {a} process is slow. People affected by {b} and {c} need {g1} {g2}; {d} is a priority.",
    "A {g1} {g2} is needed for {a}, {b} and {c}. We have limited {d}.",
]


def _inflect(term: str, rng: random.Random, p: float = 0.35) -> str:
    if term in UNCOUNTABLE or term.endswith("ing") or len(term) < 4 or rng.random() > p:
        return term
    if term.endswith("ss"):
        return term + "es"
    if term.endswith("s"):
        return term[:-1]                                  # plural -> singular
    if term.endswith("y") and term[-2] not in "aeiou":
        return term[:-1] + "ies"                          # pedagogy -> pedagogies
    if term.endswith(("x", "ch", "sh")):
        return term + "es"
    return term + "s"


def generate(seed: int, n_docs: int = 400, queries_per_topic: int = 3) -> dict:
    rng = random.Random(seed)
    topics = [(cat, name, terms) for cat, lst in TOPICS.items() for (name, terms) in lst]
    counts = {name: 8 for _, name, _ in topics}
    for _ in range(max(0, n_docs - 8 * len(topics))):
        counts[rng.choice(topics)[1]] += 1

    docs: List[dict] = []
    for cat, name, terms in topics:
        for _ in range(counts[name]):
            core = terms[:4]
            picks = rng.sample(core, 2) + rng.sample(terms[4:], 2)            # ~2 core + 2 secondary terms
            if rng.random() < 0.5:
                picks[rng.randrange(4)] = rng.choice(terms)                   # sometimes any term
            rng.shuffle(picks)
            if rng.random() < 0.30:                                           # cross-topic distractor
                _, _, other = rng.choice([t for t in topics if t[1] != name])
                picks[rng.randrange(4)] = rng.choice(other)
            p = [_inflect(t, rng) for t in picks]
            title = rng.choice(TITLE_PATTERNS).format(a=p[0], b=p[1], c=p[2]).capitalize()
            desc = rng.choice(DESC_PATTERNS).format(
                a=p[0], b=p[1], c=p[2], d=p[3], g1=rng.choice(GENERIC), g2=rng.choice(GENERIC), g3=rng.choice(GENERIC))
            docs.append({"title": title, "description": desc, "category": cat, "topic": name})
    rng.shuffle(docs)                                                         # random insertion order -> random "age"
    for i, d in enumerate(docs):
        d["id"] = i

    queries: List[dict] = []
    for cat, name, terms in topics:
        for style in ("keywords", "question", "need")[:queries_per_topic]:
            n_terms = rng.choice([2, 3])
            q = [_inflect(t, rng) for t in rng.sample(terms, n_terms)]
            if style == "keywords":
                text = " ".join(q)
            elif style == "question":
                text = f"How can we {rng.choice(QUERY_GENERIC)} " + " and ".join(q) + "?"
            else:
                text = f"Looking for a {rng.choice(QUERY_GENERIC)} {' '.join(q)}"
            if rng.random() < 0.25:
                text += " " + rng.choice(QUERY_GENERIC)
            queries.append({"text": text, "category": cat, "topic": name, "style": style})
    for i, q in enumerate(queries):
        q["id"] = i

    return {
        "seed": seed,
        "synthetic": True,
        "n_docs": len(docs),
        "n_queries": len(queries),
        "n_topics": len(topics),
        "docs": docs,
        "queries": queries,
    }


if __name__ == "__main__":
    import json
    ds = generate(1)
    print(json.dumps({k: ds[k] for k in ("seed", "n_docs", "n_queries", "n_topics")}))
    for d in ds["docs"][:3]:
        print(d)
    for q in ds["queries"][:6]:
        print(q)
