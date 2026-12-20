"""YouTube search + playability checks (standard library only, no API key). Hindi, official labels only."""
from __future__ import annotations

import collections
import concurrent.futures
import datetime as dt
import json
import re
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")

# Original Hindi-music label channels. A channel name must START with one of these (no loose partial matching,
# no auto-generated "- Topic" channels, no random "verified" channels unless allow_verified_artists is on).
LABELS = ["t-series", "sony music india", "zee music company", "saregama", "tips official", "tips music", "times music",
          "yrf", "yash raj", "eros now music", "universal music india", "warner music india", "junglee music",
          "hungama music", "ultra bollywood", "shemaroo", "rajshri", "venus", "dharma"]
# regional / non-song variants of the labels above are never accepted
REGIONAL_CHANNEL = re.compile(r"punjab|tamil|telugu|malayalam|kannada|bhojpuri|haryanvi|marathi|bengali|gujarati|odia|"
                              r"south|regional|rajasthani|devotional|bhakti|kids|nursery", re.I)
BAD_TITLE = re.compile(r"jukebox|mashup|non[- ]?stop|full album|reaction|karaoke|teaser|trailer|promo|making of|"
                       r"behind the scenes|live stream|\b24/7\b|\bstatus\b|slowed|reverb|\bbgm\b|ringtone|\bshorts?\b|"
                       r"lo-?fi|remix|\bcover\b|instrumental|\bai\b|a\.i\.|ai[- ]generated|\bsuno\b|\budio\b|ai voice|"
                       r"ai version", re.I)
# STRONG AI-song detector. Used on the title, the channel name, the oEmbed title/author, and (server pre-check) the
# video description, tags and author. Anything matching is blocked: AI covers, AI voice clones, Suno/Udio songs, etc.
AI_PATTERN = re.compile(
    r"\bai\b|\ba\.i\.|\bai[- ]?(generated|cover|covers|song|songs|music|voice|voices|version|remake|sings?|singing|lyrics|made|"
    r"produced|created|rendition|reimagined|vocals?|singer|artist|arijit)|"
    r"(generated|made|created|produced|sung|voiced|recreated|powered|composed)\s+(by|with|using|via|from)\s+(an?\s+)?"
    r"(ai|a\.i\.|artificial|suno|udio|neural|machine)|"
    r"\bsuno\b|\budio\b|\bchat ?gpt\b|artificial intelligence|deep ?fake|\bvoice[- ](clone|cloned|cloning|model|swap|conversion|changer)|"
    r"\bcloned voice\b|\brvc\b|so-?vits|synthetic (voice|vocal|singer)|\bsynthesi[sz]ed (voice|vocal)|#ai\b|\baicover|"
    r"\bin the voice of\b|\bsinging as\b|\bsung by ai\b|\bvirtual (singer|voice)|\btext[- ]to[- ](speech|song|music)|"
    r"\u090f\u0906\u0908", re.I)
AUDIO_ONLY = re.compile(r"\baudio\b", re.I)
AI_TEXT = re.compile(r"ai[- ]generated|generated (by|with|using) ai|(made|created|produced) (by|with|using) ai|\bsuno\b|"
                     r"\budio\b|artificial intelligence|ai music|ai voice|ai cover", re.I)
OTHER_LANG_TITLE = re.compile(r"\b(tamil|telugu|malayalam|kannada|punjabi|bengali|bangla|marathi|gujarati|bhojpuri|"
                              r"haryanvi|rajasthani|odia|assamese|english|korean|spanish|arabic)\b", re.I)
OTHER_SCRIPT = re.compile("[\u0980-\u0d7f\u0600-\u06ff\u3040-\u30ff\uac00-\ud7af\u4e00-\u9fff]")  # non-Devanagari scripts
# Bangla mode (Fakira, Fossils): Bengali title/script is allowed, Hindi/other languages are not
OTHER_LANG_TITLE_BN = re.compile(r"\b(tamil|telugu|malayalam|kannada|punjabi|hindi|marathi|gujarati|bhojpuri|"
                                 r"haryanvi|rajasthani|odia|assamese|english|korean|spanish|arabic)\b", re.I)
OTHER_SCRIPT_BN = re.compile("[\u0900-\u097f\u0a00-\u0d7f\u0600-\u06ff\u3040-\u30ff\uac00-\ud7af\u4e00-\u9fff]")
UNIT_DAYS = {"second": 0, "minute": 0, "hour": 0, "day": 1, "week": 7, "month": 30, "year": 365}
MIN_SECONDS, MAX_SECONDS = 90, 600


def http_get(url: str, timeout: float = 12.0) -> str:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept-Language": "en-US,en;q=0.9", "Cookie": "CONSENT=YES+1; SOCS=CAI"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _json_after(html: str, markers) -> dict | None:
    for m in markers:
        i = html.find(m)
        if i < 0:
            continue
        j = html.find("{", i + len(m) - 1)
        if j < 0:
            continue
        try:
            obj, _ = json.JSONDecoder().raw_decode(html[j:])
            return obj
        except ValueError:
            continue
    return None


def _walk(node, key):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key and isinstance(v, dict):
                yield v
            else:
                yield from _walk(v, key)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v, key)


def _text(obj) -> str:
    if not isinstance(obj, dict):
        return ""
    if "simpleText" in obj:
        return str(obj["simpleText"])
    return "".join(r.get("text", "") for r in obj.get("runs", []) if isinstance(r, dict))


def _clock(text: str) -> int | None:
    parts = re.findall(r"\d+", text or "")
    if not parts or ":" not in (text or ""):
        return None
    s = 0
    for p in parts:
        s = s * 60 + int(p)
    return s


def _age_days(text: str) -> float | None:
    m = re.search(r"(\d+)\s+(second|minute|hour|day|week|month|year)s?\s+ago", text or "", re.I)
    return int(m.group(1)) * UNIT_DAYS[m.group(2).lower()] if m else None


def is_official(channel: str, badges: list, extra: list, allow_verified: bool = False) -> bool:
    """Only used when config channel_filter is \"labels\" (the old strict mode)."""
    n = (channel or "").lower().strip()
    if not n or REGIONAL_CHANNEL.search(n):
        return False
    if any(n.startswith(l) for l in LABELS) or any(n.startswith(str(x).lower().strip()) for x in extra if str(x).strip()):
        return True
    return allow_verified and any("VERIFIED_ARTIST" in b for b in badges)


def channel_ok(channel: str, badges: list, extra: list, allow_verified: bool, video_only: bool, channel_filter: str) -> bool:
    """Default (channel_filter \"any\"): songs from ANY YouTube channel are accepted. Auto-generated \"- Topic\" channels
    are audio-only, so they are skipped while video_only is on. \"labels\" keeps the old official-label-only rule."""
    n = (channel or "").lower().strip()
    if channel_filter == "labels":
        return is_official(channel, badges, extra, allow_verified)
    if not n:
        return False
    return not (video_only and n.endswith("- topic"))


def parse_search(html: str) -> list[dict]:
    data = _json_after(html, ["var ytInitialData = ", "ytInitialData = ", 'window["ytInitialData"] = '])
    out = []
    for v in _walk(data or {}, "videoRenderer"):
        vid = v.get("videoId")
        if not vid:
            continue
        published = _text(v.get("publishedTimeText"))
        badges = [(b.get("metadataBadgeRenderer") or {}).get("style", "") for b in v.get("ownerBadges", [])]
        out.append({"video_id": vid, "title": _text(v.get("title")).strip(),
                    "channel": _text(v.get("ownerText") or v.get("longBylineText")).strip(),
                    "seconds": _clock(_text(v.get("lengthText"))),
                    "age_days": _age_days(published), "streamed": "stream" in published.lower(),
                    "badges": badges})
    return out


def search(query: str, max_age_days: float | None, extra: list, allow_verified: bool = False, video_only: bool = True,
           lang: str = "hindi", must: tuple = (), channel_filter: str = "any"):
    """Returns (candidates, stats, rejected_channels). Every rejection is counted so it can be logged.
    lang: "hindi" (default) or "bangla". must: lowercase words, one of which has to be in the title or channel
    (keeps Mohammad Rafi / Kishore Kumar / Fakira / Fossils searches on the right artist)."""
    bn = lang == "bangla"
    lang_title, lang_script = (OTHER_LANG_TITLE_BN, OTHER_SCRIPT_BN) if bn else (OTHER_LANG_TITLE, OTHER_SCRIPT)
    url = "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": query, "sp": "EgIQAQ=="})
    parsed = parse_search(http_get(url))
    st, rejected, keep = collections.Counter(parsed=len(parsed)), collections.Counter(), []
    for c in parsed:
        t = c["title"]
        if c["seconds"] is None or c["streamed"]:
            st["live"] += 1
        elif not MIN_SECONDS <= c["seconds"] <= MAX_SECONDS:
            st["length"] += 1
        elif max_age_days and c["age_days"] is not None and c["age_days"] > max_age_days:
            st["old"] += 1
        elif AI_PATTERN.search(t + " " + c["channel"]):
            st["ai"] += 1
        elif BAD_TITLE.search(t):
            st["bad_title"] += 1
        elif video_only and AUDIO_ONLY.search(t) and not re.search(r"video", t, re.I):
            st["audio_only"] += 1
        elif lang_title.search(t) or lang_script.search(t):
            st["not_bangla" if bn else "not_hindi"] += 1
        elif must and not any(w in (t + " " + c["channel"]).lower() for w in must):
            st["other_artist"] += 1
        elif not channel_ok(c["channel"], c["badges"], extra, allow_verified, video_only, channel_filter):
            st["unofficial"] += 1
            rejected[c["channel"]] += 1
        else:
            keep.append(c)
    return keep, dict(st), rejected.most_common(6)


DEFINITE_BAD = {"UNPLAYABLE", "ERROR", "CONTENT_CHECK_REQUIRED", "AGE_CHECK_REQUIRED", "LIVE_STREAM_OFFLINE"}


def verify_playable(video_id: str, max_age_days: float | None = None) -> tuple[bool, str]:
    """Server-side PRE-check. It rejects only on definite signals (embedding off, removed, blocked, live, AI text).
    If YouTube's pages cannot be read from a script (bot-check, rate limit...), the song is passed on as 'unverified'
    and the real play-test in the browser decides. max_age_days=None means songs of any year are fine."""
    watch = "https://www.youtube.com/watch?v=" + video_id
    oembed = "https://www.youtube.com/oembed?" + urllib.parse.urlencode({"url": watch, "format": "json"})
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=2)
    try:
        f_oembed = ex.submit(http_get, oembed, 10)          # both requests run at the same time
        f_watch = ex.submit(http_get, watch)
        note = ""
        try:      # oEmbed: 200 = public + embeddable, 401/403 = embedding off or age-gated, 404 = gone/private
            oe = f_oembed.result()
            try:
                od = json.loads(oe)
                if AI_PATTERN.search(f"{od.get('title', '')} {od.get('author_name', '')}"):
                    return False, "AI-generated content (title/channel)"
            except ValueError:
                pass
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                return False, "embedding disabled"
            if e.code == 404:
                return False, "unavailable"
            note = f"oEmbed {e.code}"
        except Exception as e:
            note = f"oEmbed unreachable ({e.__class__.__name__})"
        try:
            pr = _json_after(f_watch.result(), ["ytInitialPlayerResponse = ", "ytInitialPlayerResponse="])
        except Exception as e:
            return True, f"unverified ({note or 'watch page unreachable: ' + e.__class__.__name__}); browser play-test decides"
    finally:
        ex.shutdown(wait=False)
    if pr is None:
        return True, "unverified (watch page unreadable); browser play-test decides"
    ps = pr.get("playabilityStatus") or {}
    status = ps.get("status")
    if status in DEFINITE_BAD:
        return False, f"not playable ({status}: {str(ps.get('reason', ''))[:60]})"
    if ps.get("playableInEmbed") is False:
        return False, "embedding disabled"
    vd = pr.get("videoDetails") or {}
    if vd.get("isLive") or vd.get("isUpcoming") or vd.get("isPrivate"):
        return False, "live/private"
    tags = " ".join(str(k) for k in (vd.get("keywords") or []))
    if AI_PATTERN.search(f"{vd.get('title', '')} {vd.get('author', '')} {tags}") or \
            AI_TEXT.search(str(vd.get("title", "")) + " " + str(vd.get("shortDescription", ""))) or \
            AI_PATTERN.search(str(vd.get("shortDescription", ""))):
        return False, "AI-generated content (title/channel/tags/description)"
    if max_age_days:
        mf = (pr.get("microformat") or {}).get("playerMicroformatRenderer") or {}
        stamp = (mf.get("publishDate") or mf.get("uploadDate") or "")[:10]
        try:
            if (dt.date.today() - dt.date.fromisoformat(stamp)).days > max_age_days:
                return False, "too old"
        except ValueError:
            pass
    if status != "OK":
        return True, f"unverified (status {status}); browser play-test decides"
    return True, "ok"


def clean_title(t: str) -> str:
    s = re.sub(r"\s*[\(\[]\s*(official|full|lyrical|lyric|video|audio|hd|4k)[^\)\]]*[\)\]]", "", t, flags=re.I)
    s = s.split("|")[0]
    s = re.sub(r"\s*[-–:]\s*(full|official|lyrical)\s+(video|song|audio)(\s+song)?\s*$", "", s.strip(), flags=re.I)
    return s.strip(" -–|") or t


def title_key(t: str) -> str:
    """Normalised song name, to catch the same song uploaded twice (lyrical / official / other versions)."""
    s = clean_title(t).lower()
    s = re.sub(r"[\(\[].*?[\)\]]", " ", s)
    s = re.sub(r"\b(full|official|lyrical|lyric|video|audio|song|hd|4k|version|from|film|movie)\b", " ", s)
    return re.sub(r"[\W_]+", " ", s).strip()
