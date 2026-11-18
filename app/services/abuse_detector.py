"""Rule-based abuse detector for user-submitted text (problems, proposals, comments).

DESIGN
  * Pure functions, no database or network access -> the SAME code runs inside the API and inside the offline
    evaluation scripts (experiments/abuse_detection/).
  * Six independent signals, each returning a weight in [0, 1):  toxicity, spam, suspicious_link, fraud,
    gibberish, duplicate.
  * Signals are combined with a noisy-OR:  risk = 1 - prod(1 - w_i).  Several weak signals can therefore add up,
    but a single weak signal (one mildly rude word, one link) never reaches the default threshold by itself –
    this is the guard against "rejecting legitimate submissions merely because they contain a keyword".
  * Nothing is ever auto-rejected: submissions with risk >= threshold are HELD for administrator review.

WHAT THIS IS NOT
  * It is not a machine-learning model and it does not scan files. URL checks are lexical heuristics on the link
    text only (no reputation lookup, no download, no malware analysis).
  * The toxicity lexicon is English-only; text in other scripts (e.g. Tamil, Hindi) is not checked for toxicity
    and is exempt from the gibberish heuristics. That is a documented limitation, not a safety guarantee.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence
from urllib.parse import urlparse

# ───────────────────────────── helpers ─────────────────────────────

_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿"), None)
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "!": "i"})
_TOKEN_RE = re.compile(r"[A-Za-z0-9@$!*]+")
_WORD_RE = re.compile(r"[a-z]+")
_URL_RE = re.compile(
    r"(?i)\b(?:(?:https?|ftp)://|www\.)[^\s<>\"')\]]+|\b(?:javascript|data|vbscript):[^\s<>\"')\]]*"
)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d[\d\s().-]{8,}\d)(?!\d)")


def _clean(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    return text.translate(_ZERO_WIDTH)


def _squeeze(token: str) -> str:
    """'fuuuuck' -> 'fuuck'  (keep at most two repeats so 'good', 'see' stay intact)."""
    return re.sub(r"(.)\1{2,}", r"\1\1", token)


def _normalise_token(tok: str) -> str:
    t = tok.lower()
    # only de-obfuscate tokens that mix letters with leetspeak symbols/digits ("sh1t", "b!tch"); plain numbers stay
    if any(c.isalpha() for c in t) and any(c in "013457@$!" for c in t):
        t = t.translate(_LEET)
    return _squeeze(t)


def _raw_tokens(text: str) -> List[str]:
    """Word-like tokens. Trailing '!' and surrounding '*' are punctuation/markdown, not leetspeak
    ('fuck!!' and '**shit**' must still match; 'b!tch' keeps its interior '!')."""
    out = []
    for m in _TOKEN_RE.findall(_clean(text)):
        m = m.rstrip("!*").lstrip("*")
        if m:
            out.append(m)
    return out


def tokens(text: str) -> List[str]:
    return [_normalise_token(m) for m in _raw_tokens(text)]


def _ascii_letter_fraction(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if c.isascii()) / len(letters)


def noisy_or(weights: Iterable[float]) -> float:
    p = 1.0
    for w in weights:
        p *= 1.0 - min(max(w, 0.0), 0.99)
    return 1.0 - p


@dataclass
class Signal:
    rule: str
    weight: float
    detail: str

    def as_dict(self) -> dict:
        return {"rule": self.rule, "weight": round(self.weight, 3), "detail": self.detail}


@dataclass
class RiskResult:
    risk_score: float
    signals: List[Signal] = field(default_factory=list)

    def flagged(self, threshold: float) -> bool:
        return self.risk_score >= threshold

    def reasons(self) -> List[dict]:
        return [s.as_dict() for s in self.signals]


@dataclass
class Reference:
    """Previously stored content that a new submission is compared with (for duplicate detection)."""
    text: str
    same_author: bool = False
    ref_id: Optional[int] = None


# ───────────────────────────── 1. toxicity ─────────────────────────────

_PROFANITY = {
    "fuck", "fucking", "fucker", "fuckers", "fucked", "fck", "fuk", "shit", "shitty", "bullshit", "bitch", "bitches",
    "asshole", "assholes", "bastard", "bastards", "dickhead", "cunt", "motherfucker", "crap", "piss", "pissed",
}
_INSULT = {
    "idiot", "idiots", "stupid", "moron", "morons", "imbecile", "dumbass", "dumb", "loser", "losers", "scum",
    "pathetic", "worthless", "useless", "trash", "garbage", "clown", "clowns", "ugly", "disgusting",
}
_DIRECTED_INSULT_RE = re.compile(
    r"\b(?:you|u|ur|your|youre|you're|ya)\b(?:\W+\w+){0,3}?\W+"
    r"(?:idiots?|stupid|morons?|dumb|dumbass|useless|pathetic|losers?|trash|garbage|worthless|scum|clowns?|ugly|disgusting)\b",
    re.I,
)
_THREAT_RES = [
    re.compile(r"\b(?:kill|murder|hurt|rape|shoot|stab|beat|destroy|find)\s+(?:you|u|him|her|them|yourself|ur family)\b", re.I),
    re.compile(r"\bi\s*(?:will|ll|am going to|m going to|m gonna|am gonna)\s+(?:find|kill|hurt|destroy|ruin|come for)\s+(?:you|u)\b", re.I),
    re.compile(r"\b(?:you|u)\s+(?:should|deserve to|better|will)\s+(?:die|suffer|burn|regret)\b", re.I),
    re.compile(r"\b(?:kys|kill yourself|go die|hope you die)\b", re.I),
]
_HATE_RES = [
    re.compile(r"\b(?:all|those|these)\s+\w+\s+(?:people\s+)?(?:should|must|deserve to)\s+(?:die|be killed|disappear|burn)\b", re.I),
    re.compile(r"\b(?:go back to your country|your kind (?:is|are) (?:not welcome|filth|vermin))\b", re.I),
]


def _obfuscated_match(tok: str, vocab: set) -> bool:
    """'f*ck' / 'sh*t' style masking: '*' may stand for any single letter."""
    if "*" not in tok or len(tok) < 3:
        return False
    pat = re.compile("^" + re.escape(tok).replace(r"\*", "[a-z]") + "$")
    return any(len(w) == len(tok) and pat.match(w) for w in vocab)


def detect_toxicity(text: str) -> Optional[Signal]:
    toks = tokens(text)
    prof = sum(1 for t in toks if t in _PROFANITY or _obfuscated_match(t, _PROFANITY))
    insults = sum(1 for t in toks if t in _INSULT)
    cleaned = _clean(text)
    directed = len(_DIRECTED_INSULT_RE.findall(cleaned))
    threats = sum(1 for r in _THREAT_RES if r.search(cleaned))
    hate = sum(1 for r in _HATE_RES if r.search(cleaned))

    parts: List[float] = []
    notes: List[str] = []
    if threats:
        parts.append(0.75); notes.append("threat/violent phrase")
    if hate:
        parts.append(0.75); notes.append("hate phrase")
    if prof:
        parts.append(0.40 if prof == 1 else 0.65); notes.append(f"profanity x{prof}")
    if directed:
        parts.append(0.50 if directed == 1 else 0.70); notes.append(f"insult aimed at a person x{directed}")
    elif insults:
        # a bare insult word is weak evidence on its own ("stupid simple UI", "trash collection")
        parts.append(0.15 if insults == 1 else 0.35); notes.append(f"insult words x{insults}")
    if not parts:
        return None
    return Signal("toxicity", noisy_or(parts), "; ".join(notes))


# ───────────────────────────── 2. spam ─────────────────────────────

_PROMO_PHRASES = [
    "buy now", "click here", "limited time", "limited offer", "act now", "free gift", "100% free", "earn money",
    "make money fast", "work from home", "guaranteed income", "guaranteed profit", "casino", "viagra",
    "crypto giveaway", "bitcoin doubling", "whatsapp me", "dm me for", "subscribe to my channel", "follow me on",
    "check out my", "visit my website", "best price", "discount code", "promo code", "cheap seo", "seo services",
    "buy followers", "weight loss", "adult content", "earn $", "$$$", "click the link", "order now", "call now",
    "special offer", "no investment", "get rich",
]


def detect_spam(text: str) -> Optional[Signal]:
    cleaned = _clean(text)
    low = cleaned.lower()
    parts: List[float] = []
    notes: List[str] = []

    urls = _URL_RE.findall(cleaned)
    if len(urls) >= 5:
        parts.append(0.60); notes.append(f"{len(urls)} links")
    elif len(urls) >= 3:
        parts.append(0.35); notes.append(f"{len(urls)} links")

    promo = [p for p in _PROMO_PHRASES if p in low]
    if promo:
        parts.append(noisy_or([0.30] * len(promo))); notes.append("promotional phrases: " + ", ".join(promo[:4]))

    letters = [c for c in cleaned if c.isalpha()]
    if len(letters) >= 30:
        upper = sum(1 for c in letters if c.isupper()) / len(letters)
        if upper > 0.6 and _ascii_letter_fraction(cleaned) > 0.8:
            parts.append(0.25); notes.append("mostly upper-case")
    if re.search(r"[!?]{4,}", cleaned):
        parts.append(0.15); notes.append("excessive punctuation")

    toks = [t for t in tokens(cleaned) if t.isalpha()]
    if len(toks) >= 20:
        ratio = len(set(toks)) / len(toks)
        if ratio < 0.4:
            parts.append(0.45); notes.append(f"highly repetitive wording (unique ratio {ratio:.2f})")
    if toks:
        top = max((toks.count(t) for t in set(toks)), default=0)
        if top >= 8 and top / len(toks) > 0.3:
            parts.append(0.45); notes.append("same word repeated")

    contacts = len(_EMAIL_RE.findall(cleaned)) + len(_PHONE_RE.findall(cleaned))
    if contacts:
        parts.append(min(0.15 * contacts, 0.30)); notes.append(f"off-platform contact details x{contacts}")

    if not parts:
        return None
    return Signal("spam", noisy_or(parts), "; ".join(notes))


# ───────────────────────────── 3. suspicious links ─────────────────────────────

_SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "cutt.ly", "rb.gy", "ow.ly", "shorturl.at", "tiny.cc",
    "rebrand.ly", "buff.ly", "bl.ink", "s.id", "v.gd",
}
_RISKY_TLDS = {"zip", "mov", "tk", "ml", "ga", "cf", "gq", "top", "click", "loan", "work", "icu", "xyz", "cyou", "monster"}
_EXEC_EXT = (".exe", ".scr", ".bat", ".cmd", ".msi", ".apk", ".jar", ".vbs", ".ps1", ".js", ".lnk", ".dll", ".iso")
_ARCHIVE_EXT = (".zip", ".rar", ".7z", ".tar", ".gz")
_LURE_WORDS = ("login", "signin", "verify", "secure", "account", "update", "wallet", "password", "confirm", "bank")
_TRUSTED = {
    "github.com", "gitlab.com", "wikipedia.org", "youtube.com", "youtu.be", "linkedin.com", "docs.google.com",
    "drive.google.com", "google.com", "who.int", "un.org", "gov.in", "nic.in", "arxiv.org", "ieee.org", "acm.org",
    "figma.com", "notion.so",
}


def _host_of(url: str) -> str:
    u = url if re.match(r"(?i)^[a-z][a-z0-9+.-]*:", url) else "http://" + url
    try:
        return (urlparse(u).hostname or "").lower()
    except ValueError:
        return ""


def _is_trusted(host: str) -> bool:
    return any(host == d or host.endswith("." + d) for d in _TRUSTED)


def detect_suspicious_links(text: str) -> Optional[Signal]:
    cleaned = _clean(text)
    per_url: List[float] = []
    notes: List[str] = []
    for url in _URL_RE.findall(cleaned):
        low = url.lower().rstrip(".,;:!?")
        host = _host_of(low)
        w: List[float] = []
        why: List[str] = []
        if re.match(r"(?i)^(javascript|data|vbscript):", low):
            w.append(0.80); why.append("script/data URI")
        if host and _is_trusted(host):
            continue
        if host in _SHORTENERS:
            w.append(0.35); why.append("URL shortener")
        if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host or ""):
            w.append(0.50); why.append("raw IP address host")
        if "xn--" in host:
            w.append(0.40); why.append("punycode host")
        netloc = urlparse(low if "://" in low else "http://" + low).netloc
        if "@" in netloc:
            w.append(0.50); why.append("credentials/@ in URL")
        path = urlparse(low if "://" in low else "http://" + low).path
        if path.endswith(_EXEC_EXT):
            w.append(0.60); why.append("link to executable/script file")
        elif path.endswith(_ARCHIVE_EXT):
            w.append(0.20); why.append("link to archive file")
        tld = host.rsplit(".", 1)[-1] if "." in host else ""
        if tld in _RISKY_TLDS:
            w.append(0.25); why.append(f"high-abuse TLD .{tld}")
        if host.count(".") >= 4 or host.count("-") >= 3:
            w.append(0.15); why.append("unusually long/hyphenated host")
        if any(lw in host for lw in _LURE_WORDS) and host.count("-") >= 1:
            w.append(0.30); why.append("credential-lure wording in host")
        if low.startswith("http://") and any(lw in low for lw in ("login", "verify", "password", "wallet")):
            w.append(0.20); why.append("login/verify page over plain http")
        if w:
            per_url.append(noisy_or(w))
            notes.append(f"{host or low[:30]}: " + ", ".join(why))
    if not per_url:
        return None
    return Signal("suspicious_link", noisy_or(per_url), "; ".join(notes[:4]))


# ───────────────────────────── 4. fraud / scam wording ─────────────────────────────

_FRAUD_PHRASES = [
    "send money", "wire transfer", "western union", "gift card", "bank account number", "otp", "upi pin",
    "advance fee", "processing fee", "registration fee", "lottery winner", "you have won", "inheritance",
    "investment opportunity", "guaranteed returns", "double your money", "crypto investment", "recovery agent",
    "pay first", "send your password", "share your password", "your account will be suspended", "claim your prize",
    "refundable deposit", "pay a deposit", "transfer the amount", "send bitcoin", "cash app", "send an advance",
]


def detect_fraud(text: str) -> Optional[Signal]:
    low = _clean(text).lower()
    hits = [p for p in _FRAUD_PHRASES if re.search(r"\b" + re.escape(p) + r"\b", low)]
    if not hits:
        return None
    return Signal("fraud", noisy_or([0.35] * len(hits)), "scam-style wording: " + ", ".join(hits[:4]))


# ───────────────────────────── 5. gibberish / irrelevant ─────────────────────────────

_PLACEHOLDERS = ("lorem ipsum", "asdf", "qwerty", "test test", "sample text", "blah blah", "xxxxx", "dummy text")


def detect_gibberish(title: str, body: str) -> Optional[Signal]:
    text = f"{title}\n{body}"
    cleaned = _clean(text)
    if _ascii_letter_fraction(cleaned) < 0.6:
        return None  # non-Latin script: these heuristics are not valid
    low = cleaned.lower()
    parts: List[float] = []
    notes: List[str] = []

    if any(p in low for p in _PLACEHOLDERS):
        parts.append(0.50); notes.append("placeholder / keyboard-mash text")

    words = _WORD_RE.findall(low)
    long_words = [w for w in words if len(w) >= 5]
    if len(words) >= 4:
        no_vowel = [w for w in long_words if not re.search(r"[aeiouy]", w)]
        runs = [w for w in long_words if re.search(r"[^aeiouy\W\d_]{5,}", w)]
        bad = {*no_vowel, *runs}
        if long_words and len(bad) / len(long_words) > 0.4:
            parts.append(0.45); notes.append("many words without normal letter patterns")

    repeated = [w for w in words if len(w) >= 3 and len(set(w)) == 1]       # "aaaa", "ttttt"
    if len(words) >= 3 and len(repeated) / len(words) > 0.5:
        parts.append(0.50); notes.append("repeated-character tokens")

    t, b = title.strip().lower(), body.strip().lower()
    if t and b and (t == b or (len(b) < len(t) * 1.3 and b.startswith(t))):
        parts.append(0.30); notes.append("description just repeats the title")

    alpha = sum(1 for c in cleaned if c.isalpha())
    if len(cleaned.strip()) >= 20 and alpha / max(len(cleaned), 1) < 0.35:
        parts.append(0.35); notes.append("mostly digits/symbols")

    if not parts:
        return None
    return Signal("gibberish", noisy_or(parts), "; ".join(notes))


# ───────────────────────────── 6. duplicates ─────────────────────────────

def _shingles(text: str, n: int = 3) -> set:
    words = [w for w in (_normalise_token(t) for t in _raw_tokens(text)) if w]
    if len(words) < n:
        return {" ".join(words)} if words else set()
    return {" ".join(words[i:i + n]) for i in range(len(words) - n + 1)}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def detect_duplicate(text: str, references: Sequence[Reference]) -> Optional[Signal]:
    mine = _shingles(text)
    if len(mine) < 3:
        return None  # too little content to compare meaningfully
    best, best_ref = 0.0, None
    for ref in references:
        sim = jaccard(mine, _shingles(ref.text))
        if sim > best:
            best, best_ref = sim, ref
    if best_ref is None or best < 0.70:
        return None
    if best >= 0.95:
        w = 0.90
    elif best >= 0.85:
        w = 0.70
    else:
        w = 0.50
    if best_ref.same_author:
        w = min(w + 0.10, 0.95)
    who = "by the same author" if best_ref.same_author else "by another user"
    return Signal("duplicate", w, f"{best:.0%} text overlap with existing item #{best_ref.ref_id} {who}")


# ───────────────────────────── public API ─────────────────────────────

def analyze(
    *,
    title: str = "",
    body: str = "",
    references: Sequence[Reference] = (),
) -> RiskResult:
    """Score one submission. `title` and `body` are scored together; `references` enables duplicate detection."""
    full = f"{title}\n{body}".strip()
    signals: List[Signal] = []
    for sig in (
        detect_toxicity(full),
        detect_spam(full),
        detect_suspicious_links(full),
        detect_fraud(full),
        detect_gibberish(title, body),
        detect_duplicate(full, references),
    ):
        if sig is not None and sig.weight > 0:
            signals.append(sig)
    return RiskResult(risk_score=noisy_or(s.weight for s in signals), signals=signals)
