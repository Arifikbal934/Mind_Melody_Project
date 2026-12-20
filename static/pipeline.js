// Queue-building logic (no DOM here, so it can be tested on its own).
//  - FIRST mood (your predicted mood): songs are queued one by one, each after a real play-test, so playback starts fast.
//  - LATER moods: collect `target` songs (each play-tested), RE-CHECK all of them one by one, replace any that fail,
//    and add the finished list to the queue ONCE.
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.MoodPipeline = factory();
})(this, function () {
  const MAX_TRIES_FIRST = 30, MAX_TRIES_BATCH = 45, MAX_ROUNDS = 4;

  async function check(d, song, phase, idx) {
    const v = await d.verify(song, phase);
    d.api.event({ type: 'verify', phase, stage: d.labels[idx], key: song.key, title: song.title, ok: v.ok, reason: v.reason });
    return v;
  }

  // First mood: one by one. The very first song is tried directly in the main player (d.tryFirst), which is the fastest
  // possible start and the strongest test. The next candidate is fetched while the current one is being tested.
  async function firstMood(d, idx) {
    let got = 0, tried = 0, empty = 0;
    const fetchNext = () => { const p = d.api.candidates(idx, 1); p.catch(() => {}); return p; };
    let next = fetchNext();
    while (got < d.target && tried < MAX_TRIES_FIRST && !d.cancelled() && next) {
      d.onActivity(got ? `Finding ${d.labels[idx]} songs… ${got}/${d.target} ready` : 'Finding your first song…');
      const r = await next;
      if (!r.candidates.length) { if (r.exhausted || ++empty >= 6) break; next = fetchNext(); continue; }
      const song = r.candidates[0];
      tried++;
      next = got + 1 < d.target ? fetchNext() : null;                       // prefetch while this one is tested
      if (got === 0 && d.tryFirst) {
        d.onActivity(`Starting “${song.title.slice(0, 40)}”…`);
        const t = await d.tryFirst(song);
        d.api.event({ type: 'verify', phase: 'first-play', stage: d.labels[idx], key: song.key, title: song.title, ok: t.status === 'ok', reason: t.reason });
        if (t.status === 'ok') { got++; d.onTracks([song], 'one-by-one', idx); continue; }
        if (t.status === 'fail') { if (!next) next = fetchNext(); continue; }
        // 'unknown' (autoplay blocked / slow): fall through to the normal hidden play-test
      }
      d.onActivity(`Play-testing “${song.title.slice(0, 40)}”…`);
      if (!(await check(d, song, 'play-test', idx)).ok) { if (!next) next = fetchNext(); continue; }
      got++;
      d.onTracks([song], 'one-by-one', idx);
      if (!next && got < d.target) next = fetchNext();
    }
    if (got < d.target) d.api.event({ type: 'note', message: `${d.labels[idx]}: only ${got}/${d.target} songs found (tried ${tried})` });
  }

  async function batchMood(d, idx) {
    const label = d.labels[idx];
    let good = [], tried = 0, exhausted = false;
    for (let round = 0; round < MAX_ROUNDS && !d.cancelled(); round++) {
      let progress = false;
      while (good.length < d.target && tried < MAX_TRIES_BATCH && !exhausted && !d.cancelled()) {   // collect / top up
        d.onActivity(`Preparing ${label} songs… ${good.length}/${d.target} found`);
        const r = await d.api.candidates(idx, d.target - good.length);
        exhausted = r.exhausted;
        if (!r.candidates.length) break;
        for (const song of r.candidates) {
          tried++;
          d.onActivity(`Play-testing “${song.title.slice(0, 40)}” for ${label}…`);
          if ((await check(d, song, 'play-test', idx)).ok) { good.push(song); progress = true; }
        }
      }
      const kept = [];                                                                       // re-check the whole list
      for (let i = 0; i < good.length && !d.cancelled(); i++) {
        d.onActivity(`Re-checking ${label} songs… ${i + 1}/${good.length}`);
        if ((await check(d, good[i], 're-check', idx)).ok) kept.push(good[i]);
      }
      if (kept.length !== good.length) progress = true;
      good = kept;
      if (good.length >= d.target || exhausted || tried >= MAX_TRIES_BATCH || !progress) break;
    }
    if (good.length < d.target) d.api.event({ type: 'note', message: `${label}: only ${good.length}/${d.target} songs found (tried ${tried})` });
    if (good.length && !d.cancelled()) d.onTracks(good, 'whole-list', idx);                 // one single addition
  }

  async function run(d) {
    for (let pos = 0; pos < d.plan.length && !d.cancelled(); pos++) {
      const idx = d.plan[pos];
      d.onStage(idx);
      if (pos === 0) await firstMood(d, idx); else await batchMood(d, idx);
    }
  }
  return { run };
});
