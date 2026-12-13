import {api, esc, fmtDur, fmtTime, toast} from './api.js';

const state = {
  user: null,
  projects: [],
  hostFilter: '',
  search: '',
  route: '',
};

const topEl = document.getElementById('top');
const mainEl = document.getElementById('main');
const modalEl = document.getElementById('modal-root');

function navTo(hash) {
  location.hash = hash;
}

function hostBadge(take) {
  if (take.availability === 'playable') {
    return `<span class="badge pc">${take.host === 'server' ? 'Server' : 'PC'} · Playable</span>`;
  }
  if (take.availability === 'mac_only') {
    return `<span class="badge mac">Mac · Unavailable here</span>`;
  }
  return `<span class="badge bad">${esc(take.host)} · Missing</span>`;
}

function projectCard(p) {
  const latest = p.latest;
  const poster = latest?.poster_url ? `<img src="${latest.poster_url}" alt="" loading="lazy">` : `<span class="dim small">No preview yet</span>`;
  return `
    <a class="card" href="#/p/${esc(p.slug)}">
      <div class="thumb">
        ${poster}
        <span class="count">${p.take_count} ${p.take_count === 1 ? 'take' : 'takes'}</span>
        ${latest?.duration ? `<span class="dur">${fmtDur(latest.duration)}</span>` : ''}
      </div>
      <div class="card-body">
        <div class="card-title">${esc(p.title)}</div>
        <div class="card-meta">
          ${latest ? hostBadge(latest) : '<span class="badge">Empty</span>'}
          ${latest ? `<span>${esc(latest.label)}</span>` : ''}
          ${latest?.source_tool ? `<span>· ${esc(latest.source_tool)}</span>` : ''}
        </div>
      </div>
    </a>`;
}

function mosaic(covers) {
  const n = Math.min(4, covers.length);
  if (!n) return '<span class="mosaic-empty" aria-hidden="true"></span>';
  return `<div class="mosaic n${n}">${covers.slice(0, n).map((u) => `<img src="${u}" alt="" loading="lazy">`).join('')}</div>`;
}

function plural(n, one, many = one + 's') {
  return `${n} ${n === 1 ? one : many}`;
}

// ------------------------------------------------------------------ top bar
function renderTop() {
  if (!state.user) {
    topEl.innerHTML = '';
    return;
  }
  const h = location.hash || '#/';
  topEl.innerHTML = `
    <div class="bar">
      <a class="brand" href="#/"><img src="icon.svg" alt=""><span>Reelwell</span></a>
      <nav class="nav">
        <a href="#/" class="${h === '#/' || h.startsWith('#/p/') ? 'on' : ''}">Projects</a>
        <a href="#/collections" class="${h === '#/collections' || h.startsWith('#/c/') ? 'on' : ''}">Collections</a>
        <a href="#/activity" class="${h === '#/activity' ? 'on' : ''}">Activity</a>
        <a href="#/settings" class="${h === '#/settings' ? 'on' : ''}">AI &amp; Keys</a>
      </nav>
      <div class="search-wrap">
        <input id="global-search" type="search" placeholder="Search projects, takes…" value="${esc(state.search)}">
        <kbd>⌘K</kbd>
      </div>
      <button class="btn primary small" id="btn-add">+ Add video</button>
    </div>`;

  const s = document.getElementById('global-search');
  s.addEventListener('input', (e) => {
    state.search = e.target.value;
    if ((location.hash || '#/') === '#/') renderHome();
  });
  document.getElementById('btn-add').onclick = () => openAddModal();
}

window.addEventListener('keydown', (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
    const s = document.getElementById('global-search');
    if (s) {
      e.preventDefault();
      s.focus();
      s.select();
    }
  }
});

// ------------------------------------------------------------------ auth gate
async function renderGate() {
  const st = await api('/auth/status');
  const isReg = !st.has_owner;
  topEl.innerHTML = '';
  mainEl.innerHTML = `
    <div class="gate">
      <form class="gate-card" id="auth-form">
        <div class="row">
          <img src="icon.svg" width="44" height="44" style="border-radius:10px" alt="">
          <div>
            <h2 style="font-size:22px">Reelwell</h2>
            <p class="dim small">Every cut, one room.</p>
          </div>
        </div>
        <p class="small dim">${isReg ? 'Create the owner account for this server. Registration closes right after.' : 'Sign in to your Reelwell server.'}</p>
        ${isReg ? '<input name="name" placeholder="Name" required>' : ''}
        <input name="email" type="email" placeholder="Email" required autocomplete="email">
        <input name="password" type="password" placeholder="Password" required minlength="6" autocomplete="${isReg ? 'new-password' : 'current-password'}">
        <button class="btn primary" type="submit">${isReg ? 'Create owner account' : 'Sign in'}</button>
      </form>
    </div>`;

  document.getElementById('auth-form').onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      const res = await api(isReg ? '/auth/register' : '/auth/login', {
        method: 'POST',
        body: {email: fd.get('email'), password: fd.get('password'), name: fd.get('name') || ''},
      });
      state.user = res.user;
      toast(isReg ? 'Owner account created' : 'Signed in');
      route();
    } catch (err) {
      toast(err.message, true);
    }
  };
}

// ------------------------------------------------------------------ home: projects grid
async function renderHome() {
  renderTop();
  const params = new URLSearchParams();
  if (state.search) params.set('q', state.search);
  if (state.hostFilter) params.set('host', state.hostFilter);
  const {projects} = await api('/projects' + (params.toString() ? `?${params}` : ''));
  state.projects = projects;

  mainEl.innerHTML = `
    <div class="page">
      <div class="head">
        <div>
          <h1>Video Projects <span class="dim small" style="font-weight:500">${projects.length}</span></h1>
          <p class="dim small">Multiple takes grouped per project — PC files stream anywhere, Mac references stay tracked.</p>
        </div>
        <div class="row">
          <button class="btn small" id="btn-new-proj">New project</button>
        </div>
      </div>

      <div class="pills">
        ${[
          ['', 'All hosts'],
          ['pc', 'PC (Playable)'],
          ['server', 'Rendered / Uploaded'],
          ['mac', 'Mac references'],
        ]
          .map(([val, lbl]) => `<button class="pill ${state.hostFilter === val ? 'on' : ''}" data-host="${val}">${lbl}</button>`)
          .join('')}
      </div>

      ${
        projects.length
          ? `<div class="grid">
              ${projects
                .map(projectCard)
                .join('')}
            </div>`
          : `<div class="stack" style="padding:10vh 20px;text-align:center;justify-items:center">
              <h2>No video projects yet</h2>
              <p class="dim">Register a PC or Mac video path, upload a file, or let your AI agents register renders over <code>/mcp</code>.</p>
              <button class="btn primary" id="btn-empty-add">+ Add first video</button>
            </div>`
      }
    </div>`;

  mainEl.querySelectorAll('.pill[data-host]').forEach((b) => {
    b.onclick = () => {
      state.hostFilter = b.dataset.host;
      renderHome();
    };
  });
  document.getElementById('btn-new-proj').onclick = openNewProjectModal;
  const emptyBtn = document.getElementById('btn-empty-add');
  if (emptyBtn) emptyBtn.onclick = () => openAddModal();
}

// ------------------------------------------------------------------ project room: single + compare + editor
async function renderProject(slug) {
  renderTop();
  const {project} = await api(`/projects/${encodeURIComponent(slug)}`);
  const takes = project.takes || [];
  let mode = 'play'; // play | compare | edit
  let activeId = takes[0]?.id || null;
  let compareIds = takes.slice(0, 2).map((t) => t.id);

  // Non-destructive timeline state
  const firstPlayable = takes.find((t) => t.playable);
  let editClips = firstPlayable
    ? [
        {
          take_id: firstPlayable.id,
          label: firstPlayable.label,
          start: 0,
          end: Math.round((firstPlayable.duration || 10) * 10) / 10,
          speed: 1,
          volume: 1,
          mute: false,
        },
      ]
    : [];
  let editOverlays = [];
  let selClipIdx = 0;

  function draw() {
    const active = takes.find((t) => t.id === activeId) || takes[0] || null;
    mainEl.innerHTML = `
      <div class="page">
        <div class="head">
          <div>
            <div class="row" style="gap:8px;margin-bottom:4px">
              <a href="#/" class="dim small" style="text-decoration:none">← Projects</a>
              <span class="dim small">/</span>
              <span class="badge">${takes.length} ${takes.length === 1 ? 'take' : 'takes'}</span>
            </div>
            <h1>${esc(project.title)}</h1>
            ${project.description ? `<p class="dim small" style="margin-top:4px">${esc(project.description)}</p>` : ''}
            <div class="chips">
              ${(project.collections || []).map((c) => `<a class="chip" href="#/c/${esc(c.slug)}">${esc(c.title)}</a>`).join('')}
              <button class="chip add" id="btn-proj-colls">${project.collections?.length ? 'Edit collections' : '+ Add to a collection'}</button>
            </div>
          </div>
          <div class="row">
            <div class="tabs">
              <button data-mode="play" class="${mode === 'play' ? 'on' : ''}">Watch</button>
              <button data-mode="compare" class="${mode === 'compare' ? 'on' : ''}">Compare (${takes.length})</button>
              <button data-mode="edit" class="${mode === 'edit' ? 'on' : ''}">Editor</button>
            </div>
            <button class="btn primary small" id="btn-add-take">+ Add take</button>
          </div>
        </div>

        <div id="room-body"></div>
      </div>`;

    mainEl.querySelectorAll('.tabs button').forEach((b) => {
      b.onclick = () => {
        mode = b.dataset.mode;
        draw();
      };
    });
    document.getElementById('btn-add-take').onclick = () => openAddModal(project.title);
    document.getElementById('btn-proj-colls').onclick = () => openProjectCollectionsModal(project, () => renderProject(slug));

    const body = document.getElementById('room-body');
    if (!takes.length) {
      body.innerHTML = `<div class="stack" style="padding:8vh 20px;text-align:center;justify-items:center">
        <p class="dim">No takes in this project yet.</p>
        <button class="btn primary" id="empty-take">+ Register or upload a video</button>
      </div>`;
      document.getElementById('empty-take').onclick = () => openAddModal(project.title);
      return;
    }

    if (mode === 'play') drawPlayMode(body, active);
    else if (mode === 'compare') drawCompareMode(body);
    else drawEditorMode(body);
  }

  function drawPlayMode(body, active) {
    body.innerHTML = `
      <div class="room-layout">
        <div class="stack">
          <div class="stage-box">
            ${
              active.playable
                ? `<video id="main-vid" controls playsinline preload="metadata" src="${active.stream_url}" ${active.poster_url ? `poster="${active.poster_url}"` : ''}></video>`
                : `<div class="unavail">
                    ${active.poster_url ? `<img class="bg" src="${active.poster_url}" alt="">` : ''}
                    <div class="unavail-card">
                      <span class="badge mac">${active.availability === 'mac_only' ? 'Stored on Mac · Unavailable on mobile/remote' : 'File unavailable on server'}</span>
                      <h3>${esc(active.label)}</h3>
                      <p class="small dim">This take lives on <strong>${esc(active.host.toUpperCase())}</strong> and isn't stored on this server. Copy the path to open it there, or upload a copy to stream everywhere.</p>
                      <div class="path-box">${esc(active.path)}</div>
                      <div class="row">
                        <button class="btn small" id="btn-copy-path">Copy path</button>
                        <button class="btn primary small" id="btn-upload-copy">Upload playable copy</button>
                      </div>
                    </div>
                  </div>`
            }
          </div>

          <div class="takes-panel">
            <div class="row" style="justify-content:space-between">
              <div class="row">
                <strong>v${active.version_num} · ${esc(active.label)}</strong>
                ${hostBadge(active)}
                ${active.width ? `<span class="badge">${active.width}×${active.height}</span>` : ''}
                ${active.fps ? `<span class="badge">${active.fps} fps</span>` : ''}
                ${active.duration ? `<span class="badge">${fmtDur(active.duration)}</span>` : ''}
              </div>
              <div class="row">
                ${active.playable ? `<a class="btn small" href="${active.stream_url}" download>Download</a>` : ''}
                ${active.playable ? `<button class="btn small primary" id="btn-edit-this">Edit in timeline</button>` : ''}
                <button class="btn small danger" id="btn-del-take">Delete</button>
              </div>
            </div>
            <div class="path-box small">${esc(active.host)}: ${esc(active.path)}</div>
            ${active.notes ? `<p class="small" style="color:var(--soft)">${esc(active.notes)}</p>` : ''}
          </div>
        </div>

        <aside class="takes-panel">
          <div class="row" style="justify-content:space-between">
            <strong>Versions (${takes.length})</strong>
            <span class="dim small">Click to switch</span>
          </div>
          ${takes
            .map(
              (t) => `
            <button class="take-row ${t.id === active.id ? 'active' : ''}" data-tid="${t.id}">
              <div class="take-thumb">${t.poster_url ? `<img src="${t.poster_url}" alt="">` : `v${t.version_num}`}</div>
              <div style="min-width:0">
                <div style="font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">v${t.version_num} · ${esc(t.label)}</div>
                <div class="row" style="gap:6px;margin-top:4px">
                  ${hostBadge(t)}
                  ${t.duration ? `<span class="dim small">${fmtDur(t.duration)}</span>` : ''}
                </div>
              </div>
            </button>`,
            )
            .join('')}
        </aside>
      </div>`;

    body.querySelectorAll('.take-row').forEach((el) => {
      el.onclick = () => {
        activeId = el.dataset.tid;
        draw();
      };
    });
    const cp = document.getElementById('btn-copy-path');
    if (cp) cp.onclick = () => { navigator.clipboard?.writeText(active.path); toast('Path copied'); };
    const up = document.getElementById('btn-upload-copy');
    if (up) up.onclick = () => openAddModal(project.title, 'upload', `${active.label} (PC copy)`);
    const ed = document.getElementById('btn-edit-this');
    if (ed) {
      ed.onclick = () => {
        editClips = [{take_id: active.id, label: active.label, start: 0, end: Math.round((active.duration || 10) * 10) / 10, speed: 1, volume: 1, mute: false}];
        selClipIdx = 0;
        mode = 'edit';
        draw();
      };
    }
    document.getElementById('btn-del-take').onclick = async () => {
      await api(`/takes/${active.id}`, {method: 'DELETE'});
      toast('Take moved to trash');
      renderProject(slug);
    };
  }

  function drawCompareMode(body) {
    const selected = takes.filter((t) => compareIds.includes(t.id));
    const maxDur = Math.max(1, ...selected.map((t) => t.duration || 0));
    body.innerHTML = `
      <div class="stack">
        <div class="row">
          <span class="dim small">Show on screen:</span>
          ${takes
            .map(
              (t) => `<button class="pill ${compareIds.includes(t.id) ? 'on' : ''}" data-cid="${t.id}">v${t.version_num} · ${esc(t.label)}</button>`,
            )
            .join('')}
        </div>

        <div class="compare-grid">
          ${selected
            .map(
              (t) => `
            <div class="compare-cell">
              <div class="compare-head">
                <strong>v${t.version_num} · ${esc(t.label)}</strong>
                ${hostBadge(t)}
              </div>
              ${
                t.playable
                  ? `<video class="cmp-vid" controls playsinline preload="metadata" src="${t.stream_url}" ${t.poster_url ? `poster="${t.poster_url}"` : ''}></video>`
                  : `<div class="unavail" style="min-height:220px">
                      ${t.poster_url ? `<img class="bg" src="${t.poster_url}" alt="">` : ''}
                      <div class="unavail-card">
                        <span class="badge mac">Mac · Unavailable here</span>
                        <div class="path-box">${esc(t.path)}</div>
                      </div>
                    </div>`
              }
            </div>`,
            )
            .join('')}
        </div>

        <div class="sync-bar">
          <button class="btn primary small" id="sync-play">Play all synced</button>
          <button class="btn small" id="sync-pause">Pause all</button>
          <input type="range" id="sync-scrub" min="0" max="${maxDur.toFixed(1)}" step="0.1" value="0">
          <span class="small dim" id="sync-time" style="font-family:monospace">0:00</span>
        </div>
      </div>`;

    body.querySelectorAll('.pill[data-cid]').forEach((b) => {
      b.onclick = () => {
        const id = b.dataset.cid;
        if (compareIds.includes(id)) compareIds = compareIds.filter((x) => x !== id);
        else compareIds = [...compareIds.slice(-3), id];
        draw();
      };
    });

    const vids = () => Array.from(body.querySelectorAll('video.cmp-vid'));
    document.getElementById('sync-play').onclick = () => vids().forEach((v) => v.play().catch(() => {}));
    document.getElementById('sync-pause').onclick = () => vids().forEach((v) => v.pause());
    const scrub = document.getElementById('sync-scrub');
    const lbl = document.getElementById('sync-time');
    scrub.oninput = () => {
      const t = Number(scrub.value);
      lbl.textContent = fmtDur(t);
      vids().forEach((v) => { v.currentTime = Math.min(t, v.duration || t); });
    };
  }

  function drawEditorMode(body) {
    const playableTakes = takes.filter((t) => t.playable);
    if (!playableTakes.length) {
      body.innerHTML = `<div class="takes-panel"><p class="dim">The FFmpeg editor runs on this server, so add or upload at least one PC/Server take in this project to edit it here.</p></div>`;
      return;
    }
    if (!editClips.length) {
      const t = playableTakes[0];
      editClips = [{take_id: t.id, label: t.label, start: 0, end: Math.round((t.duration || 10) * 10) / 10, speed: 1, volume: 1, mute: false}];
    }
    const sel = editClips[selClipIdx] || editClips[0];
    const selTake = playableTakes.find((t) => t.id === sel.take_id) || playableTakes[0];

    body.innerHTML = `
      <div class="editor-wrap">
        <div class="room-layout">
          <div class="stage-box">
            <video id="ed-vid" controls playsinline preload="metadata" src="${selTake.stream_url}"></video>
            <div id="ed-overlay-preview" class="preview-overlay" hidden></div>
          </div>

          <div class="takes-panel">
            <strong>Render new version</strong>
            <div class="field"><label>Output take label</label><input id="ed-label" placeholder="e.g. Tight cut v${takes.length + 1}"></div>
            <div class="field-grid">
              <div class="field"><label>Fade in (s)</label><input id="ed-fi" type="number" step="0.1" min="0" value="0"></div>
              <div class="field"><label>Fade out (s)</label><input id="ed-fo" type="number" step="0.1" min="0" value="0.5"></div>
            </div>
            <label class="row small"><input type="checkbox" id="ed-lufs" style="width:auto"> Normalize audio to -14 LUFS</label>
            <button class="btn primary" id="ed-render">Render with FFmpeg</button>
            <p class="dim small" id="ed-status">Saves directly as a new version in "${esc(project.title)}".</p>
          </div>
        </div>

        <div class="timeline-panel">
          <div class="row" style="justify-content:space-between">
            <strong>Timeline clips (${editClips.length})</strong>
            <div class="row">
              <select id="ed-add-sel" style="width:auto;padding:6px 10px">
                ${playableTakes.map((t) => `<option value="${t.id}">v${t.version_num} · ${esc(t.label)} (${fmtDur(t.duration)})</option>`).join('')}
              </select>
              <button class="btn small" id="ed-add-clip">+ Append clip</button>
              <button class="btn small" id="ed-set-in">Set In = playhead</button>
              <button class="btn small" id="ed-set-out">Set Out = playhead</button>
              <button class="btn small" id="ed-split">Split at playhead</button>
            </div>
          </div>

          <div class="clip-track">
            ${editClips
              .map(
                (cl, i) => `
              <div class="clip-card ${i === selClipIdx ? 'sel' : ''}" data-idx="${i}">
                <div class="row" style="justify-content:space-between">
                  <strong class="small">#${i + 1} · ${esc(cl.label)}</strong>
                  <div class="row" style="gap:4px">
                    ${i > 0 ? `<button class="btn small" data-move="${i}:-1">←</button>` : ''}
                    ${i < editClips.length - 1 ? `<button class="btn small" data-move="${i}:1">→</button>` : ''}
                    ${editClips.length > 1 ? `<button class="btn small danger" data-rm="${i}">×</button>` : ''}
                  </div>
                </div>
                <div class="field-grid">
                  <div class="field"><label>In (s)</label><input type="number" step="0.1" min="0" value="${cl.start}" data-k="start" data-i="${i}"></div>
                  <div class="field"><label>Out (s)</label><input type="number" step="0.1" min="0.1" value="${cl.end}" data-k="end" data-i="${i}"></div>
                  <div class="field"><label>Speed</label><input type="number" step="0.25" min="0.25" max="4" value="${cl.speed}" data-k="speed" data-i="${i}"></div>
                  <div class="field"><label>Volume</label><input type="number" step="0.1" min="0" max="2" value="${cl.volume}" data-k="volume" data-i="${i}"></div>
                </div>
              </div>`,
              )
              .join('')}
          </div>

          <div class="row" style="justify-content:space-between;border-top:1px solid var(--line);padding-top:12px">
            <strong>Text overlays (${editOverlays.length})</strong>
            <button class="btn small" id="ed-add-ov">+ Add text overlay</button>
          </div>
          ${editOverlays
            .map(
              (ov, i) => `
            <div class="field-grid" style="align-items:end">
              <div class="field" style="grid-column:span 2"><label>Text</label><input value="${esc(ov.text)}" data-ov="text" data-oi="${i}"></div>
              <div class="field"><label>Start (s)</label><input type="number" step="0.1" value="${ov.start}" data-ov="start" data-oi="${i}"></div>
              <div class="field"><label>End (s)</label><input type="number" step="0.1" value="${ov.end}" data-ov="end" data-oi="${i}"></div>
              <div class="field"><label>Y (0–1)</label><input type="number" step="0.05" min="0.05" max="0.95" value="${ov.y}" data-ov="y" data-oi="${i}"></div>
              <button class="btn small danger" data-rm-ov="${i}">Remove</button>
            </div>`,
            )
            .join('')}
        </div>
      </div>`;

    const vid = document.getElementById('ed-vid');
    const ovPrev = document.getElementById('ed-overlay-preview');
    vid.ontimeupdate = () => {
      const t = vid.currentTime;
      const hit = editOverlays.find((o) => o.text && t >= o.start && t <= o.end);
      if (hit) {
        ovPrev.hidden = false;
        ovPrev.textContent = hit.text;
        ovPrev.style.top = `${Math.round(hit.y * 85)}%`;
      } else {
        ovPrev.hidden = true;
      }
    };

    body.querySelectorAll('.clip-card').forEach((c) => {
      c.onclick = (e) => {
        if (e.target.tagName === 'INPUT' || e.target.tagName === 'BUTTON') return;
        selClipIdx = Number(c.dataset.idx);
        draw();
      };
    });
    body.querySelectorAll('input[data-k]').forEach((inp) => {
      inp.onchange = () => {
        editClips[Number(inp.dataset.i)][inp.dataset.k] = Number(inp.value);
      };
    });
    body.querySelectorAll('button[data-move]').forEach((b) => {
      b.onclick = () => {
        const [i, d] = b.dataset.move.split(':').map(Number);
        const tmp = editClips[i];
        editClips[i] = editClips[i + d];
        editClips[i + d] = tmp;
        selClipIdx = i + d;
        draw();
      };
    });
    body.querySelectorAll('button[data-rm]').forEach((b) => {
      b.onclick = () => {
        editClips.splice(Number(b.dataset.rm), 1);
        selClipIdx = Math.max(0, selClipIdx - 1);
        draw();
      };
    });
    document.getElementById('ed-add-clip').onclick = () => {
      const tid = document.getElementById('ed-add-sel').value;
      const t = playableTakes.find((x) => x.id === tid);
      if (t) {
        editClips.push({take_id: t.id, label: t.label, start: 0, end: Math.round((t.duration || 10) * 10) / 10, speed: 1, volume: 1, mute: false});
        selClipIdx = editClips.length - 1;
        draw();
      }
    };
    document.getElementById('ed-set-in').onclick = () => {
      editClips[selClipIdx].start = Math.round(vid.currentTime * 10) / 10;
      draw();
    };
    document.getElementById('ed-set-out').onclick = () => {
      editClips[selClipIdx].end = Math.max(editClips[selClipIdx].start + 0.2, Math.round(vid.currentTime * 10) / 10);
      draw();
    };
    document.getElementById('ed-split').onclick = () => {
      const cur = editClips[selClipIdx];
      const cut = Math.round(vid.currentTime * 10) / 10;
      if (cut <= cur.start + 0.2 || cut >= cur.end - 0.2) {
        toast('Move playhead inside the clip bounds to split', true);
        return;
      }
      const right = {...cur, start: cut};
      cur.end = cut;
      editClips.splice(selClipIdx + 1, 0, right);
      draw();
    };
    document.getElementById('ed-add-ov').onclick = () => {
      editOverlays.push({text: 'Title caption', start: 0.5, end: 3.5, x: 0.5, y: 0.85, size: 52, color: '#FFFFFF'});
      draw();
    };
    body.querySelectorAll('input[data-ov]').forEach((inp) => {
      inp.onchange = () => {
        const oi = Number(inp.dataset.oi);
        const k = inp.dataset.ov;
        editOverlays[oi][k] = k === 'text' ? inp.value : Number(inp.value);
      };
    });
    body.querySelectorAll('button[data-rm-ov]').forEach((b) => {
      b.onclick = () => {
        editOverlays.splice(Number(b.dataset.rmOv), 1);
        draw();
      };
    });

    document.getElementById('ed-render').onclick = async (e) => {
      const btn = e.target;
      const st = document.getElementById('ed-status');
      btn.disabled = true;
      btn.textContent = 'Rendering…';
      st.textContent = 'FFmpeg is rendering on the server…';
      try {
        const res = await api('/editor/render', {
          method: 'POST',
          body: {
            project_id: project.id,
            label: document.getElementById('ed-label').value.trim(),
            spec: {
              clips: editClips,
              overlays: editOverlays,
              fade_in: Number(document.getElementById('ed-fi').value || 0),
              fade_out: Number(document.getElementById('ed-fo').value || 0),
              normalize_lufs: document.getElementById('ed-lufs').checked ? -14 : null,
            },
          },
        });
        toast(`Rendered ${res.take.label}`);
        activeId = res.take.id;
        renderProject(slug);
      } catch (err) {
        toast(err.message, true);
        btn.disabled = false;
        btn.textContent = 'Render with FFmpeg';
        st.textContent = err.message;
      }
    };
  }

  draw();
}

// ------------------------------------------------------------------ collections: groups of projects
async function renderCollections() {
  renderTop();
  const {collections} = await api('/collections');
  mainEl.innerHTML = `
    <div class="page">
      <div class="head">
        <div>
          <h1>Collections <span class="dim small" style="font-weight:500">${collections.length}</span></h1>
          <p class="dim small">Group projects by theme: launch films, Blender, family… A project can sit in more than one.</p>
        </div>
        <button class="btn primary small" id="btn-new-coll">New collection</button>
      </div>
      ${
        collections.length
          ? `<div class="grid">
              ${collections
                .map(
                  (c, i) => `
                <a class="card coll-card" href="#/c/${esc(c.slug)}" style="--i:${i}">
                  <div class="thumb">
                    ${mosaic(c.covers)}
                    <span class="count">${plural(c.project_count, 'project')}</span>
                  </div>
                  <div class="card-body">
                    <div class="card-title">${esc(c.title)}</div>
                    ${c.description ? `<p class="dim small clamp">${esc(c.description)}</p>` : ''}
                    <div class="card-meta"><span>${plural(c.take_count, 'take')}</span><span>· updated ${fmtTime(c.updated)}</span></div>
                  </div>
                </a>`,
                )
                .join('')}
            </div>`
          : `<div class="stack" style="padding:10vh 20px;text-align:center;justify-items:center">
              <h2>No collections yet</h2>
              <p class="dim">Make one for each kind of film, then add projects to it here or from a project's page.</p>
              <button class="btn primary" id="btn-empty-coll">New collection</button>
            </div>`
      }
    </div>`;
  const open = () => openCollectionModal(null, (c) => navTo(`#/c/${c.slug}`));
  document.getElementById('btn-new-coll').onclick = open;
  const e = document.getElementById('btn-empty-coll');
  if (e) e.onclick = open;
}

async function renderCollection(ref) {
  renderTop();
  const {collection: c} = await api(`/collections/${encodeURIComponent(ref)}`);
  const projects = c.projects || [];
  mainEl.innerHTML = `
    <div class="page">
      <div class="head">
        <div>
          <div class="row" style="gap:8px;margin-bottom:4px">
            <a href="#/collections" class="dim small" style="text-decoration:none">← Collections</a>
            <span class="dim small">/</span>
            <span class="badge">${plural(projects.length, 'project')}</span>
          </div>
          <h1>${esc(c.title)}</h1>
          ${c.description ? `<p class="dim small" style="margin-top:4px">${esc(c.description)}</p>` : ''}
        </div>
        <div class="row">
          <button class="btn small" id="btn-coll-edit">Rename</button>
          <button class="btn small danger" id="btn-coll-del">Delete</button>
          <button class="btn small" id="btn-coll-add-video">+ Add video</button>
          <button class="btn primary small" id="btn-coll-manage">Choose projects</button>
        </div>
      </div>
      ${
        projects.length
          ? `<div class="grid">${projects.map(projectCard).join('')}</div>`
          : `<div class="stack" style="padding:10vh 20px;text-align:center;justify-items:center">
              <h2>Nothing in ${esc(c.title)} yet</h2>
              <p class="dim">Pick existing projects, or add a new video straight into this collection.</p>
              <button class="btn primary" id="btn-coll-empty">Choose projects</button>
            </div>`
      }
    </div>`;
  const manage = () => openManageProjectsModal(c, () => renderCollection(c.id));
  document.getElementById('btn-coll-manage').onclick = manage;
  const em = document.getElementById('btn-coll-empty');
  if (em) em.onclick = manage;
  document.getElementById('btn-coll-add-video').onclick = () => openAddModal('', 'ref', '', c.title);
  document.getElementById('btn-coll-edit').onclick = () =>
    openCollectionModal(c, (nc) => (nc.slug === c.slug ? renderCollection(nc.id) : navTo(`#/c/${nc.slug}`)));
  document.getElementById('btn-coll-del').onclick = () =>
    openConfirmModal(
      `Delete ${c.title}?`,
      `The collection goes away. Its ${plural(projects.length, 'project')} and every video in them stay in Reelwell.`,
      'Delete collection',
      async () => {
        await api(`/collections/${c.id}`, {method: 'DELETE'});
        toast(`Deleted ${c.title}`);
        navTo('#/collections');
      },
    );
}

// ------------------------------------------------------------------ activity & settings (MCP)
async function renderActivity() {
  renderTop();
  const {activity} = await api('/activity?limit=80');
  mainEl.innerHTML = `
    <div class="page narrow">
      <div class="head"><h1>Activity</h1></div>
      <ul class="list-rows">
        ${activity
          .map(
            (a) => `<li>
              <div>
                <strong>${esc(a.action)}</strong> ${esc(a.target)}
                <span class="badge" style="margin-left:6px">${esc(a.via)}</span>
                <div class="dim small">${esc(a.detail)}</div>
              </div>
              <span class="dim small">${fmtTime(a.at)}</span>
            </li>`,
          )
          .join('') || '<li class="dim">No activity yet.</li>'}
      </ul>
    </div>`;
}

async function renderSettings() {
  renderTop();
  const {keys} = await api('/keys');
  const mcpUrl = `${location.origin}/mcp`;
  mainEl.innerHTML = `
    <div class="page narrow stack">
      <div class="head">
        <h1>AI Access &amp; Settings</h1>
        <button class="btn small danger" id="btn-logout">Sign out</button>
      </div>

      <div class="takes-panel">
        <strong>Connect AI agents over MCP</strong>
        <p class="dim small">Create an <code>rwk_</code> API key and point Claude Code, Antigravity, or Codex at <code>${esc(mcpUrl)}</code>.</p>
        <form class="row" id="key-form">
          <input name="name" placeholder="Agent or machine name (e.g. Mac Claude)" required style="flex:1">
          <button class="btn primary small" type="submit">Create API key</button>
        </form>
        <div id="new-key-out"></div>
        <ul class="list-rows">
          ${keys
            .map(
              (k) => `<li>
                <div><strong>${esc(k.name)}</strong> <code class="dim small">${esc(k.prefix)}…</code> <span class="badge">${esc(k.scope)}</span></div>
                <button class="btn small danger" data-rev="${k.id}">Revoke</button>
              </li>`,
            )
            .join('') || '<li class="dim small">No API keys yet.</li>'}
        </ul>
      </div>
    </div>`;

  document.getElementById('btn-logout').onclick = async () => {
    await api('/auth/logout', {method: 'POST'});
    state.user = null;
    route();
  };
  document.getElementById('key-form').onsubmit = async (e) => {
    e.preventDefault();
    const name = new FormData(e.target).get('name');
    const res = await api('/keys', {method: 'POST', body: {name}});
    document.getElementById('new-key-out').innerHTML = `
      <div class="path-box" style="border-color:var(--accent)">
        Key (shown once): <strong>${esc(res.key)}</strong><br>
        MCP URL: <code>${esc(mcpUrl)}</code>
      </div>`;
    toast('API key created');
  };
  mainEl.querySelectorAll('button[data-rev]').forEach((b) => {
    b.onclick = async () => {
      await api(`/keys/${b.dataset.rev}`, {method: 'DELETE'});
      toast('Key revoked');
      renderSettings();
    };
  });
}

// ------------------------------------------------------------------ modals
function closeModal() {
  modalEl.innerHTML = '';
}

function openNewProjectModal() {
  modalEl.innerHTML = `
    <div class="modal-bg" id="m-bg">
      <form class="modal" id="np-form">
        <h2>New video project</h2>
        <input name="title" placeholder="Project title (e.g. AppYard Launch Film)" required>
        <textarea name="description" rows="2" placeholder="Optional notes"></textarea>
        <div class="row" style="justify-content:flex-end">
          <button type="button" class="btn small" id="m-cancel">Cancel</button>
          <button type="submit" class="btn primary small">Create</button>
        </div>
      </form>
    </div>`;
  document.getElementById('m-cancel').onclick = closeModal;
  document.getElementById('np-form').onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const {project} = await api('/projects', {method: 'POST', body: {title: fd.get('title'), description: fd.get('description')}});
    closeModal();
    navTo(`#/p/${project.slug}`);
  };
}

function openCollectionModal(existing, done) {
  modalEl.innerHTML = `
    <div class="modal-bg">
      <form class="modal" id="nc-form">
        <h2>${existing ? 'Rename collection' : 'New collection'}</h2>
        <input name="title" placeholder="e.g. Server Project, Blender, Family" required value="${esc(existing?.title || '')}">
        <textarea name="description" rows="2" placeholder="Optional description">${esc(existing?.description || '')}</textarea>
        <div class="row" style="justify-content:flex-end">
          <button type="button" class="btn small" id="m-cancel">Cancel</button>
          <button type="submit" class="btn primary small">${existing ? 'Save' : 'Create'}</button>
        </div>
      </form>
    </div>`;
  document.getElementById('m-cancel').onclick = closeModal;
  modalEl.querySelector('input[name=title]').focus();
  document.getElementById('nc-form').onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const body = {title: fd.get('title'), description: fd.get('description')};
    try {
      const {collection} = existing
        ? await api(`/collections/${existing.id}`, {method: 'PATCH', body})
        : await api('/collections', {method: 'POST', body});
      closeModal();
      toast(existing ? 'Collection saved' : `Created ${collection.title}`);
      done(collection);
    } catch (err) {
      toast(err.message, true);
    }
  };
}

function openConfirmModal(title, text, action, onYes) {
  modalEl.innerHTML = `
    <div class="modal-bg">
      <div class="modal">
        <h2>${esc(title)}</h2>
        <p class="dim">${esc(text)}</p>
        <div class="row" style="justify-content:flex-end">
          <button class="btn small" id="m-cancel">Cancel</button>
          <button class="btn danger small" id="m-yes">${esc(action)}</button>
        </div>
      </div>
    </div>`;
  document.getElementById('m-cancel').onclick = closeModal;
  document.getElementById('m-yes').onclick = async () => {
    try {
      await onYes();
      closeModal();
    } catch (err) {
      toast(err.message, true);
    }
  };
}

// Tick the projects that belong in a collection.
async function openManageProjectsModal(c, done) {
  const {projects} = await api('/projects');
  const chosen = new Set((c.projects || []).map((p) => p.id));
  let filter = '';
  function drawList() {
    const fl = filter.toLowerCase();
    const list = projects.filter((p) => !fl || p.title.toLowerCase().includes(fl));
    document.getElementById('mp-list').innerHTML =
      list
        .map(
          (p) => `
        <label class="check-row">
          <input type="checkbox" value="${p.id}" ${chosen.has(p.id) ? 'checked' : ''}>
          <span class="take-thumb">${p.latest?.poster_url ? `<img src="${p.latest.poster_url}" alt="" loading="lazy">` : ''}</span>
          <span style="min-width:0">
            <span class="ellip" style="font-weight:600">${esc(p.title)}</span>
            <span class="dim small">${plural(p.take_count, 'take')}${p.collections.length ? ' · in ' + p.collections.map((x) => esc(x.title)).join(', ') : ''}</span>
          </span>
        </label>`,
        )
        .join('') || '<p class="dim small">No projects match.</p>';
    modalEl.querySelectorAll('#mp-list input').forEach((inp) => {
      inp.onchange = () => {
        if (inp.checked) chosen.add(inp.value);
        else chosen.delete(inp.value);
        document.getElementById('mp-count').textContent = plural(chosen.size, 'project');
      };
    });
  }
  modalEl.innerHTML = `
    <div class="modal-bg">
      <div class="modal">
        <div class="row" style="justify-content:space-between">
          <h2>Projects in ${esc(c.title)}</h2>
          <span class="badge" id="mp-count">${plural(chosen.size, 'project')}</span>
        </div>
        <input type="search" id="mp-filter" placeholder="Filter projects…">
        <div class="check-list" id="mp-list"></div>
        <div class="row" style="justify-content:flex-end">
          <button class="btn small" id="m-cancel">Cancel</button>
          <button class="btn primary small" id="m-save">Save</button>
        </div>
      </div>
    </div>`;
  drawList();
  document.getElementById('mp-filter').oninput = (e) => {
    filter = e.target.value;
    drawList();
  };
  document.getElementById('m-cancel').onclick = closeModal;
  document.getElementById('m-save').onclick = async () => {
    try {
      await api(`/collections/${c.id}`, {method: 'PATCH', body: {projects: [...chosen]}});
      closeModal();
      toast(`${c.title} saved`);
      done();
    } catch (err) {
      toast(err.message, true);
    }
  };
}

// Tick the collections a project belongs to, or start a new one.
async function openProjectCollectionsModal(project, done) {
  const {collections} = await api('/collections');
  const chosen = new Set((project.collections || []).map((c) => c.id));
  modalEl.innerHTML = `
    <div class="modal-bg">
      <form class="modal" id="pc-form">
        <h2>Collections for ${esc(project.title)}</h2>
        <div class="check-list">
          ${
            collections
              .map(
                (c) => `
            <label class="check-row compact">
              <input type="checkbox" value="${c.id}" ${chosen.has(c.id) ? 'checked' : ''}>
              <span style="min-width:0">
                <span class="ellip" style="font-weight:600">${esc(c.title)}</span>
                <span class="dim small">${plural(c.project_count, 'project')}</span>
              </span>
            </label>`,
              )
              .join('') || '<p class="dim small">No collections yet. Name the first one below.</p>'
          }
        </div>
        <div class="field"><label>New collection</label><input name="newTitle" placeholder="e.g. Blender"></div>
        <div class="row" style="justify-content:flex-end">
          <button type="button" class="btn small" id="m-cancel">Cancel</button>
          <button type="submit" class="btn primary small">Save</button>
        </div>
      </form>
    </div>`;
  document.getElementById('m-cancel').onclick = closeModal;
  document.getElementById('pc-form').onsubmit = async (e) => {
    e.preventDefault();
    const ids = [...modalEl.querySelectorAll('.check-list input:checked')].map((i) => i.value);
    const newTitle = String(new FormData(e.target).get('newTitle') || '').trim();
    try {
      if (newTitle) {
        const {collection} = await api('/collections', {method: 'POST', body: {title: newTitle}});
        ids.push(collection.id);
      }
      await api(`/projects/${project.id}`, {method: 'PATCH', body: {collections: ids}});
      closeModal();
      toast('Collections saved');
      done();
    } catch (err) {
      toast(err.message, true);
    }
  };
}

async function openAddModal(defaultProject = '', defaultTab = 'ref', defaultLabel = '', defaultCollection = '') {
  let tab = defaultTab;
  let collNames = [];
  try {
    collNames = (await api('/collections')).collections.map((c) => c.title);
  } catch {
    /* the field still works as free text */
  }
  const collField = (v) => `
    <div class="field"><label>Collection (optional, existing or new)</label>
      <input name="collection" list="coll-names" value="${esc(v)}" placeholder="e.g. Server Project, Blender, Family">
      <datalist id="coll-names">${collNames.map((n) => `<option value="${esc(n)}">`).join('')}</datalist>
    </div>`;
  function drawM() {
    modalEl.innerHTML = `
      <div class="modal-bg">
        <div class="modal">
          <div class="row" style="justify-content:space-between">
            <h2>Add video to Reelwell</h2>
            <div class="tabs">
              <button id="t-ref" class="${tab === 'ref' ? 'on' : ''}">Path reference</button>
              <button id="t-up" class="${tab === 'upload' ? 'on' : ''}">Upload file</button>
            </div>
          </div>
          ${
            tab === 'ref'
              ? `<form class="stack" id="ref-form">
                  <div class="field"><label>Project (existing or new)</label><input name="project" value="${esc(defaultProject)}" placeholder="e.g. AppYard Demo" required></div>
                  <div class="field-grid">
                    <div class="field"><label>Host</label><select name="host"><option value="pc">PC (streamable)</option><option value="mac">Mac (reference only)</option></select></div>
                    <div class="field"><label>Version label</label><input name="label" value="${esc(defaultLabel)}" placeholder="v1, Final cut…"></div>
                  </div>
                  <div class="field"><label>Path on host</label><input name="path" placeholder="/home/.../video.mp4 or ~/Documents/Video Editor/Render/..." required></div>
                  <div class="field"><label>Notes</label><input name="notes" placeholder="120 BPM, 60 fps, -14 LUFS"></div>
                  ${collField(defaultCollection)}
                  <div class="row" style="justify-content:flex-end">
                    <button type="button" class="btn small" id="m-cancel">Cancel</button>
                    <button type="submit" class="btn primary small">Register reference</button>
                  </div>
                </form>`
              : `<form class="stack" id="up-form">
                  <div class="field"><label>Project (existing or new)</label><input name="project" value="${esc(defaultProject)}" placeholder="e.g. AppYard Demo" required></div>
                  <div class="field"><label>Version label</label><input name="label" value="${esc(defaultLabel)}" placeholder="v1, PC copy…"></div>
                  <div class="field"><label>Video file (.mp4 / .mov / .webm)</label><input name="file" type="file" accept="video/*" required></div>
                  ${collField(defaultCollection)}
                  <div class="row" style="justify-content:flex-end">
                    <button type="button" class="btn small" id="m-cancel">Cancel</button>
                    <button type="submit" class="btn primary small">Upload</button>
                  </div>
                </form>`
          }
        </div>
      </div>`;
    const keepColl = () => { defaultCollection = modalEl.querySelector('input[name=collection]')?.value || defaultCollection; };
    document.getElementById('t-ref').onclick = () => { keepColl(); tab = 'ref'; drawM(); };
    document.getElementById('t-up').onclick = () => { keepColl(); tab = 'upload'; drawM(); };
    document.getElementById('m-cancel').onclick = closeModal;

    const rf = document.getElementById('ref-form');
    if (rf) {
      rf.onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(rf);
        try {
          await api('/takes/register', {
            method: 'POST',
            body: {project: fd.get('project'), host: fd.get('host'), path: fd.get('path'), label: fd.get('label'), notes: fd.get('notes'), collection: fd.get('collection') || ''},
          });
          closeModal();
          toast('Video reference registered');
          route();
        } catch (err) {
          toast(err.message, true);
        }
      };
    }
    const uf = document.getElementById('up-form');
    if (uf) {
      uf.onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(uf);
        try {
          await api('/takes/upload', {method: 'POST', body: fd});
          closeModal();
          toast('Video uploaded');
          route();
        } catch (err) {
          toast(err.message, true);
        }
      };
    }
  }
  drawM();
}

// ------------------------------------------------------------------ router
async function route() {
  if (!state.user) {
    try {
      const {user} = await api('/me');
      state.user = user;
    } catch {
      return renderGate();
    }
  }
  const h = location.hash || '#/';
  closeModal();
  if (h.startsWith('#/p/')) {
    await renderProject(decodeURIComponent(h.slice(4)));
  } else if (h === '#/collections') {
    await renderCollections();
  } else if (h.startsWith('#/c/')) {
    await renderCollection(decodeURIComponent(h.slice(4)));
  } else if (h === '#/activity') {
    await renderActivity();
  } else if (h === '#/settings') {
    await renderSettings();
  } else {
    await renderHome();
  }
}

window.addEventListener('hashchange', route);
route();
