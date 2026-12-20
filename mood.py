"""Mood classification: 5 answers -> one mood CATEGORY (no score is shown to the user).

The categories form a ladder, worst to best. The player starts at the user's category and
climbs one rung at a time until it reaches "Chilled".

Each category has about 40 base search keywords (15 "famous singer + mood word", 25 generic Hindi/Bollywood mood phrases) plus
EXTRA_KEYWORDS below: more Arijit Singh / Bollywood, Mohammad Rafi, Kishore Kumar, 90s Bollywood (Kumar Sanu, Udit Narayan,
Alka Yagnik) and the Bangla bands Fakira and Fossils.
The engine takes songs round-robin, one per keyword, so a stage mixes many different searches. "Hindi" and "official video"
are added by the engine.
"""
from __future__ import annotations

ANSWER_KEYS = ("valence", "energy", "stress", "irritation", "lonely")

CATEGORIES = [
    {"key": "very_bad", "label": "Very bad", "emoji": "😞", "color": "#ff8a8a",
     "note": "You seem to be having a really hard time. We'll start with songs that sit with that feeling, then lift you up step by step.",
     "keywords": [
                  "Arijit Singh sad songs",
                  "Jubin Nautiyal heartbreak songs",
                  "B Praak sad songs",
                  "Armaan Malik sad songs",
                  "Atif Aslam sad songs",
                  "Sonu Nigam sad songs",
                  "Darshan Raval sad songs",
                  "Vishal Mishra sad songs",
                  "Stebin Ben sad songs",
                  "Shreya Ghoshal sad songs",
                  "Mohit Chauhan sad songs",
                  "Ankit Tiwari sad songs",
                  "Yasser Desai sad songs",
                  "Raj Barman sad songs",
                  "Asees Kaur sad songs",
                  "very emotional Hindi songs",
                  "deep emotional Hindi songs",
                  "heart touching Hindi songs",
                  "extremely soulful Bollywood songs",
                  "emotional Hindi movie songs",
                  "latest emotional Hindi songs",
                  "new heart touching Hindi songs",
                  "heartbreak Hindi songs",
                  "very sad Hindi songs",
                  "painful emotional Hindi songs",
                  "tear jerker Hindi songs",
                  "emotional Bollywood love songs",
                  "breakup Hindi songs",
                  "sad emotional Hindi songs new",
                  "soulful heartbreak Bollywood songs",
                  "emotional Hindi film songs",
                  "deep sad Bollywood songs",
                  "emotional sad love songs Hindi",
                  "crying songs Hindi",
                  "missing someone Hindi songs",
                  "emotional Hindi songs for lonely nights",
                  "sad Hindi songs latest",
                  "heart broken Bollywood songs",
                  "most emotional Bollywood songs",
                  "Hindi songs for sad mood"]},
    {"key": "bad", "label": "Bad", "emoji": "🙁", "color": "#ffab7a",
     "note": "Things feel heavy right now. We'll begin with soulful songs and move upward gently.",
     "keywords": [
                  "Arijit Singh emotional songs",
                  "Shreya Ghoshal emotional songs",
                  "Jubin Nautiyal emotional songs",
                  "Palak Muchhal emotional songs",
                  "Amaal Mallik emotional songs",
                  "Armaan Malik soulful songs",
                  "Mohit Chauhan soulful songs",
                  "Papon soulful songs",
                  "Vishal Mishra emotional songs",
                  "Sachet Parampara emotional songs",
                  "Tulsi Kumar emotional songs",
                  "Payal Dev emotional songs",
                  "Neeti Mohan soulful songs",
                  "Shilpa Rao soulful songs",
                  "Anuv Jain emotional songs",
                  "sad mood Hindi songs",
                  "sad Bollywood songs",
                  "soulful Hindi songs",
                  "heart touching sad Hindi songs",
                  "emotional Hindi melodies",
                  "latest sad Hindi songs",
                  "new sad Bollywood songs",
                  "slow sad Hindi songs",
                  "sad love songs Hindi",
                  "melancholic Hindi songs",
                  "soulful Bollywood songs new",
                  "sad Hindi movie songs",
                  "emotional Hindi love songs",
                  "feeling low Hindi songs",
                  "sad romantic Hindi songs",
                  "sad Hindi songs new",
                  "Bollywood sad love songs",
                  "heavy heart Hindi songs",
                  "emotional Bollywood melodies",
                  "sad melodious Hindi songs",
                  "soulful sad Hindi songs",
                  "gloomy mood Hindi songs",
                  "sad Hindi film songs",
                  "sad Hindi songs for night",
                  "Hindi songs for sad day"]},
    {"key": "low", "label": "Low", "emoji": "😕", "color": "#ffd28a",
     "note": "A little low. We'll start soft and melodious, then brighten slowly.",
     "keywords": [
                  "Arijit Singh romantic songs",
                  "Shreya Ghoshal melodious songs",
                  "Armaan Malik romantic songs",
                  "Jubin Nautiyal romantic songs",
                  "Sonu Nigam melodious songs",
                  "Atif Aslam romantic songs",
                  "Darshan Raval romantic songs",
                  "Anuv Jain acoustic songs",
                  "Prateek Kuhad acoustic songs",
                  "Asees Kaur romantic songs",
                  "Dhvani Bhanushali romantic songs",
                  "Tulsi Kumar romantic songs",
                  "Vishal Mishra romantic songs",
                  "Mithoon melodious songs",
                  "Shaan melodious songs",
                  "soft mood Hindi songs",
                  "soft melodious Hindi songs",
                  "relaxing romantic Hindi songs",
                  "gentle Bollywood songs",
                  "soft feel good Hindi songs",
                  "new soft Hindi songs",
                  "soft romantic Bollywood songs",
                  "calm melodious Hindi songs",
                  "slow romantic Hindi songs",
                  "soothing Hindi love songs",
                  "peaceful Hindi songs",
                  "soft Hindi love songs latest",
                  "mellow Hindi songs",
                  "acoustic Hindi songs",
                  "gentle melodious Bollywood songs",
                  "Hindi songs for low mood",
                  "tender romantic Hindi songs",
                  "soft Hindi songs new",
                  "easy listening Hindi songs",
                  "soft Bollywood melodies",
                  "quiet evening Hindi songs",
                  "soft Hindi movie songs",
                  "relaxing Hindi melodies",
                  "soft romantic Hindi songs",
                  "warm soft Bollywood songs"]},
    {"key": "okay", "label": "Okay", "emoji": "🙂", "color": "#d6e58a",
     "note": "You're doing okay. We'll ease toward feel-good and then chilled songs.",
     "keywords": [
                  "Arijit Singh soothing songs",
                  "Shreya Ghoshal soothing songs",
                  "Sonu Nigam soothing songs",
                  "Armaan Malik soothing songs",
                  "Jubin Nautiyal soothing songs",
                  "Papon soothing songs",
                  "Shaan soothing songs",
                  "Sunidhi Chauhan melodious songs",
                  "Shankar Mahadevan melodious songs",
                  "A R Rahman melodious songs",
                  "Vishal Mishra soothing songs",
                  "Anuv Jain soothing songs",
                  "Neha Kakkar romantic songs",
                  "Palak Muchhal melodious songs",
                  "Ankit Tiwari melodious songs",
                  "songs for okay mood Hindi",
                  "feel good Hindi songs",
                  "positive Hindi songs",
                  "pleasant Bollywood songs",
                  "light happy Hindi songs",
                  "new feel good Hindi songs",
                  "light Bollywood songs",
                  "easy going Hindi songs",
                  "positive Bollywood songs new",
                  "soothing feel good Hindi songs",
                  "fresh Hindi songs",
                  "melodious feel good Hindi songs",
                  "light romantic Hindi songs",
                  "cheerful Hindi songs",
                  "pleasant Hindi melodies",
                  "neutral mood Hindi songs",
                  "Hindi songs for everyday mood",
                  "smooth Hindi songs",
                  "breezy Bollywood songs",
                  "good vibes Hindi songs",
                  "latest feel good Bollywood songs",
                  "light melodious Hindi songs",
                  "calm positive Hindi songs",
                  "casual listening Hindi songs",
                  "warm Hindi songs"]},
    {"key": "good", "label": "Good", "emoji": "😊", "color": "#8ce6bf",
     "note": "You're in a good place. A feel-good set first, then we settle into chill.",
     "keywords": [
                  "Arijit Singh feel good songs",
                  "Neha Kakkar happy songs",
                  "Darshan Raval happy songs",
                  "Armaan Malik feel good songs",
                  "Shreya Ghoshal happy songs",
                  "Sunidhi Chauhan feel good songs",
                  "Jubin Nautiyal feel good songs",
                  "Sachin Jigar feel good songs",
                  "Pritam feel good songs",
                  "Amit Trivedi feel good songs",
                  "Vishal Shekhar feel good songs",
                  "Shaan feel good songs",
                  "Ritviz feel good songs",
                  "Asees Kaur feel good songs",
                  "Tanishk Bagchi happy songs",
                  "happy mood Hindi songs",
                  "happy Bollywood songs",
                  "energetic happy Hindi songs",
                  "upbeat Hindi songs",
                  "celebration Hindi songs",
                  "latest happy Hindi songs",
                  "new upbeat Bollywood songs",
                  "joyful Hindi songs",
                  "dance Hindi songs",
                  "cheerful upbeat Hindi songs",
                  "feel good Bollywood hits",
                  "fun Hindi songs",
                  "positive energy Hindi songs",
                  "happy love songs Hindi",
                  "Bollywood party songs",
                  "new Bollywood dance songs",
                  "road trip Hindi songs",
                  "happy romantic Hindi songs",
                  "festive Hindi songs",
                  "upbeat romantic Bollywood songs",
                  "Hindi songs to boost mood",
                  "sunshine happy Hindi songs",
                  "friends fun Hindi songs",
                  "happy Hindi movie songs",
                  "latest Bollywood hits"]},
    {"key": "chilled", "label": "Chilled", "emoji": "😌", "color": "#7fd3ff",
     "note": "Calm and relaxed. Chilled songs to match that feeling.",
     "keywords": [
                  "Arijit Singh chill songs",
                  "Jubin Nautiyal chill songs",
                  "Anuv Jain chill songs",
                  "Prateek Kuhad chill songs",
                  "Ritviz chill songs",
                  "Armaan Malik chill songs",
                  "Shreya Ghoshal relaxing songs",
                  "Sonu Nigam relaxing songs",
                  "Vishal Mishra chill songs",
                  "Darshan Raval chill songs",
                  "Asees Kaur chill songs",
                  "Dhvani Bhanushali chill songs",
                  "Mohit Chauhan relaxing songs",
                  "Papon relaxing songs",
                  "Sunidhi Chauhan chill songs",
                  "chill Hindi songs",
                  "chill upbeat Hindi songs",
                  "relaxed happy Hindi songs",
                  "chill Hindi party songs",
                  "feel good chill Bollywood songs",
                  "new chill Hindi songs",
                  "relaxing Hindi songs",
                  "calm chill Bollywood songs",
                  "chill vibes Hindi songs",
                  "chill romantic Hindi songs",
                  "laid back Hindi songs",
                  "late night chill Hindi songs",
                  "smooth chill Hindi songs",
                  "peaceful chill Hindi songs",
                  "chill Hindi love songs",
                  "easy chill Bollywood songs",
                  "weekend chill Hindi songs",
                  "relaxed Bollywood songs",
                  "chill drive Hindi songs",
                  "cool mellow Hindi songs",
                  "chill Hindi songs latest",
                  "soothing chill Hindi songs",
                  "chill pop Hindi songs",
                  "sunday chill Hindi songs",
                  "relaxing romantic Bollywood songs"]},
]
CHILLED = len(CATEGORIES) - 1

# ---- extra keywords added to every mood (same mood-fitting words as the base keywords) ----
_BANGLA = ["Fakira Bangla band songs", "Fossils Bangla band songs", "Fakira Bangla songs", "Fossils Bangla songs"]


def _extra(arijit, rafi, kishore, nineties, generic):
    """nineties=None -> no 90s keywords for that mood (90s songs are only added to Okay and Chilled)."""
    out = [f"Arijit Singh {w} songs" for w in arijit]
    out += [f"Mohammad Rafi {w} songs" for w in rafi] + [f"Kishore Kumar {w} songs" for w in kishore]
    if nineties:
        out += [f"90s Bollywood {nineties[0]} songs", f"90s Hindi {nineties[1]} songs"]
        out += [f"{s} {nineties[0]} songs" for s in ("Kumar Sanu", "Udit Narayan", "Alka Yagnik")]
    out += generic + _BANGLA
    return out


EXTRA_KEYWORDS = {
    "very_bad": _extra(["heartbreak", "emotional", "soulful", "breakup"], ["sad", "emotional"], ["sad", "emotional"],
                       None, ["old Bollywood sad songs", "classic Hindi sad songs", "Bollywood heartbreak songs"]),
    "bad": _extra(["sad", "soulful", "melodious"], ["sad", "soulful"], ["sad", "soulful"],
                  None, ["old Bollywood emotional songs", "classic Hindi sad songs", "Bollywood soulful songs"]),
    "low": _extra(["melodious", "soulful", "acoustic"], ["romantic", "melodious"], ["romantic", "melodious"],
                  None, ["old Bollywood romantic songs", "classic Hindi melodious songs", "Bollywood romantic songs"]),
    "okay": _extra(["romantic", "melodious", "feel good"], ["melodious", "romantic"], ["melodious", "feel good"],
                   ("feel good", "melodious"), ["old Bollywood melodious songs", "classic Hindi feel good songs", "Bollywood melodious songs"]),
    "good": _extra(["happy", "romantic", "dance"], ["happy", "romantic"], ["happy", "feel good"],
                   None, ["old Bollywood happy songs", "classic Hindi happy songs", "Bollywood hit dance songs"]),
    "chilled": _extra(["relaxing", "soothing", "romantic"], ["relaxing", "melodious"], ["relaxing", "chill"],
                      ("chill", "relaxing"), ["old Bollywood relaxing songs", "classic Hindi relaxing songs", "Bollywood relaxing songs"]),
}
# Bad and Low moods: Arijit Singh as much as possible (the engine plays every Arijit keyword's songs BEFORE any other singer)
ARIJIT_FOCUS = ("bad", "low")
_ARIJIT_COMPOSERS = ["Pritam", "Mithoon", "Amaal Mallik", "Vishal Mishra", "Tanishk Bagchi", "Jeet Gannguli", "Sachet Parampara",
                     "A R Rahman", "Ankit Tiwari", "Sajid Wajid"]
_ARIJIT_GENERAL = ["latest", "best", "hit", "slow", "love", "movie", "old", "unplugged", "evergreen", "new"]
ARIJIT_MANY = {
    "bad": [f"Arijit Singh {w} songs" for w in ("sad", "heartbreak", "emotional", "soulful", "melodious", "breakup", "romantic", "acoustic")]
           + [f"Arijit Singh {w} sad songs" for w in _ARIJIT_GENERAL] + [f"Arijit Singh {c} songs" for c in _ARIJIT_COMPOSERS],
    "low": [f"Arijit Singh {w} songs" for w in ("romantic", "melodious", "soothing", "acoustic", "soulful", "emotional", "sad", "feel good")]
           + [f"Arijit Singh {w} romantic songs" for w in _ARIJIT_GENERAL] + [f"Arijit Singh {c} songs" for c in _ARIJIT_COMPOSERS],
}
for _c in CATEGORIES:
    _c["keywords"] += [k for k in EXTRA_KEYWORDS[_c["key"]] + ARIJIT_MANY.get(_c["key"], []) if k not in _c["keywords"]]

BANGLA_ARTISTS = ("fakira", "fossils")
# keyword start -> words one of which must appear in the video title/channel (keeps the search on that artist)
ARTIST_WORDS = {"arijit singh": ("arijit",), "mohammad rafi": ("rafi",), "kishore kumar": ("kishore",), "fakira": ("fakira",), "fossils": ("fossils",),
                "kumar sanu": ("sanu",), "udit narayan": ("udit",), "alka yagnik": ("alka",)}


def is_arijit(keyword: str) -> bool:
    return keyword.lower().startswith("arijit singh")


def language_of(keyword: str) -> str:
    return "bangla" if keyword.lower().startswith(BANGLA_ARTISTS) else "hindi"


def required_words(keyword: str) -> tuple:
    low = keyword.lower()
    return next((w for name, w in ARTIST_WORDS.items() if low.startswith(name)), ())


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def clean_answers(raw: dict) -> dict:
    out = {}
    for k in ANSWER_KEYS:
        try:
            out[k] = clamp(float((raw or {}).get(k, 0.5)))
        except (TypeError, ValueError):
            out[k] = 0.5
    return out


def wellbeing(a: dict) -> float:
    """0..100 internal estimate (never shown)."""
    return 100 * clamp(0.30 * a["valence"] + 0.15 * a["energy"] + 0.20 * (1 - a["stress"])
                       + 0.20 * (1 - a["irritation"]) + 0.15 * (1 - a["lonely"]))


def classify(a: dict) -> int:
    """Index into CATEGORIES (with a guard so one very strong negative answer can't be hidden by the others)."""
    s = wellbeing(a)
    idx = 0 if s < 18 else 1 if s < 36 else 2 if s < 50 else 3 if s < 64 else 4 if s < 80 else 5
    tension = max(a["stress"], a["irritation"])
    ceiling = 3 if tension >= 1.0 else 4 if tension >= 0.75 else CHILLED
    if a["lonely"] >= 1.0:
        ceiling = min(ceiling, 4)
    return min(idx, ceiling)


def journey(start: int) -> list:
    """Category indexes that will be fetched: the start, then each next-better one, ending at Chilled."""
    return list(range(start, CHILLED + 1))


def public_categories() -> list:
    return [{k: c[k] for k in ("key", "label", "emoji", "color")} for c in CATEGORIES]
