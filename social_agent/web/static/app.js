const state = {
  overview: null,
  videos: [],
  drafts: [],
  activeVideoId: null,
  activePlatform: null,
  selectedFrameIndex: 1,
};

function toast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => { el.hidden = true; }, 2600);
}

async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) },
    ...opts,
  });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {}
    throw new Error(detail);
  }
  return res.json();
}

async function copyText(text, label = 'Copied') {
  try {
    await navigator.clipboard.writeText(text);
    toast(`${label} ✓`);
  } catch {
    const ta = document.createElement('textarea');
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    ta.remove();
    toast(`${label} ✓`);
  }
}

function escapeHtml(s) {
  return String(s ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function setupViews() {
  document.querySelectorAll('.nav-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const view = btn.dataset.view;
      document.querySelectorAll('.nav-btn').forEach((b) => {
        if (b === btn) b.setAttribute('aria-current', 'page');
        else b.removeAttribute('aria-current');
      });
      document.querySelectorAll('.view').forEach((v) => {
        v.hidden = v.id !== `view-${view}`;
      });
      if (view === 'calendar') renderCalendar();
      if (view === 'engagement') loadEngagement();
      if (view === 'analytics') loadAnalyticsAndIdeas();
    });
  });
}

function setupDialogFallback() {
  const dialog = document.getElementById('promptBridgeDialog');
  if (!('closedBy' in HTMLDialogElement.prototype)) {
    dialog.addEventListener('click', (event) => {
      if (event.target !== dialog) return;
      const rect = dialog.getBoundingClientRect();
      const inside = (
        rect.top <= event.clientY &&
        event.clientY <= rect.top + rect.height &&
        rect.left <= event.clientX &&
        event.clientX <= rect.left + rect.width
      );
      if (!inside) dialog.close();
    });
  }
}

async function refreshAll() {
  const [overview, videos, drafts] = await Promise.all([
    api('/api/overview'),
    api('/api/videos'),
    api('/api/drafts'),
  ]);
  state.overview = overview;
  state.videos = videos;
  state.drafts = drafts;
  renderStatsStrip();
  renderReelLists();
  renderCalendar();

  const metricsSelect = document.getElementById('metricsVideoId');
  const exportVids = videos.filter((v) => v.folder === 'export');
  metricsSelect.innerHTML = exportVids
    .map((v) => `<option value="${v.id}">${escapeHtml(v.title_hint || v.filename)}</option>`)
    .join('');

  if (!state.activeVideoId && exportVids.length > 0) {
    selectVideo(exportVids[0].id);
  } else if (state.activeVideoId) {
    renderActiveStudio();
  }
}

function renderStatsStrip() {
  const c = state.overview.counts;
  const a = state.overview.analytics;
  const cards = [
    ['Export Reels', c.export_videos],
    ['Drafts', c.drafts],
    ['Scheduled (IST)', c.scheduled],
    ['Published', c.published],
    ['Pending Replies', c.pending_replies],
    ['Total Views', Number(a.total_views || 0).toLocaleString()],
  ];
  document.getElementById('statsStrip').innerHTML = cards
    .map(([label, value]) => `<div class="stat-card"><div class="label">${label}</div><div class="value">${value}</div></div>`)
    .join('');
}

function renderReelLists() {
  const exportVids = state.videos.filter((v) => v.folder === 'export');
  const rawVids = state.videos.filter((v) => v.folder === 'raw');
  document.getElementById('reelCount').textContent = exportVids.length;

  document.getElementById('reelList').innerHTML = exportVids.length
    ? exportVids.map((v) => `
      <button type="button" class="reel-item ${v.id === state.activeVideoId ? 'active' : ''}" data-vid="${v.id}">
        <div class="name">${escapeHtml(v.title_hint || v.filename)}</div>
        <div class="meta">
          <span>${v.specs.duration_seconds ? `${v.specs.duration_seconds}s` : '—'} • ${escapeHtml(v.specs.aspect_ratio || '?')}</span>
          <span>${escapeHtml(v.status)}</span>
        </div>
      </button>`).join('')
    : '<p class="muted">No videos in Export/ yet.</p>';

  document.querySelectorAll('.reel-item').forEach((btn) => {
    btn.addEventListener('click', () => selectVideo(Number(btn.dataset.vid)));
  });

  document.getElementById('rawList').innerHTML = rawVids.length
    ? rawVids.map((v) => `<div class="raw-item">${escapeHtml(v.filename)} (${v.specs.duration_seconds || 0}s)</div>`).join('')
    : '<p class="muted">No raw clips.</p>';
}

function selectVideo(videoId) {
  state.activeVideoId = videoId;
  const video = state.videos.find((v) => v.id === videoId);
  const vDrafts = state.drafts.filter((d) => d.video_id === videoId);
  state.activePlatform = vDrafts[0]?.platform || null;
  state.selectedFrameIndex = vDrafts[0]?.suggested_frame_index || video?.cover_candidates?.[0]?.index || 1;
  renderReelLists();
  renderActiveStudio();
}

function renderActiveStudio() {
  const video = state.videos.find((v) => v.id === state.activeVideoId);
  const empty = document.getElementById('emptyStudio');
  const active = document.getElementById('activeStudio');
  if (!video) {
    empty.hidden = false;
    active.hidden = true;
    return;
  }
  empty.hidden = true;
  active.hidden = false;

  document.getElementById('activeTitle').textContent = video.title_hint || video.filename;
  document.getElementById('activeMeta').textContent =
    `${video.rel_path} • ${video.specs.duration_seconds}s • ${video.specs.width}x${video.specs.height} (${video.specs.aspect_ratio || '?'}) • ${video.specs.video_codec || '?'}/${video.specs.audio_codec || '?'}`;

  const player = document.getElementById('reelPlayer');
  const desiredSrc = `/api/videos/${video.id}/stream`;
  if (!player.src.endsWith(desiredSrc)) player.src = desiredSrc;
  if (video.cover_path) {
    player.poster = `/api/videos/${video.id}/cover`;
  } else if (video.cover_candidates?.length) {
    player.poster = `/api/videos/${video.id}/frame/${video.cover_candidates[0].index}`;
  } else {
    player.removeAttribute('poster');
  }

  document.getElementById('videoIssues').innerHTML = (video.issues || [])
    .map((i) => `<div class="issue-tag"><strong>${escapeHtml(i.platform.toUpperCase())}:</strong> ${escapeHtml(i.message)}</div>`)
    .join('');

  const coverImg = document.getElementById('coverPreview');
  const coverPh = document.getElementById('coverPlaceholder');
  const dlBtn = document.getElementById('downloadCoverBtn');
  if (video.cover_path) {
    const url = `/api/videos/${video.id}/cover?t=${Date.now()}`;
    coverImg.src = url;
    coverImg.hidden = false;
    coverPh.hidden = true;
    dlBtn.href = `/api/videos/${video.id}/cover`;
    dlBtn.hidden = false;
  } else {
    coverImg.hidden = true;
    coverPh.hidden = false;
    dlBtn.hidden = true;
  }

  document.getElementById('framePicker').innerHTML = (video.cover_candidates || [])
    .map((c) => `
      <button type="button" class="frame-thumb ${c.index === state.selectedFrameIndex ? 'selected' : ''}" data-frame="${c.index}" title="${c.timestamp_seconds}s">
        <img src="/api/videos/${video.id}/frame/${c.index}" alt="Frame at ${c.timestamp_seconds}s" />
      </button>`)
    .join('');

  document.querySelectorAll('.frame-thumb').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.selectedFrameIndex = Number(btn.dataset.frame);
      document.querySelectorAll('.frame-thumb').forEach((b) => b.classList.toggle('selected', b === btn));
    });
  });

  const vDrafts = state.drafts.filter((d) => d.video_id === video.id);
  const firstDraft = vDrafts[0];
  document.getElementById('coverTitleInput').value = firstDraft?.cover_text || video.title_hint || '';
  document.getElementById('coverSubInput').value = firstDraft?.cover_subtitle || video.series_hint || '';

  renderDraftTabs(vDrafts);
}

function renderDraftTabs(vDrafts) {
  const tablist = document.getElementById('platformTablist');
  const host = document.getElementById('draftPanelHost');
  if (vDrafts.length === 0) {
    tablist.innerHTML = '';
    host.innerHTML = '<p class="muted">No drafts yet. Click <strong>Generate Drafts</strong> to create Hindi/Hinglish/English packages at ₹0 cost.</p>';
    return;
  }
  if (!state.activePlatform || !vDrafts.some((d) => d.platform === state.activePlatform)) {
    state.activePlatform = vDrafts[0].platform;
  }

  tablist.innerHTML = vDrafts
    .map((d) => `<button type="button" role="tab" id="tab-${d.platform}" aria-selected="${d.platform === state.activePlatform}" data-plat="${d.platform}">${d.platform}</button>`)
    .join('');

  tablist.querySelectorAll('[role="tab"]').forEach((tab) => {
    tab.addEventListener('click', () => {
      state.activePlatform = tab.dataset.plat;
      renderDraftTabs(vDrafts);
    });
  });

  const draft = vDrafts.find((d) => d.platform === state.activePlatform);
  const platCfg = state.overview.brand.platforms[draft.platform] || {};
  const lang = draft.active_language || 'hi';
  const captionText = draft.captions[lang] || draft.captions.hi || '';
  const tagsText = (draft.hashtags || []).join(' ');

  const notesHtml = (draft.validation_notes || [])
    .map((n) => `<div class="issue-tag">${escapeHtml(n)}</div>`)
    .join('');

  host.innerHTML = `
    <div role="tabpanel" aria-labelledby="tab-${draft.platform}" class="draft-card-inner">
      <div class="draft-actions-bar">
        <div>
          <span class="pill pill-accent">${escapeHtml(draft.status)}</span>
          <span class="pill">${escapeHtml(draft.backend_used)}</span>
          ${draft.scheduled_at_ist ? `<span class="pill pill-teal">IST: ${escapeHtml(draft.scheduled_at_ist)}</span>` : ''}
        </div>
        <div class="header-buttons">
          ${platCfg.scheduler_url ? `<a class="btn btn-ghost btn-sm" href="${escapeHtml(platCfg.scheduler_url)}" target="_blank" rel="noopener">Open ${escapeHtml(draft.platform)} Studio ↗</a>` : ''}
          <button type="button" class="btn btn-secondary btn-sm" id="autoScheduleBtn">Auto-Schedule IST</button>
          <button type="button" class="btn btn-primary btn-sm" id="markPostedBtn">Mark Posted</button>
        </div>
      </div>

      ${notesHtml}

      <div class="field-box">
        <div class="row-between">
          <strong>Title / Headline</strong>
          <button type="button" class="btn btn-ghost btn-sm" id="copyTitleBtn">Copy Title</button>
        </div>
        <input type="text" id="draftTitleInput" value="${escapeHtml(draft.title)}" />
      </div>

      <div class="field-box">
        <div class="row-between">
          <strong>Caption</strong>
          <div class="lang-pills">
            ${['hi', 'hinglish', 'en'].map((l) => `<button type="button" class="lang-pill ${l === lang ? 'active' : ''}" data-lang="${l}">${l === 'hi' ? 'हिंदी' : (l === 'hinglish' ? 'Hinglish' : 'English')}</button>`).join('')}
          </div>
          <button type="button" class="btn btn-ghost btn-sm" id="copyCaptionBtn">Copy Caption</button>
        </div>
        <textarea id="draftCaptionInput" rows="7">${escapeHtml(captionText)}</textarea>
      </div>

      <div class="field-box">
        <div class="row-between">
          <strong>Hashtags (${draft.hashtags.length})</strong>
          <button type="button" class="btn btn-ghost btn-sm" id="copyTagsBtn">Copy Hashtags</button>
        </div>
        <input type="text" id="draftTagsInput" value="${escapeHtml(tagsText)}" />
      </div>

      <div class="field-box">
        <div class="row-between">
          <strong>First / Pinned Comment</strong>
          <button type="button" class="btn btn-ghost btn-sm" id="copyFirstCommentBtn">Copy Comment</button>
        </div>
        <input type="text" id="draftFirstCommentInput" value="${escapeHtml(draft.first_comment)}" />
      </div>

      ${draft.made_for_kids_review_needed ? `
        <div class="field-box">
          <div class="row-between">
            <strong>YouTube COPPA Check — Made for Kids?</strong>
            <select id="mfkSelect" style="width:auto">
              <option value="" ${draft.made_for_kids === null ? 'selected' : ''}>Needs review</option>
              <option value="true" ${draft.made_for_kids === true ? 'selected' : ''}>Yes, made for kids</option>
              <option value="false" ${draft.made_for_kids === false ? 'selected' : ''}>No, general audience</option>
            </select>
          </div>
        </div>` : ''}

      <div class="row-between">
        <span class="muted">All edits sync to <code>Export/packages/</code> automatically.</span>
        <button type="button" class="btn btn-primary" id="saveDraftBtn">Save Edits</button>
      </div>
    </div>
  `;

  document.getElementById('copyTitleBtn').onclick = () => copyText(document.getElementById('draftTitleInput').value, 'Title copied');
  document.getElementById('copyCaptionBtn').onclick = () => copyText(document.getElementById('draftCaptionInput').value, 'Caption copied');
  document.getElementById('copyTagsBtn').onclick = () => copyText(document.getElementById('draftTagsInput').value, 'Hashtags copied');
  document.getElementById('copyFirstCommentBtn').onclick = () => copyText(document.getElementById('draftFirstCommentInput').value, 'First comment copied');

  host.querySelectorAll('.lang-pill').forEach((pill) => {
    pill.addEventListener('click', async () => {
      const nextLang = pill.dataset.lang;
      await api(`/api/drafts/${draft.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ active_language: nextLang }),
      });
      await refreshAll();
    });
  });

  document.getElementById('saveDraftBtn').onclick = async () => {
    const mfkEl = document.getElementById('mfkSelect');
    const body = {
      title: document.getElementById('draftTitleInput').value,
      captions: { [lang]: document.getElementById('draftCaptionInput').value },
      hashtags: document.getElementById('draftTagsInput').value.split(/\s+/).filter(Boolean),
      first_comment: document.getElementById('draftFirstCommentInput').value,
    };
    if (mfkEl && mfkEl.value !== '') body.made_for_kids = mfkEl.value === 'true';
    await api(`/api/drafts/${draft.id}`, { method: 'PATCH', body: JSON.stringify(body) });
    toast('Draft saved ✓');
    await refreshAll();
  };

  document.getElementById('autoScheduleBtn').onclick = async () => {
    const updated = await api(`/api/drafts/${draft.id}/schedule`, { method: 'POST', body: JSON.stringify({}) });
    toast(`Scheduled for ${updated.scheduled_at_ist} IST ✓`);
    await refreshAll();
  };

  document.getElementById('markPostedBtn').onclick = async () => {
    await api(`/api/drafts/${draft.id}`, { method: 'PATCH', body: JSON.stringify({ status: 'published' }) });
    toast('Marked as posted ✓');
    await refreshAll();
  };
}

function renderCalendar() {
  const vidsById = Object.fromEntries(state.videos.map((v) => [v.id, v]));
  const body = document.getElementById('calendarBody');
  if (!state.drafts.length) {
    body.innerHTML = '<tr><td colspan="6" class="muted">No drafts yet.</td></tr>';
    return;
  }
  body.innerHTML = state.drafts.map((d) => {
    const v = vidsById[d.video_id];
    return `
      <tr>
        <td><strong>${escapeHtml(d.platform.toUpperCase())}</strong></td>
        <td>${escapeHtml(d.title || v?.title_hint || `Video #${d.video_id}`)}</td>
        <td>${escapeHtml(d.active_language)}</td>
        <td><span class="pill">${escapeHtml(d.status)}</span></td>
        <td>${escapeHtml(d.scheduled_at_ist || '—')}</td>
        <td>
          <button type="button" class="btn btn-secondary btn-sm cal-sched" data-id="${d.id}">Auto-IST</button>
          <button type="button" class="btn btn-ghost btn-sm cal-open" data-vid="${d.video_id}" data-plat="${d.platform}">Open</button>
        </td>
      </tr>`;
  }).join('');

  body.querySelectorAll('.cal-sched').forEach((btn) => {
    btn.onclick = async () => {
      const updated = await api(`/api/drafts/${btn.dataset.id}/schedule`, { method: 'POST', body: '{}' });
      toast(`Scheduled ${updated.scheduled_at_ist} IST ✓`);
      await refreshAll();
    };
  });
  body.querySelectorAll('.cal-open').forEach((btn) => {
    btn.onclick = () => {
      state.activePlatform = btn.dataset.plat;
      document.querySelector('.nav-btn[data-view="studio"]').click();
      selectVideo(Number(btn.dataset.vid));
    };
  });
}

async function loadEngagement() {
  const items = await api('/api/engagement');
  const host = document.getElementById('engagementList');
  if (!items.length) {
    host.innerHTML = '<p class="muted">No comments logged yet. Paste a viewer comment to classify and draft a reply.</p>';
    return;
  }
  host.innerHTML = items.map((it) => `
    <div class="inbox-item">
      <div class="row-between">
        <div>
          <span class="pill">${escapeHtml(it.platform)}</span>
          <span class="pill pill-accent">${escapeHtml(it.intent)}</span>
          <span class="pill pill-teal">${escapeHtml(it.detected_language)}</span>
        </div>
        ${it.replied ? '<span class="pill">replied</span>' : ''}
      </div>
      <p style="margin:0.4rem 0"><strong>${escapeHtml(it.author || 'Viewer')}:</strong> ${escapeHtml(it.comment_text)}</p>
      <p class="muted" style="margin:0.3rem 0"><em>Suggested reply:</em> ${escapeHtml(it.suggested_reply || '(Spam — skip replying)')}</p>
      ${it.suggested_reply ? `
        <div class="header-buttons" style="margin-top:0.5rem">
          <button type="button" class="btn btn-secondary btn-sm copy-reply" data-reply="${escapeHtml(it.suggested_reply)}">Copy Reply</button>
          ${!it.replied ? `<button type="button" class="btn btn-ghost btn-sm mark-replied" data-id="${it.id}">Mark Replied</button>` : ''}
        </div>` : ''}
    </div>
  `).join('');

  host.querySelectorAll('.copy-reply').forEach((b) => { b.onclick = () => copyText(b.dataset.reply, 'Reply copied'); });
  host.querySelectorAll('.mark-replied').forEach((b) => {
    b.onclick = async () => {
      await api(`/api/engagement/${b.dataset.id}/replied`, { method: 'POST' });
      await loadEngagement();
      await refreshAll();
    };
  });
}

async function loadAnalyticsAndIdeas() {
  const [data, ideas] = await Promise.all([api('/api/analytics'), api('/api/ideas')]);
  const s = data.summary;
  document.getElementById('analyticsSummaryCard').innerHTML = `
    <strong>Summary:</strong> ${s.total_snapshots} tracked post(s) • ${Number(s.total_views).toLocaleString()} views •
    ${s.avg_engagement_rate}% engagement rate.<br/>
    <span class="muted">${escapeHtml(s.hint || 'Log your first post metrics from YouTube Studio / Instagram Insights.')}</span>
  `;
  document.getElementById('ideasList').innerHTML = ideas.length
    ? ideas.map((i) => `<div class="idea-item"><strong>${escapeHtml(i.title)}</strong> <span class="pill">${escapeHtml(i.series)}</span><div class="muted">${escapeHtml(i.moral)}</div></div>`).join('')
    : '<p class="muted">Backlog is empty. Add your next Panchatantra / folklore story idea above.</p>';
}

function wireActions() {
  document.getElementById('scanBtn').onclick = async () => {
    const res = await api('/api/scan', { method: 'POST' });
    toast(`Scanned ${res.counts.export_videos} export reel(s) ✓`);
    await refreshAll();
  };

  document.getElementById('generateDraftsBtn').onclick = async () => {
    if (!state.activeVideoId) return;
    const res = await api(`/api/videos/${state.activeVideoId}/drafts`, {
      method: 'POST',
      body: JSON.stringify({}),
    });
    toast(res.warning ? 'Ollama offline — used templates ✓' : 'Drafts & bundle updated ✓');
    await refreshAll();
  };

  document.getElementById('buildCoverBtn').onclick = async () => {
    if (!state.activeVideoId) return;
    await api(`/api/videos/${state.activeVideoId}/cover`, {
      method: 'POST',
      body: JSON.stringify({
        frame_index: state.selectedFrameIndex,
        title: document.getElementById('coverTitleInput').value || 'Reel Story',
        subtitle: document.getElementById('coverSubInput').value || '',
      }),
    });
    toast('Cover thumbnail rebuilt ✓');
    await refreshAll();
  };

  document.getElementById('openPromptBridgeBtn').onclick = async () => {
    if (!state.activeVideoId) return;
    const res = await api(`/api/videos/${state.activeVideoId}/prompt`);
    document.getElementById('promptOutput').value = res.prompt;
    document.getElementById('promptResponseInput').value = '';
    document.getElementById('promptBridgeDialog').showModal();
  };

  document.getElementById('copyPromptBtn').onclick = () => copyText(document.getElementById('promptOutput').value, 'Prompt copied');

  document.getElementById('importAiBtn').onclick = async () => {
    const raw = document.getElementById('promptResponseInput').value.trim();
    if (!raw) return toast('Paste the JSON reply first');
    try {
      await api(`/api/videos/${state.activeVideoId}/import-ai`, {
        method: 'POST',
        body: JSON.stringify({ raw_text: raw }),
      });
      document.getElementById('promptBridgeDialog').close();
      toast('Imported Web-AI drafts ✓');
      await refreshAll();
    } catch (err) {
      toast(err.message);
    }
  };

  document.getElementById('commentForm').onsubmit = async (e) => {
    e.preventDefault();
    await api('/api/engagement', {
      method: 'POST',
      body: JSON.stringify({
        platform: document.getElementById('commentPlatform').value,
        author: document.getElementById('commentAuthor').value,
        comment_text: document.getElementById('commentText').value,
      }),
    });
    document.getElementById('commentText').value = '';
    toast('Reply drafted ✓');
    await loadEngagement();
    await refreshAll();
  };

  document.getElementById('metricsForm').onsubmit = async (e) => {
    e.preventDefault();
    await api('/api/analytics', {
      method: 'POST',
      body: JSON.stringify({
        video_id: Number(document.getElementById('metricsVideoId').value),
        platform: document.getElementById('metricsPlatform').value,
        views: Number(document.getElementById('mViews').value || 0),
        likes: Number(document.getElementById('mLikes').value || 0),
        comments: Number(document.getElementById('mComments').value || 0),
        shares: Number(document.getElementById('mShares').value || 0),
        saves: Number(document.getElementById('mSaves').value || 0),
        avg_watch_seconds: Number(document.getElementById('mWatch').value || 0),
      }),
    });
    toast('Metrics saved ✓');
    await loadAnalyticsAndIdeas();
    await refreshAll();
  };

  document.getElementById('ideaForm').onsubmit = async (e) => {
    e.preventDefault();
    await api('/api/ideas', {
      method: 'POST',
      body: JSON.stringify({
        title: document.getElementById('ideaTitle').value,
        series: document.getElementById('ideaSeries').value,
        moral: document.getElementById('ideaMoral').value,
      }),
    });
    document.getElementById('ideaTitle').value = '';
    document.getElementById('ideaMoral').value = '';
    toast('Idea added ✓');
    await loadAnalyticsAndIdeas();
  };
}

setupViews();
setupDialogFallback();
wireActions();
refreshAll().catch((err) => toast(err.message));
