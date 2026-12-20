// Five questions, each on a 5-level scale (0, 25, 50, 75, 100).
const QUESTIONS = [
  { key: 'valence', title: 'How do you feel about your daily activities right now?',
    subtitle: 'Think about work, study, chores and your routine.',
    levels: [[0, '😞', 'Very negative'], [25, '🙁', 'Negative'], [50, '😐', 'Neutral'], [75, '🙂', 'Positive'], [100, '😄', 'Very positive']] },
  { key: 'energy', title: 'How would you describe your current energy level?',
    subtitle: 'Low energy and high energy both count.',
    levels: [[0, '🪫', 'Drained'], [25, '🥱', 'Low'], [50, '🙂', 'Moderate'], [75, '⚡', 'High'], [100, '🔥', 'Very high']] },
  { key: 'stress', title: 'How much stress or tension are you experiencing?',
    subtitle: 'Higher stress means we start with gentler music.',
    levels: [[0, '😌', 'None'], [25, '🙂', 'Mild'], [50, '😐', 'Moderate'], [75, '😣', 'High'], [100, '😵‍💫', 'Extreme']] },
  { key: 'irritation', title: 'Are you experiencing irritation or frustration right now?',
    subtitle: 'Irritation avoids harsh, loud songs.',
    levels: [[0, '😊', 'Not at all'], [25, '🙂', 'A little'], [50, '😕', 'Somewhat'], [75, '😠', 'Quite a bit'], [100, '🤬', 'Very much']] },
  { key: 'lonely', title: 'Are you feeling lonely or disconnected from others?',
    subtitle: 'This favours warmer, more reassuring songs.',
    levels: [[0, '🤗', 'Not at all'], [25, '🙂', 'A little'], [50, '😶', 'Somewhat'], [75, '😔', 'Quite a bit'], [100, '🥺', 'Very much']] },
];

const session = {
  qIndex: 0,
  answers: Object.fromEntries(QUESTIONS.map(q => [q.key, 50])),
  sid: null, cats: [], startIdx: 0, plan: [], target: 5, verifyMs: 10000, timeouts: 0, testOk: 0, testFail: 0, reasons: {}, testerBroken: false, trial: null, adopt: null,
  queue: [], current: null, currentIndex: -1,
  fetchIdx: 0, fetchDone: false, fetchError: '', activity: '', waiting: false, fatal: false,
  playerReady: false, intendedPlaying: false, tapLocks: new Map(), seekTimer: null, startTimer: null,
};

let ytPlayer = null;
let resolvePlayerReady;
const playerReady = new Promise(r => { resolvePlayerReady = r; });
const $ = id => document.getElementById(id);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const snap = v => Math.max(0, Math.min(100, Math.round(Number(v) / 25) * 25));
const levelOf = (q, v) => q.levels[Math.max(0, Math.min(4, Math.round(Number(v) / 25)))];
const escapeHtml = s => String(s ?? '').replace(/[&<>'"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[c]));
const fmtTime = sec => { sec = Math.max(0, Math.floor(sec || 0)); return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`; };

// ------------------------------------------------------------ questionnaire
function renderQuestion() {
  const q = QUESTIONS[session.qIndex];
  const last = session.qIndex === QUESTIONS.length - 1;
  $('stepText').textContent = `${session.qIndex + 1} / ${QUESTIONS.length}`;
  $('questionProgress').style.width = `${((session.qIndex + 1) / QUESTIONS.length) * 100}%`;
  $('backBtn').disabled = session.qIndex === 0;
  $('nextBtn').textContent = last ? 'Open player' : 'Next';
  const value = snap(session.answers[q.key]);
  const info = levelOf(q, value);
  $('questionHost').innerHTML = `
    <div class="question">
      <h2>${escapeHtml(q.title)}</h2><p>${escapeHtml(q.subtitle)}</p>
      <div class="emoji-readout"><span class="emoji" id="qEmoji">${info[1]}</span><strong id="qLabel">${info[2]}</strong></div>
      <input id="qRange" type="range" min="0" max="100" step="25" value="${value}" aria-label="${escapeHtml(q.title)}">
      <div class="level-options">${q.levels.map(l => `<button type="button" class="level-option ${l[0] === value ? 'selected' : ''}" data-value="${l[0]}"><span>${l[1]}</span><small>${l[2]}</small></button>`).join('')}</div>
    </div>`;
  const apply = raw => {
    const v = snap(raw);
    session.answers[q.key] = v;
    $('qRange').value = v;
    const n = levelOf(q, v);
    $('qEmoji').textContent = n[1];
    $('qLabel').textContent = n[2];
    document.querySelectorAll('.level-option').forEach(b => b.classList.toggle('selected', Number(b.dataset.value) === v));
  };
  $('qRange').addEventListener('input', e => apply(e.target.value));
  document.querySelectorAll('.level-option').forEach(b => b.addEventListener('click', () => apply(b.dataset.value)));
}

$('nextBtn').addEventListener('click', () => tapGuard('next', $('nextBtn'), () => {
  if (session.qIndex < QUESTIONS.length - 1) { session.qIndex++; renderQuestion(); }
  else startExperience();
}, 350));
$('backBtn').addEventListener('click', () => tapGuard('back', $('backBtn'), () => {
  if (session.qIndex > 0) { session.qIndex--; renderQuestion(); }
}, 250));
$('restartBtn').addEventListener('click', () => window.location.reload());

// ------------------------------------------------------------ server calls
async function getJSON(url, tries = 3) {
  let last;
  for (let i = 0; i < tries; i++) {
    try {
      const r = await fetch(url, { cache: 'no-store' });
      const d = await r.json();
      if (!r.ok || !d.ok) throw new Error(d.error || `HTTP ${r.status}`);
      return d;
    } catch (err) { last = err; await sleep(700); }
  }
  throw last;
}
const api = {
  candidates: (stage, n) => getJSON(`/api/candidates?sid=${session.sid}&stage=${stage}&n=${n}`),
  event: obj => { fetch('/api/event', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sid: session.sid, ...obj }) }).catch(() => {}); },
};

// ------------------------------------------------------------ start + queue building (runs in the background)
async function startExperience() {
  $('setupView').classList.add('hidden');
  $('playerView').classList.remove('hidden');
  $('restartBtn').classList.remove('hidden');
  setPlayerLoading(true, 'Finding your first song…');
  renderQueue();
  try {
    const r = await fetch('/api/start', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, cache: 'no-store',
      body: JSON.stringify({ answers: Object.fromEntries(Object.entries(session.answers).map(([k, v]) => [k, v / 100])) }),
    });
    const d = await r.json();
    if (!r.ok || !d.ok) throw new Error(d.error || 'Could not start');
    Object.assign(session, { sid: d.sid, cats: d.categories, startIdx: d.start, fetchIdx: d.start, plan: d.plan, target: d.target, verifyMs: d.verify_ms });
    $('verifierBox').classList.toggle('stealth', d.test_player === 'hidden');
    renderMood(d.mood);
    renderJourney();
  } catch (err) { return showFatal(`Could not start: ${err.message}`); }
  try {
    await MoodPipeline.run({
      plan: session.plan, target: session.target, labels: session.cats.map(c => c.label), api,
      verify: browserVerify, tryFirst: tryFirstInMainPlayer, cancelled: () => false, onActivity: setActivity, onTracks: pushTracks,
      onStage: idx => { session.fetchIdx = idx; renderJourney(); },
    });
    session.activity = 'Chilled mood reached. Fetching stopped; enjoy the music.';
  } catch (err) {
    session.fetchError = `Song search stopped: ${err.message}`;
    api.event({ type: 'note', message: session.fetchError });
  }
  session.fetchDone = true; setTesting(false);
  renderQueue(); renderJourney();
  if (!session.queue.length) return showFatal(session.fetchError || 'No playable songs were found. Check logs/player.log for details.');
  if (session.waiting) { session.waiting = false; playNext(); }
}

function testSummary() {
  if (!session.testOk && !session.testFail) return '';
  const why = Object.entries(session.reasons).sort((a, b) => b[1] - a[1]).slice(0, 2).map(([r, n]) => `${r} ×${n}`).join(', ');
  return ` · play-tests: ${session.testOk} ok, ${session.testFail} failed${why ? ` (${why})` : ''}`;
}
function setActivity(text) {
  session.activity = text + testSummary();
  $('fetchNote').textContent = session.activity;
}
function setTesting(on) { $('verifierBox').classList.toggle('idle', !on); }

// Adds songs to the queue (a single song for the first mood, a whole checked list for later moods).
function pushTracks(tracks, mode, stageIdx) {
  const fresh = tracks.filter(t => !session.queue.some(q => q.key === t.key || q.title.toLowerCase() === t.title.toLowerCase()));
  if (!fresh.length) return;
  const adopt = !session.current && session.adopt && fresh[0].key === session.adopt;   // first song is already playing
  session.queue.push(...fresh);
  api.event({ type: 'queued', stage: session.cats[stageIdx].label, mode, keys: fresh.map(t => t.key) });
  if (adopt) {
    const song = fresh[0];
    session.current = song; session.currentIndex = 0; session.waiting = false; session.intendedPlaying = true;
    $('nowTitle').textContent = song.title;
    $('nowArtist').textContent = song.artist;
    const chip = $('nowChip');
    chip.textContent = `${song.category_label} mood`;
    chip.style.setProperty('--c', (session.cats[catIndex(song.category)] || {}).color || '#8ce6bf');
    chip.classList.remove('hidden');
    setPlayIcon(true); setPlayerLoading(false);
    renderQueue(); renderJourney();
    return;
  }
  renderQueue(); renderJourney();
  if (!session.current) playerReady.then(() => { if (!session.current) loadTrack(0, true); });
  else if (session.waiting) { session.waiting = false; loadTrack(session.currentIndex + 1, true); }
}

// First song: the real player is also the play-test (fastest start). It counts only if it really starts playing.
//  ok = playing, fail = YouTube error (unavailable etc.), unknown = nothing happened (autoplay blocked / slow) -> normal hidden test.
async function tryFirstInMainPlayer(song) {
  await playerReady;
  return new Promise(resolve => {
    const done = (status, reason) => { clearTimeout(timer); session.trial = null; if (status === 'ok') session.adopt = song.key; resolve({ status, reason }); };
    const timer = setTimeout(() => { try { ytPlayer.stopVideo(); } catch (_) {} done('unknown', 'did not start in 9s'); }, 9000);
    session.trial = { done };
    setPlayerLoading(true, 'Loading first song…');
    try { ytPlayer.loadVideoById(song.video_id); } catch (err) { done('unknown', `player error: ${err.message}`); }
  });
}

function showFatal(msg) {
  session.fatal = true; session.fetchDone = true;
  setPlayerLoading(false);
  $('nowTitle').textContent = 'No music yet';
  $('nowArtist').textContent = msg;
  setStatus(msg, true);
  renderQueue();
}

// ------------------------------------------------------------ real play-test in a hidden YouTube player
let verifier = null, verifyHandlers = null, resolveVerifierReady;
const verifierReady = new Promise(r => { resolveVerifierReady = r; });

async function waitVisible() {
  while (document.hidden) {
    setActivity('Paused: come back to this tab so songs can be play-tested.');
    await new Promise(r => document.addEventListener('visibilitychange', () => r(), { once: true }));
  }
}

// If the test player itself cannot run (never loads / nothing ever starts), the app must not hang: it warns and falls back
// to the server check only, instead of searching forever.
function breakTester(why) {
  session.testerBroken = true; setTesting(false);
  const msg = `Play-test unavailable (${why}). Using the server check only for now.`;
  api.event({ type: 'note', message: msg });
  setStatus(msg, true);
  return { ok: true, reason: 'play-test unavailable; server check only' };
}

// A song only counts as playable if the real YouTube player actually starts it (muted) and the clock moves.
async function browserVerify(song) {
  if (session.testerBroken) return { ok: true, reason: 'play-test unavailable; server check only' };
  await waitVisible();
  const ready = await Promise.race([verifierReady.then(() => true), sleep(12000).then(() => false)]);
  if (!ready) return breakTester('the test player did not load');
  setTesting(true);
  const res = await new Promise(resolve => {
    let done = false, poll = null;
    const finish = (ok, reason) => {
      if (done) return; done = true; clearTimeout(timer); clearInterval(poll); verifyHandlers = null;
      try { verifier.stopVideo(); } catch (_) {}
      resolve({ ok, reason });
    };
    const timer = setTimeout(() => finish(false, `did not start within ${Math.round(session.verifyMs / 1000)}s`), session.verifyMs);
    verifyHandlers = {
      state: s => { if (s === YT.PlayerState.PLAYING && !poll) poll = setInterval(() => { if ((verifier.getCurrentTime?.() || 0) >= 0.4) finish(true, 'plays'); }, 200); },
      error: code => finish(false, `YouTube error ${code}`),
    };
    try { verifier.mute(); verifier.loadVideoById({ videoId: song.video_id }); }
    catch (err) { finish(false, `player error: ${err.message}`); }
  });
  if (res.ok) { session.testOk++; session.timeouts = 0; }
  else {
    session.testFail++;
    const key = res.reason.replace(/ within \d+s/, '');
    session.reasons[key] = (session.reasons[key] || 0) + 1;
    session.timeouts = res.reason.startsWith('did not start') ? session.timeouts + 1 : 0;
    if (session.timeouts >= 5 && session.testOk === 0) return breakTester('songs never start in the test player');
  }
  return res;
}

// ------------------------------------------------------------ mood + queue UI
function renderMood(m) {
  $('moodEmoji').textContent = m.emoji;
  $('moodName').textContent = m.label;
  $('moodNote').textContent = m.note;
}

function catIndex(key) { return session.cats.findIndex(c => c.key === key); }

function renderJourney() {
  if (!session.cats.length) return;
  const playing = session.current ? catIndex(session.current.category) : -1;
  $('journey').innerHTML = session.cats.map((c, i) => {
    let st = 'pending';
    if (i < session.startIdx) st = 'off';
    else if (i === playing) st = 'playing';
    else if (i < playing) st = 'past';
    else if (i === session.fetchIdx && !session.fetchDone) st = 'fetching';
    else if (i <= session.fetchIdx) st = 'ready';
    const tag = i === session.startIdx ? '<em>You</em>' : i === session.cats.length - 1 ? '<em>Goal</em>' : '';
    return `<li class="j-node ${st}" style="--c:${c.color}"><span class="dot">${c.emoji}</span><b>${c.label}</b>${tag}</li>`;
  }).join('');
}

// The list is rebuilt ONLY when songs are added/removed. Changing the playing song or the status text never redraws it.
let queueSig = '', activeShown = -2;
const EQ = '<span class="eq"><i></i><i></i><i></i></span>';

function renderQueue() {
  const fetching = !session.fetchDone;
  $('queueState').textContent = session.fatal ? 'Stopped' : fetching ? `Preparing… ${session.queue.length} ready` : `${session.queue.length} ready`;
  $('fetchNote').textContent = fetching ? session.activity : (session.fetchError || session.activity || '');
  $('fetchNote').classList.toggle('busy', fetching && !session.fatal);
  const sig = `${session.queue.map(s => s.key).join(',')}|${fetching ? 1 : 0}|${session.fatal ? 1 : 0}`;
  if (sig !== queueSig) {
    queueSig = sig;
    const host = $('queueList');
    let html = '', last = null;
    if (session.fatal) {
      html = `<div class="empty-state">${escapeHtml($('nowArtist').textContent)}<br><button class="primary small" style="margin-top:12px" onclick="location.reload()">Try again</button></div>`;
    } else {
      session.queue.forEach((s, i) => {
        if (s.category !== last) {
          last = s.category;
          const c = session.cats[catIndex(s.category)] || {};
          html += `<div class="group-head" style="--c:${c.color || '#8ce6bf'}"><i></i>${escapeHtml(s.category_label)}</div>`;
        }
        html += `<button class="queue-item" data-index="${i}">
          <img class="thumb" src="${escapeHtml(s.thumb)}" alt="" loading="lazy">
          <span class="q-text"><span class="queue-title">${escapeHtml(s.title)}</span><span class="queue-artist">${escapeHtml(s.artist)}</span></span>
          <span class="queue-time">${fmtTime(s.duration)}</span></button>`;
      });
      if (fetching) html += `<div class="queue-item skeleton-card" aria-hidden="true"><span class="thumb sk"></span>
        <span class="q-text"><span class="skeleton-line wide"></span><span class="skeleton-line short"></span></span></div>`;
    }
    host.innerHTML = html;
    host.querySelectorAll('button.queue-item').forEach(b => b.addEventListener('click', () =>
      tapGuard('q' + b.dataset.index, b, () => loadTrack(Number(b.dataset.index), true), 500)));
    activeShown = -2;
  }
  if (activeShown !== session.currentIndex) {
    $('queueList').querySelectorAll('button.queue-item').forEach(b => {
      const i = Number(b.dataset.index), on = i === session.currentIndex;
      b.classList.toggle('active', on);
      b.querySelector('.queue-time').innerHTML = on ? EQ : fmtTime(session.queue[i].duration);
    });
    activeShown = session.currentIndex;
  }
}

// ------------------------------------------------------------ playback
function loadTrack(index, autoplay = true) {
  const song = session.queue[index];
  if (!song) return;
  session.current = song;
  session.currentIndex = index;
  session.waiting = false;
  session.intendedPlaying = autoplay;
  $('nowTitle').textContent = song.title;
  $('nowArtist').textContent = song.artist;
  const chip = $('nowChip');
  chip.textContent = `${song.category_label} mood`;
  chip.style.setProperty('--c', (session.cats[catIndex(song.category)] || {}).color || '#8ce6bf');
  chip.classList.remove('hidden');
  setPlayIcon(autoplay);
  setPlayerLoading(true, 'Loading track…');
  renderQueue();
  renderJourney();
  if (session.playerReady && ytPlayer) {
    if (autoplay) ytPlayer.loadVideoById(song.video_id); else ytPlayer.cueVideoById(song.video_id);
    clearTimeout(session.startTimer);
    if (autoplay) session.startTimer = setTimeout(() => {      // browsers may block autoplay
      const st = ytPlayer.getPlayerState?.();
      if (st !== YT.PlayerState.PLAYING && st !== YT.PlayerState.BUFFERING) {
        session.intendedPlaying = false; setPlayIcon(false); setPlayerLoading(false);
        setStatus('Press ▶ to start playback.');
      }
    }, 3500);
  }
}

// Next song: queue first; if the list ran out while still searching, wait; if searching is over, keep playing the last mood's songs.
function playNext() {
  const i = session.currentIndex + 1;
  if (i < session.queue.length) return loadTrack(i, true);
  if (!session.fetchDone) {
    session.waiting = true;
    setPlayerLoading(true, 'Finding the next song…', true);
    return setStatus('Finding the next song…');
  }
  if (!session.queue.length) return;
  const lastCat = session.queue[session.queue.length - 1].category;       // fetching finished: continue with the final (chilled) set
  loadTrack(session.queue.findIndex(t => t.category === lastCat), true);
}

window.onYouTubeIframeAPIReady = () => {
  verifier = new YT.Player('verifierPlayer', {
    width: '200', height: '200', videoId: '',
    playerVars: { controls: 0, rel: 0, playsinline: 1, mute: 1, origin: window.location.origin },
    events: { onReady: () => resolveVerifierReady(), onStateChange: e => verifyHandlers?.state(e.data), onError: e => verifyHandlers?.error(e.data) },
  });
  ytPlayer = new YT.Player('youtubePlayer', {
    width: '560', height: '315', videoId: '',
    playerVars: { controls: 1, rel: 0, playsinline: 1, origin: window.location.origin },
    events: {
      onReady: e => {
        session.playerReady = true;
        e.target.setVolume(Number($('volumeSlider').value));
        if (!session.current) setPlayerLoading(true, 'Finding your first song…');
        else setPlayerLoading(false);
        startSeekTicker();
        resolvePlayerReady();
      },
      onStateChange: onPlayerStateChange,
      onError: onPlayerError,
    },
  });
};

function onPlayerStateChange(e) {
  if (!window.YT) return;
  const S = YT.PlayerState;
  if (session.trial && e.data === S.PLAYING) session.trial.done('ok', 'plays');
  if (e.data === S.PLAYING) { session.intendedPlaying = true; setPlayIcon(true); setPlayerLoading(false); setStatus('Playing'); }
  else if (e.data === S.PAUSED) { session.intendedPlaying = false; setPlayIcon(false); setPlayerLoading(false); setStatus('Paused'); }
  else if (e.data === S.BUFFERING) { setPlayerLoading(true, 'Buffering…', true); }
  else if (e.data === S.CUED) { session.intendedPlaying = false; setPlayIcon(false); setPlayerLoading(false); setStatus('Ready to play.'); }
  else if (e.data === S.ENDED) { setPlayIcon(false); setPlayerLoading(false); playNext(); }
}

// Songs are verified before queueing, so this should never fire; it is only a last-resort safety net.
function onPlayerError(e) {
  if (session.trial) return session.trial.done('fail', `YouTube error ${e.data}`);   // first-song trial: just try the next one
  setStatus(`This song could not be played (YouTube error ${e.data}); moving on.`, true);
  playNext();
}

function setPlayIcon(playing) {
  const b = $('playPauseBtn');
  b.textContent = playing ? '⏸' : '▶';
  b.setAttribute('aria-label', playing ? 'Pause' : 'Play');
  b.title = playing ? 'Pause' : 'Play';
}

function setPlayerLoading(on, msg = 'Loading…', thin = false) {
  $('youtubeWrap').classList.toggle('thin-loading', on && thin);
  $('playerLoading').classList.toggle('hidden', !on);
  $('playerLoadMessage').textContent = msg;
}

function setStatus(text, isError = false) {
  $('statusLine').textContent = text;
  $('statusLine').classList.toggle('error', isError);
}

$('playPauseBtn').addEventListener('click', () => tapGuard('pp', $('playPauseBtn'), () => {
  if (!session.current) return setStatus('Waiting for the first song…');
  if (!session.playerReady || !ytPlayer) return setStatus('Player is still initializing.');
  const st = ytPlayer.getPlayerState?.();
  const playing = st === YT.PlayerState.PLAYING || (st === YT.PlayerState.BUFFERING && session.intendedPlaying);
  if (playing) { session.intendedPlaying = false; setPlayIcon(false); ytPlayer.pauseVideo(); }
  else { session.intendedPlaying = true; setPlayIcon(true); setPlayerLoading(true, 'Starting…', true); ytPlayer.playVideo(); }
}, 420));

$('nextTrackBtn').addEventListener('click', () => tapGuard('next-track', $('nextTrackBtn'), () => {
  if (session.current) playNext();
}, 550));

$('previousBtn').addEventListener('click', () => tapGuard('prev', $('previousBtn'), () => {
  if (!session.current) return;
  const t = Number(ytPlayer?.getCurrentTime?.() || 0);
  if (t > 4 || session.currentIndex === 0) return ytPlayer?.seekTo(0, true);     // restart the song first
  loadTrack(session.currentIndex - 1, true);
}, 550));

$('volumeSlider').addEventListener('input', e => ytPlayer?.setVolume(Number(e.target.value)));
$('seekSlider').addEventListener('input', e => {
  const d = ytPlayer?.getDuration?.() || 0;
  if (d > 0) ytPlayer.seekTo((Number(e.target.value) / 1000) * d, true);
});

function startSeekTicker() {
  clearInterval(session.seekTimer);
  session.seekTimer = setInterval(() => {
    if (!ytPlayer?.getDuration) return;
    const d = Number(ytPlayer.getDuration() || 0), c = Number(ytPlayer.getCurrentTime() || 0);
    $('duration').textContent = fmtTime(d);
    $('elapsed').textContent = fmtTime(c);
    if (d > 0 && document.activeElement !== $('seekSlider')) $('seekSlider').value = Math.round((c / d) * 1000);
  }, 650);
}

async function tapGuard(key, el, action, cooldown = 450) {
  const now = Date.now();
  if (now < (session.tapLocks.get(key) || 0) || el?.disabled) return;
  session.tapLocks.set(key, now + cooldown);
  try { await action(); }
  catch (err) { console.error(err); setStatus(err?.message || 'Unexpected error', true); }
}

renderQuestion();
