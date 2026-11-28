/* Lightweight synthesized audio: no files to download, never blocks gameplay. */
const Sound = (() => {
  let ctx = null, master, musicGain, noiseBuf, vol = 0.7, muted = false, musicOn = true,
      style = 'calm', timer = null, step = 0, next = 0, unlocked = false;

  const STYLES = {
    calm:      {bpm: 76,  wave: 'sine',     root: 220,   seq: [0,7,12,7,5,12,10,7,3,10,12,10,7,5,3,0], bassEvery: 8, g: .5},
    energetic: {bpm: 132, wave: 'triangle', root: 196,   seq: [0,0,12,0,7,0,12,7,3,3,15,3,10,3,15,10], bassEvery: 2, g: .45},
    adventure: {bpm: 104, wave: 'triangle', root: 174.6, seq: [0,3,7,12,10,7,3,7,0,5,8,12,10,8,5,8],  bassEvery: 4, g: .5},
  };

  function init() {
    if (ctx) return true;
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return false;
    ctx = new AC();
    master = ctx.createGain(); master.connect(ctx.destination);
    musicGain = ctx.createGain(); musicGain.gain.value = 0.14; musicGain.connect(master);
    noiseBuf = ctx.createBuffer(1, ctx.sampleRate * 0.5, ctx.sampleRate);
    const d = noiseBuf.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    applyVol();
    return true;
  }
  function applyVol() { if (master) master.gain.value = muted ? 0 : vol; }

  function tone(f, d, o = {}) {
    if (!ctx) return;
    const t0 = ctx.currentTime + (o.at || 0), g = o.g ?? 0.22;
    const osc = ctx.createOscillator(), a = ctx.createGain();
    osc.type = o.type || 'sine';
    osc.frequency.setValueAtTime(f, t0);
    if (o.slide) osc.frequency.exponentialRampToValueAtTime(Math.max(20, f * o.slide), t0 + d);
    a.gain.setValueAtTime(0.0001, t0);
    a.gain.exponentialRampToValueAtTime(g, t0 + 0.012);
    a.gain.exponentialRampToValueAtTime(0.0001, t0 + d);
    osc.connect(a); a.connect(o.dest || master);
    osc.start(t0); osc.stop(t0 + d + 0.03);
  }
  function noise(d, g, at = 0) {
    if (!ctx) return;
    const t0 = ctx.currentTime + at, s = ctx.createBufferSource(), a = ctx.createGain(), f = ctx.createBiquadFilter();
    s.buffer = noiseBuf; f.type = 'bandpass'; f.frequency.value = 1800;
    a.gain.setValueAtTime(g, t0); a.gain.exponentialRampToValueAtTime(0.0001, t0 + d);
    s.connect(f); f.connect(a); a.connect(master); s.start(t0); s.stop(t0 + d + 0.02);
  }

  const SFX = {
    roll()  { for (let i = 0; i < 6; i++) { noise(0.05, 0.25, i * 0.09); tone(500 + Math.random() * 500, 0.04, {type: 'square', g: .06, at: i * 0.09}); } },
    stop()  { tone(170, 0.18, {type: 'sine', g: .35, slide: .5}); noise(0.06, .2); },
    out()   { tone(392, .1, {type: 'triangle'}); tone(587, .16, {type: 'triangle', at: .09}); },
    step()  { tone(560, .04, {type: 'triangle', g: .12}); },
    land()  { tone(300, .1, {type: 'sine', g: .22, slide: .7}); },
    capture() { tone(420, .3, {type: 'sawtooth', g: .22, slide: .2}); noise(.18, .4); },
    ret()   { [660, 520, 400, 300].forEach((f, i) => tone(f, .09, {type: 'triangle', g: .15, at: i * .07})); },
    lane()  { tone(523, .1, {g: .2}); tone(784, .18, {g: .2, at: .09}); },
    home()  { [523, 659, 784, 1047].forEach((f, i) => tone(f, .16, {type: 'triangle', g: .22, at: i * .08})); },
    turn()  { tone(660, .09, {g: .16}); tone(880, .12, {g: .16, at: .1}); },
    win()   { [523, 659, 784, 1047, 784, 1047, 1319].forEach((f, i) => tone(f, .22, {type: 'triangle', g: .25, at: i * .13})); },
    chat()  { tone(880, .07, {g: .14}); tone(1180, .1, {g: .14, at: .07}); },
    nudge() { [0, .14, .28].forEach(a => tone(740, .09, {type: 'square', g: .1, at: a})); },
  };

  function playStep(i, at) {
    const S = STYLES[style], semi = S.seq[i % S.seq.length], dur = 60 / S.bpm;
    const rel = Math.max(0, at - ctx.currentTime);
    tone(S.root * 2 ** (semi / 12), dur * 0.9, {type: S.wave, g: S.g, at: rel, dest: musicGain});
    if (i % S.bassEvery === 0) tone(S.root / 2, dur * 1.6, {type: 'sine', g: .6, at: rel, dest: musicGain});
  }
  function startMusic() {
    if (!ctx || timer || !musicOn) return;
    step = 0; next = ctx.currentTime + 0.1;
    timer = setInterval(() => {
      if (!ctx || ctx.state !== 'running') return;
      const spb = 60 / STYLES[style].bpm / 2;
      while (next < ctx.currentTime + 0.35) { playStep(step++, next); next += spb; }
    }, 120);
  }
  function stopMusic() { clearInterval(timer); timer = null; }

  document.addEventListener('visibilitychange', () => {
    if (!ctx) return;
    document.hidden ? ctx.suspend() : ctx.resume();
  });

  return {
    /* Call from a user gesture (browser autoplay rules). */
    unlock() {
      if (!init()) return;
      if (ctx.state === 'suspended') ctx.resume();
      if (!unlocked) { unlocked = true; startMusic(); }
    },
    play(n) { if (ctx && !muted && SFX[n]) { try { SFX[n](); } catch (e) {} } },
    setVolume(v) { vol = Math.max(0, Math.min(1, v)); applyVol(); },
    setMuted(m) { muted = !!m; applyVol(); },
    setMusic(on) { musicOn = !!on; on ? (unlocked && startMusic()) : stopMusic(); },
    setStyle(s) { if (STYLES[s]) { style = s; step = 0; } },
  };
})();
