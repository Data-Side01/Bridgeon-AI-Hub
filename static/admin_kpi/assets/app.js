/* =========================================================================
   Advisor KPI Performance Dashboard — UI layer
   ========================================================================= */
(function () {
  'use strict';
  const En = window.KPIEngine, E = En.load(window.__DATA__);
  const { nn, sum, divide, avg } = En.util;
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const pct = (v, d = 1) => (nn(v) ? (v * 100).toFixed(d) + '%' : '—');
  const int = (v) => (nn(v) ? Math.round(v).toLocaleString('en-IN') : '—');
  const trim = (x) => String(x).replace(/\.0+$/, '');
  const stat = (v) => (!nn(v) ? 'na' : v >= 0.75 ? 'good' : v >= 0.5 ? 'warn' : 'bad');
  const COL = { good: '#2F855A', warn: '#C0841A', bad: '#B4534A', na: '#94A3B8' };
  const colorOf = (v) => COL[stat(v)];
  const NAVY = '#0E2B59', AMBER = '#E8A12F', BLUE = '#043E8D';
  const initials = (n) => { const p = String(n || '').trim().split(/\s+/); return !p[0] ? '' : p.length === 1 ? p[0][0].toUpperCase() : (p[0][0] + p[p.length - 1][0]).toUpperCase(); };
  const fdate = (s) => new Date(s + 'T00:00:00Z').toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC' });

  /* ---------------- state ---------------- */
  const DEFAULT_F = { preset: 'Show All', from: '', to: '', year: '', half: '', quarter: '', month: '', tl: [], adv: [], batch: [], mode: [], intern: [] };
  let F = JSON.parse(JSON.stringify(DEFAULT_F));
  let page = 'p1';
  const dirty = { p1: true, p2: true, p3: true };
  const charts = {};
  const TBL = {};

  /* ---------------- filters ---------------- */
  const uniqSorted = (arr, f) => [...new Set(arr)].filter((x) => x !== null && x !== '').sort(f);
  const monthOrder = new Map(E.dates.map((d) => [d['Cal Month'], d['Cal Month No']]));
  const SINGLES = [
    ['preset', 'Period', En.PRESETS.map((p) => [p, p])],
    ['year', 'Year', uniqSorted(E.dates.map((d) => d['Cal Year'])).map((y) => [String(y), String(y)])],
    ['half', 'Half', uniqSorted(E.dates.map((d) => d['Cal Half'])).map((h) => [h, h])],
    ['quarter', 'Quarter', uniqSorted(E.dates.map((d) => d['Cal Quarter'])).map((q) => [q, q])],
    ['month', 'Month', uniqSorted(E.dates.map((d) => d['Cal Month']), (a, b) => monthOrder.get(a) - monthOrder.get(b)).map((m) => [m, m])],
  ];
  const MULTIS = [
    ['tl', 'Team Lead', () => E.teamLeads.map((t) => [t.TeamLead_ID, t.TeamLead_Name])],
    ['adv', 'Advisor', () => E.advisors.filter((a) => !F.tl.length || F.tl.includes(a.TeamLead_ID)).sort((a, b) => a.Advisor_Name.localeCompare(b.Advisor_Name)).map((a) => [a.Advisor_ID, a.Advisor_Name])],
    ['batch', 'Batch', () => uniqSorted(E.interns.map((i) => i.Batch)).map((b) => [b, b])],
    ['mode', 'Work Mode', () => uniqSorted(E.interns.map((i) => i.Work_Mode)).map((m) => [m, m])],
    ['intern', 'Intern', () => E.interns.slice().sort((a, b) => a.Intern_Name.localeCompare(b.Intern_Name)).map((i) => [i.Intern_ID, i.Intern_Name + '  ·  ' + i.Batch])],
  ];

  function buildFilters() {
    const root = $('#filtersIn'); root.innerHTML = '';
    const mk = (label, node) => { const w = document.createElement('div'); w.className = 'f'; w.innerHTML = `<label>${label}</label>`; w.appendChild(node); root.appendChild(w); return w; };
    SINGLES.forEach(([key, label, opts]) => {
      const s = document.createElement('select'); s.className = 'ctl'; s.dataset.key = key; s.setAttribute('aria-label', label);
      if (key !== 'preset') s.innerHTML = '<option value="">All</option>';
      s.innerHTML += opts.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join('');
      s.addEventListener('change', () => { F[key] = s.value; changed(); });
      mk(label, s);
    });
    [['from', 'From'], ['to', 'To']].forEach(([key, label]) => {
      const i = document.createElement('input'); i.type = 'date'; i.className = 'ctl'; i.dataset.key = key; i.min = E.minDate; i.max = E.maxDate; i.setAttribute('aria-label', label);
      i.addEventListener('change', () => { F[key] = i.value; changed(); });
      mk(label, i);
    });
    MULTIS.forEach(([key, label, getOpts]) => {
      const btn = document.createElement('button'); btn.type = 'button'; btn.className = 'ctl'; btn.dataset.key = key; btn.setAttribute('aria-haspopup', 'listbox');
      const w = mk(label, btn);
      let panel = null;
      const close = () => { if (panel) { panel.remove(); panel = null; btn.setAttribute('aria-expanded', 'false'); } };
      const open = () => {
        $$('.panel').forEach((p) => p.remove());
        const opts = getOpts();
        panel = document.createElement('div'); panel.className = 'panel';
        panel.innerHTML = `<input type="search" placeholder="Search ${label.toLowerCase()}…" aria-label="Search ${label}"><div class="opts"></div><div class="pf"><button type="button" class="link" data-a="clear">Clear</button><button type="button" class="link" data-a="done">Done</button></div>`;
        const list = $('.opts', panel);
        const draw = (q) => {
          const ql = (q || '').toLowerCase();
          list.innerHTML = opts.filter(([, t]) => t.toLowerCase().includes(ql)).slice(0, 400).map(([v, t]) => `<label class="opt"><input type="checkbox" value="${esc(v)}" ${F[key].includes(v) ? 'checked' : ''}> <span>${esc(t)}</span></label>`).join('') || '<div class="empty">No matches</div>';
        };
        draw('');
        $('input[type=search]', panel).addEventListener('input', (e) => draw(e.target.value));
        list.addEventListener('change', (e) => {
          const v = e.target.value; const s = new Set(F[key]); e.target.checked ? s.add(v) : s.delete(v); F[key] = [...s];
          if (key === 'tl') F.adv = F.adv.filter((id) => { const a = E.advById.get(id); return !F.tl.length || (a && F.tl.includes(a.TeamLead_ID)); });
          changed();
        });
        panel.addEventListener('click', (e) => { const a = e.target.dataset.a; if (a === 'clear') { F[key] = []; draw($('input[type=search]', panel).value); changed(); } if (a === 'done') close(); });
        w.appendChild(panel); btn.setAttribute('aria-expanded', 'true');
        setTimeout(() => $('input[type=search]', panel).focus(), 0);
      };
      btn.addEventListener('click', (e) => { e.stopPropagation(); panel ? close() : open(); });
      document.addEventListener('click', (e) => { if (panel && !w.contains(e.target)) close(); });
      document.addEventListener('keydown', (e) => { if (e.key === 'Escape') close(); });
    });
    const r = document.createElement('button'); r.className = 'reset'; r.type = 'button'; r.textContent = 'Reset filters';
    r.addEventListener('click', () => { F = JSON.parse(JSON.stringify(DEFAULT_F)); changed(); });
    const wr = document.createElement('div'); wr.className = 'f'; wr.innerHTML = '<label>&nbsp;</label>'; wr.appendChild(r); root.appendChild(wr);
    syncFilterUI();
  }
  function syncFilterUI() {
    $$('select.ctl').forEach((s) => { s.value = F[s.dataset.key] || ''; s.classList.toggle('active', !!F[s.dataset.key] && F[s.dataset.key] !== 'Show All'); });
    $$('input.ctl').forEach((i) => { i.value = F[i.dataset.key] || ''; i.classList.toggle('active', !!F[i.dataset.key]); });
    MULTIS.forEach(([key, label, getOpts]) => {
      const b = $(`button.ctl[data-key="${key}"]`); const n = F[key].length; b.classList.toggle('active', n > 0);
      let txt = 'All';
      if (n === 1) { const o = getOpts().find(([v]) => v === F[key][0]); txt = o ? o[1].split('  ·  ')[0] : '1 selected'; } else if (n > 1) txt = n + ' selected';
      b.innerHTML = `<span class="v ${n ? '' : 'ph'}">${esc(txt)}</span><span class="chev">▾</span>`;
    });
  }

  /* ---------------- helpers ---------------- */
  function busy(fn) { const b = $('#busy'); b.hidden = false; setTimeout(() => { try { fn(); } finally { b.hidden = true; } }, 20); }
  function killCharts(prefix) { Object.keys(charts).forEach((k) => { if (k.startsWith(prefix)) { charts[k].destroy(); delete charts[k]; } }); }
  function chart(key, canvasId, cfg) { const c = document.getElementById(canvasId); if (!c) return; if (charts[key]) charts[key].destroy(); charts[key] = new Chart(c, cfg); }
  Chart.defaults.font.family = 'Inter, system-ui, sans-serif'; Chart.defaults.font.size = 12; Chart.defaults.color = '#5F6F87';
  const gridCol = '#E9EEF4';

  function donut(v, size = 96, col) {
    const c = col || colorOf(v), r = size * 0.4167, C = 2 * Math.PI * r, f = nn(v) ? Math.max(0, Math.min(1, v)) : 0, sw = size * 0.104;
    return `<div class="donut" style="width:${size}px;height:${size}px"><svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" aria-hidden="true"><circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="${col ? 'rgba(255,255,255,.18)' : '#E8EDF4'}" stroke-width="${sw}"/><circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="${c}" stroke-width="${sw}" stroke-linecap="round" stroke-dasharray="${f * C} ${C}"/></svg><div class="c" style="color:${col ? '#fff' : c};font-size:${size * 0.17}px">${pct(v, 1)}</div></div>`;
  }
  function kcard(name, v, weight, tipKey) {
    return `<div class="kcard" ${tipKey ? `data-tip="${tipKey}"` : ''} role="group" aria-label="${esc(name)} ${pct(v)}">${tipKey ? '<span class="i">ⓘ</span>' : ''}<div class="nm">${esc(name)}</div>${donut(v)}${weight ? `<span class="w">Weight: ${weight}</span>` : ''}</div>`;
  }
  const scoreBar = (v) => { if (!nn(v)) return '—'; const p = v <= 1 ? v * 100 : v; const c = p >= 80 ? '#22C55E' : p >= 60 ? '#F59E0B' : '#EF4444'; return `<span class="bar"><i style="width:${Math.min(100, p)}%;background:${c}"></i></span><b class="num">${p.toFixed(1)}%</b>`; };
  const heat = (v) => { if (!nn(v)) return '—'; const s = stat(v); const bg = { good: 'rgba(47,133,90,.12)', warn: 'rgba(192,132,26,.14)', bad: 'rgba(180,83,74,.14)' }[s]; return `<span class="cellh num" style="background:${bg};color:${COL[s]}">${(v * 100).toFixed(1)}%</span>`; };
  const weightLabel = (pool) => { const tot = sum(E.kpis.filter((k) => k.Pool === pool).map((k) => k.Weight)); return (n) => { const k = E.kpis.find((x) => x.KPI_Name === n); return k ? trim(((k.Weight / tot) * 100).toFixed(1)) + '%' : ''; }; };
  const wI = weightLabel('Intern'), wA = weightLabel('Advisor');

  /* ---------------- tooltip pages (TT_*) ---------------- */
  const TIPS = {};
  function hrsText(rows, f) {
    const m = avg(rows.map((r) => (nn(r[f]) ? Math.round(r[f] * 60) : null)));
    if (m === null) return '—'; const mm = Math.round(m); return Math.floor(mm / 60) + ':' + String(mm % 60).padStart(2, '0') + ' h/day';
  }
  function buildTips(M) {
    const ie = M.ie, ae = M.ae, S = (rows, f) => sum(rows.map((r) => r[f]));
    const rowsTip = (title, items) => `<h4>${esc(title)}</h4>` + items.map(([k, v]) => `<div class="row"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join('');
    const issues = S(ie, 'Total_Issues'), resolved = S(ie, 'Resolved_Issues');
    let riskEvals = 0; if (M.internScore !== null) ie.forEach((r) => { if (En.K.riskStatus([r]) === 'At Risk') riskEvals++; });
    const cnt = (f) => divide(ie.filter((r) => r[f] === true).length, ie.length);
    const hi = { done: S(ae, 'Tasks_High_Completed'), ns: S(ae, 'Tasks_High_NotStarted'), st: S(ae, 'Tasks_High_Started') };
    const hiTot = hi.done + hi.ns + hi.st;
    TIPS.attInt = rowsTip('Attendance Monitoring', [['Half days', int(S(ie, 'Half_Days'))], ['Unexcused leave', int(S(ie, 'Unexcused_Leave'))], ['Excused leave', int(S(ie, 'Excused_Leave'))], ['Late count', int(S(ie, 'Late_Count'))]]);
    TIPS.disc = rowsTip('Discipline Handling', [['Total issues', int(issues)], ['Resolved issues', int(resolved)], ['Unresolved issues', int(issues - resolved)], ['Repeat issues', int(S(ie, 'Repeat_Issues'))], ['Resolution rate', pct(divide(resolved, issues))], ['No-issue evaluations', int(ie.filter((r) => r.Total_Issues === 0).length)]]);
    TIPS.risk = rowsTip('Risk Management', [['At-risk evaluations', int(M.internScore === null ? null : riskEvals)], ['At-risk interns', int(M.atRiskInterns)], ['Risk management score', pct(M.riskScore)], ['At-risk intern %', pct(M.atRiskPct)], ['Not at risk', int(M.notAtRisk)], ['Students handled', int(M.studentsHandled)]]);
    TIPS.career = rowsTip('Career Readiness', [['LinkedIn reviewed', pct(cnt('LinkedIn_Reviewed'))], ['GitHub reviewed', pct(cnt('GitHub_Reviewed (3 in a weak)'))], ['LeetCode completed', pct(cnt('LeetCode_Completed'))]]);
    TIPS.k1 = rowsTip('Attendance & Working Hours', [['Working days', int(S(ae, 'Working_Days'))], ['Present days', int(S(ae, 'Present_Days'))], ['Excused leave', int(S(ae, 'Excused_Leave'))], ['Unexcused leave', int(S(ae, 'Unexcused_Leave'))], ['Late count', int(S(ae, 'Late_Count'))], ['Half days', int(S(ae, 'Half_Days'))], ['Actual hours', hrsText(ae, 'Actual_Work_Hours')], ['Expected hours', hrsText(ae, 'Expected_Work_Hours')]]);
    TIPS.k7 = rowsTip('Task Completion', [['Tasks assigned', int(S(ae, 'Tasks_Assigned'))], ['Completed', int(S(ae, 'Tasks_High_Completed') + S(ae, 'Tasks_Medium_Completed') + S(ae, 'Tasks_Low_Completed'))], ['In progress', int(S(ae, 'Tasks_High_Started') + S(ae, 'Tasks_Medium_Started') + S(ae, 'Tasks_Low_Started'))], ['Not started', int(S(ae, 'Tasks_High_NotStarted') + S(ae, 'Tasks_Medium_NotStarted') + S(ae, 'Tasks_Low_NotStarted'))], ['High priority done', hiTot ? hi.done + ' / ' + hiTot : '—'], ['High priority pending', int(hi.ns + hi.st)]]);
    TIPS.k12 = rowsTip('Student Status', [['Students handled', int(M.studentsHandled)], ['Net credit', int(M.netCredit)], ['Outcome', pct(M.outcome)], ['Placed', '0'], ['Dropped', '0'], ['Work from home', '0']]);
  }
  const tipEl = $('#tip');
  document.addEventListener('mousemove', (e) => {
    const c = e.target.closest && e.target.closest('[data-tip]');
    if (!c || !TIPS[c.dataset.tip]) { tipEl.hidden = true; return; }
    tipEl.innerHTML = TIPS[c.dataset.tip]; tipEl.hidden = false;
    const w = tipEl.offsetWidth, h = tipEl.offsetHeight; let x = e.clientX + 16, y = e.clientY + 16;
    if (x + w > innerWidth - 8) x = e.clientX - w - 16; if (y + h > innerHeight - 8) y = e.clientY - h - 16;
    tipEl.style.left = x + 'px'; tipEl.style.top = y + 'px';
  });
  document.addEventListener('mouseleave', () => { tipEl.hidden = true; });

  /* ---------------- sortable tables ---------------- */
  function table(id, cols, rows, opts) {
    const t = TBL[id] = { cols, rows, sort: (opts && opts.sort) || { k: cols[0].k, dir: 1 }, limit: (opts && opts.limit) || 1e9, step: (opts && opts.limit) || 1e9 };
    return `<div class="tbl-wrap" id="w-${id}"></div><button class="btn more" id="m-${id}" hidden>Show more</button>`;
  }
  function drawTable(id) {
    const t = TBL[id], w = document.getElementById('w-' + id); if (!w) return;
    const col = t.cols.find((c) => c.k === t.sort.k);
    const rows = t.rows.slice().sort((a, b) => { const x = col.get(a), y = col.get(b); if (!nn(x) && !nn(y)) return 0; if (!nn(x)) return 1; if (!nn(y)) return -1; return (typeof x === 'string' ? x.localeCompare(y) : x - y) * t.sort.dir; });
    const shown = rows.slice(0, t.limit);
    w.innerHTML = `<table><thead><tr>${t.cols.map((c) => `<th data-t="${id}" data-k="${c.k}" class="${c.num ? 'r ' : ''}${t.sort.k === c.k ? (t.sort.dir === 1 ? 's-asc' : 's-desc') : ''}" tabindex="0" role="columnheader" aria-sort="${t.sort.k === c.k ? (t.sort.dir === 1 ? 'ascending' : 'descending') : 'none'}">${esc(c.label)}</th>`).join('')}</tr></thead><tbody>${shown.map((r) => `<tr>${t.cols.map((c) => `<td class="${c.num ? 'r' : ''}">${c.fmt(r)}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${t.cols.length}" class="empty">No data for the current filters</td></tr>`}</tbody></table>`;
    const m = document.getElementById('m-' + id); m.hidden = rows.length <= t.limit; m.textContent = `Show ${Math.min(t.step, rows.length - t.limit)} more (${rows.length - t.limit} remaining)`;
    m.onclick = () => { t.limit += t.step; drawTable(id); };
  }
  document.addEventListener('click', (e) => {
    const th = e.target.closest('th[data-t]'); if (!th) return;
    const t = TBL[th.dataset.t], k = th.dataset.k; t.sort = { k, dir: t.sort.k === k ? -t.sort.dir : (t.cols.find((c) => c.k === k).num ? -1 : 1) }; drawTable(th.dataset.t);
  });
  document.addEventListener('keydown', (e) => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches && e.target.matches('th[data-t]')) { e.preventDefault(); e.target.click(); } });

  /* ---------------- PAGE 1 — Executive dashboard ---------------- */
  function perfCard(kind, r, anyRanked) {
    const top = kind === 'top';
    const tag = top ? '🏆 Top performer' : 'Needs support';
    if (!r) return `<div class="card pcard"><div class="avatar" style="background:#CBD5E1">–</div><div><div class="tag" style="color:var(--muted)">${tag}</div><div class="meta">${anyRanked ? 'The overall ' + (top ? '#1' : 'last-ranked') + ' advisor is outside this selection' : 'Not enough data for the current filters'}</div></div></div>`;
    const m = r.M, c = top ? COL.good : COL.bad;
    return `<div class="card pcard"><div class="avatar" style="background:${c}">${esc(initials(r.adv.Advisor_Name))}</div>
      <div><div class="tag" style="color:${c}">${tag} · Rank #${r.rank}</div><div class="nm">${esc(r.adv.Advisor_Name)}</div>
      <div class="meta">Lead: ${esc(r.tl ? r.tl.TeamLead_Name : '—')} · ${m.evaluatedOfAssigned} of ${m.totalInterns} interns evaluated</div>
      <div class="meta">${int(m.studentsHandled)} interns · ${int(m.evals.intern)} evaluations (period)</div></div>
      <div class="sc"><div class="n" style="color:${c}">${pct(m.cas)}</div><div class="r">Coverage-adjusted score</div></div></div>`;
  }

  function renderP1() {
    killCharts('p1:');
    const S = En.scope(E, F), M = En.measures(S);
    buildTips(M);
    const rows = En.advisorTable(E, F), perf = En.performers(rows);
    const pts = En.points(E, M);
    const basis = nn(M.internScore) || nn(M.coverage) ? (nn(M.advisorPool) ? 'Intern + Advisor' : 'Intern only') : (nn(M.advisorPool) ? 'Advisor only' : 'No data');
    const earnedTotal = sum(pts.map((p) => p.earned));
    const lever = pts.filter((p) => nn(p.lost)).sort((a, b) => b.lost - a.lost)[0];

    const html = `
    <div class="hero">
      <div class="card score-card">${donut(M.cas, 120, '#E8A12F')}
        <div><div class="lbl">Overall performance</div><div class="big num">${pct(M.cas)}</div>
          <div class="pools"><span>Intern pool (70%) <b>${pct(M.internScore)}</b></span><span>Advisor pool (30%) <b>${pct(M.advisorPool)}</b></span></div>
          <span class="basis">Basis: ${basis}</span></div></div>
      <div class="card"><div class="stats">
        <div class="stat"><span class="k">Advisors</span><span class="v num">${int(M.totalAdvisors)}</span><span class="s">active in scope</span></div>
        <div class="stat"><span class="k">Interns</span><span class="v num">${int(M.totalInterns)}</span><span class="s">${int(M.evaluatedOfAssigned)} evaluated · ${pct(M.coverage, 0)} coverage</span></div>
        <div class="stat risk"><span class="k">At-risk interns</span><span class="v num">${int(M.atRiskInterns)}</span><span class="s">${pct(M.atRiskPct)} of evaluated · ${int(M.monitorInterns)} to monitor</span></div>
        <div class="stat"><span class="k">Evaluations</span><span class="v num">${int(M.evals.intern + M.evals.advisor)}</span><span class="s">${int(M.evals.intern)} intern · ${int(M.evals.advisor)} advisor</span></div>
      </div></div>
      <div class="perf">${perfCard('top', perf.top, rows.some((r) => r.rank !== null))}${perfCard('bottom', perf.bottom, rows.some((r) => r.rank !== null))}</div>
    </div>
    ${nn(M.coverage) && M.coverage < 1 ? `<div class="warnbar"><span>⚠️</span><span><b>${int(M.totalInterns - M.evaluatedOfAssigned)} of ${int(M.totalInterns)} assigned interns</b> have no evaluation in this period, so intern-pool scores are scaled by the evaluation coverage (${pct(M.coverage)}).</span></div>` : ''}

    <section class="sec"><div class="sec-h"><h2>Intern KPIs</h2><span class="sub">Hover a card for the underlying numbers</span></div>
      <div class="kgrid k7">
        ${kcard('Attendance Monitoring Effectiveness', M.attendance, wI('Attendance Monitoring'), 'attInt')}
        ${kcard('Discipline Handling Effectiveness', M.discipline, wI('Discipline Handling'), 'disc')}
        ${kcard('Academic Performance Index', M.academic, wI('Academic Performance'))}
        ${kcard('Career Readiness', M.career, wI('Career Readiness'), 'career')}
        ${kcard('Operational Compliance', M.compliance, wI('Operational Compliance'))}
        ${kcard('Risk Management', M.riskScore, wI('Risk Management'), 'risk')}
        ${kcard('Soft Skill Participation', M.softskill, wI('Soft Skill'))}
      </div></section>

    <section class="sec"><div class="sec-h"><h2>Advisor KPIs</h2><span class="sub">Share of the advisor pool</span></div>
      <div class="kgrid">
        ${kcard('1 · Attendance & Working Hours', M.k1, wA('Attendance & Hours'), 'k1')}
        ${kcard('2 · Meeting Performance', M.k2, wA('Meetings'))}
        ${kcard('3 · Reporting Performance', M.k3, wA('Reporting'))}
        ${kcard('4 · Documentation & Data Quality', M.k4, wA('Documentation'))}
        ${kcard('5 · Communication & Responsiveness', M.k5, wA('Communication'))}
        ${kcard('6 · Discipline & Professional Behaviour', M.k6, wA('Discipline & Behaviour'))}
        ${kcard('7 · Task Completion', M.k7, wA('Task Completion'), 'k7')}
        ${kcard('8 · Training & Skill Development', M.k8, wA('Training & Skills'))}
        ${kcard('9 · Extra Contribution & Initiative', M.k9, wA('Extra Contribution'))}
        ${kcard('11 · Escalation Management', M.k11, wA('Escalation Control'))}
        ${kcard('12 · Student Status', M.k12, wA('Student Outcome'), 'k12')}
      </div></section>

    <section class="sec two">
      <div class="card"><div class="sec-h"><h2>Where are we earning points?</h2>${lever ? `<span class="lever">Biggest lever: ${esc(lever.name)}</span>` : ''}</div>
        <div class="chart tall"><canvas id="c-points"></canvas></div>
        <div class="legend"><span><i style="background:${NAVY}"></i>Intern pool earned</span><span><i style="background:${AMBER}"></i>Advisor pool earned</span><span>Total earned: <b>${(earnedTotal * 100).toFixed(1)}</b> / 100</span></div></div>
      <div class="card"><div class="sec-h"><h2>Overall performance trend</h2><span class="sub">By bi-weekly period</span></div>
        <div class="chart"><canvas id="c-trend"></canvas></div>
        <div class="sec-h" style="margin-top:18px"><h2>Advisor performance</h2><span class="sub">Coverage-adjusted score</span></div>
        <div class="chart"><canvas id="c-adv"></canvas></div></div>
    </section>`;
    $('#p1').innerHTML = html;

    // charts
    const valid = pts.filter((p) => nn(p.earned));
    chart('p1:points', 'c-points', { type: 'bar',
      data: { labels: valid.map((p) => p.name), datasets: [
        { label: 'Points earned', data: valid.map((p) => +(p.earned * 100).toFixed(2)), backgroundColor: valid.map((p) => (p.pool === 'Intern' ? NAVY : AMBER)), borderRadius: 4, stack: 's' }] },
      options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => ` ${c.dataset.label}: ${c.parsed.x.toFixed(2)} pts`, afterBody: (i) => { const p = valid[i[0].dataIndex]; return `KPI score ${pct(p.score)} · pool: ${p.pool}`; } } } },
        scales: { x: { stacked: true, grid: { color: gridCol }, title: { display: true, text: 'Points (of 100)' } }, y: { stacked: true, grid: { display: false }, ticks: { autoSkip: false } } } } });

    const tr = En.trend(E, F);
    chart('p1:trend', 'c-trend', { type: 'line',
      data: { labels: tr.map((t) => t.bucket), datasets: [
        { label: 'Overall (coverage-adjusted)', data: tr.map((t) => +(t.cas * 100).toFixed(2)), borderColor: NAVY, backgroundColor: 'rgba(14,43,89,.10)', fill: true, tension: 0.3, pointRadius: 2, borderWidth: 2 },
      ] },
      options: { responsive: true, maintainAspectRatio: false, interaction: { mode: 'index', intersect: false }, plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, usePointStyle: true } }, tooltip: { callbacks: { label: (c) => ` ${c.dataset.label}: ${c.parsed.y.toFixed(1)}%` } } }, spanGaps: true,
        scales: { y: { min: 0, max: 100, grid: { color: gridCol }, ticks: { callback: (v) => v + '%' } }, x: { grid: { display: false }, ticks: { maxRotation: 50, minRotation: 30, font: { size: 10.5 } } } } } });

    const ar = rows.filter((r) => nn(r.M.cas)).sort((a, b) => b.M.cas - a.M.cas);
    chart('p1:adv', 'c-adv', { type: 'bar',
      data: { labels: ar.map((r) => r.adv.Advisor_Name), datasets: [{ data: ar.map((r) => +(r.M.cas * 100).toFixed(2)), backgroundColor: ar.map((r) => colorOf(r.M.cas)), borderRadius: 5 }] },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => ` ${c.parsed.y.toFixed(1)}%` } } }, scales: { y: { min: 0, max: 100, grid: { color: gridCol }, ticks: { callback: (v) => v + '%' } }, x: { grid: { display: false }, ticks: { maxRotation: 60, minRotation: 40, autoSkip: false, font: { size: 10.5 } } } } } });
  }

  /* ---------------- PAGE 2 — Advisor & Team Lead ---------------- */
  function renderP2() {
    killCharts('p2:');
    const S = En.scope(E, F), M = En.measures(S);
    const rows = En.advisorTable(E, F);
    const tls = En.teamLeadTable(E, F);
    const bestTL = tls.filter((t) => nn(t.score)).sort((a, b) => b.score - a.score || a.tl.TeamLead_Name.localeCompare(b.tl.TeamLead_Name))[0];
    const visTL = tls.filter((t) => nn(t.score) && (!F.tl.length || F.tl.includes(t.tl.TeamLead_ID)));
    const KP = [['k1', 'Attend. & Hours'], ['k2', 'Meetings'], ['k3', 'Reporting'], ['k4', 'Docs & Data'], ['k5', 'Comms'], ['k6', 'Discipline'], ['k7', 'Tasks'], ['k8', 'Training'], ['k9', 'Extra'], ['k11', 'Escalation'], ['k12', 'Student Status']];
    const cols = [
      { k: 'rank', label: 'Rank', get: (r) => r.rank, fmt: (r) => (nn(r.rank) ? `<span class="rank ${r.rank === 1 ? 'r1' : ''}">${r.rank}</span>` : '—') },
      { k: 'name', label: 'Advisor', get: (r) => r.adv.Advisor_Name, fmt: (r) => `<b>${esc(r.adv.Advisor_Name)}</b>${r.adv.Active === true ? '' : ' <span class="pill na">inactive</span>'}` },
      { k: 'tl', label: 'Team lead', get: (r) => (r.tl ? r.tl.TeamLead_Name : ''), fmt: (r) => esc(r.tl ? r.tl.TeamLead_Name : '—') },
      { k: 'score', label: 'Overall score', num: 1, get: (r) => r.M.cas, fmt: (r) => scoreBar(r.M.cas) },
      { k: 'cov', label: 'Interns evaluated / assigned', num: 1, get: (r) => r.M.coverage, fmt: (r) => (r.M.totalInterns ? `${r.M.evaluatedOfAssigned}/${r.M.totalInterns}` : '—') },
      { k: 'risk', label: 'At-risk intern %', num: 1, get: (r) => r.M.atRiskPct, fmt: (r) => (nn(r.M.atRiskPct) ? `<span style="color:${r.M.atRiskPct > 0.3 ? COL.bad : 'inherit'}" class="num">${pct(r.M.atRiskPct)}</span>` : '—') },
      ...KP.map(([k, l]) => ({ k, label: l, num: 1, get: (r) => r.M[k], fmt: (r) => heat(r.M[k]) })),
    ];
    const tableRows = rows.filter((r) => nn(r.M.cas) || r.M.totalInterns > 0);
    const ext = rows.filter((r) => r.M.evals.intern > 0).sort((a, b) => b.M.evals.extended / b.M.evals.intern - a.M.evals.extended / a.M.evals.intern);

    $('#p2').innerHTML = `
      <div class="hero" style="grid-template-columns:1fr">
        <div class="card"><div style="display:flex;gap:16px;flex-wrap:wrap;align-items:center;justify-content:space-between">
          ${bestTL ? `<span class="badge">🏆 Best team lead · ${esc(bestTL.tl.TeamLead_Name)} · ${pct(bestTL.score)}</span>` : '<span class="pill na">No team lead score yet</span>'}
          <div class="stats" style="flex:1;min-width:340px;grid-template-columns:repeat(5,minmax(0,1fr))">
            <div class="stat"><span class="k">Advisors</span><span class="v num">${int(M.totalAdvisors)}</span></div>
            <div class="stat"><span class="k">Interns</span><span class="v num">${int(M.totalInterns)}</span></div>
            <div class="stat risk"><span class="k">At-risk</span><span class="v num">${int(M.atRiskInterns)}</span></div>
            <div class="stat"><span class="k">Overall</span><span class="v num" style="color:${colorOf(M.cas)}">${pct(M.cas)}</span></div>
            <div class="stat"><span class="k">Evaluations</span><span class="v num">${int(M.evals.advisor + M.evals.intern)}</span><span class="s">${int(M.evals.onTime)} on time · ${int(M.evals.extended)} extended</span></div>
          </div></div></div></div>
      <section class="sec two">
        <div class="card"><div class="sec-h"><h2>Team lead comparison</h2><span class="sub">Avg. coverage-adjusted advisor score</span></div><div class="chart"><canvas id="c-tl"></canvas></div></div>
        <div class="card"><div class="sec-h"><h2>Extension analysis</h2><span class="sub">On-time vs extended intern evaluations</span></div><div class="chart"><canvas id="c-ext"></canvas></div></div>
      </section>
      <section class="sec"><div class="sec-h"><h2>Advisor leaderboard</h2><span class="sub">${tableRows.length} advisors · click a column to sort</span></div>
        ${table('lb', cols, tableRows, { sort: { k: 'rank', dir: 1 } })}</section>`;
    drawTable('lb');

    chart('p2:tl', 'c-tl', { type: 'bar',
      data: { labels: visTL.map((t) => t.tl.TeamLead_Name), datasets: [{ data: visTL.map((t) => +(t.score * 100).toFixed(2)), backgroundColor: visTL.map((t) => (bestTL && t.tl === bestTL.tl ? AMBER : NAVY)), borderRadius: 6, maxBarThickness: 64 }] },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => ` ${c.parsed.y.toFixed(1)}%`, afterLabel: (c) => ` ${visTL[c.dataIndex].n} advisors` } } }, scales: { y: { min: 0, max: 100, grid: { color: gridCol }, ticks: { callback: (v) => v + '%' } }, x: { grid: { display: false } } } } });
    chart('p2:ext', 'c-ext', { type: 'bar',
      data: { labels: ext.map((r) => r.adv.Advisor_Name), datasets: [
        { label: 'On-time', data: ext.map((r) => +((r.M.evals.onTime / r.M.evals.intern) * 100).toFixed(1)), backgroundColor: '#2F855A', borderRadius: 3 },
        { label: 'Extended', data: ext.map((r) => +((r.M.evals.extended / r.M.evals.intern) * 100).toFixed(1)), backgroundColor: AMBER, borderRadius: 3 }] },
      options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, usePointStyle: true } }, tooltip: { callbacks: { label: (c) => { const r = ext[c.dataIndex]; const n = c.datasetIndex ? r.M.evals.extended : r.M.evals.onTime; return ` ${c.dataset.label}: ${n} (${c.parsed.x.toFixed(0)}%)`; } } } }, scales: { x: { stacked: true, max: 100, grid: { color: gridCol }, ticks: { callback: (v) => v + '%' } }, y: { stacked: true, grid: { display: false }, ticks: { autoSkip: false, font: { size: 10.5 } } } } } });
  }

  /* ---------------- PAGE 3 — Intern breakdown ---------------- */
  function renderP3() {
    killCharts('p3:');
    const S = En.scope(E, F), M = En.measures(S);
    buildTips(M);
    const rows = En.internTable(E, F).filter((r) => r.info.Active === true);
    const advName = S.advisorIds.size === 1 ? E.advById.get([...S.advisorIds][0]).Advisor_Name : 'Multiple Advisors';
    const tlSet = new Set([...S.advisorIds].map((id) => E.advById.get(id).TeamLead_ID));
    const tlName = 'Lead: ' + (tlSet.size === 1 ? E.tlById.get([...tlSet][0]).TeamLead_Name : 'Multiple Team Leads');
    const cols = [
      { k: 'rank', label: 'Rank', get: (r) => r.rank, fmt: (r) => (nn(r.rank) ? `<span class="rank ${r.rank === 1 ? 'r1' : ''}">${r.rank}</span>` : '—') },
      { k: 'name', label: 'Intern', get: (r) => r.info.Intern_Name, fmt: (r) => `<b>${esc(r.info.Intern_Name)}</b>${r.info.Active === true ? '' : ' <span class="pill na">inactive</span>'}` },
      { k: 'batch', label: 'Batch', get: (r) => r.info.Batch || '', fmt: (r) => esc(r.info.Batch || '—') },
      { k: 'adv', label: 'Advisor', get: (r) => (r.adv ? r.adv.Advisor_Name : ''), fmt: (r) => esc(r.adv ? r.adv.Advisor_Name : '—') },
      { k: 'score', label: 'Performance score', num: 1, get: (r) => r.M.internScore, fmt: (r) => scoreBar(r.M.internScore) },
      { k: 'att', label: 'Attendance', num: 1, get: (r) => r.M.attendance, fmt: (r) => heat(r.M.attendance) },
      { k: 'dis', label: 'Discipline', num: 1, get: (r) => r.M.discipline, fmt: (r) => heat(r.M.discipline) },
      { k: 'aca', label: 'Academic', num: 1, get: (r) => r.M.academic, fmt: (r) => heat(r.M.academic) },
      { k: 'car', label: 'Career', num: 1, get: (r) => r.M.career, fmt: (r) => heat(r.M.career) },
      { k: 'ar', label: 'At-risk evals', num: 1, get: (r) => r.riskEvals, fmt: (r) => (nn(r.riskEvals) ? (r.riskEvals ? `<span class="pill bad">${r.riskEvals}</span>` : '0') : '—') },
      { k: 'wk', label: 'Weakest KPI', get: (r) => r.weakest || '', fmt: (r) => `<span style="white-space:normal;display:inline-block;min-width:140px">${esc(r.weakest || '—')}</span>` },
    ];
    $('#p3').innerHTML = `
      <div class="hero" style="grid-template-columns:1fr">
        <div class="card"><div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px"><span class="pill good" style="background:var(--soft);color:var(--navy)">${esc(advName)}</span><span class="pill na">${esc(tlName)}</span></div>
        <div class="kgrid">
          ${kcard('Intern Performance Score', M.internScore, '')}
          ${kcard('Career Readiness', M.career, '', 'career')}
          ${kcard('Academic Performance Index', M.academic, '')}
          ${kcard('Attendance Monitoring', M.attendance, '', 'attInt')}
          ${kcard('Discipline Handling', M.discipline, '', 'disc')}
          ${kcard('Risk Management', M.riskScore, '', 'risk')}
        </div></div></div>
      <section class="sec"><div class="sec-h"><h2>Intern performance</h2><span class="sub">${int(rows.length)} interns · rank is within each intern's advisor</span></div>
        ${table('in', cols, rows, { sort: { k: 'score', dir: -1 }, limit: 100 })}</section>`;
    drawTable('in');
  }

  /* ---------------- orchestration ---------------- */
  const RENDER = { p1: renderP1, p2: renderP2, p3: renderP3 };
  function show(p) {
    page = p;
    $$('.tabs button').forEach((b) => { const on = b.dataset.page === p; b.classList.toggle('on', on); b.setAttribute('aria-selected', on); });
    $$('.page').forEach((s) => s.classList.toggle('on', s.id === p));
    if (dirty[p]) { dirty[p] = false; busy(RENDER[p]); }
    window.scrollTo({ top: 0 });
  }
  let timer;
  function changed() {
    syncFilterUI();
    Object.keys(dirty).forEach((k) => (dirty[k] = true));
    clearTimeout(timer);
    timer = setTimeout(() => { dirty[page] = false; busy(RENDER[page]); }, 120);
    window.dispatchEvent(new CustomEvent('kpi-filters-changed', { detail: { ...F, page } }));
  }
  $$('.tabs button').forEach((b) => b.addEventListener('click', () => {
    show(b.dataset.page);
    window.dispatchEvent(new CustomEvent('kpi-filters-changed', { detail: { ...F, page } }));
  }));

  window.__KPI_ACTIVE_FILTERS__ = () => ({ ...F, page });

  const last = [...E.ie.map((r) => r.Evaluation_Date), ...E.ae.map((r) => r.Evaluation_Date)].sort().pop();
  $('#asOf').textContent = 'Data through ' + fdate(last);
  buildFilters();
  dirty.p1 = false; busy(renderP1);
})();
