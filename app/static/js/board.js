/* Board geometry + token rendering. Mirrors app/game/board.py. */
const Geo = (() => {
  const TRACK = [
    [6,1],[6,2],[6,3],[6,4],[6,5],[5,6],[4,6],[3,6],[2,6],[1,6],[0,6],[0,7],[0,8],
    [1,8],[2,8],[3,8],[4,8],[5,8],[6,9],[6,10],[6,11],[6,12],[6,13],[6,14],[7,14],[8,14],
    [8,13],[8,12],[8,11],[8,10],[8,9],[9,8],[10,8],[11,8],[12,8],[13,8],[14,8],[14,7],[14,6],
    [13,6],[12,6],[11,6],[10,6],[9,6],[8,5],[8,4],[8,3],[8,2],[8,1],[8,0],[7,0],[6,0]];
  const LANE = [
    [[7,1],[7,2],[7,3],[7,4],[7,5]], [[1,7],[2,7],[3,7],[4,7],[5,7]],
    [[7,13],[7,12],[7,11],[7,10],[7,9]], [[13,7],[12,7],[11,7],[10,7],[9,7]]];
  const START = [0, 13, 26, 39];
  const YARD_ORIGIN = [[0,0],[0,9],[9,9],[9,0]];
  const YARD_SPOTS = [[2,2],[2,4],[4,2],[4,4]];
  const COLORS = ['red','green','yellow','blue'];
  const FIN = [[7.5,6.55],[6.55,7.5],[7.5,8.45],[8.45,7.5]];
  const isStar = i => i % 13 === 8;

  /* returns [x, y] in cell units (centre of the token) */
  function pos(seat, prog, idx) {
    if (prog < 0) { const o = YARD_ORIGIN[seat], s = YARD_SPOTS[idx]; return [o[1] + s[1], o[0] + s[0]]; }
    if (prog <= 50) { const c = TRACK[(START[seat] + prog) % 52]; return [c[1] + .5, c[0] + .5]; }
    if (prog <= 55) { const c = LANE[seat][prog - 51]; return [c[1] + .5, c[0] + .5]; }
    const f = FIN[seat], k = (idx - 1.5) * 0.13, horiz = seat % 2 === 0;
    return horiz ? [f[0], f[1] + k] : [f[0] + k, f[1]];
  }
  return {TRACK, LANE, START, COLORS, pos, isStar, YARD_ORIGIN, YARD_SPOTS};
})();

class Board {
  constructor(el, onPick) {
    this.el = el; this.onPick = onPick;
    this.prog = {}; this.toks = {}; this.legal = new Set();
    this.build();
  }
  pct(v) { return (v / 15 * 100) + '%'; }
  build() {
    const el = this.el; el.innerHTML = '';
    Geo.COLORS.forEach((c, s) => {
      const [r, col] = Geo.YARD_ORIGIN[s];
      const y = document.createElement('div'); y.className = 'yard c-' + c;
      y.style.left = this.pct(col); y.style.top = this.pct(r);
      y.innerHTML = '<i></i>'; el.appendChild(y);
      Geo.YARD_SPOTS.forEach(sp => {
        const d = document.createElement('div'); d.className = 'slot c-' + c;
        d.style.left = this.pct(col + sp[1]); d.style.top = this.pct(r + sp[0]); el.appendChild(d);
      });
    });
    const cell = (r, c, cls, txt) => {
      const d = document.createElement('div'); d.className = 'cell ' + (cls || '');
      d.style.left = this.pct(c); d.style.top = this.pct(r); if (txt) d.textContent = txt; el.appendChild(d);
    };
    Geo.TRACK.forEach(([r, c], i) => {
      const owner = Geo.START.indexOf(i);
      cell(r, c, owner >= 0 ? 'fill c-' + Geo.COLORS[owner] : '', Geo.isStar(i) ? '★' : (owner >= 0 ? '➤' : ''));
    });
    Geo.LANE.forEach((cells, s) => cells.forEach(([r, c]) => cell(r, c, 'fill c-' + Geo.COLORS[s])));
    const ctr = document.createElement('div'); ctr.className = 'center';
    const polys = ['0 0,50% 50%,0 100%', '0 0,100% 0,50% 50%', '100% 0,100% 100%,50% 50%', '0 100%,100% 100%,50% 50%'];
    polys.forEach((p, s) => { const b = document.createElement('b'); b.className = 'c-' + Geo.COLORS[s];
      b.style.background = 'var(--c)'; b.style.clipPath = `polygon(${p})`; ctr.appendChild(b); });
    el.appendChild(ctr);
  }
  /* tokensBySeat: {"0":[...], ...} */
  sync(tokensBySeat) {
    for (const s in tokensBySeat) {
      this.prog[s] = tokensBySeat[s].slice();
      this.toks[s] = this.toks[s] || tokensBySeat[s].map((_, i) => this.makeTok(+s, i));
    }
    for (const s of Object.keys(this.toks)) if (!(s in tokensBySeat)) { this.toks[s].forEach(t => t.remove()); delete this.toks[s]; delete this.prog[s]; }
    this.render();
  }
  makeTok(seat, idx) {
    const t = document.createElement('div'); t.className = 'tok c-' + Geo.COLORS[seat];
    t.addEventListener('click', () => { if (this.legal.has(seat + ':' + idx) && this.onPick) this.onPick(idx); });
    this.el.appendChild(t); return t;
  }
  setProg(seat, idx, p) { this.prog[seat][idx] = p; this.render(); }
  render() {
    const groups = {}, all = [];
    for (const s in this.toks) this.toks[s].forEach((t, i) => {
      const [x, y] = Geo.pos(+s, this.prog[s][i], i), k = x.toFixed(2) + ',' + y.toFixed(2);
      (groups[k] = groups[k] || []).push(all.length); all.push({t, x, y, s, i});
    });
    for (const k in groups) {
      const g = groups[k], n = g.length;
      g.forEach((ai, j) => {
        const a = all[ai]; let dx = 0, dy = 0, sc = 1;
        if (n > 1) { const ang = j / n * Math.PI * 2; dx = Math.cos(ang) * .2; dy = Math.sin(ang) * .2; sc = n > 2 ? .62 : .72; }
        a.t.style.left = this.pct(a.x + dx); a.t.style.top = this.pct(a.y + dy); a.t.style.setProperty('--s', sc);
      });
    }
  }
  highlight(seat, legal) {
    this.clearHighlight();
    legal.forEach(i => { this.legal.add(seat + ':' + i); this.toks[seat][i].classList.add('can'); });
  }
  clearHighlight() {
    this.legal.clear(); this.el.querySelectorAll('.tok.can').forEach(t => t.classList.remove('can'));
  }
  fx(seat, idx, cls) {
    const [x, y] = Geo.pos(seat, this.prog[seat][idx], idx), d = document.createElement('div');
    d.className = 'fx ' + (cls || ''); d.style.left = this.pct(x); d.style.top = this.pct(y);
    this.el.appendChild(d); setTimeout(() => d.remove(), 900);
  }
}
if (typeof module !== 'undefined') module.exports = {Geo};
