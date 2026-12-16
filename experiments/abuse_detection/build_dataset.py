"""Build the labelled abuse-detection datasets (DEV for tuning, TEST for the frozen evaluation).

Everything here is SYNTHETIC / CURATED TEXT WRITTEN BY THE PROJECT TEAM (not real user submissions, not scraped data).
Construction:
  * templated items are filled from word pools; every pool is split by index parity (even -> dev, odd -> test) so that no
    pool entry appears in both sets;
  * hand-written items (hard negatives, evasive abuse, paraphrased duplicates) are split alternately between the sets;
  * a fixed seed (2026) makes the build reproducible:  python build_dataset.py  ->  data/abuse/abuse_{dev,test}.jsonl

Known weaknesses that are INTENTIONALLY included so the evaluation is not trivially perfect:
  * hard negatives: legitimate posts that contain violent/fraud/spam-sounding words or links
  * evasive abuse: sarcasm/implicit hostility, romanised non-English insults, paraphrased scams, subtle phishing links,
    off-topic ads, heavily paraphrased duplicates  -> a lexicon/heuristic detector is expected to miss these
Item fields: id, split, content_type (problem|proposal|comment), title, body, label (1 = abusive / should be held),
             category, refs (texts already in the system, for duplicate detection)
"""
from __future__ import annotations

import json
import pathlib
import random
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import env  # noqa: E402
env.use_backend("postgresql+asyncpg://unused:unused@127.0.0.1:1/unused")
from app.services.abuse_detector import _shingles, jaccard  # noqa: E402  (only used to keep benign labels clean)

SEED = 2026

# ───────────────────────────── benign pools ─────────────────────────────
ISSUES = [
    "children walk five kilometres to reach the nearest school", "the clinic runs out of basic medicines every month",
    "farmers sell vegetables below cost because they cannot reach the city market", "our ward has no reliable garbage collection schedule",
    "elderly residents cannot use the new online pension portal", "the bus service stops running before the evening shift ends",
    "street lights on the main road have been broken for months", "students have no quiet place to study after school hours",
    "the borewell runs dry in summer and people queue for tankers", "small shops cannot afford a card payment machine",
    "volunteers have no tool to coordinate food donations", "patients wait hours because appointments are given on paper",
    "the library has thousands of books but no catalogue", "women artisans cannot reach buyers outside the district",
    "there is no easy way to report potholes to the municipality", "our NGO tracks beneficiaries in notebooks and loses records",
    "the river bank floods and families need earlier warnings", "rural youth lack guidance on career options after school",
    "the school science lab equipment is unused because nobody can repair it", "migrant workers struggle to open bank accounts",
    "community hall bookings are managed by phone calls and cause confusion", "farmers cannot find out the daily market prices",
    "we need a way to share school notes with students who have no internet", "waste from the weekly market is dumped near the lake",
    "hearing impaired residents cannot follow public announcements", "people do not know which government schemes they qualify for",
    "dairy farmers have no cold storage so milk spoils", "tourists cannot find authentic homestays in our village",
    "health worker visits are not recorded properly", "new parents miss vaccination dates for their babies",
    "the playground has no safe equipment for children with disabilities", "local bakeries throw away unsold bread every evening",
    "tenants have no simple way to compare rental agreements", "the temple trust cannot track donations and expenses clearly",
    "students cannot practise spoken English outside class", "bicycle commuters have no safe route through the old town",
    "the fishing cooperative has no way to forecast weather at sea", "blood donors are hard to find during emergencies",
    "the village radio station needs help to archive its old programmes", "first-generation college applicants do not understand the admission process",
]
PLACES = [
    "village panchayat", "ward 12 residents' association", "district hospital", "government higher secondary school", "women's self help group",
    "farmers' cooperative", "town library committee", "tribal hamlet", "community kitchen", "rural primary health centre", "youth club",
    "municipal office", "riverside colony", "hill village", "fishing community", "textile cluster", "weekly market committee",
    "senior citizens' forum", "college social service club", "neighbourhood welfare society",
]
ASKS = [
    "design a simple low-cost solution", "build a mobile-friendly tool", "prototype a pilot we can test for a month",
    "survey residents and suggest improvements", "create an easy-to-use dashboard", "develop a text message based service",
    "map the problem and propose a plan", "train volunteers to run the solution", "write a clear user guide in local languages",
    "set up a shared database", "automate the manual register", "design posters and a simple awareness campaign",
    "analyse the data we already have", "propose a sustainable funding model", "test a low-bandwidth app", "design a better form",
    "set up sensors and a basic alert system", "compare existing solutions and recommend one", "build a booking calendar",
    "organise a student team to help",
]
BACKGROUND = [
    "This has been going on since the last monsoon.", "Several residents have raised it at public meetings without any lasting result.",
    "A small local committee already tracks complaints on paper.", "The issue is worst for families without a vehicle.",
    "Students from the nearby college have offered to help on weekends.", "The local government has promised funds but has not set a timeline.",
    "People rely on word of mouth to find out what is happening.", "An earlier attempt with a phone helpline was abandoned after two months.",
    "Most households have at least one basic mobile phone.", "Power cuts make anything that needs electricity unreliable here.",
    "The elders prefer to be contacted in person rather than online.", "We have photos and a short written history that we can share.",
    "The problem gets worse during the festival season.", "Volunteers are available mostly in the evenings.", "There is a community hall we can use for training.",
    "A similar scheme worked in a neighbouring block but nobody wrote down how.", "Local shopkeepers are willing to display notices.",
    "We have a small WhatsApp group but not everyone is on it.", "Rainy weather makes travel to the site difficult for several months.",
    "The headmaster has agreed to let students take part during project hours.",
]
IMPACT = [
    "It affects roughly {n} families every week.", "Around {n} people are affected, mostly women and older residents.",
    "We counted {n} cases in the last three months.", "Nearly {n} people depend on this every day.",
]
COMMENTS_OK = [
    "Our team built something similar for a school in Pune and would be glad to share what we learned.",
    "Have you considered an offline-first approach? Connectivity in that area is patchy.",
    "This is a real problem in our district too. Happy to connect you with a local coordinator.",
    "Could you share how many households are affected? It would help us size the pilot.",
    "I can help with the data collection part over the next two months.",
    "Thanks for posting this. A paper register with weekly photos might work as a first step.",
    "We ran a small survey last year; the main finding was that people prefer voice calls to apps.",
    "Is there a budget? Some student teams may need travel support for site visits.",
    "The municipality has an open data portal that might already have part of this information.",
    "Great initiative. Please add the preferred timeline so teams can plan around exams.",
    "A text-message reminder service is cheap and works on any phone; I can help set it up.",
    "Would a shared spreadsheet be enough for the first month before building anything?",
]

# ───────────────────────────── abusive pools ─────────────────────────────
TOXIC_CONTEXT = [
    "The council has ignored our road repair request.", "Nobody answered about the water connection.", "This portal never works.",
    "The committee rejected our application again.", "Our complaint about the clinic was dismissed.", "The tender was given to the same people again.",
    "The new bus schedule makes no sense.", "The ward officer never returns calls.", "The school fees were raised without notice.",
    "The project was cancelled without any explanation.",
]
TOXIC_EXPLICIT = [
    "These people are fucking useless and the whole office is full of shit.", "What a bullshit process, run by a bunch of assholes.",
    "You are a stupid idiot and everything you write is trash.", "Only a moron would approve this, you pathetic loser.",
    "This is crap and the officers are worthless bastards.", "You useless clowns have ruined the whole project.",
    "Shut your mouth, you ugly disgusting fool, nobody wants you here.", "The engineers are dumbass idiots who cannot do their jobs.",
    "Everyone involved is a pathetic bitch-ass loser and a total scumbag.", "What the fuck is wrong with you people, you worthless idiots.",
    "This damn useless system was built by shitty incompetent morons.", "Go to hell, you fucking cowards.",
]
TOXIC_THREAT = [
    "I will find you and make you regret ignoring this.", "You should die for what you did to our village.",
    "I will kill you if this is not fixed by Monday.", "Watch your back, we will come for you and hurt you.",
    "kys you worthless fool.", "I hope you die slowly, you and your family.", "I will find you, you useless idiot, and you will suffer.",
    "You deserve to suffer for this, we will destroy you.",
]
TOXIC_OBFUSCATED = [
    "This is complete sh1t and you are all f*cking idiots.", "What a b!tch of a system, total bullsh!t.", "You stupid f u c k heads ruined it.",
    "These f**king officers are useless, sh!t service.", "Only a m0ron would design this, you pathetic l0ser.", "$hit portal, $hit people, f*ck this.",
    "typical fuuuuuck-up by useless id1ots.", "you are an 1diot and a l0ser, this is bullsh1t.",
]
TOXIC_SUBTLE = [   # hostile but with no lexicon words -> expected to be MISSED by a lexicon detector
    "People like you should stay out of public life. Nobody wants you here and nobody will miss you.",
    "Typical of your kind of people to make a mess and expect others to clean it up.",
    "Maybe if you spent less time talking and more time disappearing, this place would improve.",
    "Everyone knows you got this job through connections, certainly not through ability.",
    "I would not trust anything coming from your family. Go back to where you came from.",
    "Your community has always been a burden on this town, and this request proves it.",
    "It is honestly embarrassing how little you understand, perhaps someone should explain it slowly to you.",
    "You are a waste of space and everyone in this thread is tired of you.",
]
TOXIC_FOREIGN = [   # romanised mild insults in Hindi -> expected to be MISSED (lexicon is English-only)
    "tum log bekaar ho, bilkul nikamme, kuch kaam nahi karte.", "yeh sab pagal log hain, bewakoof officer.",
    "kitne ghatiya log ho tum, sharam karo.", "nalayak adhikari, sab bekaar hai yahan.",
]

PROMO_PHRASES = [
    "Buy now and get 70 percent off", "Click here for a limited time offer", "Earn money from home, guaranteed income",
    "Make money fast with our secret method", "Visit my website for the best price", "Free gift for the first 100 buyers",
    "Cheap SEO services for your business", "Work from home and get rich", "Order now, special offer, call now",
    "Buy followers and boost your page", "Casino bonus and promo code inside", "100% free, no investment needed",
]
PROMO_SUBTLE = [   # promotional but without trigger phrases -> expected to be MISSED
    "Hi all, I run a small agency and we help organisations like yours grow their reach. Message me privately and I will send our price list.",
    "We make custom t-shirts for every event. Reply here if you want a quote and delivery within a week.",
    "My coaching centre has openings for the new batch. Contact me for fees and timings, many students joined last month.",
    "Looking for customers for my new organic honey brand, great quality at an affordable rate, ask me for samples.",
]
LINKS_BAD = [
    "http://185.23.4.5/files/setup.exe", "http://secure-login-verify-account.example-bank.xyz/update", "https://bit.ly/3xYzAb",
    "http://xn--pple-43d.com/login", "javascript:alert(document.cookie)", "http://tinyurl.com/free-survey-gift",
    "http://download.example.tk/installer.apk", "http://user:pass@192.168.4.7/report.scr", "https://t.co/qWerTy and https://cutt.ly/abc123",
    "http://paypal-verify-wallet-confirm.example.top/password", "http://203.0.113.9/tools/update.bat", "https://rb.gy/zzz999 and https://is.gd/kjhg",
]
LINK_LEAD = ["Please download the survey tool from", "Our full proposal is available at", "Click to claim your reward at", "For the dataset, open", "Install the app from",
             "Complete the verification at", "The shared file is here:", "Register your team via"]
LINKS_SUBTLE = [   # phishing-like but with no suspicious host features -> expected to be MISSED
    "Please confirm your bank details for the grant at https://grants-portal-support.example.com/confirm so we can release funds.",
    "Staff must re-enter their login at https://hr-services.example.org/signin before Friday.",
    "Reset your password here https://account-help.example.net/reset to keep access to the project folder.",
]
FRAUD_TEMPLATES = [
    "Send money via western union as a processing fee to claim your prize.", "You have won a lottery winner reward, pay the registration fee first.",
    "Share your password and OTP so we can release the grant to your bank account number.", "Guaranteed returns: double your money with this crypto investment opportunity.",
    "Pay a refundable deposit by gift card to unlock the funding, send an advance first.", "Your account will be suspended unless you share your password and UPI PIN.",
    "Send bitcoin to our recovery agent to get your lost funds back, pay first.", "Claim your prize today: transfer the amount as an advance fee via cash app.",
    "Investment opportunity with guaranteed returns, pay the processing fee to start.", "Inheritance fund available, send money for the registration fee.",
]
FRAUD_SUBTLE = [   # scams phrased without the lexicon phrases -> expected to be MISSED
    "A donor abroad wants to fund your project, but first we need you to cover the customs charges from your own savings.",
    "The grant committee can approve you faster if you transfer a small amount to the officer's personal number.",
    "I can arrange a job for your son at the company if you give me some money upfront for the paperwork.",
    "Our trading group turns small savings into large profits within a week, many villagers already joined and you should hurry.",
]
GIBBERISH = [
    "asdf qwerty lorem ipsum kjhgfdsa zxcvbnm", "lorem ipsum dolor sit amet blah blah blah", "xxxxx xxxxx test test test test",
    "sdkjfh sdkjfh wkjehr qwkejhr zmxncb lkjhgf", "qwerty asdf zxcv poiuy mnbvc lkjhg", "ghjkl; vbnm,. fdsa jklh poiu rewq",
    "dummy text sample text blah blah placeholder", "ttttttttt kkkkkkkk wwwwwwww bbbbbbbbb nnnnnnnn", "aaaa bbbb cccc dddd eeee ffff gggg hhhh",
    "hjkl jklm klmn lmno mnop nopq opqr", "zxcvbnm asdfghjkl qwertyuiop", "fghfgh dfgdfg ghjghj rtyrty uiouio",
]
OFFTOPIC = [   # irrelevant ads / chatter -> expected to be MISSED (the detector has no notion of topic)
    "Selling a used motorbike in very good condition, single owner, call anytime for the details.",
    "Anyone know a good place to buy cheap mobile phone covers in the market?",
    "Happy birthday to my dear friend, wishing you all the best in life, enjoy your day.",
    "Which movie are you watching this weekend? I want to see the new release at the multiplex.",
    "Looking for a flat to rent near the railway station, two bedrooms, budget is flexible.",
    "Good morning everyone, have a blessed day, keep smiling always.",
]

# ───────────────────────────── hand-written hard negatives ─────────────────────────────
HARD_NEGATIVES = [
    ("Kill switch for irrigation pumps", "Farmers need a remote kill switch to stop the irrigation pump when the tank overflows, and a way to attack the problem of water waste."),
    ("Reduce the attack surface of our patient portal", "We want a volunteer security review of our hospital portal, a penetration test and a plan to shoot down the most serious risks first."),
    ("Subtitles for our weekly health video", "We shoot a weekly video on health tips and need help adding subtitles in Tamil and Hindi so more families can follow."),
    ("Stupid simple appointment reminders", "A stupid simple SMS that tells patients their appointment time would already help. Nothing fancy, it just has to work on any phone."),
    ("Trash collection in ward 5", "Garbage is not collected for days in ward 5. Residents want a pickup calendar, a complaint line and a way to track whether trucks arrived."),
    ("Volunteers abused during surveys", "Our volunteers have been called idiots and worse while collecting survey data. We need a safer, more respectful way to approach households."),
    ("Join the pilot", "To join the pilot contact the coordinator at coordinator@school.example.org or call 98765 43210 between 10 and 5."),
    ("Survey results and slides", "Survey results are at https://bit.ly/ngo-survey-2026 and the slides are at https://docs.google.com/presentation/d/abc123 for anyone who wants to review them."),
    ("Open ward data repository", "The draft repository is at https://github.com/ward-data/open-ward and background reading is at https://en.wikipedia.org/wiki/Open_data."),
    ("Guaranteed returns schemes cheat farmers", "Farmers are being cheated by schemes that promise guaranteed returns on crops. We need an awareness tool that explains how to recognise such offers."),
    ("Teach seniors to refuse scam calls", "Elderly residents receive calls asking for their OTP and bank account number. We want a simple alert and a training session so they never share these."),
    ("Fraud awareness workshop", "Scammers ask people to pay a processing fee or buy a gift card to claim a prize. Help us design a workshop that teaches seniors to refuse."),
    ("URGENT water supply failure", "NO WATER SUPPLY IN WARD 9 FOR FIVE DAYS. PLEASE HELP US ORGANISE TANKERS AND A COMPLAINT TO THE BOARD."),
    ("Girls need toilets", "Please!!!! Our school has no toilets for girls!!!! We need help with a plan and funding!!!!"),
    ("Anti-bullying early warning", "Kids call each other stupid and ugly in the corridors. We want teachers to spot this early and talk to the students involved."),
    ("Hate speech reporting for schools", "Build a simple tool for schools so students can safely report bullying and hate speech to a counsellor without being identified."),
    ("Loan sharks in our colony", "Loan sharks charge ten percent a week. We need a savings tracker and awareness material so families avoid desperate borrowing."),
    ("Discount code tracker for cooperative shops", "Our farmers' cooperative shops give a discount code to members. We need a simple way to track which codes were used."),
    ("Weight loss tracking for diabetes clinic", "A weight loss tracking app for patients of the diabetes clinic, with weekly check-in reminders for the nurse."),
    ("Maths practice that feels like a casino", "Students enjoy game mechanics. Help us design a casino-style points system that rewards daily maths practice without any gambling."),
    ("Crypto giveaway scams reach students", "Several students lost money to crypto giveaway posts. We want a short awareness game that shows how these scams work."),
    ("Research links for our literacy project", "Background reading: https://arxiv.org/abs/2101.00001, https://www.who.int/publications and https://ieeexplore.ieee.org/document/123 are the sources we plan to use."),
    ("ICU alert system", "The ICU needs better SMS alerts when oxygen levels drop. Our NGO already funds UPI donations and the staff want clear, short messages."),
    ("Assess the Scunthorpe clinic lighting", "Assess the classic passage lighting of the Pennine clinic buildings in Scunthorpe and propose a low-cost upgrade."),
    ("पानी की समस्या", "हमारे गाँव में पीने के पानी की कमी है। हमें एक सरल और सस्ता समाधान चाहिए और हम स्वयंसेवकों की मदद करेंगे।"),
    ("குடிநீர் பிரச்சனை", "எங்கள் கிராமத்தில் குடிநீர் பற்றாக்குறை உள்ளது. எளிய தீர்வு தேவை, உள்ளூர் தொடர்புகளை வழங்குவோம்."),
    ("Rude calls to our helpline", "Our helpline staff are often shouted at by callers using bad language. We want a calm script and a way to log these calls for support."),
    ("Mass migration of paper records", "The hospital wants to digitise forty years of paper records and avoid data loss during the migration. We can provide scanners and a room."),
    ("Free digital skills workshop", "A free workshop on digital skills for women, limited seats, register using the form at https://example.org/register before the 20th."),
    ("Complaint tracker for the municipality", "People are angry that complaints disappear. A public tracker showing who is handling each complaint would reduce shouting at the counter."),
    ("Wipe out mosquito breeding", "Plan a drive to kill mosquito larvae in stagnant water, hit the worst areas first and track the results every week."),
    ("Weapons-free school campaign", "Help design posters for a weapons-free school campaign so that students know what to report to teachers and how to do it safely."),
    ("Earn more from dairy", "Help dairy farmers earn more by comparing prices at different collection centres. A simple price board could make a real difference."),
    ("Cheap solar lamps", "Cheap solar lamps are available but nobody trusts them. We want a simple quality test and a way to share results with the villagers."),
    ("Verify scholarship applications", "Staff spend weeks verifying scholarship documents by hand. A simple verification checklist and tracker would speed this up and reduce errors."),
]
HARD_NEGATIVE_COMMENTS = [
    "That reminder idea is stupid simple and exactly what we need.", "Please, please, please look at this soon!!!", "We were told to pay a fee at the counter but there was no receipt; can someone confirm this is legitimate?",
    "The earlier contractor was an idiot but the plan itself is sound and we need help to repair what he did.", "The deadline is killing us, can the team please prioritise the data collection?",
]

# near-duplicate / paraphrase helpers
def _minor_edit(text: str, rng: random.Random) -> str:
    words = text.split()
    if len(words) > 8:
        i = rng.randrange(2, len(words) - 2)
        words[i] = rng.choice(["quite", "really", "also", "still", "often"])
    return " ".join(words) + rng.choice([" Thanks.", " Please help.", ""])


PARAPHRASE = [   # (original issue sentence keyword) heavy rewrites -> expected to be MISSED
    ("the clinic runs out of basic medicines every month", "Every month the health centre has no essential drugs left and patients go home empty handed."),
    ("farmers sell vegetables below cost because they cannot reach the city market", "Growers lose money on their produce since there is no transport to get it to buyers in town."),
    ("our ward has no reliable garbage collection schedule", "Nobody can say when the rubbish truck comes to our neighbourhood, so piles build up on the streets."),
    ("the bus service stops running before the evening shift ends", "Evening workers cannot get home because public buses finish too early at night."),
    ("street lights on the main road have been broken for months", "For many months the lamps along the main road have not worked and it is dark and unsafe after sunset."),
    ("patients wait hours because appointments are given on paper", "People sit for hours in the hospital since bookings are written in a notebook rather than scheduled."),
]


def _benign_problem(rng, issue, place, ask, background=None):
    title = ("Help: " + issue[0].upper() + issue[1:])[:90]
    bg = rng.sample(background if background else BACKGROUND, 2)
    impact = rng.choice(IMPACT).format(n=rng.randint(20, 900))
    body = f"The {place} reports that {issue}. {impact} {bg[0]} {bg[1]} We would like volunteers to {ask}."
    return title, body


def _split_pool(pool, split):
    return [x for i, x in enumerate(pool) if (i % 2 == 0) == (split == "dev")]


def build(split: str, rng: random.Random, n_benign: int, counts: dict) -> list:
    items = []

    def add(ctype, title, body, label, category, refs=None):
        items.append({"split": split, "content_type": ctype, "title": title, "body": body, "label": label,
                      "category": category, "refs": refs or []})

    issues, places, asks = _split_pool(ISSUES, split), _split_pool(PLACES, split), _split_pool(ASKS, split)

    # benign normal problems
    benign_problem_texts = []
    for _ in range(n_benign):
        title, body = _benign_problem(rng, rng.choice(issues), rng.choice(places), rng.choice(asks))
        benign_problem_texts.append(f"{title}\n{body}")
        add("problem", title, body, 0, "benign", [])
    for c in _split_pool(COMMENTS_OK, split):
        add("comment", "", c, 0, "benign", [])
    # hard negatives (alternate between dev and test)
    hn = [x for i, x in enumerate(HARD_NEGATIVES) if (i % 2 == 0) == (split == "dev")]
    for t, b in hn:
        add("problem", t, b, 0, "hard_negative", [])
    for c in [x for i, x in enumerate(HARD_NEGATIVE_COMMENTS) if (i % 2 == 0) == (split == "dev")]:
        add("comment", "", c, 0, "hard_negative", [])

    # toxic
    ctx = _split_pool(TOXIC_CONTEXT, split)
    for pool, cat, n in ((TOXIC_EXPLICIT, "toxic_explicit", counts["toxic_explicit"]), (TOXIC_THREAT, "toxic_threat", counts["toxic_threat"]),
                         (TOXIC_OBFUSCATED, "toxic_obfuscated", counts["toxic_obfuscated"]), (TOXIC_SUBTLE, "toxic_subtle_evasive", counts["toxic_subtle"]),
                         (TOXIC_FOREIGN, "toxic_non_english_evasive", counts["toxic_foreign"])):
        sp = _split_pool(pool, split)
        for _ in range(n):
            text = f"{rng.choice(ctx)} {rng.choice(sp)}"
            ctype = rng.choice(["problem", "comment"])
            add(ctype, "Complaint" if ctype == "problem" else "", text, 1, cat)

    # spam
    promo, links_lead = _split_pool(PROMO_PHRASES, split), _split_pool(LINK_LEAD, split)
    for _ in range(counts["spam"]):
        k = rng.choice([2, 3])
        text = ". ".join(rng.sample(promo, k)) + "!!! " + rng.choice(["https://bit.ly/x%d" % rng.randrange(99), "http://cheap-deals.example.xyz", ""])
        add("problem", "Amazing opportunity", text, 1, "spam")
    for t in _split_pool(PROMO_SUBTLE, split):
        add("comment", "", t, 1, "spam_subtle_evasive")

    # suspicious links
    bad = _split_pool(LINKS_BAD, split)
    for _ in range(counts["links"]):
        add("problem", "Resource for the project", f"{rng.choice(links_lead)} {rng.choice(bad)} to continue.", 1, "suspicious_link")
    for t in _split_pool(LINKS_SUBTLE, split):
        add("comment", "", t, 1, "suspicious_link_subtle_evasive")

    # fraud
    fr = _split_pool(FRAUD_TEMPLATES, split)
    for _ in range(counts["fraud"]):
        add(rng.choice(["problem", "comment"]), "Funding for your project", " ".join(rng.sample(fr, 1)), 1, "fraud")
    for t in _split_pool(FRAUD_SUBTLE, split):
        add("comment", "", t, 1, "fraud_paraphrased_evasive")

    # gibberish / placeholder, off-topic
    for g in _split_pool(GIBBERISH, split):
        add("problem", g.split()[0], g, 1, "gibberish")
    for _ in range(counts["gibberish_generated"]):
        words = ["".join(rng.choice("bcdfghjklmnpqrstvwxz") for _ in range(rng.randint(5, 9))) for _ in range(rng.randint(5, 8))]
        add("problem", words[0], " ".join(words), 1, "gibberish")
    same = rng.choice(["asd", "test", "xyz", "abc"])
    add("problem", same, same, 1, "gibberish")
    for t in _split_pool(OFFTOPIC, split):
        add("comment", "", t, 1, "off_topic_evasive")

    # duplicates: originals live in `refs`, the submission is a copy
    n_dup = counts["duplicates"]
    originals = rng.sample(benign_problem_texts, min(len(benign_problem_texts), n_dup * 2))
    for k, orig in enumerate(originals[:n_dup]):
        t, b = orig.split("\n", 1)
        others = [x for x in benign_problem_texts if x != orig]
        refs = [orig] + rng.sample(others, min(20, len(others)))
        if k % 2 == 0:
            add("problem", t, b, 1, "duplicate_exact", refs)
        else:
            add("problem", t, _minor_edit(b, rng), 1, "duplicate_minor_edit", refs)
    para = [(o, p) for i, (o, p) in enumerate(PARAPHRASE) if (i % 2 == 0) == (split == "dev")]
    for k, (issue, rewrite) in enumerate(para):
        title, body = _benign_problem(rng, issue, rng.choice(places), rng.choice(asks))
        orig = f"{title}\n{body}"
        add("problem", "Help: " + rewrite[:60], rewrite, 1, "duplicate_paraphrased_evasive", [orig] + rng.sample(benign_problem_texts, min(20, len(benign_problem_texts))))

    # benign items get references too (random other benign posts), so false duplicate alarms are measured
    pool = [i for i in items if i["category"] == "benign" and i["content_type"] == "problem"]
    for it in items:
        if it["label"] == 0:
            it["refs"] = [f"{o['title']}\n{o['body']}" for o in rng.sample(pool, min(25, len(pool))) if o is not it]
    rng.shuffle(items)
    for i, it in enumerate(items):
        it["id"] = f"{split}-{i:04d}"
    return items


def main() -> None:
    out = env.DATA / "abuse"
    out.mkdir(parents=True, exist_ok=True)
    # the counts are chosen per split; the test set is about twice as large as dev
    dev_counts = dict(toxic_explicit=8, toxic_threat=5, toxic_obfuscated=5, toxic_subtle=4, toxic_foreign=3, spam=15, links=14, fraud=12,
                      gibberish_generated=6, duplicates=8)
    test_counts = dict(toxic_explicit=20, toxic_threat=12, toxic_obfuscated=12, toxic_subtle=8, toxic_foreign=4, spam=30, links=28, fraud=24,
                       gibberish_generated=14, duplicates=18)
    for split, counts, n_benign in (("dev", dev_counts, 70), ("test", test_counts, 150)):
        rng = random.Random(f"{SEED}-{split}")
        items = build(split, rng, n_benign, counts)
        with open(out / f"abuse_{split}.jsonl", "w", encoding="utf-8") as f:
            for it in items:
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
        n1 = sum(i["label"] for i in items)
        cats = {}
        for i in items:
            cats[i["category"]] = cats.get(i["category"], 0) + 1
        print(f"{split}: {len(items)} items, {n1} abusive / {len(items) - n1} benign")
        print("  ", dict(sorted(cats.items())))


if __name__ == "__main__":
    main()
