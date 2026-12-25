'use strict';
/* ==========================================================================
   우리 가족 게임방 — 클라이언트 (외부 라이브러리 0개, CDN 없음)
   · 화면: 홈 → 로비 → 게임(윷놀이 / 초성퀴즈 / 맞고)
   · 실시간: SSE(EventSource) 우선, 실패하면 자동으로 폴링 폴백
   · 사운드: Web Audio 합성 효과음 + 보이스 MP3 16개 (public/audio/*.mp3)
   ========================================================================== */

/* ------------------------------------------------------------------ utils */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
));
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

const Store = {
  get(k, d) {
    try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; }
  },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* 사파리 사생활 보호 모드 */ } },
};

class ApiError extends Error {
  constructor(msg, status, code, data) {
    super(msg);
    this.status = status;
    this.code = code;
    this.data = data;
  }
}

async function api(path, body) {
  const opt = body === undefined
    ? { method: 'GET' }
    : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
  let res;
  try {
    res = await fetch(path, opt);
  } catch (e) {
    throw new ApiError('네트워크가 끊겼어요. 연결을 확인해 주세요.', 0, 'network');
  }
  let data = null;
  try { data = await res.json(); } catch (e) { data = null; }
  if (!res.ok || !data || data.ok === false) {
    throw new ApiError((data && data.error) || ('요청을 처리하지 못했어요 (' + res.status + ')'),
      res.status, data && data.code, data);
  }
  return data;
}

/* ------------------------------------------------------------------ toast / fx */
function toast(msg, kind) {
  const root = $('#toast-root');
  if (!root) return;
  const el = document.createElement('div');
  el.className = 'toast ' + (kind || '');
  el.textContent = msg;
  root.appendChild(el);
  while (root.children.length > 3) root.removeChild(root.firstChild);
  setTimeout(() => { el.classList.add('out'); setTimeout(() => el.remove(), 260); }, 2100);
}

function confetti(n = 36) {
  const root = $('#fx-root');
  if (!root) return;
  const colors = ['#E05A47', '#D99B26', '#2E8B74', '#3B6FB6', '#F4A9C0', '#F6E3B8'];
  for (let i = 0; i < n; i++) {
    const d = document.createElement('i');
    d.className = 'confetti';
    d.style.left = (Math.random() * 100) + '%';
    d.style.background = colors[i % colors.length];
    d.style.animationDelay = (Math.random() * 0.5) + 's';
    d.style.animationDuration = (1.8 + Math.random() * 1.2) + 's';
    root.appendChild(d);
    setTimeout(() => d.remove(), 3200);
  }
}

function floatEmojis(emoji, n = 4) {
  const root = $('#fx-root');
  if (!root) return;
  for (let i = 0; i < n; i++) {
    const s = document.createElement('span');
    s.className = 'fx-emoji';
    s.textContent = emoji;
    s.style.left = (8 + Math.random() * 76) + '%';
    s.style.animationDelay = (i * 0.12) + 's';
    root.appendChild(s);
    setTimeout(() => s.remove(), 2400);
  }
}

/* ==========================================================================
   SoundManager — 🔊/🔇 토글 · Web Audio 합성 SFX · 보이스 MP3 16종
   ========================================================================== */
const SoundManager = {
  enabled: true,
  ctx: null,
  unlocked: false,
  voices: {},
  _noise: null,
  VOICE_KEYS: [
    'yut_do', 'yut_gae', 'yut_geol', 'yut_yut', 'yut_mo', 'yut_backdo',
    'yut_capture', 'yut_stack',
    'matgo_go', 'matgo_stop', 'matgo_jjok', 'matgo_ppeok', 'matgo_ssul',
    'quiz_correct', 'quiz_wrong', 'win',
  ],

  init() {
    const saved = Store.get('fgh:sound', null);
    this.enabled = saved === null ? true : !!saved;
    const unlock = () => this.unlock();
    window.addEventListener('pointerdown', unlock, { once: true, capture: true });
    window.addEventListener('keydown', unlock, { once: true, capture: true });
    window.addEventListener('touchstart', unlock, { once: true, capture: true, passive: true });
  },

  unlock() {
    if (this.unlocked) return;
    this.unlocked = true;
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (AC) {
        this.ctx = this.ctx || new AC();
        if (this.ctx.state === 'suspended') this.ctx.resume();
      }
    } catch (e) { /* 오디오 미지원 기기 */ }
    this.warmVoices();
  },

  // iOS Safari 정책: 첫 사용자 제스처 안에서 미리 재생해 두어야 나중에 소리가 난다
  warmVoices() {
    this.VOICE_KEYS.forEach((k) => {
      try {
        const a = this._audio(k);
        a.muted = true;
        const p = a.play();
        if (p && p.then) {
          p.then(() => {
            try { a.pause(); a.currentTime = 0; } catch (e) { /* noop */ }
            a.muted = false;
          }).catch(() => { a.muted = false; });
        } else {
          try { a.pause(); a.currentTime = 0; } catch (e) { /* noop */ }
          a.muted = false;
        }
      } catch (e) { /* noop */ }
    });
  },

  _audio(k) {
    if (!this.voices[k]) {
      const a = new Audio('audio/' + k + '.mp3');
      a.preload = 'auto';
      this.voices[k] = a;
    }
    return this.voices[k];
  },

  setEnabled(v) {
    this.enabled = !!v;
    Store.set('fgh:sound', this.enabled);
    if (!this.enabled) this.stopVoices(); else this.unlock();
    return this.enabled;
  },
  toggle() { return this.setEnabled(!this.enabled); },
  stopVoices() {
    Object.values(this.voices).forEach((a) => { try { a.pause(); } catch (e) { /* noop */ } });
  },

  _ac() {
    if (!this.enabled) return null;
    if (!this.ctx) {
      try {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (AC) this.ctx = new AC();
      } catch (e) { return null; }
    }
    if (this.ctx && this.ctx.state === 'suspended') { try { this.ctx.resume(); } catch (e) { /* noop */ } }
    return this.ctx;
  },

  tone({ freq = 440, to = null, type = 'sine', dur = 0.15, vol = 0.2, when = 0 }) {
    const ctx = this._ac();
    if (!ctx) return;
    try {
      const t0 = ctx.currentTime + when;
      const osc = ctx.createOscillator();
      const g = ctx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, t0);
      if (to) osc.frequency.exponentialRampToValueAtTime(Math.max(20, to), t0 + dur);
      g.gain.setValueAtTime(0.0001, t0);
      g.gain.exponentialRampToValueAtTime(vol, t0 + 0.012);
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
      osc.connect(g).connect(ctx.destination);
      osc.start(t0);
      osc.stop(t0 + dur + 0.03);
    } catch (e) { /* noop */ }
  },

  noise({ dur = 0.08, vol = 0.3, when = 0, freq = 2200, q = 1, type = 'bandpass' }) {
    const ctx = this._ac();
    if (!ctx) return;
    try {
      if (!this._noise) {
        const len = Math.floor(ctx.sampleRate * 0.5);
        const buf = ctx.createBuffer(1, len, ctx.sampleRate);
        const d = buf.getChannelData(0);
        for (let i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
        this._noise = buf;
      }
      const t0 = ctx.currentTime + when;
      const src = ctx.createBufferSource();
      src.buffer = this._noise;
      const f = ctx.createBiquadFilter();
      f.type = type; f.frequency.value = freq; f.Q.value = q;
      const g = ctx.createGain();
      g.gain.setValueAtTime(vol, t0);
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
      src.connect(f).connect(g).connect(ctx.destination);
      src.start(t0);
      src.stop(t0 + dur + 0.03);
    } catch (e) { /* noop */ }
  },

  // ---------- 합성 효과음 ----------
  sfx: {
    click() { SoundManager.tone({ freq: 680, to: 900, type: 'triangle', dur: 0.05, vol: 0.1 }); },
    pop() {
      SoundManager.tone({ freq: 420, to: 920, type: 'sine', dur: 0.12, vol: 0.2 });
      SoundManager.tone({ freq: 920, to: 1320, type: 'sine', dur: 0.1, vol: 0.12, when: 0.08 });
    },
    whoosh() { SoundManager.noise({ dur: 0.22, vol: 0.16, freq: 900, q: 0.7 }); },
    woodClack() {
      for (let i = 0; i < 4; i++) {
        const w = i * 0.07;
        SoundManager.noise({ dur: 0.05, vol: 0.32, when: w, freq: 1800 + i * 240, q: 2.2 });
        SoundManager.tone({ freq: 210 + i * 30, to: 120, type: 'square', dur: 0.05, vol: 0.1, when: w });
      }
    },
    cardSlap() {
      SoundManager.noise({ dur: 0.07, vol: 0.4, freq: 1500, q: 1.2 });
      SoundManager.tone({ freq: 170, to: 70, type: 'sine', dur: 0.09, vol: 0.26 });
    },
    cardFlip() { SoundManager.noise({ dur: 0.045, vol: 0.24, freq: 3200, q: 2 }); },
    ding() {
      [880, 1320, 1760].forEach((f, i) => SoundManager.tone({ freq: f, type: 'triangle', dur: 0.22, vol: 0.2, when: i * 0.07 }));
    },
    buzz() {
      SoundManager.tone({ freq: 165, to: 110, type: 'sawtooth', dur: 0.24, vol: 0.14 });
      SoundManager.tone({ freq: 150, to: 100, type: 'square', dur: 0.24, vol: 0.07, when: 0.02 });
    },
    fanfare() {
      const seq = [523.25, 659.25, 783.99, 1046.5];
      seq.forEach((f, i) => {
        SoundManager.tone({ freq: f, type: 'triangle', dur: 0.32, vol: 0.22, when: i * 0.11 });
        SoundManager.tone({ freq: f * 2, type: 'sine', dur: 0.3, vol: 0.09, when: i * 0.11 });
      });
      seq.forEach((f) => SoundManager.tone({ freq: f, type: 'sawtooth', dur: 0.9, vol: 0.06, when: 0.44 }));
      SoundManager.noise({ dur: 0.5, vol: 0.09, freq: 5200, q: 0.8, when: 0.44 });
    },
    boom() {
      SoundManager.noise({ dur: 0.5, vol: 0.48, freq: 300, q: 0.6 });
      SoundManager.tone({ freq: 110, to: 40, type: 'sine', dur: 0.5, vol: 0.32 });
    },
    steal() { SoundManager.tone({ freq: 900, to: 300, type: 'square', dur: 0.18, vol: 0.11 }); },
    shuffle() { for (let i = 0; i < 6; i++) SoundManager.noise({ dur: 0.03, vol: 0.2, freq: 2600, q: 2, when: i * 0.045 }); },
  },

  // ---------- 보이스 클립 ----------
  voice(key) {
    if (!this.enabled || !key) return;
    try {
      const a = this._audio(key);
      a.muted = false;
      a.volume = 0.95;
      try { a.currentTime = 0; } catch (e) { /* noop */ }
      const p = a.play();
      if (p && p.catch) p.catch(() => { /* 자동재생 차단/파일 없음 → 조용히 넘어감 */ });
    } catch (e) { /* noop */ }
  },
};

/* ==========================================================================
   App 상태
   ========================================================================== */
const App = {
  catalog: [],
  view: 'home',            // home | lobby | game
  state: null,             // 마지막 서버 상태
  conn: { code: null, token: null },
  ui: {
    name: '', code: '', invite: null, inviteInfo: null,
    selGame: 'yut',
    selResult: 0,
    selCard: null, shake: false,
    guessText: '',
  },
};

function saveRoom(code, token) {
  const rooms = Store.get('fgh:rooms', {});
  rooms[code] = token;
  Store.set('fgh:rooms', rooms);
}
function forgetRoom(code) {
  const rooms = Store.get('fgh:rooms', {});
  delete rooms[code];
  Store.set('fgh:rooms', rooms);
}

/* ------------------------------------------------------------------ 연결 (SSE + 폴링 폴백) */
const Conn = {
  es: null,
  pollTimer: null,
  code: null,
  token: null,

  stop() {
    if (this.es) { try { this.es.close(); } catch (e) { /* noop */ } this.es = null; }
    if (this.pollTimer) { clearInterval(this.pollTimer); this.pollTimer = null; }
    this.code = null;
    this.token = null;
  },

  start(code, token) {
    this.stop();
    this.code = code;
    this.token = token;
    App.conn.code = code;
    App.conn.token = token;
    if (window.EventSource) {
      try {
        const es = new EventSource('/api/rooms/' + code + '/stream?token=' + encodeURIComponent(token));
        this.es = es;
        es.addEventListener('state', (ev) => {
          try { onServerState(JSON.parse(ev.data)); } catch (e) { /* noop */ }
        });
        es.addEventListener('reconnect', () => this.startPolling(code, token));
        es.onerror = () => this.startPolling(code, token);
        return;
      } catch (e) { /* EventSource 사용 불가 → 폴링 */ }
    }
    this.startPolling(code, token);
  },

  startPolling(code, token) {
    if (this.es) { try { this.es.close(); } catch (e) { /* noop */ } this.es = null; }
    if (this.pollTimer) clearInterval(this.pollTimer);
    const tick = async () => {
      if (this.code !== code) return;
      try {
        const d = await api('/api/rooms/' + code + '/state?token=' + encodeURIComponent(token));
        onServerState(d);
      } catch (e) {
        if (e.status === 401 || e.status === 404) {
          forgetRoom(code);
          backToHome('방이 닫혔어요. 다시 들어가 주세요.');
        }
      }
    };
    tick();
    this.pollTimer = setInterval(tick, 1400);
  },
};

/* ------------------------------------------------------------------ 상태 반영 */
function normalizeUi() {
  const d = App.state;
  if (!d || !d.state) return;
  const s = d.state;
  const ui = App.ui;
  if (s.game === 'yut') {
    if (!s.turn || !s.turn.is_you) { ui.selResult = 0; return; }
    const lm = s.legal_moves || [];
    let cur = lm[ui.selResult];
    if (!cur || !cur.options || !cur.options.length) {
      const idx = lm.findIndex((m) => m.options && m.options.length);
      ui.selResult = idx >= 0 ? idx : 0;
    }
  } else if (s.game === 'matgo') {
    const hand = s.your_hand || [];
    if (ui.selCard && !hand.some((c) => c.id === ui.selCard)) ui.selCard = null;
    if (s.phase !== 'play' || !s.turn.is_you) { ui.selCard = null; ui.shake = false; }
    if (ui.selCard) {
      const card = hand.find((c) => c.id === ui.selCard);
      if (!card || !(s.can_shake || []).includes(card.month)) ui.shake = false;
    }
  }
}

function onServerState(d) {
  if (!d || !d.ok) return;
  const prev = App.state;
  if (prev && prev.code === d.code && typeof d.version === 'number' && d.version < prev.version) return;
  App.state = d;
  if (d.catalog && d.catalog.length) App.catalog = d.catalog;
  if (d.you && d.you.name) Store.set('fgh:name', d.you.name);

  const inGame = d.status === 'playing' && d.state && !d.state.error;
  const nextView = inGame ? 'game' : 'lobby';
  if (App.view !== nextView) {
    App.ui.selCard = null; App.ui.shake = false; App.ui.selResult = 0;
  }
  App.view = nextView;

  if (d.reaction && (!prev || !prev.reaction || prev.reaction.seq !== d.reaction.seq)) {
    SoundManager.sfx.pop();
    floatEmojis(d.reaction.emoji, 4);
    toast(d.reaction.name + ': ' + d.reaction.emoji);
  }
  if (prev && prev.code === d.code) GameSounds.diff(prev.state, d.state);

  normalizeUi();
  render();
}

function enterRoom(d) {
  const code = d.code;
  const token = d.you.token;
  saveRoom(code, token);
  App.ui.invite = null;
  App.ui.inviteInfo = null;
  App.ui.code = '';
  try { history.replaceState(null, '', '?room=' + code); } catch (e) { /* noop */ }
  App.state = d;
  App.view = (d.status === 'playing' && d.state) ? 'game' : 'lobby';
  Conn.start(code, token);
  normalizeUi();
  render();
}

function backToHome(msg) {
  Conn.stop();
  App.state = null;
  App.view = 'home';
  App.conn.code = null;
  App.conn.token = null;
  App.ui.invite = null;
  App.ui.inviteInfo = null;
  try { history.replaceState(null, '', location.pathname); } catch (e) { /* noop */ }
  if (msg) toast(msg, 'bad');
  render();
}

function handleApiError(e) {
  if (!e) return;
  if (e.status === 401 || e.status === 404) {
    backToHome(e.message || '방을 다시 확인해 주세요.');
    return;
  }
  toast(e.message || '요청을 처리하지 못했어요.', 'bad');
}

/* ------------------------------------------------------------------ 서버 액션 */
async function postRoom(path, body) {
  const code = App.conn.code;
  const token = App.conn.token;
  try {
    const d = await api('/api/rooms/' + code + path, Object.assign({ token }, body || {}));
    onServerState(d);
    return d;
  } catch (e) {
    handleApiError(e);
    return null;
  }
}
function act(action, payload = {}) {
  return postRoom('/action', Object.assign({ action }, payload));
}

/* ==========================================================================
   사운드/토스트 트리거 (상태 비교)
   ========================================================================== */
const GameSounds = {
  diff(prev, next) {
    if (!prev || !next || prev.game !== next.game) return;
    if (next.game === 'yut') return this.yut(prev, next);
    if (next.game === 'chosung') return this.chosung(prev, next);
    if (next.game === 'matgo') return this.matgo(prev, next);
  },

  yut(prev, next) {
    const pt = prev.last_throw;
    const nt = next.last_throw;
    if (nt && (!pt || pt.seq !== nt.seq)) {
      const map = { do: 'yut_do', gae: 'yut_gae', geol: 'yut_geol', yut: 'yut_yut', mo: 'yut_mo', backdo: 'yut_backdo' };
      SoundManager.sfx.whoosh();
      setTimeout(() => SoundManager.sfx.woodClack(), 130);
      SoundManager.voice(map[nt.result]);
      $$('.stick').forEach((s) => s.classList.add('tossing'));
      setTimeout(() => $$('.stick').forEach((s) => s.classList.remove('tossing')), 700);
      if (nt.result === 'yut' || nt.result === 'mo') toast(nt.label + '! 한 번 더! 🎉', 'big');
      else if (nt.result === 'backdo') toast('빽도! 😱', 'big');
    }
    // 새 로그에서 잡기·업기·완주 찾기
    const prevLast = (prev.log && prev.log.length) ? prev.log[prev.log.length - 1].seq : 0;
    (next.log || []).filter((l) => l.seq > prevLast).forEach((l) => {
      if (l.text.includes('잡기')) { SoundManager.voice('yut_capture'); SoundManager.sfx.cardSlap(); toast('잡았다! 🎯', 'big'); }
      else if (l.text.includes('업기')) { SoundManager.voice('yut_stack'); toast('업기! 🐎🐎', 'big'); }
      else if (l.text.includes('완주')) { SoundManager.sfx.ding(); }
    });
    if (!prev.finished && next.finished) {
      SoundManager.voice('win');
      SoundManager.sfx.fanfare();
      confetti(60);
    }
  },

  chosung(prev, next) {
    const before = new Set((prev.guesses || []).map((g) => g.seq));
    (next.guesses || []).filter((g) => !before.has(g.seq)).forEach((g) => {
      if (!g.correct) {
        SoundManager.sfx.buzz();
        if (g.is_you) SoundManager.voice('quiz_wrong');
      }
    });
    if (prev.phase === 'playing' && next.phase === 'solved') {
      SoundManager.voice('quiz_correct');
      SoundManager.sfx.ding();
      confetti(28);
      toast('정답! ' + (next.solved ? next.solved.name : '') + ' +1 🎉', 'big good');
    }
    if (!prev.finished && next.finished) {
      SoundManager.voice('win');
      SoundManager.sfx.fanfare();
      confetti(60);
    }
  },

  matgo(prev, next) {
    const pe = prev.last_event;
    const ne = next.last_event;
    if (ne && (!pe || pe.seq !== ne.seq)) {
      const types = (ne.events || []).map((e) => e.type);
      SoundManager.sfx.cardSlap();
      if (types.includes('ppuk')) { SoundManager.voice('matgo_ppeok'); toast('뻑! 💥', 'big bad'); }
      if (types.includes('jjok')) { SoundManager.voice('matgo_jjok'); toast('쪽! 😘', 'big'); }
      if (types.includes('ttadak')) { SoundManager.voice('matgo_jjok'); toast('따닥! 👏', 'big'); }
      if (types.includes('ppuk_take')) { SoundManager.voice('matgo_ssul'); toast('뻑 먹기! 🍽️', 'big'); }
      else if (types.includes('sweep')) { SoundManager.voice('matgo_ssul'); toast('쓸! 바닥 싹쓸이! 🧹', 'big'); }
      if (types.includes('bomb')) { SoundManager.sfx.boom(); toast('폭탄! 💣 4장 싹!', 'big'); }
      if (types.includes('shake')) { SoundManager.sfx.shuffle(); toast('흔들기! 👋 이기면 ×2', 'big'); }
      if (types.includes('steal')) SoundManager.sfx.steal();
    }
    // 고 선언
    (next.seats || []).forEach((s, i) => {
      const p = (prev.seats || [])[i];
      if (p && s.go_count > p.go_count) {
        SoundManager.voice('matgo_go');
        toast(s.name + ' 고! ⏫', 'big');
      }
    });
    if (prev.phase === 'play' && next.phase === 'await_decision' && next.decision) {
      SoundManager.sfx.ding();
      toast(next.decision.name + ' ' + next.decision.base + '점 — 고 또는 스톱!', 'big');
    }
    if (prev.phase !== 'finished' && next.phase === 'finished') {
      if (next.result && next.result.winner) {
        SoundManager.voice('matgo_stop');
        SoundManager.sfx.fanfare();
        confetti(50);
      } else {
        SoundManager.sfx.buzz();
        toast('나가리! 🌀 다음 판은 ×2', 'big');
      }
    }
  },
};

/* ==========================================================================
   화투 카드 SVG (48장 전부 코드로 그림)
   ========================================================================== */
const MONTH_STYLE = {
  1: { name: '송학', main: '#2E6B4F', accent: '#C8402F', soft: '#E8F1E6' },
  2: { name: '매조', main: '#C2456A', accent: '#8A2F4C', soft: '#FBE9EF' },
  3: { name: '벚꽃', main: '#E58AA8', accent: '#C2456A', soft: '#FDEEF3' },
  4: { name: '흑싸리', main: '#3E5C3A', accent: '#7A4B9C', soft: '#EAF0E6' },
  5: { name: '난초', main: '#5C8A4A', accent: '#8E5BB8', soft: '#EDF4E8' },
  6: { name: '모란', main: '#C8402F', accent: '#E58AA8', soft: '#FBEAE6' },
  7: { name: '홍싸리', main: '#B23A48', accent: '#5C8A4A', soft: '#F8E7E9' },
  8: { name: '공산', main: '#C99A2E', accent: '#3B4A6B', soft: '#F7F0DC' },
  9: { name: '국진', main: '#D4A017', accent: '#8A6B12', soft: '#FBF2D8' },
  10: { name: '단풍', main: '#D2601F', accent: '#8E3B12', soft: '#FBEDE3' },
  11: { name: '오동', main: '#6B4E9E', accent: '#3E2E63', soft: '#EFEAF7' },
  12: { name: '비', main: '#4A6B8A', accent: '#2E3E52', soft: '#E8EEF4' },
};

function blossoms(pts, fill, core, r) {
  return pts.map(([cx, cy]) => {
    let petals = '';
    for (let a = 0; a < 360; a += 72) {
      const rad = a * Math.PI / 180;
      petals += `<circle cx="${(cx + Math.cos(rad) * r).toFixed(1)}" cy="${(cy + Math.sin(rad) * r).toFixed(1)}" r="${(r * 0.82).toFixed(1)}" fill="${fill}"/>`;
    }
    return `<g>${petals}<circle cx="${cx}" cy="${cy}" r="${(r * 0.48).toFixed(1)}" fill="${core}"/></g>`;
  }).join('');
}

const MAPLE = 'M0 -26 L8 -10 L22 -14 L14 2 L26 10 L8 12 L4 28 L0 16 L-4 28 L-8 12 L-26 10 L-14 2 L-22 -14 L-8 -10 Z';

const MOTIFS = {
  1: () => `
    <circle cx="84" cy="48" r="15" fill="#E0533F"/>
    <path d="M18 112 L42 66 L66 112 Z" fill="#2E6B4F"/>
    <path d="M40 116 L58 82 L78 116 Z" fill="#3E8060"/>
    <rect x="41" y="108" width="7" height="20" fill="#7A5232"/>
    <path d="M70 64 q8 -9 17 0 q-9 -4 -17 0z" fill="#FFFFFF" stroke="#8A7A66" stroke-width="1.4"/>`,
  2: () => `
    <path d="M16 122 C 40 98, 60 78, 102 46" stroke="#6E4526" stroke-width="5" fill="none" stroke-linecap="round"/>
    <path d="M46 98 C 52 86, 62 82, 70 86" stroke="#6E4526" stroke-width="3" fill="none" stroke-linecap="round"/>
    ${blossoms([[42, 94], [64, 76], [84, 58], [56, 60], [90, 82]], '#E0557E', '#C2456A', 5)}`,
  3: () => `
    ${blossoms([[32, 52], [68, 44], [90, 80], [50, 96], [76, 114]], '#F4A9C0', '#D9608A', 7)}
    <ellipse cx="22" cy="86" rx="4.5" ry="2.5" fill="#F4A9C0" transform="rotate(30 22 86)"/>
    <ellipse cx="100" cy="48" rx="4.5" ry="2.5" fill="#F4A9C0" transform="rotate(-20 100 48)"/>`,
  4: () => `
    <ellipse cx="36" cy="70" rx="16" ry="12" fill="#3E5C3A"/>
    <ellipse cx="62" cy="60" rx="15" ry="11" fill="#4C6E46"/>
    <ellipse cx="46" cy="90" rx="17" ry="11" fill="#35502F"/>
    <path d="M72 86 q10 16 2 36" stroke="#7A4B9C" stroke-width="4" fill="none" stroke-linecap="round"/>
    ${[0, 1, 2, 3].map((i) => `<circle cx="${72 + (i % 2) * 4}" cy="${94 + i * 9}" r="4.5" fill="#8E5BB8"/>`).join('')}`,
  5: () => `
    <path d="M30 126 C 28 98, 36 74, 52 52" stroke="#5C8A4A" stroke-width="4" fill="none" stroke-linecap="round"/>
    <path d="M42 126 C 44 102, 56 84, 72 68" stroke="#6E9C58" stroke-width="4" fill="none" stroke-linecap="round"/>
    <path d="M62 126 C 70 106, 86 94, 98 86" stroke="#5C8A4A" stroke-width="3.5" fill="none" stroke-linecap="round"/>
    <ellipse cx="60" cy="52" rx="8" ry="5" fill="#8E5BB8" transform="rotate(-30 60 52)"/>
    <ellipse cx="80" cy="70" rx="8" ry="5" fill="#A06FCC" transform="rotate(-30 80 70)"/>
    <ellipse cx="92" cy="90" rx="7" ry="4.5" fill="#8E5BB8" transform="rotate(-30 92 90)"/>`,
  6: () => `
    <circle cx="46" cy="66" r="18" fill="#E0574A"/>
    <circle cx="70" cy="56" r="16" fill="#E86E60"/>
    <circle cx="60" cy="86" r="16" fill="#D94F42"/>
    <circle cx="84" cy="80" r="14" fill="#E0574A"/>
    <circle cx="36" cy="92" r="12" fill="#E86E60"/>
    <circle cx="58" cy="72" r="10" fill="#F7B8AE"/>
    <circle cx="58" cy="72" r="4" fill="#D99B26"/>
    <path d="M20 116 q14 -14 26 -4 q-16 10 -26 4z" fill="#4C7A46"/>
    <path d="M98 112 q-14 -12 -26 -4 q14 10 26 4z" fill="#4C7A46"/>`,
  7: () => `
    <path d="M20 124 C 40 98, 52 76, 60 46" stroke="#6E4526" stroke-width="4" fill="none" stroke-linecap="round"/>
    <path d="M44 100 C 62 92, 78 78, 96 54" stroke="#6E4526" stroke-width="3.5" fill="none" stroke-linecap="round"/>
    ${[[56, 52], [50, 66], [62, 80], [78, 62], [88, 78], [72, 94], [46, 104], [60, 112]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="5.5" fill="#C8402F"/>`).join('')}`,
  8: () => `
    <circle cx="62" cy="60" r="30" fill="#F3D47A" stroke="#D9B44A" stroke-width="3"/>
    <path d="M18 124 q6 -22 4 -30 M30 124 q4 -24 10 -34 M44 126 q0 -18 -4 -30 M92 124 q6 -22 2 -32 M102 126 q2 -18 8 -26" stroke="#3B4A6B" stroke-width="3" fill="none" stroke-linecap="round"/>
    <path d="M74 42 q5 -6 10 0 q5 -6 10 0" stroke="#3B4A6B" stroke-width="2.4" fill="none" stroke-linecap="round"/>
    <path d="M34 50 q4 -5 8 0 q4 -5 8 0" stroke="#3B4A6B" stroke-width="2" fill="none" stroke-linecap="round"/>`,
  9: () => `
    <g transform="translate(60,72)">
      ${Array.from({ length: 12 }, (_, i) => `<ellipse cx="0" cy="-22" rx="6" ry="12" fill="#F0C33C" transform="rotate(${i * 30})"/>`).join('')}
      <circle r="10" fill="#D99B26"/><circle r="5" fill="#8A6B12"/>
    </g>
    <path d="M40 116 h40 l-6 12 h-28 z" fill="#D9B44A" stroke="#8A6B12" stroke-width="2"/>`,
  10: () => `
    <g transform="translate(52,64) rotate(-15)">
      <path d="${MAPLE}" fill="#D2601F"/><path d="M0 16 L0 32" stroke="#8E3B12" stroke-width="3"/>
    </g>
    <g transform="translate(86,94) rotate(20) scale(.62)"><path d="${MAPLE}" fill="#E5843C"/></g>`,
  11: () => `
    ${[[42, 58], [68, 50], [90, 70]].map(([x, y]) => `<g><ellipse cx="${x}" cy="${y}" rx="12" ry="10" fill="#7B5BB0"/><path d="M${x - 8} ${y + 6} h16 l-8 14 z" fill="#9A7BC8"/><circle cx="${x}" cy="${y}" r="3" fill="#3E2E63"/></g>`).join('')}
    <path d="M28 114 q18 -16 36 -4 q-20 12 -36 4z" fill="#4C7A46"/>
    <path d="M58 118 q18 -14 34 -2 q-18 10 -34 2z" fill="#5C8A4A"/>`,
  12: () => `
    ${[[26, 40], [46, 34], [70, 44], [92, 38], [36, 62], [60, 66], [84, 64]].map(([x, y]) => `<line x1="${x}" y1="${y}" x2="${x - 10}" y2="${y + 18}" stroke="#4A6B8A" stroke-width="2.5" stroke-linecap="round" opacity=".7"/>`).join('')}
    <path d="M16 120 C 34 86, 52 72, 66 62" stroke="#4C7A46" stroke-width="3.5" fill="none" stroke-linecap="round"/>
    <path d="M28 126 C 46 100, 70 94, 102 80" stroke="#5C8A4A" stroke-width="3.5" fill="none" stroke-linecap="round"/>
    <path d="M76 102 q8 -10 18 -2 q8 8 -2 14 q-10 4 -16 -12z" fill="#E0533F" opacity=".85"/>`,
};

function hwatuBadge(card) {
  const k = card.kind;
  let text = '피', bg = '#E05A47', fg = '#fff';
  if (k === 'gwang') { text = '광'; bg = '#D99B26'; fg = '#3A2A08'; }
  else if (k === 'yeol') { text = card.junkin ? '국진' : '열끗'; bg = '#2E8B74'; }
  else if (k === 'tti') {
    text = card.dan === 'hong' ? '홍단' : card.dan === 'cheong' ? '청단' : card.dan === 'cho' ? '초단' : '띠';
    bg = card.dan === 'cheong' ? '#2F6FB0' : '#D63B3B';
  } else if (k === 'ssangpi') { text = '쌍피'; bg = '#C4432F'; }
  const w = text.length >= 2 ? 38 : 26;
  return `<g><rect x="${112 - w}" y="8" width="${w}" height="19" rx="7" fill="${bg}"/>` +
    `<text x="${112 - w / 2}" y="21.5" font-size="11" font-weight="900" fill="${fg}" text-anchor="middle">${text}</text></g>`;
}

function hwatuRibbon(card) {
  const col = card.dan === 'cheong' ? '#2F6FB0' : '#D63B3B';
  const label = card.dan === 'hong' ? '홍단' : card.dan === 'cheong' ? '청단' : card.dan === 'cho' ? '초단' : '비 띠';
  return `<g><path d="M10 130 L100 98 L106 112 L16 144 Z" fill="${col}" stroke="#FFFDF6" stroke-width="2"/>` +
    `<text x="58" y="125" font-size="11" font-weight="900" fill="#fff" text-anchor="middle" transform="rotate(-18 58 125)">${label}</text></g>`;
}

function hwatuSVG(card, cls = '') {
  if (!card) return '';
  const m = card.month;
  const st = MONTH_STYLE[m] || MONTH_STYLE[1];
  const motif = (MOTIFS[m] || (() => ''))(st);
  const gwang = card.kind === 'gwang'
    ? `<g transform="translate(28,44)" opacity=".9">${Array.from({ length: 8 }, (_, i) => {
      const a = (i * 45) * Math.PI / 180;
      return `<line x1="0" y1="0" x2="${(Math.cos(a) * 34).toFixed(1)}" y2="${(Math.sin(a) * 34).toFixed(1)}" stroke="#EBB84B" stroke-width="3" stroke-linecap="round"/>`;
    }).join('')}<circle r="8" fill="#EBB84B"/></g>
       <text x="96" y="52" font-size="22" font-weight="900" fill="#D9A026" opacity=".85" text-anchor="middle">光</text>`
    : '';
  return `<svg class="hcard ${cls}" viewBox="0 0 120 180" role="img" aria-label="${esc(card.label)}">` +
    `<rect x="1.5" y="1.5" width="117" height="177" rx="10" fill="#FFFDF6" stroke="#C9B596" stroke-width="2.5"/>` +
    `<rect x="6" y="27" width="108" height="118" rx="7" fill="${st.soft}" opacity=".6"/>` +
    gwang +
    `<g>${motif}</g>` +
    (card.kind === 'tti' ? hwatuRibbon(card) : '') +
    `<text x="10" y="22" font-size="14" font-weight="900" fill="${st.accent}">${m}월</text>` +
    hwatuBadge(card) +
    `<text x="10" y="170" font-size="10.5" font-weight="800" fill="${st.accent}">${esc(st.name)}${card.kind === 'ssangpi' ? ' 쌍피' : ''}</text>` +
    (card.junkin ? `<text x="110" y="146" font-size="8.5" font-weight="800" fill="#8A6B12" text-anchor="end">쌍피 가능</text>` : '') +
    `</svg>`;
}

function cardBackSVG(cls = 'sm') {
  return `<svg class="hcard ${cls}" viewBox="0 0 120 180" aria-hidden="true">` +
    `<rect x="3" y="3" width="114" height="174" rx="10" fill="#23364B" stroke="#A8843A" stroke-width="4"/>` +
    `<rect x="13" y="13" width="94" height="154" rx="6" fill="none" stroke="#A8843A" stroke-width="2" stroke-dasharray="7 5"/>` +
    `<circle cx="60" cy="90" r="26" fill="none" stroke="#A8843A" stroke-width="3"/>` +
    `<path d="M60 66 L70 90 L60 114 L50 90 Z" fill="#A8843A"/>` +
    `</svg>`;
}

/* ==========================================================================
   윷놀이 판 SVG
   ========================================================================== */
const YUT_POS = {
  0: [40, 360], 1: [104, 360], 2: [168, 360], 3: [232, 360], 4: [296, 360], 5: [360, 360],
  6: [360, 296], 7: [360, 232], 8: [360, 168], 9: [360, 104], 10: [360, 40],
  11: [296, 40], 12: [232, 40], 13: [168, 40], 14: [104, 40], 15: [40, 40],
  16: [40, 104], 17: [40, 168], 18: [40, 232], 19: [40, 296],
  20: [306.7, 306.7], 21: [253.3, 253.3], 22: [200, 200], 23: [146.7, 146.7], 24: [93.3, 93.3],
  25: [306.7, 93.3], 26: [253.3, 146.7], 27: [146.7, 253.3], 28: [93.3, 306.7],
};
const YUT_BIG = new Set([0, 5, 10, 15, 22]);
const YUT_RESULT_LABEL = { do: '도', gae: '개', geol: '걸', yut: '윷', mo: '모', backdo: '빽도' };
const YUT_STEPS = { do: 1, gae: 2, geol: 3, yut: 4, mo: 5, backdo: -1 };

function yutBoardSVG(st) {
  const legal = st.legal_moves || [];
  const sel = legal[App.ui.selResult] || null;
  const destSet = {};
  const srcSet = {};
  const optsByPiece = {};
  const optsByDest = {};
  if (sel && sel.options) {
    sel.options.forEach((o) => {
      if (typeof o.from === 'number') srcSet[o.from] = true;
      if (typeof o.from === 'number') optsByPiece[o.piece_id] = o;
      if (typeof o.to === 'number') { destSet[o.to] = true; (optsByDest[o.to] = optsByDest[o.to] || []).push(o); }
      if (o.to === 'home') destSet[0] = destSet[0] || 'home';
    });
  }
  let svg = '<svg class="yut-board" viewBox="0 0 400 400" role="img" aria-label="윷놀이 판">';
  svg += '<rect class="board-bg" x="8" y="8" width="384" height="384" rx="26"/>';
  const P = (i) => YUT_POS[i];
  const ln = (a, b) => `<line class="board-line" x1="${P(a)[0]}" y1="${P(a)[1]}" x2="${P(b)[0]}" y2="${P(b)[1]}"/>`;
  svg += ln(0, 5) + ln(5, 10) + ln(10, 15) + ln(15, 0);
  svg += ln(5, 22) + ln(22, 15) + ln(10, 22) + ln(22, 0);

  // 이동 목적지 하이라이트
  Object.keys(destSet).forEach((k) => {
    const n = Number(k);
    const [x, y] = P(n);
    svg += `<circle class="dest ${destSet[k] === 'home' ? 'home' : ''}" data-act="yut-dest" data-node="${n}" cx="${x}" cy="${y}" r="13"/>`;
  });

  // 점(칸)
  for (let i = 0; i < 29; i++) {
    const [x, y] = P(i);
    const cls = i === 22 ? 'center' : (YUT_BIG.has(i) ? 'corner' : '');
    svg += `<circle class="node ${cls}" cx="${x}" cy="${y}" r="${YUT_BIG.has(i) ? 15 : 10}"/>`;
  }
  // 출발 표시
  svg += `<text x="40" y="390" class="start-label">출발·골</text>`;
  svg += `<text x="200" y="234" class="node-text">방</text>`;
  svg += `<text x="360" y="386" class="node-text">모</text>`;
  svg += `<text x="360" y="22" class="node-text">뒷모</text>`;
  svg += `<text x="40" y="22" class="node-text">찌모</text>`;

  // 말 무리
  const byNode = {};
  (st.groups || []).forEach((g) => { (byNode[g.node] = byNode[g.node] || []).push(g); });
  Object.keys(byNode).forEach((nk) => {
    const arr = byNode[nk];
    const [bx, by] = P(Number(nk));
    arr.forEach((g, gi) => {
      const off = (gi - (arr.length - 1) / 2) * 20;
      const x = bx + off;
      const tappable = !!(sel && optsByPiece[g.piece_ids[0]]);
      const r = g.count > 1 ? 15 : 13;
      svg += `<g data-act="${tappable ? 'yut-move' : ''}" data-piece="${g.piece_ids[0]}" style="cursor:${tappable ? 'pointer' : 'default'}">`;
      if (tappable) svg += `<circle class="src-ring" cx="${x}" cy="${by}" r="${r + 6}"/>`;
      svg += `<circle class="piece ${tappable ? 'tappable' : ''}" cx="${x}" cy="${by}" r="${r}" fill="${g.color}"/>`;
      if (g.count > 1) svg += `<text x="${x}" y="${by + 0.5}" class="piece-count">${g.count}</text>`;
      svg += `</g>`;
    });
  });
  svg += '</svg>';
  return svg;
}

/* ==========================================================================
   화면: 공통
   ========================================================================== */
function soundBtn() {
  return `<button class="icon-btn" data-act="toggle-sound" aria-label="소리 켜기/끄기" title="소리">${SoundManager.enabled ? '🔊' : '🔇'}</button>`;
}

function inviteLink(code) {
  return location.origin + location.pathname + '?room=' + code;
}

async function copyText(text) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch (e) { /* noop */ }
  try {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand('copy');
    ta.remove();
    return ok;
  } catch (e) { return false; }
}

/* ==========================================================================
   화면: 홈
   ========================================================================== */
function homeGameCard(g, selected) {
  const locked = !g.ready;
  return `<button class="game-card ${selected ? 'selected' : ''} ${locked ? 'locked' : ''}" ` +
    `data-act="${locked ? 'noop' : 'pick-create-game'}" data-game="${g.id}" ${locked ? 'aria-disabled="true"' : ''}>` +
    `<div class="gc-top"><span class="gc-emoji">${g.emoji}</span><span class="gc-name">${esc(g.name)}</span></div>` +
    `<div class="gc-desc">${esc(g.description)}</div>` +
    `<div class="gc-meta">👥 ${g.min_players === g.max_players ? g.min_players + '명' : g.min_players + '~' + g.max_players + '명'}</div>` +
    (locked ? '<span class="soon">곧 오픈</span>' : '') +
    `</button>`;
}

function viewHome() {
  const ui = App.ui;
  const catalog = App.catalog || [];
  const invite = ui.invite;
  const info = ui.inviteInfo;
  const saved = Store.get('fgh:rooms', {});
  const savedCodes = Object.keys(saved).filter((c) => c !== invite);

  let inviteBlock = '';
  if (invite) {
    const detail = info && info.exists
      ? `${info.game_emoji || ''} ${esc(info.game_name || '')} · 지금 ${info.players}명${info.in_progress ? ' · 게임 진행 중' : ''}`
      : (info && info.exists === false ? '지금은 없는 방이에요. 코드를 확인해 주세요.' : '방 정보를 확인하는 중…');
    const canJoin = !!(info && info.exists && info.can_join);
    inviteBlock = `
      <div class="invite-banner">
        <div style="flex:1">
          <div>🎉 초대받은 방 <span class="big">${esc(invite)}</span></div>
          <div class="muted">${detail}</div>
        </div>
      </div>`;
    // 초대 링크로 들어온 경우: 닉네임 + 입장 버튼만 크게
    return `
    <section class="screen home">
      <div class="brand">
        <div class="brand-emoji">🎲</div>
        <h1>우리 가족 게임방</h1>
        <p class="sub">초대받았어요! 닉네임만 넣고 입장하면 돼요.</p>
      </div>
      ${inviteBlock}
      <div class="card home-card">
        <label class="lbl" for="name-input">내 닉네임</label>
        <input id="name-input" class="input" data-bind="name" maxlength="12" placeholder="예: 수환, 나은, 할머니"
               value="${esc(ui.name)}" autocomplete="nickname" enterkeyhint="go">
        <button class="btn btn-primary btn-xl btn-block" data-act="join-code" data-code="${esc(invite)}"
                ${canJoin ? '' : 'disabled'} style="margin-top:12px">이 방에 입장하기 →</button>
        <button class="text-btn" data-act="cancel-invite" style="margin-top:6px; width:100%">직접 방 만들기</button>
      </div>
      ${savedCodes.length ? `<div class="section-title">최근 방 이어가기</div>` + savedCodes.map((c) =>
        `<div class="saved-room"><b>${esc(c)}</b><button class="btn btn-ghost btn-sm" data-act="resume" data-code="${esc(c)}">이어하기</button></div>`).join('') : ''}
    </section>`;
  }

  return `
  <section class="screen home">
    <div class="brand">
      <div class="brand-emoji">🎲</div>
      <h1>우리 가족 게임방</h1>
      <p class="sub">링크 하나로 온 가족이 함께 · 설치 없이 바로!</p>
    </div>
    <div class="card home-card">
      <label class="lbl" for="name-input">내 닉네임</label>
      <input id="name-input" class="input" data-bind="name" maxlength="12" placeholder="예: 수환, 나은, 할머니"
             value="${esc(ui.name)}" autocomplete="nickname" enterkeyhint="done">
      <div class="section-title">할 게임 고르기</div>
      <div class="game-grid">${catalog.map((g) => homeGameCard(g, ui.selGame === g.id)).join('')}</div>
      <button class="btn btn-primary btn-lg btn-block" data-act="create" style="margin-top:12px">방 만들기 🏠</button>
    </div>
    <div class="card home-card">
      <div class="lbl">초대 코드로 입장</div>
      <div class="row">
        <input id="code-input" class="input code-input grow" data-bind="code" maxlength="4" placeholder="ABCD"
               autocapitalize="characters" autocomplete="off" spellcheck="false" value="${esc(ui.code)}"
               enterkeyhint="go">
        <button class="btn btn-jade" data-act="join-code">입장</button>
      </div>
    </div>
    ${savedCodes.length ? `<div class="section-title">최근 방 이어가기</div>` + savedCodes.map((c) =>
      `<div class="saved-room"><b>${esc(c)}</b><button class="btn btn-ghost btn-sm" data-act="resume" data-code="${esc(c)}">이어하기</button></div>`).join('') : ''}
  </section>`;
}

/* ==========================================================================
   화면: 로비
   ========================================================================== */
function viewLobby() {
  const st = App.state;
  const isHost = st.you.is_host;
  const g = st.game_info || {};
  const catalog = st.catalog || App.catalog || [];
  const link = inviteLink(st.code);
  const n = st.players.length;
  const tooFew = n < (g.min_players || 2);
  const tooMany = n > (g.max_players || 8);

  let startArea = '';
  if (isHost) {
    let note = '';
    if (tooFew) note = `${esc(g.name)}은(는) ${g.min_players}명 이상 필요해요. (지금 ${n}명)`;
    else if (tooMany) note = `${esc(g.name)}은(는) 최대 ${g.max_players}명까지예요. (지금 ${n}명${g.id === 'matgo' ? ' — 2명만 남기고 시작해 주세요' : ''})`;
    startArea = `
      ${note ? `<div class="turn-notice" style="margin-bottom:8px">${note}</div>` : ''}
      <button class="btn btn-primary btn-xl btn-block" data-act="start" ${(tooFew || tooMany) ? 'disabled' : ''}>
        ${g.emoji || ''} ${esc(g.name || '게임')} 시작하기 ▶</button>`;
  } else {
    startArea = `<div class="waiting-box">⏳ ${esc(st.players.find((p) => p.is_host)?.name || '방장')}님이 시작하기를 기다리는 중…</div>`;
  }

  let options = '';
  if (g.options && g.options.length) {
    options = `<div class="card options-card">
      <div class="section-title" style="margin-top:0">${esc(g.name)} 설정 ${isHost ? '' : '· 방장만 바꿀 수 있어요'}</div>
      ${g.options.map((o) => `
        <div class="opt-row">
          <div class="opt-label">${esc(o.label)}</div>
          <div class="opt-choices">
            ${o.choices.map((c) => {
              const on = st.options[o.key] === c.value;
              return `<button class="opt-btn ${on ? 'on' : ''}" data-act="set-option" data-key="${esc(o.key)}"
                        data-value='${JSON.stringify(c.value)}' ${isHost ? '' : 'disabled'}>${esc(c.label)}</button>`;
            }).join('')}
          </div>
        </div>`).join('')}
    </div>`;
  }

  return `
  <header class="topbar">
    <div class="tb-left">
      <button class="room-chip" data-act="share" title="초대 링크 공유">${esc(st.code)} <small>공유</small></button>
      <span class="tb-title">우리 가족 게임방</span>
    </div>
    <div class="tb-right">
      ${soundBtn()}
      <button class="text-btn" data-act="leave">나가기</button>
    </div>
  </header>
  <section class="screen lobby">
    <div class="card lobby-head">
      <div class="lobby-title">🔗 초대 링크를 카톡으로 보내세요</div>
      <code class="link-box" id="link-box">${esc(link)}</code>
      <div class="row" style="margin-top:8px">
        <button class="btn btn-gold grow" data-act="share">📤 카톡·링크로 공유</button>
        <button class="btn btn-ghost" data-act="copy-link">📋 복사</button>
      </div>
      <div class="player-list">
        ${st.players.map((p) => `
          <span class="player-chip ${p.is_you ? 'you' : ''}">
            <span class="dot ${p.online ? 'on' : ''}"></span>
            ${p.is_host ? '<span class="crown">👑</span>' : ''}${esc(p.name)}${p.is_you ? ' (나)' : ''}
          </span>`).join('')}
      </div>
      <div class="emoji-bar">
        ${['👏', '😂', '🔥', '🎉', '❤️', '😱'].map((e) => `<button class="emoji-btn" data-act="emoji" data-emoji="${e}" aria-label="이모지 ${e}">${e}</button>`).join('')}
      </div>
    </div>

    <div class="section-title">게임 고르기 ${isHost ? '' : '· 방장이 고른 게임으로 진행돼요'}</div>
    <div class="game-grid lobby-grid">
      ${catalog.map((cg) => {
        const locked = !cg.ready;
        const sel = st.game === cg.id;
        return `<button class="game-card ${sel ? 'selected' : ''} ${locked ? 'locked' : ''}"
                  data-act="${(!locked && isHost) ? 'pick-game' : 'noop'}" data-game="${cg.id}"
                  ${(locked || !isHost) ? 'aria-disabled="true"' : ''}>
          <div class="gc-top"><span class="gc-emoji">${cg.emoji}</span><span class="gc-name">${esc(cg.name)}</span></div>
          <div class="gc-desc">${esc(cg.description)}</div>
          <div class="gc-meta">👥 ${cg.min_players === cg.max_players ? cg.min_players + '명' : cg.min_players + '~' + cg.max_players + '명'}</div>
          ${locked ? '<span class="soon">곧 오픈</span>' : ''}
        </button>`;
      }).join('')}
    </div>

    ${options}

    ${g.long_description ? `<div class="card quick-rules"><b>${g.emoji} ${esc(g.name)}</b> — ${esc(g.long_description)}</div>` : ''}

    <div class="start-area">${startArea}</div>
  </section>`;
}

/* ==========================================================================
   화면: 게임 공통 래퍼
   ========================================================================== */
function gameTopbar(gs) {
  const st = App.state;
  const isHost = st.you.is_host;
  return `<header class="topbar">
    <div class="tb-left">
      <button class="room-chip" data-act="share" title="초대 링크 공유">${esc(st.code)} <small>공유</small></button>
      <span class="tb-title">${st.game_info ? st.game_info.emoji + ' ' + esc(st.game_info.name) : ''}</span>
    </div>
    <div class="tb-right">
      ${soundBtn()}
      ${(gs && gs.finished && isHost) ? `<button class="btn btn-ghost btn-sm" data-act="restart">다시 하기</button>` : ''}
      ${isHost ? `<button class="text-btn" data-act="to-lobby">로비</button>` : `<button class="text-btn" data-act="leave">나가기</button>`}
    </div>
  </header>`;
}

function logFeed(log, n = 6) {
  const lines = (log || []).slice(-n).reverse();
  if (!lines.length) return '';
  return `<div class="card"><div class="log-feed">${lines.map((l) => `<div class="log-line">${esc(l.text)}</div>`).join('')}</div></div>`;
}

function viewGame() {
  const st = App.state;
  const gs = st.state;
  if (!gs) return viewLobby();
  if (gs.error) {
    return `${gameTopbar(null)}<div class="card"><b>게임 화면 오류</b><p class="muted">${esc(gs.error)}</p></div>`;
  }
  if (gs.game === 'yut') return viewYut(gs, st);
  if (gs.game === 'chosung') return viewChosung(gs, st);
  if (gs.game === 'matgo') return viewMatgo(gs, st);
  return `${gameTopbar(gs)}<div class="card">이 게임 화면은 아직 준비 중이에요.</div>`;
}

/* ------------------------------------------------------------------ 윷놀이 화면 */
function viewYut(gs, st) {
  const ui = App.ui;
  const isMyTurn = gs.turn.is_you;
  const legal = gs.legal_moves || [];
  const sel = legal[ui.selResult] || null;
  const lt = gs.last_throw;

  // 윷가락
  const sticks = (lt && lt.sticks) || [false, false, false, false];
  const sticksHTML = sticks.map((s, i) => `<div class="stick ${s ? 'flat' : ''} ${i === 0 ? 'marked' : ''}"></div>`).join('');

  let throwResult = '';
  if (lt) {
    const who = st.players.find((p) => p.id === lt.by);
    throwResult = `${esc(lt.label)}!<small>${lt.owner === gs.turn.owner ? '' : ''}${who ? esc(who.name) : ''}${(lt.result === 'yut' || lt.result === 'mo') ? ' · 한 번 더 던져요' : (lt.result === 'backdo' ? ' · 한 칸 뒤로' : ' · ' + YUT_STEPS[lt.result] + '칸')}</small>`;
  } else {
    throwResult = `<span class="muted">아직 던지지 않았어요</span>`;
  }

  // 대기 결과 칩
  let pendingHTML = '';
  if (gs.pending.length) {
    pendingHTML = `<div class="pending-row">${gs.pending.map((res, i) => {
      const lm = legal.find((m) => m.result_index === i);
      const usable = !!(lm && lm.options && lm.options.length);
      const extra = (res === 'yut' || res === 'mo');
      const cls = `pending-chip ${isMyTurn && i === ui.selResult ? 'on' : ''} ${extra ? 'extra' : ''}`;
      const label = extra ? `${YUT_RESULT_LABEL[res]}${isMyTurn ? ' (한 번 더)' : ''}` : YUT_RESULT_LABEL[res];
      return `<button class="${cls}" data-act="yut-pick-result" data-i="${i}" ${(isMyTurn && usable) ? '' : 'disabled'}>
        <b>${label}</b><small>${res === 'backdo' ? '뒤로 1칸' : YUT_STEPS[res] + '칸'}</small></button>`;
    }).join('')}</div>`;
  }

  // 선택한 결과의 옵션 목록
  let optionsHTML = '';
  if (isMyTurn && sel && sel.options && sel.options.length) {
    optionsHTML = `<div class="option-list">${sel.options.map((o) => {
      const fromTxt = o.from === null ? '새 말' : o.from + '번 칸';
      const toTxt = o.to === 'home' ? '골인 🏁' : (o.to === 'out' ? '대기로' : o.to + '번 칸');
      const tags = [];
      if (o.captures && o.captures.length) tags.push(`<span class="ob-tag">잡기 ${o.captures.length}</span>`);
      if (o.stacks && o.stacks.length) tags.push(`<span class="ob-tag stack">업기</span>`);
      if (o.to === 'home') tags.push('<span class="ob-tag home">완주</span>');
      if (o.count > 1) tags.push(`<span class="ob-tag stack">${o.count}마리</span>`);
      if (o.to === 'out') tags.push('<span class="ob-tag stack">빽도</span>');
      return `<button class="option-btn" data-act="yut-option" data-result="${sel.result_index}" data-piece="${o.piece_id}">
        <span class="ob-main"><b>${fromTxt} → ${toTxt}</b> ${tags.join('')}</span><span>▶</span></button>`;
    }).join('')}</div>`;
  }

  const canThrow = isMyTurn && gs.can_throw;
  const throwLabel = gs.bonus_throws > 0 ? `한 번 더 던지기! 🎲 (보너스 ${gs.bonus_throws})` : '윷 던지기 🎲';
  const turnChip = `<div class="turn-banner ${isMyTurn ? 'mine' : ''}">
      <span class="tdot" style="background:${gs.turn.color}"></span>
      ${isMyTurn ? (gs.options.team ? gs.turn.name + ' 차례 — 내 차례!' : '내 차례! 윷을 던져요') : esc(gs.turn.name) + ' 차례'}
    </div>`;

  const ownerCards = gs.owners.map((o) => {
    const mals = [];
    for (let i = 0; i < o.total; i++) {
      let cls = 'mal-ico', txt = '';
      if (i < o.home) { cls += ' home'; txt = '✓'; }
      else if (i < o.home + o.waiting) { cls += ' wait'; txt = ''; }
      mals.push(`<span class="${cls}" style="${cls.includes('wait') ? '' : 'background:' + o.color}">${txt}</span>`);
    }
    return `<div class="owner-card ${o.is_turn ? 'turn' : ''}">
      <div class="oc-name"><span class="oc-dot" style="background:${o.color}"></span>${esc(o.name)}${o.is_you ? ' (나)' : ''}</div>
      <div class="oc-mals">${mals.join('')}</div>
      <div class="oc-sub">완주 ${o.home}/${o.total} · 대기 ${o.waiting}</div>
    </div>`;
  }).join('');

  let modal = '';
  if (gs.finished) {
    const win = gs.winner === (gs.owners.find((o) => o.is_you) || {}).id;
    modal = `<div class="modal-backdrop"><div class="modal-card">
      <div class="modal-emoji">🎉</div>
      <h2>${esc(gs.winner_name)} 승리!</h2>
      <p class="sub">${win ? '축하해요! 말을 모두 완주했어요.' : '다음엔 이겨 보자!'}</p>
      <div class="row" style="margin-top:14px; justify-content:center">
        ${st.you.is_host ? '<button class="btn btn-primary btn-lg grow" data-act="restart">다시 하기 🔁</button>' : ''}
        ${st.you.is_host ? '<button class="btn btn-ghost btn-lg" data-act="to-lobby">로비로</button>' : ''}
      </div>
      ${st.you.is_host ? '' : '<p class="muted">방장이 다시 시작할 수 있어요.</p>'}
    </div></div>`;
  }

  return `
  ${gameTopbar(gs)}
  <section class="screen yut">
    ${turnChip}
    <div class="owner-strip">${ownerCards}</div>
    <div class="board-wrap">${yutBoardSVG(gs)}</div>
    <div class="sub-label">🎲 윷가락 ${lt ? `<span class="dot" style="background:${gs.turn.color}"></span>` : ''}</div>
    <div class="card" style="padding:12px 14px">
      <div class="sticks">${sticksHTML}</div>
      <div class="throw-result">${throwResult}</div>
      ${isMyTurn ? `<button class="btn btn-primary btn-lg btn-block" data-act="yut-throw" ${canThrow ? '' : 'disabled'} style="margin-top:8px">${throwLabel}</button>` : ''}
      ${pendingHTML}
      ${optionsHTML}
      ${isMyTurn && gs.pending.length && !optionsHTML ? '<div class="turn-notice">남은 결과를 써 주세요.</div>' : ''}
      ${isMyTurn && !gs.pending.length && !canThrow ? '<div class="turn-notice">윷을 던져 주세요.</div>' : ''}
    </div>
    ${logFeed(gs.log, 6)}
    ${modal}
  </section>`;
}

/* ------------------------------------------------------------------ 초성퀴즈 화면 */
function viewChosung(gs, st) {
  const ui = App.ui;
  const isHost = gs.is_host;
  const phase = gs.phase;
  const tiles = gs.chosung ? [...gs.chosung].map((c) => `<div class="chosung-tile">${esc(c)}</div>`).join('') : '';
  const dots = Array.from({ length: gs.total_rounds }, (_, i) => {
    const idx = i + 1;
    const cls = idx < gs.round ? 'done' : (idx === gs.round ? 'on' : '');
    return `<i class="${cls}"></i>`;
  }).join('');

  let body = '';
  if (phase === 'await_round') {
    body = isHost
      ? `<div class="card center"><div class="modal-emoji">🔤</div><p class="sub">초성만 보고 단어를 맞혀요!<br>가장 먼저 정확히 입력한 사람이 +1점.</p>
           <button class="btn btn-primary btn-lg btn-block" data-act="chosung-next">첫 문제 내기 ▶</button></div>`
      : `<div class="waiting-box">⏳ 방장이 첫 문제를 낼 차례예요</div>`;
  } else if (phase === 'playing' || phase === 'solved' || phase === 'revealed') {
    const solved = gs.solved;
    let banner = '';
    if (phase === 'solved' && solved) {
      banner = `<div class="solved-banner">
          <div class="modal-emoji">🎉</div>
          <div class="sb-answer">${esc(gs.answer)}</div>
          <div class="sub"><b>${esc(solved.name)}</b> 정답! +1점</div>
        </div>`;
    } else if (phase === 'revealed') {
      banner = `<div class="solved-banner" style="border-color:var(--wood-soft)">
          <div class="muted">건너뛰었어요 — 정답은</div>
          <div class="sb-answer" style="color:var(--wood-dark)">${esc(gs.answer)}</div>
        </div>`;
    }

    const hintLine = gs.hint
      ? `<div class="hint-box">💡 ${esc(gs.hint)}${gs.length ? ` · ${gs.length}글자` : ''}</div>`
      : `<div class="hint-box" style="border-style:dotted;color:#9A8B78">💡 힌트는 아직 비밀!${isHost && phase === 'playing' ? '' : ' (방장이 열 수 있어요)'}</div>`;

    const hintBtn = (isHost && phase === 'playing' && gs.hint_available)
      ? `<button class="btn btn-gold btn-sm" data-act="chosung-hint">💡 힌트 열기</button>` : '';
    const skipBtn = (isHost && phase === 'playing')
      ? `<button class="btn btn-ghost btn-sm" data-act="chosung-skip">건너뛰기</button>` : '';
    const nextBtn = (gs.can_next && phase !== 'playing')
      ? `<button class="btn btn-primary btn-lg btn-block" data-act="chosung-next">${gs.round >= gs.total_rounds ? '결과 보기 🏆' : '다음 문제 ▶'}</button>` : '';
    const autoNote = (phase === 'solved' && gs.auto_advance > 0) ? `<div class="muted center">잠시 뒤 자동으로 다음 문제로 넘어가요…</div>` : '';
    const inputDisabled = phase !== 'playing';

    body = `
      ${banner}
      <div class="card" style="padding:14px 12px">
        <div class="quiz-head">
          <span class="cat-pill">${gs.category ? esc(gs.category) : ''}</span>
          <span class="round-pill">제 ${gs.round} / ${gs.total_rounds} 문제</span>
        </div>
        <div class="round-dots">${dots}</div>
        <div class="chosung-tiles">${tiles}</div>
        ${hintLine}
        <div class="row" style="margin-bottom:8px">${hintBtn}${skipBtn}</div>
        <form class="guess-form" data-form="guess" autocomplete="off">
          <input id="guess-input" class="input grow" data-bind="guessText" maxlength="20"
                 placeholder="${inputDisabled ? '지금은 입력할 수 없어요' : '정답이라고 생각하는 단어!'}"
                 value="${esc(ui.guessText)}" ${inputDisabled ? 'disabled' : ''} enterkeyhint="send">
          <button class="btn btn-primary" type="submit" ${inputDisabled ? 'disabled' : ''}>보내기</button>
        </form>
        <div class="guess-list">
          ${(gs.guesses || []).slice().reverse().map((g) =>
            `<div class="guess-item ${g.correct ? 'ok' : 'no'} ${g.is_you ? 'you' : ''}">
               <span><b>${esc(g.name)}</b> · ${esc(g.text)}</span><span>${g.correct ? '✅ 정답' : '❌'}</span></div>`).join('')
            || '<div class="muted center">아직 아무도 답을 내지 않았어요</div>'}
        </div>
        ${nextBtn}
        ${autoNote}
      </div>`;
  } else if (phase === 'finished') {
    const winners = gs.winner_names || [];
    body = `<div class="card center">
        <div class="modal-emoji">🏆</div>
        <h2 style="margin:4px 0; color:var(--wood-dark)">${winners.length > 1 ? '공동 우승!' : '우승!'}</h2>
        <p class="sub">${winners.map(esc).join(', ')}</p>
        <div class="row" style="margin-top:14px; justify-content:center">
          ${isHost ? '<button class="btn btn-primary btn-lg grow" data-act="restart">다시 하기 🔁</button>' : ''}
          ${isHost ? '<button class="btn btn-ghost btn-lg" data-act="to-lobby">로비로</button>' : ''}
        </div>
        ${isHost ? '' : '<p class="muted">방장이 다시 시작할 수 있어요.</p>'}
      </div>`;
  }

  const board = (gs.players || []).slice().sort((a, b) => b.score - a.score).map((p) => `
      <div class="score-row ${p.is_you ? 'you' : ''}">
        <span>${p.is_host ? '👑 ' : ''}${esc(p.name)}${p.is_you ? ' (나)' : ''}</span>
        <span class="sc">${p.score}점</span>
      </div>`).join('');

  return `
  ${gameTopbar(gs)}
  <section class="screen chosung">
    ${body}
    <div class="section-title">점수판</div>
    <div class="card scoreboard">${board}</div>
    ${logFeed(gs.log, 4)}
  </section>`;
}

/* ------------------------------------------------------------------ 맞고 화면 */
function matgoSeatPanel(seat, st, showHandBack) {
  if (!seat) return '';
  const sc = seat.score || { total: 0, lines: [] };
  const isTurn = st.phase !== 'finished' && st.turn.pid === seat.id;
  const badges = [];
  if (seat.go_count) badges.push(`<span class="badge-you" style="background:#D99B26;color:#3A2A08">${seat.go_count}고</span>`);
  if (seat.shake_count) badges.push(`<span class="badge-you" style="background:#C4432F">흔들기 ${seat.shake_count}</span>`);
  return `<div class="mseat ${isTurn ? 'turn' : ''}">
    <div class="mseat-head">
      <div class="mseat-name">${esc(seat.name)} ${seat.is_you ? '<span class="badge-you">나</span>' : ''} ${badges.join(' ')}</div>
      <div class="mseat-score">${sc.total}점 <small>손 ${seat.hand_count}장</small></div>
    </div>
    <div class="breakdown">
      ${(sc.lines || []).map((l) => `<span class="bd-chip hot">${esc(l)}</span>`).join('') || '<span class="bd-chip">아직 먹은 패가 없어요</span>'}
      ${seat.junkin_pi ? '<span class="bd-chip dan">국진 → 쌍피</span>' : ''}
    </div>
    <div class="captured-strip">
      ${(seat.captured || []).length ? seat.captured.map((c) => hwatuSVG(c, 'xs')).join('') : '<span class="empty">먹은 패 없음</span>'}
    </div>
    ${showHandBack ? `<div class="mini-hand">${Array.from({ length: seat.hand_count }).map(() => '<div class="cardback"></div>').join('')}</div>` : ''}
  </div>`;
}

function matgoMyControls(st, selCard, matches) {
  const ui = App.ui;
  if (!selCard) {
    return `<div class="turn-notice you">내 차례! 손패에서 낼 패를 골라 주세요.</div>`;
  }
  const canShake = (st.can_shake || []).includes(selCard.month);
  const shakeAttr = (ui.shake && canShake) ? '1' : '0';
  let body = '';
  if (matches.length === 0) {
    body = `<button class="btn btn-primary grow" data-act="matgo-play" data-card="${selCard.id}" data-shake="${shakeAttr}">내기 · 바닥에 깔기</button>` +
      (canShake ? `<button class="btn ${ui.shake ? 'btn-gold' : 'btn-ghost'}" data-act="matgo-shake-toggle">${ui.shake ? '✓ 흔들기 켜짐 (×2)' : '흔들기!'}</button>` : '');
  } else if (matches.length === 1) {
    body = `<button class="btn btn-primary grow" data-act="matgo-play" data-card="${selCard.id}" data-target="${matches[0].id}">내기 → ${esc(matches[0].label)} 가져오기</button>`;
  } else if (matches.length === 2) {
    body = matches.map((f) => `<button class="btn btn-primary grow" data-act="matgo-play" data-card="${selCard.id}" data-target="${f.id}">${esc(f.label)} 가져오기</button>`).join('');
  } else {
    body = `<button class="btn btn-primary grow" data-act="matgo-play" data-card="${selCard.id}" data-target="${matches[0].id}">내기 → 4장 모두 가져오기!</button>`;
  }
  const hint = matches.length === 2 ? ' · 바닥에 같은 달 2장! 가져올 패를 고르세요' : '';
  return `<div class="action-bar">
      <div class="ab-title">고른 패: ${esc(selCard.label)}${hint}</div>
      <div class="ab-buttons">${body}</div>
    </div>`;
}

function matgoDecision(st) {
  const d = st.decision;
  if (!d) return '';
  if (d.is_you) {
    return `<div class="decision-bar">
      <button class="btn btn-navy" data-act="matgo-go">⏫ 고!<br><small style="font-weight:700">${d.go_count + 1}고 · 계속</small></button>
      <button class="btn btn-primary" data-act="matgo-stop">🛑 스톱!<br><small style="font-weight:700">${d.base}점으로 이기기</small></button>
    </div>`;
  }
  return `<div class="turn-notice">${esc(d.name)}님이 ${d.base}점 — 고 또는 스톱을 고르는 중…</div>`;
}

function matgoResultModal(st) {
  const r = st.result;
  if (!r) return '';
  if (!r.winner) {
    return `<div class="modal-backdrop"><div class="modal-card">
      <div class="modal-emoji">🌀</div><h2>나가리!</h2>
      <p class="sub">아무도 스톱하지 못했어요.<br>다음 판 점수는 <b>×2</b>!</p>
      <div class="res-list">
        ${(r.breakdowns_view || []).map((b) => `<div class="res-line"><span>${esc(b.name)}${b.is_you ? ' (나)' : ''}</span><b>${b.breakdown.total}점</b></div>`).join('')}
      </div>
      <button class="btn btn-primary btn-lg btn-block" data-act="matgo-next">다음 판 ▶</button>
    </div></div>`;
  }
  const bd = r.breakdown || { lines: [], total: 0 };
  const isW = r.is_you_winner;
  return `<div class="modal-backdrop"><div class="modal-card">
    <div class="modal-emoji">${isW ? '🏆' : '🃏'}</div>
    <h2>${isW ? '내가 이겼다!' : esc(r.winner_name) + ' 승리!'}</h2>
    ${r.reason === 'auto_stop' ? '<p class="muted">마지막 차례 · 7점 이상 자동 스톱</p>' : ''}
    <div class="res-total">${r.total}<small>점</small></div>
    <div class="res-list">
      ${(bd.lines || []).map((l) => `<div class="res-line"><span>${esc(l)}</span></div>`).join('')}
      <div class="res-line"><span>기본 점수</span><b>${bd.total}점</b></div>
      ${r.go_bonus ? `<div class="res-line"><span>고 ${r.go_count}회 보너스</span><b>+${r.go_bonus}</b></div>` : ''}
      ${(r.multipliers || []).map((m) => `<div class="res-line mult"><span>${esc(m.label)}</span><b>×${m.factor}</b></div>`).join('')}
      <div class="res-line sum"><span>최종 점수</span><b>${r.total}점</b></div>
    </div>
    <div class="row" style="margin-top:8px; justify-content:center">
      <button class="btn btn-primary btn-lg grow" data-act="matgo-next">다음 판 ▶</button>
      ${App.state.you.is_host ? '<button class="btn btn-ghost btn-lg" data-act="to-lobby">로비로</button>' : ''}
    </div>
  </div></div>`;
}

function viewMatgo(gs, st) {
  const ui = App.ui;
  const seats = gs.seats || [];
  const you = seats.find((s) => s.is_you);
  const opp = seats.find((s) => !s.is_you);
  const myTurn = gs.phase === 'play' && gs.turn.is_you;
  const hand = gs.your_hand || [];
  const selCard = ui.selCard ? hand.find((c) => c.id === ui.selCard) : null;
  const matches = selCard ? (gs.floor || []).filter((f) => f.month === selCard.month) : [];
  const floorCount = {};
  (gs.floor || []).forEach((f) => { floorCount[f.month] = (floorCount[f.month] || 0) + 1; });

  const floorHTML = (gs.floor || []).length
    ? gs.floor.map((f) => {
      const isMatch = !!(selCard && selCard.month === f.month);
      if (isMatch) {
        return `<button class="hcard-btn match" data-act="matgo-play" data-card="${selCard.id}" data-target="${f.id}" aria-label="${esc(f.label)}">${hwatuSVG(f, 'md')}</button>`;
      }
      return `<div class="hcard-btn" aria-label="${esc(f.label)}">${hwatuSVG(f, 'md')}</div>`;
    }).join('')
    : '<span class="empty-floor">바닥이 비었어요!</span>';

  const handHTML = hand.map((c) => {
    const mm = floorCount[c.month] || 0;
    const selected = ui.selCard === c.id;
    const cls = `hcard-btn ${selected ? 'up' : ''} ${mm ? 'has-match' : ''} ${(!myTurn || gs.phase !== 'play') ? 'dim' : ''}`;
    return `<button class="${cls}" data-act="matgo-pick" data-card="${c.id}" ${myTurn ? '' : 'disabled'} aria-label="${esc(c.label)}">${hwatuSVG(c, 'lg')}</button>`;
  }).join('');

  const extraButtons = [];
  if (myTurn) {
    (gs.can_bomb || []).forEach((m) => extraButtons.push(`<button class="btn btn-navy btn-sm" data-act="matgo-bomb" data-month="${m}">💣 ${m}월 폭탄!</button>`));
    if (gs.free_flips > 0) extraButtons.push(`<button class="btn btn-ghost btn-sm" data-act="matgo-flip-only">🂠 빈 패로 뒤집기 (${gs.free_flips})</button>`);
    if (gs.junkin_convertible) extraButtons.push(`<button class="btn btn-ghost btn-sm" data-act="matgo-junkin">국진 → 쌍피로 바꾸기</button>`);
  }

  let turnNotice = '';
  if (gs.phase === 'play' && !myTurn) turnNotice = `<div class="turn-notice">${esc(gs.turn.name)}님 차례…</div>`;

  return `
  ${gameTopbar(gs)}
  <section class="screen matgo">
    <div class="matgo-table">
      ${matgoSeatPanel(opp, gs, true)}
      <div class="matgo-center">
        <span class="deck-pile">🂠 더미 <b>${gs.deck_count}</b>장</span>
        <span class="round-pill">제 ${gs.round}판${gs.round_mult > 1 ? ' · ×' + gs.round_mult : ''}</span>
        <span class="deck-pile">🎯 <b>${gs.threshold}</b>점부터</span>
      </div>
      <div class="floor-wrap"><div class="floor-row">${floorHTML}</div></div>
      ${matgoDecision(gs)}
      ${turnNotice}
      ${myTurn ? matgoMyControls(gs, selCard, matches) : ''}
      ${extraButtons.length ? `<div class="row wrap" style="margin-bottom:8px">${extraButtons.join('')}</div>` : ''}
      <div class="sub-label">🖐 내 손패 (${hand.length}장) ${myTurn ? '— 낼 패를 고르세요' : ''}</div>
      <div class="hand-row">${handHTML || '<span class="muted">손에 든 패가 없어요</span>'}</div>
      ${matgoSeatPanel(you, gs, false)}
    </div>
    ${logFeed(gs.log, 5)}
    ${gs.phase === 'finished' ? matgoResultModal(gs) : ''}
  </section>`;
}

/* ==========================================================================
   렌더링
   ========================================================================== */
let _renderScheduled = false;
function render() {
  if (_renderScheduled) return;
  _renderScheduled = true;
  requestAnimationFrame(() => {
    _renderScheduled = false;
    doRender();
  });
}

function doRender() {
  const root = $('#app');
  if (!root) return;
  const active = document.activeElement;
  const focusId = (active && active.id) ? active.id : null;
  let selStart = null;
  let selEnd = null;
  try {
    if (focusId && typeof active.selectionStart === 'number') {
      selStart = active.selectionStart;
      selEnd = active.selectionEnd;
    }
  } catch (e) { /* noop */ }

  let html;
  if (App.view === 'home' || !App.state) html = viewHome();
  else if (App.view === 'lobby') html = viewLobby();
  else html = viewGame();
  root.innerHTML = html;

  if (focusId) {
    const el = document.getElementById(focusId);
    if (el && !el.disabled) {
      try {
        el.focus({ preventScroll: true });
        if (selStart != null && el.setSelectionRange && el.type !== 'number') {
          el.setSelectionRange(selStart, selEnd);
        }
      } catch (e) { /* noop */ }
    }
  }
}

/* ==========================================================================
   액션 핸들러
   ========================================================================== */
const Actions = {
  noop() { /* 잠금 카드 등 */ },

  'toggle-sound'() {
    const on = SoundManager.toggle();
    if (on) SoundManager.sfx.pop();
    toast(on ? '🔊 소리 켜짐' : '🔇 소리 꺼짐');
    render();
  },

  'pick-create-game'(el) {
    App.ui.selGame = el.dataset.game;
    SoundManager.sfx.click();
    render();
  },

  async 'create'() {
    const name = (App.ui.name || '').trim() || '손님';
    const game = App.ui.selGame || 'yut';
    SoundManager.sfx.click();
    try {
      const d = await api('/api/rooms', { name, game });
      enterRoom(d);
      SoundManager.sfx.pop();
    } catch (e) { handleApiError(e); }
  },

  async 'join-code'(el) {
    const code = String(el.dataset.code || App.ui.code || '').trim().toUpperCase();
    if (code.length !== 4) { toast('초대 코드 4글자를 정확히 넣어 주세요.', 'bad'); return; }
    const name = (App.ui.name || '').trim() || '손님';
    const saved = Store.get('fgh:rooms', {});
    const body = { name };
    if (saved[code]) body.token = saved[code];
    try {
      const d = await api('/api/rooms/' + encodeURIComponent(code) + '/join', body);
      enterRoom(d);
      SoundManager.sfx.pop();
    } catch (e) {
      if (e.code === 'no_room') { toast('그런 방이 없어요. 코드를 다시 확인해 주세요.', 'bad'); return; }
      handleApiError(e);
    }
  },

  async 'resume'(el) {
    const code = el.dataset.code;
    const saved = Store.get('fgh:rooms', {})[code];
    if (!saved) { forgetRoom(code); toast('다시 들어갈 정보가 없어요.', 'bad'); render(); return; }
    try {
      const d = await api('/api/rooms/' + encodeURIComponent(code) + '/join', { name: (App.ui.name || '손님'), token: saved });
      enterRoom(d);
    } catch (e) {
      if (e.status === 404 || e.status === 409) forgetRoom(code);
      handleApiError(e);
      render();
    }
  },

  'cancel-invite'() {
    App.ui.invite = null;
    App.ui.inviteInfo = null;
    App.ui.code = '';
    try { history.replaceState(null, '', location.pathname); } catch (e) { /* noop */ }
    render();
  },

  async 'share'() {
    const st = App.state;
    if (!st) return;
    const url = inviteLink(st.code);
    const text = `우리 가족 게임방 — 같이 하자! 방 코드 ${st.code}`;
    try {
      if (navigator.share) {
        await navigator.share({ title: '우리 가족 게임방', text, url });
        return;
      }
    } catch (e) { /* 사용자가 취소했거나 미지원 → 복사로 */ }
    const ok = await copyText(url);
    toast(ok ? '초대 링크를 복사했어요! 카톡에 붙여넣기 📋' : '복사가 안 됐어요. 주소창에서 직접 복사해 주세요.', ok ? 'good' : 'bad');
  },

  async 'copy-link'() {
    const st = App.state;
    if (!st) return;
    const ok = await copyText(inviteLink(st.code));
    toast(ok ? '초대 링크 복사 완료! 📋' : '복사 실패 — 주소창에서 복사해 주세요.', ok ? 'good' : 'bad');
  },

  async 'emoji'(el) {
    SoundManager.sfx.pop();
    await act('send_emoji', { emoji: el.dataset.emoji });
  },

  async 'pick-game'(el) {
    const gid = el.dataset.game;
    if (!gid || gid === App.state.game) return;
    SoundManager.sfx.click();
    const d = await postRoom('/game', { game: gid });
    if (d) SoundManager.sfx.pop();
  },

  async 'set-option'(el) {
    let value;
    try { value = JSON.parse(el.dataset.value); } catch (e) { value = el.dataset.value; }
    SoundManager.sfx.click();
    await postRoom('/options', { options: { [el.dataset.key]: value } });
  },

  async 'start'() {
    SoundManager.sfx.shuffle();
    const d = await postRoom('/start', {});
    if (d) SoundManager.sfx.pop();
  },

  async 'restart'() {
    SoundManager.sfx.shuffle();
    await act('restart');
  },

  async 'to-lobby'() {
    await act('to_lobby');
  },

  async 'leave'() {
    const code = App.conn.code;
    const token = App.conn.token;
    try {
      await api('/api/rooms/' + code + '/leave', { token });
    } catch (e) { /* 이미 닫힌 방이어도 그냥 나간다 */ }
    forgetRoom(code);
    backToHome('방에서 나왔어요.');
  },

  /* ---------------- 윷놀이 ---------------- */
  async 'yut-throw'() {
    SoundManager.unlock();
    SoundManager.sfx.whoosh();
    await act('throw');
  },

  'yut-pick-result'(el) {
    App.ui.selResult = Number(el.dataset.i) || 0;
    SoundManager.sfx.click();
    render();
  },

  async 'yut-option'(el) {
    const idx = Number(el.dataset.result);
    const piece = el.dataset.piece;
    SoundManager.sfx.click();
    await act('move', { result_index: idx, piece_id: piece });
  },

  async 'yut-dest'(el) {
    const st = App.state;
    const gs = st && st.state;
    if (!gs) return;
    const sel = (gs.legal_moves || [])[App.ui.selResult];
    if (!sel) return;
    const node = Number(el.dataset.node);
    const cands = sel.options.filter((o) => typeof o.to === 'number' && o.to === node && typeof o.from === 'number');
    if (!cands.length) return;
    SoundManager.sfx.click();
    await act('move', { result_index: sel.result_index, piece_id: cands[0].piece_id });
  },

  async 'yut-move'(el) {
    const st = App.state;
    const gs = st && st.state;
    if (!gs) return;
    const sel = (gs.legal_moves || [])[App.ui.selResult];
    if (!sel) return;
    const piece = el.dataset.piece;
    const opt = sel.options.find((o) => o.piece_id === piece);
    if (!opt) return;
    SoundManager.sfx.click();
    await act('move', { result_index: sel.result_index, piece_id: opt.piece_id });
  },

  /* ---------------- 초성퀴즈 ---------------- */
  async 'chosung-hint'() { SoundManager.sfx.click(); await act('hint'); },
  async 'chosung-skip'() { SoundManager.sfx.click(); await act('skip'); },
  async 'chosung-next'() { SoundManager.sfx.click(); await act('next_round'); },

  /* ---------------- 맞고 ---------------- */
  'matgo-pick'(el) {
    const id = el.dataset.card;
    if (App.ui.selCard === id) { App.ui.selCard = null; App.ui.shake = false; }
    else { App.ui.selCard = id; App.ui.shake = false; SoundManager.sfx.cardFlip(); }
    render();
  },

  'matgo-shake-toggle'() {
    App.ui.shake = !App.ui.shake;
    SoundManager.sfx.shuffle();
    render();
  },

  async 'matgo-play'(el) {
    const payload = { card_id: el.dataset.card };
    if (el.dataset.target) payload.target_id = el.dataset.target;
    if (el.dataset.shake === '1') payload.shake = true;
    App.ui.selCard = null;
    App.ui.shake = false;
    SoundManager.sfx.cardFlip();
    await act('play_card', payload);
    render();
  },

  async 'matgo-bomb'(el) {
    SoundManager.sfx.boom();
    await act('bomb', { month: Number(el.dataset.month) });
  },

  async 'matgo-flip-only'() {
    SoundManager.sfx.cardFlip();
    await act('flip_only');
  },

  async 'matgo-junkin'() {
    SoundManager.sfx.pop();
    await act('convert_junkin');
  },

  async 'matgo-go'() { SoundManager.sfx.click(); await act('go'); },
  async 'matgo-stop'() { SoundManager.sfx.click(); await act('stop'); },
  async 'matgo-next'() { SoundManager.sfx.click(); await act('next_round'); },
};

async function submitGuess() {
  const text = String(App.ui.guessText || '').trim();
  if (!text) return;
  App.ui.guessText = '';
  await act('submit_guess', { text });
  render();
}

/* ==========================================================================
   이벤트 연결
   ========================================================================== */
document.addEventListener('click', (e) => {
  SoundManager.unlock();
  const el = e.target.closest('[data-act]');
  if (!el) return;
  const name = el.dataset.act;
  if (!name || name === 'noop') return;
  if (el.disabled) return;
  const fn = Actions[name];
  if (!fn) return;
  e.preventDefault();
  try {
    const r = fn(el, e);
    if (r && typeof r.catch === 'function') r.catch(handleApiError);
  } catch (err) {
    handleApiError(err);
  }
});

document.addEventListener('input', (e) => {
  const el = e.target.closest('[data-bind]');
  if (!el) return;
  const key = el.dataset.bind;
  App.ui[key] = el.value;
  if (key === 'code') App.ui.code = el.value.toUpperCase();
  if (key === 'name') Store.set('fgh:name', el.value);
});

document.addEventListener('submit', (e) => {
  const form = e.target.closest('form[data-form]');
  if (!form) return;
  e.preventDefault();
  if (form.dataset.form === 'guess') submitGuess();
});

document.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter') return;
  const el = e.target;
  if (!el || !el.id) return;
  if (el.id === 'code-input') {
    e.preventDefault();
    const btn = document.querySelector('[data-act="join-code"]:not([data-code])');
    if (btn) Actions['join-code']({ dataset: {} });
  } else if (el.id === 'name-input' && App.ui.invite) {
    e.preventDefault();
    Actions['join-code']({ dataset: { code: App.ui.invite } });
  }
});

// 탭이 다시 보일 때: 폴링 모드면 즉시 한 번 상태를 받아 온다
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible' && Conn.code && Conn.pollTimer) {
    api('/api/rooms/' + Conn.code + '/state?token=' + encodeURIComponent(Conn.token))
      .then(onServerState).catch(() => {});
  }
});

/* ==========================================================================
   부팅
   ========================================================================== */
async function boot() {
  SoundManager.init();
  App.ui.name = Store.get('fgh:name', '') || '';
  try {
    const d = await api('/api/catalog');
    App.catalog = d.catalog || [];
  } catch (e) { /* 오프라인이면 빈 카탈로그 */ }

  const params = new URLSearchParams(location.search);
  const room = (params.get('room') || '').trim().toUpperCase();
  if (room) {
    App.ui.invite = room;
    App.ui.code = room;
    try {
      App.ui.inviteInfo = await api('/api/rooms/' + encodeURIComponent(room) + '/exists');
    } catch (e) { App.ui.inviteInfo = { exists: false }; }
    // 저장된 토큰이 있으면 바로 재접속 시도
    const saved = Store.get('fgh:rooms', {})[room];
    if (saved) {
      try {
        const d = await api('/api/rooms/' + encodeURIComponent(room) + '/join', { name: App.ui.name || '손님', token: saved });
        enterRoom(d);
        return;
      } catch (e) { /* 재접속 실패 → 초대 화면 유지 */ }
    }
  }
  render();
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
else boot();
