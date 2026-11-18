"""Keyword search + relevance ranking, and the two baseline modes used by the evaluation."""
import pytest

from tests.conftest import GOOD_PROBLEM

CORPUS = [  # created in this order, so the newest is the last one
    ("Hospital outpatient queue management", "Patients wait for hours at the outpatient registration desk.", "healthcare"),
    ("Rural water purification kiosks", "Villages need affordable clean drinking water from shared kiosks.", "science"),
    ("Online tutoring for village students", "Students in remote villages have no access to maths tutors.", "education"),
    ("Micro loan tracking for self help groups", "Women groups track small loans on paper notebooks today.", "fintech"),
    ("Patient appointment reminder messages", "Missed visits could fall if every patient received a reminder.", "healthcare"),
    ("Hospital waste segregation tracker", "Clinics mix biomedical waste with ordinary rubbish.", "healthcare"),
]


@pytest.fixture
async def corpus(client, make_user):
    owner = await make_user("community")
    ids = {}
    for title, desc, cat in CORPUS:
        r = await client.post("/api/problems", json=dict(GOOD_PROBLEM, title=title, description=desc, details=None, category=cat), headers=owner["headers"])
        assert r.status_code == 201 and r.json()["moderation_status"] == "approved", r.text
        ids[title.split()[0] + "-" + title.split()[1]] = r.json()["id"]
    ids["owner"] = owner
    return ids


async def search(client, **params):
    r = await client.get("/api/problems", params=params)
    assert r.status_code == 200, r.text
    return [p["title"] for p in r.json()]


async def test_ranked_search_puts_the_best_match_first(client, corpus):
    ranked = await search(client, q="hospital queue")
    assert ranked[0] == "Hospital outpatient queue management"          # matches BOTH terms in the title
    assert "Hospital waste segregation tracker" in ranked                # matches one term
    # the plain keyword baseline cannot rank: newest-first puts the waste tracker on top
    keyword = await search(client, q="hospital queue", mode="keyword")
    assert keyword[0] == "Hospital waste segregation tracker"


async def test_stemming_finds_word_variants_that_the_keyword_baseline_misses(client, corpus):
    ranked = await search(client, q="patients appointments")
    keyword = await search(client, q="patients appointments", mode="keyword")
    assert "Patient appointment reminder messages" in ranked
    assert "Patient appointment reminder messages" not in keyword     # 'patients' is not a substring of 'Patient appointment'


async def test_title_matches_outrank_description_matches(client, corpus):
    # "water" appears in the title of the kiosk problem and in no other title
    assert (await search(client, q="water"))[0] == "Rural water purification kiosks"
    # "waste" is in the title of one problem; "patients" appears in the DESCRIPTION of another
    assert (await search(client, q="waste"))[0] == "Hospital waste segregation tracker"


async def test_category_filter_and_category_baseline(client, corpus):
    only_health = await search(client, q="hospital", category="healthcare")
    assert set(only_health) == {"Hospital outpatient queue management", "Hospital waste segregation tracker"}
    # baseline 2 ignores the text and returns the whole category, newest first
    cat = await search(client, q="completely unrelated words", category="healthcare", mode="category")
    assert cat == ["Hospital waste segregation tracker", "Patient appointment reminder messages", "Hospital outpatient queue management"]
    assert await search(client, category="science") == ["Rural water purification kiosks"]


async def test_no_query_lists_newest_first_and_explicit_sort_overrides_relevance(client, corpus):
    assert (await search(client))[0] == "Hospital waste segregation tracker"
    by_date = await search(client, q="hospital queue", sort="newest")
    assert by_date[0] == "Hospital waste segregation tracker"


async def test_unmatched_and_hostile_queries_are_safe(client, corpus):
    assert await search(client, q="xyzzyplugh") == []
    assert await search(client, q="the and of") == []                       # only stop-words
    assert await search(client, q="!!! ??? ***") == []                      # no searchable terms
    assert await search(client, q="'; DROP TABLE problems; --") == []       # tokens survive as plain words only
    assert len(await search(client)) == 6                                    # table is intact
    assert (await client.get("/api/problems", params={"q": "x" * 201})).status_code == 422
    assert (await client.get("/api/problems", params={"q": "a", "mode": "bogus"})).status_code == 422


async def test_pagination(client, corpus):
    first = await search(client, category="healthcare", limit=2)
    rest = await search(client, category="healthcare", limit=2, skip=2)
    assert len(first) == 2 and len(rest) == 1 and not set(first) & set(rest)


async def test_search_respects_moderation_visibility(client, make_user, corpus):
    spammer = await make_user("community")
    r = await client.post("/api/problems", json=dict(GOOD_PROBLEM, title="Hospital cheap seo services", description="Buy now!!! click here for a limited time offer https://bit.ly/a https://bit.ly/b https://t.co/c", details=None), headers=spammer["headers"])
    assert r.json()["moderation_status"] == "pending"
    assert "Hospital cheap seo services" not in await search(client, q="hospital")
    mine = await client.get("/api/problems", params={"q": "hospital"}, headers=spammer["headers"])
    assert "Hospital cheap seo services" in [p["title"] for p in mine.json()]      # the author can still find their own
