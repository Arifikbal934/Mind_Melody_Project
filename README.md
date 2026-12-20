MODULE 2 - PLAYER
=================
Run: start.bat (opens one browser tab).   Check: check.bat (shows what the YouTube search finds and why songs pass or fail).
Needs Python 3.9+, an internet connection and a browser that can play YouTube. No dataset, no API key, no extra packages.
LOG FILE: logs/player.log - every search, server check, play-test, replacement and queue addition. EVERY song line carries the
  keyword (and singer) that found it; each queued list ends with "song <- keyword" lines. Stages are marked "── STAGE: ... ──".

FLOW
5 questions -> "Open player" -> mood category shown -> songs are found, tested and queued in the background.
1 daily activities   2 energy   3 stress/tension   4 irritation   5 loneliness

MOOD CATEGORY (no score is shown):  Very bad -> Bad -> Low -> Okay -> Good -> Chilled
A guard stops one very strong negative answer (e.g. extreme stress) from being hidden by the others.

SONG PIPELINE
  1. Search: each mood has 55-80 keywords (mood.py): famous singers + mood word, generic Hindi/Bollywood mood phrases, and the
    extra sets added for every mood: more Arijit Singh + Bollywood, Mohammad Rafi, Kishore Kumar, old/classic Bollywood and
    90s Bollywood (also Kumar Sanu, Udit Narayan, Alka Yagnik) - the 90s songs are ONLY in the Okay and Chilled moods and the Bangla bands Fakira and Fossils.
    "Hindi" and "official video" are added automatically (Fakira/Fossils are searched without "Hindi"). Songs are taken
    round-robin, one per keyword, from searches that start in parallel, so every list mixes many different searches.
 2. Filter (finder.py): songs from ANY YouTube channel are accepted (no label whitelist any more; auto-generated "- Topic"
    channels are skipped because they are audio-only; set channel_filter to "labels" in config.json to bring back the old
    official-label-only rule). Language: Hindi for everything except Fakira/Fossils, which must be Bangla (Bengali title/script
    allowed, Hindi/other languages rejected). Rafi / Kishore / Kumar Sanu / Udit / Alka / Fakira / Fossils searches only keep
    videos whose title or channel names that artist. Any year (no age limit); no audio-only, AI/AI-cover, lofi, remix,
    mashup, jukebox, live, shorts, teasers. Descriptions mentioning AI generation are rejected.
    BAD and LOW moods: Arijit Singh as much as possible - ~30 Arijit keywords (moods, composers, latest/best/old...). All Arijit songs
    are used before any other singer; other singers only fill in if Arijit songs run out.
    AI BLOCK (strong): AI covers / AI voice clones / Suno / Udio songs are rejected by title, channel name, YouTube oEmbed
    title+author, and (server check) the video description, tags and author. See AI_PATTERN in finder.py; log reason "AI-generated content".
 3. Server pre-check: rejects only on definite signals (embedding off, removed, blocked, live, AI text). If YouTube's
    pages cannot be read from a script, the song is passed on as "unverified" and the browser play-test decides.
 4. REAL PLAY-TEST in your browser: a hidden YouTube player loads the song (muted) and it only counts if it really starts
    and the clock moves. Songs that give "Video unavailable" or any YouTube error never reach the queue.
    The test player is a tiny (28 px), faint (35% opacity) muted icon in the bottom-right corner (config test_player: "tiny", or "hidden" to make it
    invisible - if songs then fail to start, switch back to "tiny"); it must stay rendered by the page; the play-test count and failure reasons are shown
    under "Up next". If the test player itself cannot run (never loads / nothing ever starts), the app says so and uses the
    server check only instead of searching forever.
 5. FIRST mood (your predicted mood): the very first song is started directly in the main player (that is its play-test, so it
    starts as soon as possible); the next song is prepared while it plays. Songs are queued one by one.
    LATER moods: 5 songs are collected and play-tested, then ALL 5 are RE-CHECKED one by one; failed songs are replaced
    (and tested again); the finished list is added to the queue ONCE.
 6. After a mood is done, the next better mood is prepared, up to "Chilled", then fetching stops and playback continues
    (when the Chilled songs end they play again so music does not stop).
 7. No repeats: never the same video or the same song name twice in a list, and songs queued in earlier runs
    (data/history.json, 90 days) are skipped, so every run is different. They are only reused if everything else is used up.

TIPS
 - Keep the player tab visible while the first lists are being prepared (browsers pause hidden tabs, which pauses the play-test).
 - If YouTube changes its search page, only parse_search() in finder.py needs adjusting. The log shows it quickly
   (SEARCH lines with results=0).

CONFIG (config.json)
 channel_filter ("any" = every channel, default | "labels" = official Hindi labels only) | tracks_per_mood 3-5 | max_age_years (optional: leave out for songs of ANY year; e.g. 5 = last 5 years) | video_only (reject audio-only uploads) | allow_verified_artists (off)
 verify_timeout_seconds (play-test limit per song, default 10) | test_player ("tiny" or "hidden") | trusted_channels (extra official channel names)

Not a medical or mental-health tool: the category only guides music selection.
