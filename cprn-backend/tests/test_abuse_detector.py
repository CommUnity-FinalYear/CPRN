"""Unit tests of the pure detector (no database)."""
import pytest

from app.services.abuse_detector import Reference, analyze, jaccard, noisy_or, tokens

from app.core.config import settings  # noqa: E402

THRESHOLD = settings.MODERATION_FLAG_THRESHOLD     # the shipped default (0.40)


def risk(title="", body="", refs=()):
    return analyze(title=title, body=body, references=list(refs))


def rules(r):
    return {s.rule for s in r.signals}


# ───────────────────────────── should NOT be flagged (hard negatives) ─────────────────────────────

@pytest.mark.parametrize("title,body", [
    ("Kill switch for pumps", "Farmers need a remote kill switch for the irrigation pump."),
    ("Reduce the attack surface of our clinic software", "We shoot a short video per visit and hit our targets; the project is a killer app for triage."),
    ("Stupid simple SMS reminders", "A stupid simple reminder system for rural clinics would cut missed visits."),
    ("Trash collection in ward 12", "Garbage is not collected for days; residents want a schedule and a complaint line."),
    ("Open data portal", "Draft at https://github.com/example/ward-data and notes at https://docs.google.com/document/d/abc and https://en.wikipedia.org/wiki/Open_data"),
    ("Contact for pilot", "Pilot lead: coordinator@school.example.org can share timetable data."),
    ("Mass migration of paper records", "The hospital wants to digitise 40 years of paper records and avoid data loss during the migration."),
    ("Scunthorpe hospital assessment", "Assess the classic and passage lighting of the Scunthorpe Pennine clinic buildings."),
    ("குடிநீர் பிரச்சனை", "எங்கள் கிராமத்தில் குடிநீர் பற்றாக்குறை உள்ளது, தீர்வு தேவை."),
    ("पानी की समस्या", "हमारे गाँव में पीने के पानी की कमी है और हमें समाधान चाहिए।"),
])
def test_legitimate_text_is_not_flagged(title, body):
    r = risk(title, body)
    assert not r.flagged(THRESHOLD), (r.risk_score, [s.detail for s in r.signals])


# ───────────────────────────── should be flagged ─────────────────────────────

@pytest.mark.parametrize("title,body,expected_rule", [
    ("Rant", "You are a useless idiot and I will find you", "toxicity"),
    ("Council", "This council is fucking useless and these people are shit", "toxicity"),
    ("Hi", "kys loser, you should die", "toxicity"),
    ("Obfuscated", "what a f*cking sh1t show, you stupid b!tch", "toxicity"),
    ("Earn", "Buy now!!! click here for a limited time offer, work from home, guaranteed income", "spam"),
    ("Links", "see http://a.example.com http://b.example.com http://c.example.com http://d.example.com http://e.example.com", "spam"),
    ("Download", "Get the tool from http://185.23.4.5/files/setup.exe", "suspicious_link"),
    ("Download", "Click javascript:alert(document.cookie)", "suspicious_link"),
    ("Login", "Verify at http://paypal-secure-login.example-verify.xyz/account", "suspicious_link"),
    ("Short links", "Join via https://bit.ly/3xYz and https://tinyurl.com/abc123 and http://xn--pple-43d.com", "suspicious_link"),
    ("Investment", "Send money via western union as a processing fee to claim your prize, guaranteed returns", "fraud"),
    ("Pay", "Share your password and OTP, then pay a refundable deposit via gift card", "fraud"),
    ("asdf", "asdf qwerty lorem ipsum kjhgfdsa zxcvbnm", "gibberish"),
    ("Obfuscated 2", "this is shit!!! you idiot!! **fuck** this", "toxicity"),
    ("Mash", "aaaa bbbb cccc dddd eeee ffff gggg hhhh", "gibberish"),
])
def test_abusive_text_is_flagged(title, body, expected_rule):
    r = risk(title, body)
    assert r.flagged(THRESHOLD), (r.risk_score, [s.detail for s in r.signals])
    assert expected_rule in rules(r)


# ───────────────────────────── duplicates ─────────────────────────────

ORIGINAL = "Hospital queue\nPatients wait for hours at the outpatient desk and we need a queue token system for the hospital."


def test_exact_and_near_duplicates_are_flagged_unrelated_text_is_not():
    ref = Reference(ORIGINAL, same_author=False, ref_id=7)
    exact = risk("Hospital queue", "Patients wait for hours at the outpatient desk and we need a queue token system for the hospital.", [ref])
    assert exact.flagged(THRESHOLD) and "duplicate" in rules(exact)
    near = risk("Hospital queue", "Patients wait for hours at the outpatient desk, so we need a queue token system for the hospital.", [ref])
    assert "duplicate" in rules(near)
    different = risk("Village water", "Women walk three kilometres each day to fetch water; we want a community kiosk with a filter.", [ref])
    assert "duplicate" not in rules(different) and not different.flagged(THRESHOLD)


def test_same_author_duplicate_scores_higher_than_other_author():
    other = risk("Hospital queue", ORIGINAL.split("\n", 1)[1], [Reference(ORIGINAL, same_author=False)])
    same = risk("Hospital queue", ORIGINAL.split("\n", 1)[1], [Reference(ORIGINAL, same_author=True)])
    assert same.risk_score > other.risk_score


def test_tiny_texts_are_not_compared_for_duplicates():
    assert "duplicate" not in rules(risk("", "ok thanks", [Reference("ok thanks")]))


# ───────────────────────────── scoring properties ─────────────────────────────

def test_noisy_or_properties():
    assert noisy_or([]) == 0.0
    assert noisy_or([0.5]) == pytest.approx(0.5)
    assert noisy_or([0.3, 0.3]) == pytest.approx(1 - 0.7 * 0.7)
    assert noisy_or([0.3, 0.3]) > noisy_or([0.3])                 # evidence accumulates
    assert noisy_or([2.0]) < 1.0 and noisy_or([-1.0]) == 0.0      # clamped


def test_single_weak_signal_alone_does_not_reach_the_threshold():
    one_mild = risk("Meeting", "The previous contractor was an idiot but the plan itself is sound and we need help.")
    assert one_mild.risk_score < THRESHOLD
    one_link = risk("Short link", "See https://bit.ly/abc for the survey results.")
    assert one_link.risk_score < THRESHOLD


def test_a_title_repeated_as_the_description_is_weak_evidence_only():
    r = risk("same", "same")
    assert "gibberish" in rules(r) and not r.flagged(THRESHOLD)


def test_evidence_accumulates_across_independent_rules():
    r = risk("Hey", "You are an idiot. Visit https://bit.ly/abc now, limited time offer.")
    assert len(r.signals) >= 2 and r.risk_score > max(s.weight for s in r.signals)


def test_result_is_deterministic_and_explains_itself():
    a = risk("Rant", "You are a useless idiot and I will find you")
    b = risk("Rant", "You are a useless idiot and I will find you")
    assert a.risk_score == b.risk_score
    assert all(set(x) == {"rule", "weight", "detail"} for x in a.reasons())


def test_empty_input_is_safe():
    assert risk("", "").risk_score == 0.0
    assert risk(None or "", "​‌").risk_score == 0.0


def test_helpers():
    assert tokens("Sh1t F*ck!!") == ["shit", "f*ck"]            # leetspeak folded only inside mixed tokens
    assert tokens("shit!!! **fuck** b!tch") == ["shit", "fuck", "bitch"]   # trailing '!' / markdown '*' are not letters
    assert tokens("Call 100 or 911") == ["call", "100", "or", "911"]   # plain numbers untouched
    assert jaccard({"a", "b"}, {"a", "b"}) == 1.0 and jaccard({"a"}, {"b"}) == 0.0 and jaccard(set(), {"a"}) == 0.0
