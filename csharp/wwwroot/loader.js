/* The scanning animation: the app's floppy disk logo, filling with colour as the scan progresses.
   While scanning, the shutter is open over a spinning disk, files drop in, and a beam sweeps the blocks.
   Everything moves by CSS transform or opacity, so it stays smooth while the scan keeps the computer busy. */
(function () {
  const NS = 'http://www.w3.org/2000/svg';
  // Same layout as app.ico, in a 512 x 512 box: x, y, width, height, colour. Listed in the order they fill.
  const BLOCKS = [
    [14, 362, 104, 136, '#2cce96'], [124, 362, 135, 136, '#12b27b'], [271, 421, 104, 77, '#7365ce'], [387, 388, 111, 110, '#ffb922'],
    [271, 314, 104, 101, '#9685ff'], [387, 314, 111, 68, '#dc9c13'], [14, 179, 146, 171, '#2f8dff'], [166, 265, 93, 85, '#2772ce'],
    [271, 179, 130, 123, '#f8672a'], [407, 179, 91, 123, '#c35224'], [166, 179, 93, 80, '#65abff'], [14, 14, 109, 153, '#4498ff'],
    [362, 14, 136, 153, '#ff763c'],
  ];
  const DISK = ['#2f8dff', '#ff6a2b', '#14c98a', '#ffb514', '#8f7dff'];
  // Files falling into the slot: start x, start delay (s), size, colour.
  const FILES = [[120, 0, 30, 0], [420, .28, 24, 1], [250, .5, 34, 2], [500, .78, 26, 3], [60, 1, 24, 4], [340, 1.2, 30, 0], [180, 1.45, 22, 1], [450, 1.62, 32, 2]];
  const AREA = BLOCKS.reduce((sum, b) => sum + b[2] * b[3], 0);
  const FINISH_MS = 900;

  const css = `
.dsm-loader { width: min(320px, 70vw); margin: 0 auto; }
.dsm-loader svg { display: block; width: 100%; height: auto; overflow: visible; }
.dsm-loader .float { animation: dsm-float 3.6s ease-in-out infinite; }
.dsm-loader .glow { fill: url(#dsm-glow); opacity: 0; transition: opacity .5s; transform-box: fill-box; transform-origin: center; }
.dsm-loader .ghost { opacity: .2; }
.dsm-loader .fill { transform-box: fill-box; transform-origin: 50% 100%; transition: transform .35s linear; }
.dsm-loader.instant .fill, .dsm-loader.instant .block { transition: none; animation: none; }
.dsm-loader .block { transform-box: fill-box; transform-origin: center; }
.dsm-loader .block.full { animation: dsm-pop .45s cubic-bezier(.3, 1.6, .5, 1); }
.dsm-loader .shutter { transition: transform .4s cubic-bezier(.5, 0, .2, 1.25); }
.dsm-loader .platter { transform-origin: 256px 178px; animation: dsm-spin 1.1s linear infinite; }
.dsm-loader .head { animation: dsm-seek 1.7s steps(1) infinite; }
.dsm-loader .beam { opacity: 0; transition: opacity .3s; mix-blend-mode: screen; }
.dsm-loader .beam > g { animation: dsm-sweep 2.1s cubic-bezier(.45, .05, .55, .95) infinite; }
.dsm-loader .file { opacity: 0; }
.dsm-loader.badge { width: 100%; margin: 0; }
.dsm-loader.badge .float { animation: none; }
.dsm-loader.badge:hover .shutter,
.dsm-loader.scanning .shutter { transform: translateX(-128px); }
.dsm-loader.scanning .beam { opacity: 1; }
.dsm-loader.scanning .glow { opacity: .55; animation: dsm-breathe 2.1s ease-in-out infinite; }
.dsm-loader.scanning .file { animation: dsm-drop 1.8s cubic-bezier(.5, .05, .8, .5) infinite; animation-delay: var(--wait); }
.dsm-loader.endless .fill { transform: none !important; animation: dsm-wave 2.1s ease-in-out infinite; animation-delay: var(--wave); }
.dsm-loader.halted svg { filter: saturate(.25); opacity: .75; transition: filter .5s, opacity .5s; }
.dsm-loader.badge:hover .platter { animation-play-state: running !important; }
.dsm-loader:not(.scanning) .platter, .dsm-loader:not(.scanning) .head, .dsm-loader:not(.scanning) .beam > g, .dsm-loader.halted .float { animation-play-state: paused; }
.dsm-loader.done .block { animation: dsm-flash .5s ease-out; animation-delay: var(--ripple); }
.dsm-loader.done svg { animation: dsm-leave .34s cubic-bezier(.6, 0, .9, .4) .56s forwards; }
@keyframes dsm-float { 50% { transform: translateY(-9px); } }
@keyframes dsm-breathe { 50% { transform: scale(1.14); opacity: .85; } }
@keyframes dsm-spin { to { transform: rotate(360deg); } }
@keyframes dsm-seek { 0% { transform: none; } 18% { transform: translateX(-34px); } 31% { transform: translateX(-12px); } 47% { transform: translateX(-46px); } 66% { transform: translateX(-22px); } 82% { transform: translateX(-52px); } }
@keyframes dsm-sweep { from { transform: translateY(-20px); } to { transform: translateY(660px); } }
@keyframes dsm-pop { 0% { transform: none; filter: none; } 35% { transform: scale(1.07); filter: brightness(1.5); } }
@keyframes dsm-flash { 30% { transform: scale(1.05); filter: brightness(1.55); } }
@keyframes dsm-wave { 0%, 100% { opacity: .1; } 45% { opacity: 1; } }
@keyframes dsm-drop {
  0% { opacity: 0; transform: translate(var(--from), -150px) rotate(var(--turn)); }
  18% { opacity: 1; }
  82% { opacity: 1; }
  100% { opacity: 0; transform: translate(290px, 70px) rotate(0deg) scale(.45); }
}
@keyframes dsm-leave { to { transform: scale(1.5); opacity: 0; } }
@media (prefers-reduced-motion: reduce) {
  .dsm-loader *, .dsm-loader svg { animation: none !important; transition: none !important; }
  .dsm-loader .file, .dsm-loader .beam { display: none; }
}
`;

  function svg(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.append(e);
    return e;
  }

  /* Adds the logo to the container. It starts at rest, in full colour. With badge, it's just the logo, cropped to fit
     a page header, and the shutter opens when you point at it.
     progress(p): scanning, p from 0 to 1, or null when the total isn't known.
     finish(then): plays the ending, then calls back. halt(): the scan was cancelled or failed. */
  function create(container, badge) {
    if (!document.getElementById('dsm-loader-style')) {
      const s = document.createElement('style');
      s.id = 'dsm-loader-style';
      s.textContent = css;
      document.head.append(s);
    }
    const box = document.createElement('div');
    box.className = 'dsm-loader' + (badge ? ' badge' : '');
    const root = svg('svg', { viewBox: badge ? '0 0 512 512' : '-20 -120 552 660', 'aria-hidden': 'true' });
    const defs = svg('defs', {}, root);
    svg('path', { d: 'M43.5 14H418.7L498 93.3V468.5A29.5 29.5 0 0 1 468.5 498H43.5A29.5 29.5 0 0 1 14 468.5V43.5A29.5 29.5 0 0 1 43.5 14Z' }, svg('clipPath', { id: 'dsm-in' }, defs));
    svg('rect', { x: 135, y: 14, width: 216, height: 153, rx: 7 }, svg('clipPath', { id: 'dsm-slot' }, defs));
    const steel = svg('linearGradient', { id: 'dsm-steel', x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
    svg('stop', { offset: 0, 'stop-color': '#fafbfd' }, steel);
    svg('stop', { offset: 1, 'stop-color': '#c4c7d0' }, steel);
    const light = svg('linearGradient', { id: 'dsm-light', x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
    svg('stop', { offset: 0, 'stop-color': '#7cc4ff', 'stop-opacity': 0 }, light);
    svg('stop', { offset: 1, 'stop-color': '#bfe3ff', 'stop-opacity': .55 }, light);

    const glow = svg('radialGradient', { id: 'dsm-glow' }, defs);
    svg('stop', { offset: .5, 'stop-color': '#2f8dff', 'stop-opacity': .5 }, glow);
    svg('stop', { offset: 1, 'stop-color': '#2f8dff', 'stop-opacity': 0 }, glow);

    svg('circle', { class: 'glow', cx: 256, cy: 256, r: 390 }, root);
    const float = svg('g', { class: 'float' }, root);
    svg('path', { fill: '#0e0f14', d: 'M43.5 0H425L512 87V468.5A43.5 43.5 0 0 1 468.5 512H43.5A43.5 43.5 0 0 1 0 468.5V43.5A43.5 43.5 0 0 1 43.5 0Z' }, float);
    const inside = svg('g', { 'clip-path': 'url(#dsm-in)' }, float);

    const fills = BLOCKS.map(([x, y, width, height, fill], i) => {
      const g = svg('g', { class: 'block' }, inside);
      g.style.setProperty('--ripple', (i * 22) + 'ms');
      svg('rect', { class: 'ghost', x, y, width, height, rx: 7, fill }, g);
      const f = svg('rect', { class: 'fill', x, y, width, height, rx: 7, fill }, g);
      f.style.setProperty('--wave', (-2.1 + i * .16) + 's');
      return { g, f, share: width * height / AREA };
    });

    // What the open shutter shows: the disk spinning, and the head reading it.
    const slot = svg('g', { 'clip-path': 'url(#dsm-slot)' }, inside);
    svg('rect', { x: 135, y: 14, width: 216, height: 153, fill: '#05060a' }, slot);
    const platter = svg('g', { class: 'platter' }, slot);
    DISK.forEach((stroke, i) => svg('circle', { cx: 256, cy: 178, r: 92, fill: 'none', stroke, 'stroke-width': 62, pathLength: 100, 'stroke-dasharray': '17.6 82.4', transform: 'rotate(' + i * 72 + ' 256 178)' }, platter));
    svg('circle', { cx: 256, cy: 178, r: 34, fill: '#f6f7fb' }, platter);
    const head = svg('g', { class: 'head' }, slot);
    svg('rect', { x: 316, y: 8, width: 14, height: 92, rx: 5, fill: '#f6f7fb', stroke: '#05060a', 'stroke-width': 5 }, head);

    // Files are drawn before the shutter, so they pass behind it.
    const files = svg('g', {}, float);
    for (const [from, wait, size, c] of FILES) {
      const f = svg('g', { class: 'file' }, files);
      f.style.cssText = '--from:' + from + 'px;--wait:' + wait + 's;--turn:' + (from - 260) / 5 + 'deg';
      svg('rect', { x: -size / 2, y: -size / 2, width: size, height: size, rx: 5, fill: DISK[c] }, f);
    }
    const shutter = svg('g', { class: 'shutter' }, svg('g', { 'clip-path': 'url(#dsm-in)' }, float));
    svg('rect', { x: 129, y: 8, width: 228, height: 165, rx: 11, fill: '#0e0f14' }, shutter);
    svg('rect', { x: 135, y: 14, width: 216, height: 153, rx: 7, fill: 'url(#dsm-steel)' }, shutter);
    svg('rect', { x: 273, y: 43, width: 47, height: 94, rx: 4, fill: '#1a1d27' }, shutter);

    const beam = svg('g', {}, svg('g', { class: 'beam', 'clip-path': 'url(#dsm-in)' }, float));
    svg('rect', { x: 0, y: -130, width: 512, height: 130, fill: 'url(#dsm-light)' }, beam);
    svg('rect', { x: 0, y: -4, width: 512, height: 5, fill: '#e9f6ff' }, beam);

    box.append(root);
    container.replaceChildren(box);

    // Colour rises through the blocks from the bottom row up, by area, so it reads like a gauge.
    function paint(p) {
      let left = p;
      for (const b of fills) {
        const part = Math.max(0, Math.min(1, left / b.share));
        left -= b.share;
        b.f.style.transform = part >= 1 ? '' : 'scaleY(' + part.toFixed(3) + ')';
        b.g.classList.toggle('full', part >= 1);
      }
    }
    return {
      progress(p) {
        const first = !box.classList.contains('scanning');
        box.classList.toggle('instant', first); // start empty, rather than draining from the full logo
        box.classList.add('scanning');
        box.classList.toggle('endless', p == null);
        if (p != null) paint(p);
        if (first) { box.getBoundingClientRect(); box.classList.remove('instant'); }
      },
      finish(then) {
        paint(1);
        box.classList.remove('scanning', 'endless');
        if (document.hidden || matchMedia('(prefers-reduced-motion: reduce)').matches) { then(); return; }
        box.classList.add('done');
        setTimeout(then, FINISH_MS); // a timer, not animationend, so a paused animation can't keep the map from opening
      },
      halt() {
        box.classList.remove('scanning', 'endless');
        box.classList.add('halted');
      },
    };
  }
  window.DsmLoader = { create };
})();
