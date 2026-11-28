(() => {
'use strict';
const S = window.STRINGS, $ = (s, r = document) => r.querySelector(s);
const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} },
  del(k) { try { localStorage.removeItem(k); } catch (e) {} },
};
const sleep = ms => new Promise(r => setTimeout(r, ms));
const cfg = {
  lang: store.get('lk_lang', (navigator.language || '').startsWith('ar') ? 'ar' : 'en'),
  theme: store.get('lk_theme', 'dark'),
  reduce: store.get('lk_reduce', matchMedia('(prefers-reduced-motion: reduce)').matches),
  sound: store.get('lk_sound', true), vol: store.get('lk_vol', 70),
  music: store.get('lk_music', true), style: store.get('lk_style', 'calm'),
};
const t = (k, v) => {
  let s = (S[cfg.lang] && S[cfg.lang][k]) || S.en[k] || k;
  if (v) for (const x in v) s = s.replace('{' + x + '}', v[x]);
  return s;
};
const colorName = c => t(c);

/* ---------------------------------------------------------------- state */
let ws = null, retry = 0, pingT = null;
let room = null, game = null, mySeat = -1, inGame = false;
let queue = [], busy = false, board = null;
let timerEnd = 0, timerTotal = 25, timerSeat = -1;
let unread = 0, lastTurnSeat = -1;

/* ----------------------------------------------------------------- i18n */
function applyI18n() {
  const d = document.documentElement;
  d.lang = cfg.lang; d.dir = S[cfg.lang].dir; d.dataset.theme = cfg.theme;
  document.querySelectorAll('[data-i18n]').forEach(e => { e.textContent = t(e.dataset.i18n); });
  document.querySelectorAll('[data-i18n-ph]').forEach(e => { e.placeholder = t(e.dataset.i18nPh); });
  document.body.classList.toggle('noanim', cfg.reduce);
  if (room) renderRoom();
  if (game) { renderPlayers(); refreshControls(); }
}

/* ------------------------------------------------------------------ toast */
let toastT;
function toast(msg, ms = 2200) {
  const e = $('#toast'); e.textContent = msg; e.classList.add('show');
  clearTimeout(toastT); toastT = setTimeout(() => e.classList.remove('show'), ms);
}
function confirmBox(msg) {
  return new Promise(res => {
    $('#confirmMsg').textContent = msg; $('#confirm').classList.remove('hidden');
    const done = v => { $('#confirm').classList.add('hidden'); $('#cfYes').onclick = $('#cfNo').onclick = null; res(v); };
    $('#cfYes').onclick = () => done(true); $('#cfNo').onclick = () => done(false);
  });
}

/* -------------------------------------------------------------------- net */
function connect() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.onopen = () => {
    retry = 0; setConn(true);
    const tk = store.get('lk_token', null);
    if (tk) send({t: 'reconnect', token: tk});
    clearInterval(pingT); pingT = setInterval(() => send({t: 'ping'}), 25000);
  };
  ws.onmessage = e => { try { onMsg(JSON.parse(e.data)); } catch (err) { console.error(err); } };
  ws.onclose = () => { setConn(false); clearInterval(pingT); setTimeout(connect, Math.min(1000 * 2 ** retry++, 8000)); };
}
function send(o) {
  if (ws && ws.readyState === 1) { ws.send(JSON.stringify(o)); return true; }
  toast(t('reconnecting')); return false;
}
function setConn(ok) { const d = $('#conn'); d.classList.toggle('off', !ok); d.title = ok ? t('connected') : t('reconnecting'); }

function onMsg(m) {
  switch (m.t) {
    case 'joined':
      store.set('lk_token', m.token); history.replaceState(null, '', location.pathname); break;
    case 'room': onRoom(m); break;
    case 'state': mySeat = m.you_seat; enqueue({kind: 'state', m}); (m.chat || []).forEach(c => addChat(c, true)); break;
    case 'update': enqueue({kind: 'update', m}); break;
    case 'chat': onChat(m.msg); break;
    case 'nudge': Sound.play('nudge'); toast(t('nudged', {n: m.from}), 3500); break;
    case 'left': store.del('lk_token'); resetAll(); break;
    case 'error':
      if (m.code === 'session_expired') { store.del('lk_token'); resetAll(); break; }
      toast(S[cfg.lang]['err_' + m.code] ? t('err_' + m.code) : m.msg); break;
  }
}

/* ----------------------------------------------------------------- screens */
function show(name) {
  ['home', 'lobby', 'game'].forEach(n => $('#' + n).classList.toggle('hidden', n !== name));
  if (name !== 'game') { $('#chat').classList.add('hidden'); }
}
function resetAll() {
  room = game = null; inGame = false; mySeat = -1; queue = []; busy = false; board = null;
  $('#victory').classList.add('hidden'); $('#chatLog').innerHTML = ''; unread = 0; updateBadge();
  show('home');
}

/* ------------------------------------------------------------------- lobby */
function onRoom(m) {
  room = m;
  if (m.phase === 'lobby') {
    inGame = false; game = null; queue = []; busy = false;
    $('#victory').classList.add('hidden'); show('lobby'); renderRoom();
  } else if (m.phase === 'playing') {
    inGame = true; renderRoom(); if (game) renderPlayers();
  } else if (m.phase === 'finished') {
    enqueue({kind: 'finished'});
  }
}
function renderRoom() {
  if (!room) return;
  $('#lobCode').textContent = room.code;
  const me = room.players[room.you], amHost = me && me.host;
  const box = $('#lobPlayers'); box.innerHTML = '';
  for (let i = 0; i < room.max; i++) {
    const p = room.players[i], d = document.createElement('div');
    if (!p) { d.className = 'prow'; d.innerHTML = '<span class="nm muted">…</span>'; box.appendChild(d); continue; }
    d.className = 'prow c-' + p.color;
    const tags = [];
    if (p.host) tags.push(`<span class="tag">${t('host')}</span>`);
    if (p.bot) tags.push(`<span class="tag">🤖 ${t('cpu')}</span>`);
    tags.push(`<span class="tag ${p.ready ? 'ok' : 'no'}">${p.ready ? t('ready') : t('not_ready')}</span>`);
    d.innerHTML = `<span class="dot ${p.connected ? '' : 'off'}"></span><span class="nm"></span>${tags.join('')}`;
    d.querySelector('.nm').textContent = p.name + (i === room.you ? ' ★' : '');
    box.appendChild(d);
  }
  $('#btnReady').textContent = me && me.ready ? t('not_ready') : t('ready');
  $('#btnAddCpu').classList.toggle('hidden', !amHost);
  $('#btnRemCpu').classList.toggle('hidden', !amHost);
  $('#btnStart').classList.toggle('hidden', !amHost);
  $('#btnStart').disabled = !room.can_start;
  $('#lobHint').classList.toggle('hidden', room.can_start);
}

/* ------------------------------------------------------------------- queue */
function enqueue(item) { queue.push(item); drain(); }
async function drain() {
  if (busy) return; busy = true;
  while (queue.length) {
    const it = queue.shift();
    try {
      if (it.kind === 'state') applyState(it.m.state, it.m.timer, true);
      else if (it.kind === 'update') { await playEvents(it.m.events); applyState(it.m.state, it.m.timer, false); }
      else if (it.kind === 'finished') showVictory();
    } catch (e) { console.error(e); }
  }
  busy = false; refreshControls();
}

/* ------------------------------------------------------------------- game */
function ensureBoard() {
  if (!board) board = new Board($('#board'), idx => { Sound.unlock(); send({t: 'move', token: idx}); });
}
function applyState(st, timer, full) {
  game = st; ensureBoard();
  if (full) { show('game'); $('#victory').classList.add('hidden'); }
  board.sync(st.tokens);
  if (timer) { timerSeat = timer.seat; timerTotal = Math.max(timer.left, 1); timerEnd = performance.now() + timer.left * 1000; }
  else { timerSeat = -1; }
  renderPlayers();
  if (queue.length === 0) refreshControls();
}
function playerBySeat(seat) { return game && game.players.find(p => p.seat === seat); }
function renderPlayers() {
  if (!game) return;
  const box = $('#pstrip'); box.innerHTML = '';
  game.players.forEach(p => {
    const done = (game.tokens[p.seat] || []).filter(x => x === 56).length;
    const d = document.createElement('div');
    d.className = `pcard c-${p.color}` + (p.seat === game.current && game.phase !== 'finished' ? ' active' : '');
    d.innerHTML = `<div class="n"></div><div class="s">${p.bot ? '🤖 ' : `<span class="dot ${p.connected ? '' : 'off'}" style="width:7px;height:7px"></span> `}${t('tokens_home', {n: done})}</div>`;
    d.querySelector('.n').textContent = p.name + (p.seat === mySeat ? ' ★' : '');
    box.appendChild(d);
  });
}
function refreshControls() {
  if (!game || !board) return;
  const dice = $('#dice'), idle = queue.length === 0 && !busy;
  const cur = playerBySeat(game.current), mine = game.current === mySeat && game.phase !== 'finished';
  dice.className = 'dice' + (cur ? ' c-' + cur.color : '');
  const canRoll = mine && game.phase === 'roll' && idle;
  dice.disabled = !canRoll; dice.classList.toggle('ready', canRoll);
  setFace(game.dice || 0);
  $('#turnLabel').textContent = game.phase === 'finished' ? '' : (mine ? t('your_turn') : t('turn_of', {n: cur ? cur.name : ''}));
  if (game.phase === 'move' && mine && idle) board.highlight(mySeat, game.legal); else board.clearHighlight();
  $('#btnNudge').classList.toggle('hidden', !(game.phase !== 'finished' && cur && !cur.bot && !mine));
  if (mine && idle && game.current !== lastTurnSeat && game.phase === 'roll') { Sound.play('turn'); }
  lastTurnSeat = game.current;
}
const PIPS = {0: [], 1: [4], 2: [0, 8], 3: [0, 4, 8], 4: [0, 2, 6, 8], 5: [0, 2, 4, 6, 8], 6: [0, 2, 3, 5, 6, 8]};
function setFace(n) {
  const pips = $('#dice').children;
  for (let i = 0; i < 9; i++) pips[i].classList.toggle('on', PIPS[n].includes(i));
}
async function diceAnim(value, seat) {
  const dice = $('#dice'), p = playerBySeat(seat);
  if (p) dice.className = 'dice c-' + p.color;
  Sound.play('roll');
  if (!cfg.reduce) {
    dice.classList.add('shake');
    let d = 55;
    while (d < 280) { setFace(1 + Math.floor(Math.random() * 6)); await sleep(d); d *= 1.22; }
    dice.classList.remove('shake');
  } else await sleep(150);
  setFace(value); Sound.play('stop');
  if (!cfg.reduce) { dice.classList.add('pop'); setTimeout(() => dice.classList.remove('pop'), 260); }
  await sleep(cfg.reduce ? 150 : 350);
}
async function playEvents(events) {
  const stepMs = cfg.reduce ? 40 : 150;
  board.clearHighlight(); $('#dice').disabled = true;
  for (const ev of events) {
    switch (ev.type) {
      case 'rolled': await diceAnim(ev.value, ev.seat); break;
      case 'moved': {
        if (ev.left_home) { Sound.play('out'); board.setProg(ev.seat, ev.token, 0); await sleep(stepMs * 2); Sound.play('land'); break; }
        for (const p of ev.path) { board.setProg(ev.seat, ev.token, p); Sound.play('step'); await sleep(stepMs); }
        if (ev.to === 56) { Sound.play('home'); if (!cfg.reduce) board.fx(ev.seat, ev.token, 'star'); await sleep(250); }
        else if (ev.to >= 51 && ev.from < 51) { Sound.play('lane'); await sleep(150); }
        else Sound.play('land');
        break;
      }
      case 'captured': {
        if (!cfg.reduce) board.fx(ev.victim, ev.token); Sound.play('capture');
        toast(t('captured', {a: colorName(Geo.COLORS[ev.by]), b: colorName(Geo.COLORS[ev.victim])}), 2600);
        await sleep(cfg.reduce ? 200 : 500);
        board.setProg(ev.victim, ev.token, -1); Sound.play('ret'); await sleep(cfg.reduce ? 100 : 400); break;
      }
      case 'no_moves': toast(t('no_moves'), 1200); await sleep(500); break;
      case 'triple_six': toast(t('triple_six'), 1800); await sleep(700); break;
      case 'extra_turn': if (ev.seat === mySeat) toast(t('extra'), 1200); break;
    }
  }
}

/* ------------------------------------------------------------------ timer */
setInterval(() => {
  if (!game || timerSeat < 0 || game.phase === 'finished') { $('#tfill').style.width = '0'; $('#tnum').textContent = ''; return; }
  const left = Math.max(0, (timerEnd - performance.now()) / 1000);
  $('#tfill').style.width = (left / timerTotal * 100) + '%';
  $('#tnum').textContent = Math.ceil(left) + 's';
}, 250);

/* ------------------------------------------------------------------ victory */
function showVictory() {
  if (!game) return;
  const w = playerBySeat(game.winner); if (!w) return;
  $('#winTitle').textContent = t('winner', {n: w.name}); $('#winTitle').style.color = `var(--${w.color === 'blue' ? 'bluec' : w.color})`;
  const list = $('#winList'); list.innerHTML = '';
  const rows = game.players.map(p => ({p, n: (game.tokens[p.seat] || []).filter(x => x === 56).length}))
    .sort((a, b) => (b.p.seat === game.winner) - (a.p.seat === game.winner) || b.n - a.n);
  rows.forEach(({p, n}, i) => {
    const d = document.createElement('div'); d.className = 'prow c-' + p.color;
    d.innerHTML = `<span>${['🥇', '🥈', '🥉', '4'][i]}</span><span class="nm"></span><span class="tag">${t('tokens_home', {n})}</span>`;
    d.querySelector('.nm').textContent = p.name; list.appendChild(d);
  });
  $('#victory').classList.remove('hidden'); Sound.play('win');
  const c = $('#confetti'); c.innerHTML = '';
  if (!cfg.reduce) for (let i = 0; i < 40; i++) {
    const e = document.createElement('i'); e.style.left = Math.random() * 100 + '%';
    e.style.background = ['#E53935', '#43A047', '#FDD835', '#1E88E5', '#EC70BB'][i % 5];
    e.style.animationDuration = (2 + Math.random() * 2.5) + 's'; e.style.animationDelay = Math.random() + 's'; c.appendChild(e);
  }
}

/* -------------------------------------------------------------------- chat */
function addChat(m, silent) {
  const log = $('#chatLog'), d = document.createElement('div');
  d.className = 'msg c-' + m.color + (m.kind === 'react' ? ' rx' : '');
  const b = document.createElement('b'); b.textContent = m.name + ': ';
  const s = document.createElement('span'); s.textContent = m.text;
  d.append(b, s); log.appendChild(d);
  while (log.children.length > 100) log.firstChild.remove();
  log.scrollTop = log.scrollHeight;
}
function onChat(m) {
  addChat(m);
  const mine = room && room.players[room.you] && room.players[room.you].name === m.name;
  if (m.kind === 'react' && !cfg.reduce) {
    const f = document.createElement('div'); f.className = 'fl'; f.textContent = m.text;
    f.style.left = (20 + Math.random() * 60) + '%'; $('#floaters').appendChild(f); setTimeout(() => f.remove(), 1700);
  }
  if (mine) return;
  Sound.play('chat');
  if ($('#chat').classList.contains('hidden')) {
    unread++; updateBadge(); toast(`${m.name}: ${m.text}`.slice(0, 60), 1800);
    const b = $('#btnChat'); b.classList.remove('flash'); void b.offsetWidth; b.classList.add('flash');
  }
}
function updateBadge() { const b = $('#badge'); b.textContent = unread; b.classList.toggle('hidden', unread === 0); }
function openChat(open) {
  $('#chat').classList.toggle('hidden', !open); $('#emojiPop').classList.add('hidden');
  if (open) { unread = 0; updateBadge(); $('#chatLog').scrollTop = 1e6; }
}
function sendChat() {
  const i = $('#chatText'), v = i.value.trim(); if (!v) return;
  if (send({t: 'chat', text: v})) i.value = '';
}

/* ----------------------------------------------------------------- settings */
function applySound() {
  Sound.setMuted(!cfg.sound); Sound.setVolume(cfg.vol / 100); Sound.setMusic(cfg.music); Sound.setStyle(cfg.style);
  $('#setSound').checked = cfg.sound; $('#setVol').value = cfg.vol; $('#setMusic').checked = cfg.music;
  $('#setStyle').value = cfg.style; $('#setReduce').checked = cfg.reduce;
}

/* ------------------------------------------------------------------- wiring */
function getName() {
  const n = $('#inName').value.trim();
  if (!n) { toast(t('err_name')); $('#inName').focus(); return null; }
  store.set('lk_name', n); return n;
}
function init() {
  $('#inName').value = store.get('lk_name', '');
  const q = new URLSearchParams(location.search).get('room'); if (q) $('#inCode').value = q.toUpperCase();
  applySound(); applyI18n();
  const emo = ['😀','😁','😅','🤣','😉','😍','🤔','😴','🙏','👍','👎','🤝','💪','🥳','🤯','😤','🎲','👑','⭐','💥','🙈','😱','🤞','🏆'];
  const pop = $('#emojiPop');
  emo.forEach(e => { const b = document.createElement('button'); b.textContent = e;
    b.onclick = () => { const i = $('#chatText'); i.value += e; i.focus(); pop.classList.add('hidden'); }; pop.appendChild(b); });
  document.addEventListener('pointerdown', () => Sound.unlock(), {once: false});

  $('#btnCpu').onclick = () => { const n = getName(); if (n) send({t: 'create', name: n, cpu: +$('#selCpu').value}); };
  $('#btnCreate').onclick = () => { const n = getName(); if (n) send({t: 'create', name: n}); };
  $('#btnJoin').onclick = () => { const n = getName(); if (n) send({t: 'join', name: n, code: $('#inCode').value}); };
  $('#inCode').onkeydown = e => { if (e.key === 'Enter') $('#btnJoin').click(); };
  $('#btnReady').onclick = () => send({t: 'ready'});
  $('#btnAddCpu').onclick = () => send({t: 'add_bot'});
  $('#btnRemCpu').onclick = () => send({t: 'remove_bot'});
  $('#btnStart').onclick = () => send({t: 'start'});
  $('#btnLeaveLobby').onclick = () => send({t: 'leave'});
  $('#btnCopy').onclick = async () => {
    const link = `${location.origin}/?room=${room.code}`;
    try { await navigator.clipboard.writeText(link); toast(t('copied')); } catch (e) { toast(room.code); }
  };
  $('#dice').onclick = () => { Sound.unlock(); $('#dice').disabled = true; send({t: 'roll'}); };
  $('#btnNudge').onclick = () => { send({t: 'nudge'}); toast(t('nudge_sent'), 1200); };
  $('#btnLeaveGame').onclick = async () => { if (await confirmBox(t('confirm_leave'))) send({t: 'leave'}); };
  $('#btnChat').onclick = () => openChat($('#chat').classList.contains('hidden'));
  $('#chatClose').onclick = () => openChat(false);
  $('#chatSend').onclick = sendChat;
  $('#chatText').onkeydown = e => { if (e.key === 'Enter') sendChat(); };
  $('#btnEmoji').onclick = () => pop.classList.toggle('hidden');
  document.querySelectorAll('.rx').forEach(b => b.onclick = () => send({t: 'react', emoji: b.dataset.e}));
  $('#btnRematch').onclick = async () => { if (await confirmBox(t('confirm_rematch'))) send({t: 'rematch'}); };
  $('#btnHome').onclick = () => send({t: 'leave'});

  $('#btnLang').onclick = () => { cfg.lang = cfg.lang === 'ar' ? 'en' : 'ar'; store.set('lk_lang', cfg.lang); applyI18n(); };
  $('#btnTheme').onclick = () => { cfg.theme = cfg.theme === 'dark' ? 'light' : 'dark'; store.set('lk_theme', cfg.theme); applyI18n(); };
  $('#btnSettings').onclick = () => $('#settings').classList.remove('hidden');
  $('#setClose').onclick = () => $('#settings').classList.add('hidden');
  const bind = (id, key, prop, after) => $(id).addEventListener('input', e => { cfg[key] = prop === 'checked' ? e.target.checked : (prop === 'num' ? +e.target.value : e.target.value); store.set('lk_' + key, cfg[key]); after(); });
  bind('#setSound', 'sound', 'checked', applySound); bind('#setVol', 'vol', 'num', applySound);
  bind('#setMusic', 'music', 'checked', applySound); bind('#setStyle', 'style', 'value', applySound);
  bind('#setReduce', 'reduce', 'checked', () => document.body.classList.toggle('noanim', cfg.reduce));

  window.addEventListener('beforeunload', e => { if (room && room.phase === 'playing') { e.preventDefault(); e.returnValue = t('leave_warning'); } });
  connect();
}
init();
})();
