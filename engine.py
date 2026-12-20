"""Song source for the player: searches YouTube per mood keyword, pre-checks every song on the server, remembers what
was already played (so each run is different) and writes everything it does to logs/player.log.

The browser then play-tests each song in a hidden YouTube player before it is queued (see static/pipeline.js)."""
from __future__ import annotations

import collections
import concurrent.futures
import datetime as dt
import json
import logging
import logging.handlers
import os
import random
import re
import threading
import time
import uuid
from pathlib import Path

import finder as F
import mood as M

ROOT = Path(__file__).resolve().parent
LOG_DIR = Path(os.environ.get("MOOD_LOG_DIR") or ROOT / "logs")
DATA_DIR = Path(os.environ.get("MOOD_DATA_DIR") or ROOT / "data")
HISTORY_DAYS, HISTORY_MAX = 90, 800
log = logging.getLogger("mood")
_MOOD_WORDS = re.compile(r"\s+(sad|heartbreak|breakup|emotional|soulful|romantic|melodious|acoustic|soothing|feel good|happy|chill|relaxing|dance|bangla band|bangla)\s+songs$", re.I)


def singer_of(keyword: str) -> str:
    """'Arijit Singh sad songs' -> 'Arijit Singh' (every keyword is singer + mood word)."""
    if M.is_arijit(keyword):
        return "Arijit Singh"
    return _MOOD_WORDS.sub("", keyword).strip() or keyword


def setup_logging():
    if log.handlers:
        return
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(LOG_DIR / "player.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%Y-%m-%d %H:%M:%S"))
    log.addHandler(h)
    log.setLevel(logging.INFO)
    log.propagate = False


class History:
    """Songs already put in a queue in earlier runs; they are skipped so every run sounds different."""

    def __init__(self, path: Path):
        self.path, self.lock, self.items = path, threading.Lock(), []
        try:
            self.items = json.loads(path.read_text(encoding="utf-8")).get("items", [])
        except Exception:
            self.items = []
        cutoff = time.time() - HISTORY_DAYS * 86400
        self.items = [i for i in self.items if i.get("t", 0) >= cutoff][-HISTORY_MAX:]

    def has(self, vid: str, tk: str) -> bool:
        return any(i["id"] == vid or (tk and i.get("tk") == tk) for i in self.items)

    def add(self, entries: list):
        with self.lock:
            self.items = (self.items + [{"id": v, "tk": tk, "t": time.time()} for v, tk in entries])[-HISTORY_MAX:]
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text(json.dumps({"items": self.items}), encoding="utf-8")
            except OSError as e:
                log.info("HISTORY save failed: %s", e)


class Session:
    def __init__(self, raw_answers: dict, cfg: dict, history: History):
        self.id = uuid.uuid4().hex[:6]
        self.cfg, self.history = cfg, history
        self.answers = M.clean_answers(raw_answers)
        self.start = M.classify(self.answers)
        self.plan = M.journey(self.start)
        self.lock = threading.Lock()
        self.gens: dict[int, object] = {}
        self.pools: dict[str, list] = {}
        self.seen_ids: set[str] = set()
        self.seen_titles: set[str] = set()
        self.sent: dict[str, dict] = {}             # video_id -> keyword / singer / channel / title ... (for the log)
        self.stage_logged: set[int] = set()
        self.kw_order: dict[int, list] = {}
        self._plocks: dict[str, threading.Lock] = {}
        self._plock_guard = threading.Lock()
        self.target = max(3, min(5, int(cfg.get("tracks_per_mood", 5) or 5)))
        years = cfg.get("max_age_years")
        self.max_age_days = 365 * float(years) if years else None      # None = songs of ANY year
        self.extra = [str(x) for x in cfg.get("trusted_channels") or []]
        self.allow_verified = bool(cfg.get("allow_verified_artists", False))
        self.video_only = bool(cfg.get("video_only", True))
        self.channel_filter = "labels" if str(cfg.get("channel_filter", "any")).lower() == "labels" else "any"
        self.history_skips = 0
        names = " > ".join(M.CATEGORIES[i]["label"] for i in self.plan)
        self.info(f"START mood={M.CATEGORIES[self.start]['label']} plan=[{names}] answers={ {k: round(v, 2) for k, v in self.answers.items()} } "
                  f"target={self.target}/mood songs_of={'any year' if not self.max_age_days else str(cfg.get('max_age_years')) + ' years'} video_only={self.video_only} channels={self.channel_filter} history={len(history.items)} songs")

    def info(self, msg: str):
        log.info("[%s] %s", self.id, msg)

    # ------------------------------------------------------------------ search
    def _order(self, idx: int) -> list:
        with self._plock_guard:
            if idx not in self.kw_order:
                kws = list(M.CATEGORIES[idx]["keywords"])
                random.shuffle(kws)
                if M.CATEGORIES[idx]["key"] in M.ARIJIT_FOCUS:      # Bad / Low: Arijit Singh keywords come first (stable sort)
                    kws.sort(key=lambda k: not M.is_arijit(k))
                self.kw_order[idx] = kws
            return self.kw_order[idx]

    @staticmethod
    def _queries(kw: str) -> tuple:
        """Bangla artists (Fakira, Fossils) are searched without 'Hindi'; everything else is Hindi."""
        if M.language_of(kw) == "bangla":
            return (f"{kw} official video", kw, f"{kw} full song")
        return (f"{kw} Hindi official video", f"{kw} Hindi", f"{kw} Hindi full video song")

    def _pool(self, kw: str) -> list:
        """All usable songs for one keyword (searched once, lazily); top results are shuffled for variety."""
        with self._plock_guard:
            lock = self._plocks.setdefault(kw, threading.Lock())
        with lock:
            if kw in self.pools:
                return self.pools[kw]
            pool = []
            for q in self._queries(kw):
                try:
                    kept, st, rej = F.search(q, self.max_age_days, self.extra, self.allow_verified, self.video_only,
                                             M.language_of(kw), M.required_words(kw), self.channel_filter)
                except Exception as e:
                    self.info(f"SEARCH FAILED kw=\"{kw}\" q=\"{q}\" error={e.__class__.__name__}: {e}")
                    continue
                drops = " ".join(f"{k}={v}" for k, v in st.items() if k != "parsed")
                chans = ", ".join(f"{c}({n})" for c, n in rej) or "-"
                self.info(f"SEARCH kw=\"{kw}\" q=\"{q}\" results={st.get('parsed', 0)} usable={len(kept)} dropped[{drops}] skipped_channels=[{chans}]")
                for c in kept:
                    if all(c["video_id"] != p["video_id"] for p in pool):
                        pool.append(dict(c, keyword=kw))
                if len(pool) >= 4:
                    break
            head = pool[:10]
            random.shuffle(head)
            self.pools[kw] = head + pool[10:]
            return self.pools[kw]

    def warm_up(self):
        """Starts the first searches of the start mood in parallel right away, so the first song is ready as soon as possible."""
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
                list(ex.map(self._pool, self._order(self.start)[:4]))
        except Exception as e:
            self.info(f"WARM-UP failed: {e}")

    def _gen(self, idx: int):
        """Round-robin over the category's keywords: one song per keyword per round. Songs from earlier runs are skipped;
        only if everything is used up are they allowed again. In the Bad and Low moods the Arijit Singh keywords form
        a first group that is used up completely before any other singer is touched."""
        cat = M.CATEGORIES[idx]
        kws = self._order(idx)
        groups = ([[k for k in kws if M.is_arijit(k)], [k for k in kws if not M.is_arijit(k)]]
                  if cat["key"] in M.ARIJIT_FOCUS else [kws])
        for allow_history in (False, True):
            if allow_history:
                self.info(f"STAGE {cat['label']}: unseen songs used up, allowing songs from earlier runs")
            for group in groups:
                progressed = True
                while progressed:
                    progressed = False
                    for kw in group:
                        for c in self._pool(kw):
                            tk = F.title_key(c["title"])
                            if c["video_id"] in self.seen_ids or (tk and tk in self.seen_titles):
                                continue
                            if not allow_history and self.history.has(c["video_id"], tk):
                                self.history_skips += 1
                                continue
                            self.seen_ids.add(c["video_id"])
                            self.seen_titles.add(tk)
                            progressed = True
                            yield c, tk
                            break

    def next_candidates(self, idx: int, n: int):
        """Up to n songs for a stage that already passed the server pre-check. Returns (songs, exhausted)."""
        cat = M.CATEGORIES[idx]
        with self.lock:
            if idx not in self.stage_logged:
                self.stage_logged.add(idx)
                mode = ("first mood: songs added one by one" if idx == self.plan[0]
                        else f"list of {self.target} songs added once, after re-check")
                self.info(f"── STAGE: {cat['label']} ({mode}) ──")
            gen = self.gens.setdefault(idx, self._gen(idx))
            out, checks, exhausted = [], 0, False
            while len(out) < n and checks < n * 4 + 4:
                nxt = next(gen, None)
                if nxt is None:
                    exhausted = True
                    break
                c, tk = nxt
                checks += 1
                ok, why = F.verify_playable(c["video_id"], self.max_age_days)
                self.info(f"SERVER-CHECK {cat['label']} | kw=\"{c['keyword']}\" | singer={singer_of(c['keyword'])} | id={c['video_id']} | "
                          f"\"{F.clean_title(c['title'])}\" | {c['channel']} -> {'OK' if ok else 'REJECTED: ' + why}")
                if ok:
                    self.sent[c["video_id"]] = {"tk": tk, "title": F.clean_title(c["title"]), "keyword": c["keyword"],
                                                "singer": singer_of(c["keyword"]), "channel": c["channel"], "stage": cat["label"]}
                    out.append({"key": c["video_id"], "video_id": c["video_id"], "title": F.clean_title(c["title"]),
                                "full_title": c["title"], "artist": c["channel"], "keyword": c["keyword"],
                                "category": cat["key"], "category_index": idx, "category_label": cat["label"],
                                "duration": c["seconds"], "thumb": f"https://i.ytimg.com/vi/{c['video_id']}/mqdefault.jpg"})
            if self.history_skips:
                self.info(f"HISTORY skipped {self.history_skips} songs already played in earlier runs")
                self.history_skips = 0
            return out, exhausted

    # ------------------------------------------------------------------ events from the browser
    def event(self, e: dict):
        kind = e.get("type")
        if kind == "verify":
            key = str(e.get("key", ""))
            i = self.sent.get(key, {})
            title, stage, phase = i.get("title") or e.get("title"), e.get("stage"), e.get("phase")
            who = f"kw=\"{i.get('keyword', '?')}\" | singer={i.get('singer', '?')} | id={key} | \"{title}\""
            if e.get("ok"):
                extra = "" if e.get("reason") == "plays" else f" ({e.get('reason')})"
                self.info(f"PLAY-TEST[{phase}] {stage} | {who} -> OK{extra}")
            else:
                self.info(f"PLAY-TEST[{phase}] {stage} | {who} -> FAILED: {e.get('reason')}")
                why = "failed re-check" if phase == "re-check" else "failed play-test"
                self.info(f"REPLACED {stage} | \"{title}\" (kw=\"{i.get('keyword', '?')}\") {why}, finding another")
        elif kind == "queued":
            keys = [k for k in e.get("keys", []) if isinstance(k, str)]
            self.history.add([(k, self.sent.get(k, {}).get("tk", "")) for k in keys])
            rows = [(self.sent.get(k, {}).get("title", k), self.sent.get(k, {}).get("keyword", "?"),
                     self.sent.get(k, {}).get("channel", "?")) for k in keys]
            head = f"QUEUED  {e.get('stage')} | {e.get('mode')} | {len(rows)} song{'s' if len(rows) != 1 else ''}"
            if len(rows) == 1:
                self.info(f"{head}: \"{rows[0][0]}\" <- kw=\"{rows[0][1]}\" ({rows[0][2]})")
            else:
                lines = "\n".join(f"{' ' * 28}{n}. \"{t}\" <- kw=\"{k}\"  ({c})" for n, (t, k, c) in enumerate(rows, 1))
                self.info(f"{head}:\n{lines}")
        elif kind == "note":
            self.info(f"NOTE {str(e.get('message', ''))[:300]}")


_SESSIONS: dict[str, Session] = {}
_LOCK = threading.Lock()
_HISTORY = None


def start_session(raw_answers: dict, cfg: dict) -> Session:
    global _HISTORY
    setup_logging()
    if _HISTORY is None:
        _HISTORY = History(DATA_DIR / "history.json")
    s = Session(raw_answers, cfg, _HISTORY)
    with _LOCK:
        _SESSIONS.clear()
        _SESSIONS[s.id] = s
    threading.Thread(target=s.warm_up, daemon=True).start()
    return s


def get_session(sid: str):
    with _LOCK:
        return _SESSIONS.get(sid)


def check(cfg: dict):
    """Command-line test (check.bat): shows exactly what the search finds and why songs are accepted or rejected."""
    sample = {"valence": .25, "energy": .25, "stress": .75, "irritation": .5, "lonely": .75}
    s = start_session(sample, cfg)
    cat = M.CATEGORIES[s.start]
    kw = random.choice(cat["keywords"])
    print(f"Sample mood: {cat['label']}   (climb: {' -> '.join(M.CATEGORIES[i]['label'] for i in s.plan)})")
    q = s._queries(kw)[0]
    print(f"\n1) YouTube search: {q}")
    try:
        kept, st, rej = F.search(q, s.max_age_days, s.extra, s.allow_verified, s.video_only,
                                 M.language_of(kw), M.required_words(kw), s.channel_filter)
        print(f"   results={st.get('parsed', 0)}  usable={len(kept)}  dropped={ {k: v for k, v in st.items() if k != 'parsed'} }")
        if rej:
            print("   channels skipped:", ", ".join(f"{c}({n})" for c, n in rej))
        if not st.get("parsed"):
            print("   !! 0 results: YouTube could not be reached, or its search page format changed.")
    except Exception as e:
        print(f"   !! search failed: {e.__class__.__name__}: {e}")
    print("\n2) Server pre-check of songs (the real play-test happens in the browser):")
    shown = 0
    gen = s._gen(s.start)
    for c, _tk in gen:
        ok, why = F.verify_playable(c["video_id"], s.max_age_days)
        print(f"   {'OK      ' if ok else 'REJECTED'} {F.clean_title(c['title'])[:50]:50s} | {c['channel']} | {why}")
        shown += 1
        if shown >= 6:
            break
    if not shown:
        print("   (no songs to check)")
    print(f"\nFull details: {LOG_DIR / 'player.log'}")
