// Reelwell site: film-strip canvas, swapping headline word, live mock, tabs, copy buttons, reveals.
(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------- hero canvas: film strips drifting past ---------- */
  const cv = document.getElementById('reels');
  const ctx = cv.getContext('2d');
  const TINTS = [['#22D3A6', '#0f8f72'], ['#3E7BFA', '#1B2B6B'], ['#8D5CF6', '#241443'], ['#E0782F', '#4A1D0E'],
                 ['#38C1D6', '#08222E'], ['#C9A96E', '#2E2A24'], ['#2FBF8F', '#053B33']];
  let W = 0, H = 0, dpr = 1, strips = [], pointer = { x: -1e4, y: -1e4 }, running = true, last = 0;

  function layout() {
    dpr = Math.min(2, devicePixelRatio || 1);
    W = cv.clientWidth; H = cv.clientHeight;
    cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const sh = Math.max(84, Math.min(120, H / 6.5));
    const n = Math.ceil(H / (sh * 1.35)) + 1;
    strips = [];
    for (let i = 0; i < n; i++) {
      const fw = sh * 1.5;
      const frames = Array.from({ length: Math.ceil(W / fw) + 3 }, (_, k) => TINTS[(i * 3 + k * 5) % TINTS.length]);
      strips.push({ y: i * sh * 1.35 - sh * 0.3, h: sh, fw, frames, off: Math.random() * fw, speed: (i % 2 ? -1 : 1) * (10 + (i % 3) * 6) });
    }
  }

  function draw(dt) {
    ctx.clearRect(0, 0, W, H);
    for (const s of strips) {
      s.off = (s.off + s.speed * dt) % s.fw;
      const fh = s.h - 26, fy = s.y + 13;
      ctx.fillStyle = '#12171a';
      ctx.fillRect(0, s.y, W, s.h);
      // sprocket holes
      ctx.fillStyle = '#0b0e10';
      for (let x = (s.off % 22) - 22; x < W + 22; x += 22) {
        ctx.fillRect(x, s.y + 4, 10, 6);
        ctx.fillRect(x, s.y + s.h - 10, 10, 6);
      }
      for (let k = 0; k < s.frames.length; k++) {
        const x = (s.off - s.fw) + k * s.fw + 4;
        const cx = x + s.fw / 2, cy = fy + fh / 2;
        const d = Math.hypot(cx - pointer.x, cy - pointer.y);
        const lift = Math.max(0, 1 - d / 260);
        const [a, b] = s.frames[k];
        const g = ctx.createLinearGradient(x, fy, x + s.fw, fy + fh);
        g.addColorStop(0, a); g.addColorStop(1, b);
        ctx.globalAlpha = 0.13 + lift * 0.5;
        ctx.fillStyle = g;
        ctx.beginPath(); ctx.roundRect ? ctx.roundRect(x, fy, s.fw - 8, fh, 4) : ctx.rect(x, fy, s.fw - 8, fh); ctx.fill();
        // a title bar inside each frame, like a title card
        ctx.globalAlpha = 0.18 + lift * 0.5;
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(x + s.fw * 0.22, cy - 4, s.fw * 0.46, 5);
        ctx.fillRect(x + s.fw * 0.3, cy + 6, s.fw * 0.3, 3);
        ctx.globalAlpha = 1;
      }
    }
  }

  function loop(t) {
    if (!running) return;
    const dt = Math.min(0.05, (t - (last || t)) / 1000); last = t;
    draw(dt);
    requestAnimationFrame(loop);
  }
  function start() { if (!running) { running = true; last = 0; requestAnimationFrame(loop); } }
  function stop() { running = false; }

  layout();
  if (reduce) { draw(0); running = false; }
  else requestAnimationFrame(loop);
  addEventListener('resize', () => { layout(); if (reduce) draw(0); });
  const hero = document.querySelector('.hero');
  hero.addEventListener('pointermove', (e) => { const r = cv.getBoundingClientRect(); pointer = { x: e.clientX - r.left, y: e.clientY - r.top }; });
  hero.addEventListener('pointerleave', () => { pointer = { x: -1e4, y: -1e4 }; });
  if (!reduce) {
    new IntersectionObserver(([en]) => (en.isIntersecting && !document.hidden ? start() : stop())).observe(hero);
    document.addEventListener('visibilitychange', () => (document.hidden ? stop() : start()));
  }

  /* ---------- headline word ---------- */
  const words = ['cut', 'take', 'render', 'version'];
  const el = document.getElementById('swap-word');
  let wi = 0;
  if (!reduce) setInterval(() => {
    if (document.hidden) return;
    el.classList.add('out');
    setTimeout(() => {
      wi = (wi + 1) % words.length;
      el.textContent = words[wi];
      el.classList.remove('out'); el.classList.add('in');
      void el.offsetWidth; el.classList.remove('in');
    }, 380);
  }, 2400);

  /* ---------- live mock ---------- */
  const stage = document.getElementById('stage');
  const filmA = document.getElementById('filmA');
  const scrub = document.getElementById('scrub');
  const list = document.getElementById('versions');
  const agent = document.getElementById('agent');
  const segs = document.querySelectorAll('.seg span');
  const setSeg = (name) => segs.forEach((s) => s.classList.toggle('on', s.dataset.seg === name));
  const mark = (v) => list.querySelectorAll('.v').forEach((x) => x.classList.toggle('on', x.dataset.v === String(v)));
  let p = 0, scrubbing = true;
  const tick = () => { if (scrubbing) { p = (p + 0.6) % 100; scrub.style.width = p + '%'; } requestAnimationFrame(tick); };
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));

  function reset() {
    list.querySelector('[data-v="4"]')?.remove();
    stage.classList.remove('split'); filmA.classList.remove('social');
    filmA.querySelector('.tag').textContent = 'LAUNCH FILM · FINAL';
    setSeg('watch'); mark(3); agent.classList.remove('show');
  }
  async function play() {
    for (;;) {
      reset(); p = 0;
      await wait(2600);
      agent.classList.add('show');
      await wait(1300);
      const li = document.createElement('li');
      li.className = 'v new'; li.dataset.v = '4';
      li.innerHTML = '<span class="th t4"></span><span><b>v4 · Social cut</b><small><i class="ok">Server · Playable</i> 0:06</small></span>';
      list.prepend(li); void li.offsetWidth; li.classList.remove('new');
      await wait(500);
      mark(4); filmA.classList.add('social'); filmA.querySelector('.tag').textContent = 'SOCIAL CUT · 0:06'; p = 0;
      await wait(1400);
      agent.classList.remove('show');
      await wait(900);
      setSeg('compare'); mark(1);
      list.querySelector('[data-v="4"]').classList.add('on');
      stage.classList.add('split'); p = 0;
      await wait(3600);
    }
  }
  if (reduce) {
    stage.classList.add('split'); setSeg('compare'); scrub.style.width = '40%';
  } else { requestAnimationFrame(tick); play(); }

  // tilt for the mock and the feature cards
  function tilt(node, max) {
    node.addEventListener('pointermove', (e) => {
      const r = node.getBoundingClientRect();
      const x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
      node.style.setProperty('--mx', x * 100 + '%'); node.style.setProperty('--my', y * 100 + '%');
      if (!reduce) node.style.transform = `rotateX(${(0.5 - y) * max}deg) rotateY(${(x - 0.5) * max}deg)`;
    });
    node.addEventListener('pointerleave', () => { node.style.transform = ''; });
  }
  tilt(document.getElementById('mock'), 6);
  document.querySelectorAll('.card').forEach((c) => { c.parentElement.style.perspective = '1000px'; tilt(c, 5); });

  /* ---------- stats count-up ---------- */
  const counters = document.querySelectorAll('[data-count]');
  const countIO = new IntersectionObserver((ens) => ens.forEach((en) => {
    if (!en.isIntersecting) return;
    countIO.unobserve(en.target);
    const n = en.target, to = Number(n.dataset.count), suf = n.dataset.suffix || '';
    if (reduce || to === 0) { n.textContent = to + suf; return; }
    const t0 = performance.now(), dur = 600;
    const step = (t) => {
      const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3);
      n.textContent = Math.round(to * e) + suf;
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }), { threshold: 0.6 });
  counters.forEach((c) => countIO.observe(c));

  /* ---------- screens tabs ---------- */
  const SHOTS = {
    library: ['The library: six video projects as poster cards with take counts, lengths and where each file plays',
              'Every film is a project; the badge says whether its latest version plays on this server.', 900],
    watch: ['A launch film playing, with its four versions listed beside the player and the take details below',
            'Watch any version; the list beside the player switches between them.', 900],
    compare: ['Compare mode: the final cut (teal) and the first cut (blue) side by side with one shared play bar',
              'Compare plays two to four versions together, so you see exactly what changed.', 900],
    editor: ['The editor: a preview with a title caption, render settings, and a two-clip timeline built from two versions',
             'The editor joins clips from any version and renders the next take with FFmpeg.', 1240],
    hosts: ['A teaser project where version 2 plays from the server and version 1 is a reference to a file on a Mac',
            'Files on the server stream; files on another computer stay tracked with their poster.', 900],
    activity: ['The activity log: takes registered over MCP and from the web, with their file paths',
               'Every change is logged with where it came from: web, API or MCP.', 900],
    agents: ['AI and keys: two named API keys for agents, each revocable',
             'One rwk_ key per agent or computer, full or read-only.', 900],
  };
  const img = document.getElementById('shot');
  const cap = document.getElementById('shot-cap');
  const tabs = document.querySelectorAll('.tabs [role="tab"]');
  const pick = (btn) => {
    tabs.forEach((t) => t.setAttribute('aria-selected', String(t === btn)));
    const [alt, caption, h] = SHOTS[btn.dataset.shot];
    img.classList.add('fading');
    setTimeout(() => {
      img.src = `assets/shots/${btn.dataset.shot}.webp`; img.alt = alt; img.height = h; cap.textContent = caption;
      const done = () => img.classList.remove('fading');
      img.complete ? done() : img.addEventListener('load', done, { once: true });
    }, reduce ? 0 : 200);
  };
  tabs.forEach((t, i) => {
    t.addEventListener('click', () => pick(t));
    t.addEventListener('keydown', (e) => {
      if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
      const n = tabs[(i + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length];
      n.focus(); pick(n);
    });
  });
  // preload the other screens once the section is near
  new IntersectionObserver(([en], o) => {
    if (!en.isIntersecting) return; o.disconnect();
    Object.keys(SHOTS).forEach((k) => { const i = new Image(); i.src = `assets/shots/${k}.webp`; });
  }, { rootMargin: '400px' }).observe(document.getElementById('screens'));

  /* ---------- copy buttons ---------- */
  document.querySelectorAll('.copy').forEach((b) => b.addEventListener('click', async () => {
    const text = b.parentElement.querySelector('code').textContent;
    try { await navigator.clipboard.writeText(text); } catch {
      const ta = document.createElement('textarea'); ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove();
    }
    b.textContent = 'Copied'; b.classList.add('done');
    setTimeout(() => { b.textContent = 'Copy'; b.classList.remove('done'); }, 1400);
  }));

  /* ---------- reveal on scroll ---------- */
  const rv = document.querySelectorAll('.section > *, .stat, .card, .steps li, .facts > div');
  if (!reduce) {
    rv.forEach((n) => n.classList.add('reveal'));
    const io = new IntersectionObserver((ens) => ens.forEach((en) => {
      if (en.isIntersecting) { en.target.classList.add('seen'); io.unobserve(en.target); }
    }), { threshold: 0.12 });
    rv.forEach((n, i) => { n.style.transitionDelay = (i % 3) * 60 + 'ms'; io.observe(n); });
  }

  /* ---------- launch film ---------- */
  const filmStage = document.getElementById('film-stage');
  const filmVideo = document.getElementById('film-video');
  const filmPlay = document.getElementById('film-play');
  const filmErr = document.getElementById('film-err');
  if (filmStage && filmVideo && filmPlay) {
    const fail = () => { filmStage.classList.remove('playing'); if (filmErr) filmErr.hidden = false; };
    filmPlay.addEventListener('click', () => {
      if (filmErr) filmErr.hidden = true;
      const p = filmVideo.play();
      if (p && p.catch) p.catch(fail);
    });
    filmVideo.addEventListener('play', () => filmStage.classList.add('playing'));
    filmVideo.addEventListener('ended', () => filmStage.classList.remove('playing'));
    filmVideo.addEventListener('error', fail);
    filmVideo.querySelector('source')?.addEventListener('error', fail);
  }
})();
