"""Module 2 - mood player server (Python 3.9+, standard library only)."""
from __future__ import annotations

import json
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import engine
import mood as M

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
CONFIG = ROOT / "config.json"
HOST = "127.0.0.1"
DEFAULTS = {"open_browser_on_start": True, "port": 8765, "tracks_per_mood": 5,
            "video_only": True, "allow_verified_artists": False, "channel_filter": "any", "verify_timeout_seconds": 10, "test_player": "tiny", "trusted_channels": []}
FILES = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "application/javascript; charset=utf-8"),
         "/pipeline.js": ("pipeline.js", "application/javascript; charset=utf-8"),
         "/styles.css": ("styles.css", "text/css; charset=utf-8")}


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(CONFIG.read_text(encoding="utf-8")))
    except Exception:
        CONFIG.write_text(json.dumps(DEFAULTS, indent=2), encoding="utf-8")
    return cfg


CFG = load_config()


class Handler(BaseHTTPRequestHandler):
    server_version = "MoodMusicPlayer/4.0"

    def log_message(self, *args):
        pass

    def _send(self, body: bytes, ctype: str, status=200):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, status=200):
        self._send(json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", status)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path in FILES:
            name, ctype = FILES[url.path]
            return self._send((STATIC / name).read_bytes(), ctype)
        if url.path == "/api/candidates":
            q = parse_qs(url.query)
            s = engine.get_session((q.get("sid") or [""])[0])
            if not s:
                return self._json({"ok": False, "error": "Session expired. Please restart."}, 404)
            try:
                stage, n = int((q.get("stage") or ["-1"])[0]), max(1, min(5, int((q.get("n") or ["1"])[0])))
            except ValueError:
                return self._json({"ok": False, "error": "Bad request."}, 400)
            if stage not in s.plan:
                return self._json({"ok": False, "error": "Unknown stage."}, 400)
            try:
                songs, exhausted = s.next_candidates(stage, n)
            except Exception as exc:
                s.info(f"ERROR while fetching candidates: {exc.__class__.__name__}: {exc}")
                return self._json({"ok": False, "error": str(exc)}, 500)
            return self._json({"ok": True, "candidates": songs, "exhausted": exhausted})
        self.send_error(404)

    def do_POST(self):
        path = urlparse(self.path).path
        if path not in ("/api/start", "/api/event"):
            return self.send_error(404)
        try:
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        except Exception:
            return self._json({"ok": False, "error": "Invalid JSON request."}, 400)
        if path == "/api/event":
            s = engine.get_session(str((payload or {}).get("sid") or ""))
            if s:
                s.event(payload)
            return self._json({"ok": True})
        try:
            s = engine.start_session((payload or {}).get("answers") or {}, CFG)
        except Exception as exc:
            return self._json({"ok": False, "error": str(exc)}, 500)
        c = M.CATEGORIES[s.start]
        return self._json({"ok": True, "sid": s.id, "categories": M.public_categories(), "start": s.start, "plan": s.plan,
                           "target": s.target, "test_player": "hidden" if str(CFG.get("test_player")).lower() == "hidden" else "tiny", "verify_ms": int(float(CFG.get("verify_timeout_seconds", 10)) * 1000),
                           "mood": {"key": c["key"], "label": c["label"], "emoji": c["emoji"], "note": c["note"]}})


def main():
    if "--check" in sys.argv:
        return engine.check(CFG)
    port = int(CFG.get("port") or 8765)
    server = ThreadingHTTPServer((HOST, port), Handler)
    url = f"http://{HOST}:{port}/"
    print("Mood Music - Module 2: Player")
    engine.setup_logging()
    age = f"last {CFG.get('max_age_years')} years" if CFG.get('max_age_years') else "any year"
    print(f"Songs   : Bollywood/Arijit/Rafi/Kishore/90s (Hindi) + Fakira/Fossils (Bangla), any channel, {age}, searched live on YouTube")
    print(f"Log     : {engine.LOG_DIR / 'player.log'}")
    print(f"Open    : {url}   (Ctrl+C to stop)")
    if CFG.get("open_browser_on_start", True):
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
