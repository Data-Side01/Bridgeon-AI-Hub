/* =========================================================================
   KPI ENGINE — a 1:1 port of the DAX measures in ADVISOR_PERFORMANCE_Dashboard.pbix
   Pure functions, no DOM. Data is never modified: everything is computed from
   window.__DATA__ (a snapshot of the model's tables).
   ========================================================================= */
(function (root) {
  'use strict';

  // ---------- table helpers ----------
  const toObjs = (t) => t.rows.map((r) => { const o = {}; t.cols.forEach((c, i) => (o[c] = r[i])); return o; });
  const nn = (v) => v !== null && v !== undefined && !Number.isNaN(v);       // not blank
  const num = (v) => (nn(v) ? v : 0);                                         // DAX blank → 0 in +,-
  const divide = (a, b) => (!nn(a) || !nn(b) || b === 0 ? null : a / b);      // DIVIDE()
  const avg = (arr) => { const x = arr.filter(nn); return x.length ? x.reduce((s, v) => s + v, 0) / x.length : null; }; // AVERAGEX
  const sum = (arr) => arr.reduce((s, v) => s + num(v), 0);
  const clamp01 = (v) => Math.max(0, Math.min(1, v));
  const uniq = (arr) => Array.from(new Set(arr));

  const Engine = {};

  Engine.load = function (DATA) {
    const E = {};
    E.advisors = toObjs(DATA.DIM_Advisor);
    E.teamLeads = toObjs(DATA.DIM_TeamLead);
    E.interns = toObjs(DATA.DIM_Intern);
    E.dates = toObjs(DATA.DIM_Date);
    E.ie = toObjs(DATA.FACT_Intern_Evaluation);
    E.ae = toObjs(DATA.FACT_Advisor_Evaluation);
    E.kpis = toObjs(DATA.KPI_Contribution);
    E.advById = new Map(E.advisors.map((a) => [a.Advisor_ID, a]));
    E.tlById = new Map(E.teamLeads.map((t) => [t.TeamLead_ID, t]));
    E.internById = new Map(E.interns.map((i) => [i.Intern_ID, i]));
    E.dateIndex = new Map(E.dates.map((d) => [d.Date, d]));
    E.ie.forEach((r) => { r._d = r.Evaluation_Date; });
    E.internActive = (id) => { const i = E.internById.get(id); return !!(i && i.Active === true); };
    E.minDate = E.dates[0].Date; E.maxDate = E.dates[E.dates.length - 1].Date;
    return E;
  };

  // ---------- date filter (slicers on DIM_Date + Period_Filter) ----------
  const iso = (d) => d.toISOString().slice(0, 10);
  const addDays = (s, n) => { const d = new Date(s + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return iso(d); };
  Engine.PRESETS = ['Show All', 'Last 7 Days', 'Last 2 Weeks', 'Last 30 Days', 'This Week', 'Last Week', 'This Month', 'Last Month'];
  Engine.presetRange = function (preset, today) {
    const T = today || iso(new Date());
    const wd = (new Date(T + 'T00:00:00Z').getUTCDay() + 6) % 7;         // Mon=0
    const weekStart = addDays(T, -wd);
    const t = new Date(T + 'T00:00:00Z');
    const monthStart = iso(new Date(Date.UTC(t.getUTCFullYear(), t.getUTCMonth(), 1)));
    const lastMonthStart = iso(new Date(Date.UTC(t.getUTCFullYear(), t.getUTCMonth() - 1, 1)));
    const lastMonthEnd = addDays(monthStart, -1);
    switch (preset) {
      case 'Last 7 Days': return [addDays(T, -6), T];
      case 'Last 2 Weeks': return [addDays(T, -13), T];
      case 'Last 30 Days': return [addDays(T, -29), T];
      case 'This Week': return [weekStart, T];
      case 'Last Week': return [addDays(weekStart, -7), addDays(weekStart, -1)];
      case 'This Month': return [monthStart, T];
      case 'Last Month': return [lastMonthStart, lastMonthEnd];
      default: return null;
    }
  };

  // ---------- scope = the "filter context" ----------
  // F: {preset, from, to, year, half, quarter, month, tl[], adv[], batch[], mode[], intern[]}
  // o: overrides used for context transition: {advisor, intern, date, clearTL, today}
  Engine.scope = function (E, F, o) {
    F = F || {}; o = o || {};
    const S = { E, F, o };
    // date set
    const rng = F.preset && F.preset !== 'Show All' ? Engine.presetRange(F.preset, o.today) : null;
    const dateActive = rng || F.from || F.to || F.year || F.half || F.quarter || F.month || o.date || o.bucket;
    if (dateActive) {
      const set = new Set();
      for (const d of E.dates) {
        if (rng && (d.Date < rng[0] || d.Date > rng[1])) continue;
        if (F.from && d.Date < F.from) continue;
        if (F.to && d.Date > F.to) continue;
        if (F.year && String(d['Cal Year']) !== String(F.year)) continue;
        if (F.half && d['Cal Half'] !== F.half) continue;
        if (F.quarter && d['Cal Quarter'] !== F.quarter) continue;
        if (F.month && d['Cal Month'] !== F.month) continue;
        if (o.date && d.Date !== o.date) continue;
        if (o.bucket && d.Month_Biweekly !== o.bucket) continue;
        set.add(d.Date);
      }
      S.dateSet = set;
    } else S.dateSet = null;

    // team lead / advisor scope (DIM_TeamLead → DIM_Advisor, advisor slicer on DIM_Advisor)
    const tlSel = !o.clearTL && F.tl && F.tl.length ? new Set(F.tl) : null;
    S.tlIds = tlSel || new Set(E.teamLeads.map((t) => t.TeamLead_ID));
    S.tlFiltered = !!tlSel;
    const advSel = o.advisor ? new Set([].concat(o.advisor)) : (F.adv && F.adv.length ? new Set(F.adv) : null);
    S.advFiltered = !!(tlSel || advSel);
    S.advisorIds = new Set(E.advisors.filter((a) => (!tlSel || tlSel.has(a.TeamLead_ID)) && (!advSel || advSel.has(a.Advisor_ID))).map((a) => a.Advisor_ID));

    // DIM_Intern filters
    const iSel = o.intern ? new Set([].concat(o.intern)) : (F.intern && F.intern.length ? new Set(F.intern) : null);
    const bSel = F.batch && F.batch.length ? new Set(F.batch) : null;
    const mSel = F.mode && F.mode.length ? new Set(F.mode) : null;
    S.internFiltered = !!(iSel || bSel || mSel);
    S.internSet = S.internFiltered
      ? new Set(E.interns.filter((i) => (!iSel || iSel.has(i.Intern_ID)) && (!bSel || bSel.has(i.Batch)) && (!mSel || mSel.has(i.Work_Mode))).map((i) => i.Intern_ID))
      : null;
    S.internActiveOnly = false;

    S.ie = E.ie.filter((r) =>
      (!S.dateSet || S.dateSet.has(r.Evaluation_Date)) &&
      (!S.advFiltered || S.advisorIds.has(r.Advisor_ID)) &&
      (!S.internSet || S.internSet.has(r.Intern_ID)));
    S.ae = E.ae.filter((r) =>
      (!S.dateSet || S.dateSet.has(r.Evaluation_Date)) &&
      (!S.advFiltered || S.advisorIds.has(r.Advisor_ID)));
    return S;
  };

  // ---------- INTERN-SIDE KPIs (functions of a row set) ----------
  const K = {};
  K.attendanceRow = (r) => Math.max(0, num(divide(r.Present_Days + r.Half_Days * 0.3 + r.Late_Count * 0.5 - r.Unexcused_Leave, r.Working_Days)));
  K.attendance = (rows) => avg(rows.map(K.attendanceRow));
  K.disciplineRow = (r) => {
    if (r.Total_Issues === 0) return 1;
    const res = divide(r.Resolved_Issues, r.Total_Issues);
    const rep = 1 - divide(r.Repeat_Issues, r.Total_Issues);
    return Math.max(0, res * 0.6 + rep * 0.4);
  };
  K.discipline = (rows) => avg(rows.map(K.disciplineRow));
  K.career = (rows) => avg(rows.map((r) => (r.LinkedIn_Reviewed ? 0.4 : 0) + (r['GitHub_Reviewed (3 in a weak)'] ? 0.3 : 0) + (r.LeetCode_Completed ? 0.3 : 0)));
  K.compliance = (rows) => avg(rows.map((r) => (r.Meeting_Conducted_Last_2_Weeks ? 0.5 : 0) + (r.Completed_LMS_Updates ? 0.5 : 0)));
  K.academic = (rows) => { const a = avg(rows.map((r) => r.Academic_API_Score)); return nn(a) ? a / 100 : null; };
  K.softskill = (rows) => avg(rows.map((r) => divide(r.SoftSkill_Sessions_Attended, r.Total_SoftSkill_Sessions)));
  K.band = (raw) => {
    if (!nn(raw)) return null;
    const s = raw / 2;
    return s < 4 ? 'Critical' : s < 6 ? 'Weak' : s < 8 ? 'Pass' : 'Excellent';
  };
  const maxOf = (rows, f) => { const v = rows.map((r) => r[f]).filter(nn); return v.length ? Math.max(...v) : null; };

  // Intern Current Risk Status (evaluated over a set of rows)
  K.riskStatus = (rows) => {
    if (!rows.length) return null;
    const cb = K.band(maxOf(rows, 'Current_Score'));
    const pb = K.band(maxOf(rows, 'Previous_Score'));
    const imm = cb === null ? null : (cb === 'Critical' || (pb === 'Weak' && cb === 'Weak') ? 1 : 0);
    const att = K.attendance(rows);
    const attF = att === null ? null : (att < 0.75 ? 1 : 0);
    const acF = cb === null ? null : (cb === 'Weak' ? 1 : 0);
    const disc = K.discipline(rows);
    const rep = sum(rows.map((r) => r.Repeat_Issues));
    const diF = (disc === null && rep === null) ? null : ((disc < 0.75 || rep > 0) ? 1 : 0);
    const mod = (attF === null && acF === null && diF === null) ? null : num(attF) + num(acF) + num(diF);
    if (imm === null && mod === null) return null;
    if (imm === 1) return 'At Risk';
    if (mod !== null && mod >= 2) return 'At Risk';
    if (mod === 1) return 'Monitor';
    return 'Healthy';
  };

  // ---------- MEASURES over a scope ----------
  Engine.measures = function (S) {
    const E = S.E, ie = S.ie, ae = S.ae;
    const M = { ie, ae };

    // distinct interns in current scope
    const byIntern = new Map();
    ie.forEach((r) => { if (!byIntern.has(r.Intern_ID)) byIntern.set(r.Intern_ID, []); byIntern.get(r.Intern_ID).push(r); });
    const activeInterns = [...byIntern.keys()].filter(E.internActive);
    M.studentsHandled = activeInterns.length;

    // At-Risk Interns — status evaluated on each intern's LAST evaluation date in scope
    let atRisk = 0, monitored = 0;
    activeInterns.forEach((id) => {
      const rows = byIntern.get(id);
      const last = rows.reduce((m, r) => (r.Evaluation_Date > m ? r.Evaluation_Date : m), '');
      const st = K.riskStatus(rows.filter((r) => r.Evaluation_Date === last));
      if (st === 'At Risk') atRisk++; else if (st === 'Monitor') monitored++;
    });
    M.atRiskInterns = atRisk; M.monitorInterns = monitored;
    M.atRiskPct = M.studentsHandled ? atRisk / M.studentsHandled : null;
    M.riskScore = M.atRiskPct === null ? null : Math.max(0, 1 - M.atRiskPct);
    M.notAtRisk = M.studentsHandled - atRisk;

    // Total Interns (active interns assigned to advisors in scope, honouring intern slicers)
    M.totalInterns = E.interns.filter((i) => i.Active === true && S.advisorIds.has(i.Advisor_ID) && (!S.internSet || S.internSet.has(i.Intern_ID))).length;
    M.totalAdvisors = E.advisors.filter((a) => a.Active === true && S.tlIds.has(a.TeamLead_ID) && S.advisorIds.has(a.Advisor_ID)).length;
    M.evaluatedOfAssigned = uniq(ie.filter((r) => { const i = E.internById.get(r.Intern_ID); return i && i.Active === true && S.advisorIds.has(i.Advisor_ID); }).map((r) => r.Intern_ID)).length;
    M.coverage = M.totalInterns ? M.evaluatedOfAssigned / M.totalInterns : null;

    // ---- intern pool KPIs
    M.attendance = K.attendance(ie);
    M.discipline = K.discipline(ie);
    M.academic = K.academic(ie);
    M.career = K.career(ie);
    M.compliance = K.compliance(ie);
    M.softskill = K.softskill(ie);

    const iw = [[M.attendance, 20], [M.discipline, 15], [M.academic, 25], [M.career, 15], [M.compliance, 10], [M.riskScore, 10], [M.softskill, 5]];
    const iwDen = iw.reduce((s, [v, w]) => s + (nn(v) ? w : 0), 0);
    M.internScore = iwDen === 0 ? null : iw.reduce((s, [v, w]) => s + num(v) * w, 0) / iwDen;   // Overall Advisor Performance Score

    // ---- advisor pool KPIs
    const rate = (v) => v / 10;
    M.k1 = (() => {
      const base = avg(ae.map((r) => {
        const dayRaw = divide(r.Present_Days + 0.3 * r.Half_Days + 0.5 * r.Late_Count - r.Unexcused_Leave, r.Working_Days - r.Excused_Leave);
        const dayScore = dayRaw === null ? null : clamp01(dayRaw);
        const hrRaw = divide(r.Actual_Work_Hours, r.Expected_Work_Hours);
        const hrScore = hrRaw === null ? null : Math.min(1, hrRaw);
        if (dayScore === null) return hrScore; if (hrScore === null) return dayScore;
        return 0.5 * dayScore + 0.5 * hrScore;
      }));
      if (base === null) return null;
      const ot = avg(ae.map((r) => { const h = divide(r.Actual_Work_Hours, r.Expected_Work_Hours); return h === null ? null : 0.5 * Math.min(0.2, Math.max(0, h - 1)); }));
      return base + num(ot);
    })();
    M.k2 = avg(ae.map((r) => {
      const p = r.Meeting_Presentation_Rating;
      const total = r.Meeting_Punctuality_Rating + r.Meeting_Listening_Rating + r.Meeting_Professionalism_Rating + r.Meeting_Communication_Rating + (p > 0 ? p : 0);
      return divide(total / (4 + (p > 0 ? 1 : 0)), 10);
    }));
    M.k3 = avg(ae.map((r) => 0.2 * rate(r.Report_Timeliness_Rating) + 0.35 * rate(r.Report_Accuracy_Rating) + 0.3 * rate(r.Report_Completeness_Rating) + 0.15 * rate(r.Report_FollowUp_Rating)));
    M.k4 = avg(ae.map((r) => {
      const docs = ['Retro', 'Sprint', 'DailyPlan', 'Logs', 'LMSComments', 'ReviewFeedback', 'Others'].map((p) => {
        const t = r[p + '_Timeliness_Rating'];
        return t > 0 ? 0.4 * rate(t) + 0.6 * rate(r[p + '_Quality_Rating']) : null;
      });
      const have = docs.filter(nn);
      const documents = have.length ? have.reduce((s, v) => s + v, 0) / have.length : null;
      const acc = nn(r.Data_Accuracy_Rating) ? r.Data_Accuracy_Rating / 10 : null;
      if (documents === null) return acc; if (acc === null) return documents;
      return 0.7 * documents + 0.3 * acc;
    }));
    M.k5 = avg(ae.map((r) => (r.Comm_Clarity_Rating + r.Responsiveness_Rating + r.Response_Timeliness_Rating + r.Active_Listening_Rating) / 40));
    M.k6 = avg(ae.map((r) => 0.3 * rate(r.Professional_Behaviour_Rating) + 0.1 * rate(r.Professional_Attire_Rating) + 0.25 * rate(r.Instruction_Compliance_Rating) + 0.35 * rate(r.Responsibility_Accountability_Rating)));
    M.k7 = avg(ae.map((r) => {
      const earned = 3 * (0.5 * r.Tasks_High_Started + r.Tasks_High_Completed) + 2 * (0.5 * r.Tasks_Medium_Started + r.Tasks_Medium_Completed) + (0.5 * r.Tasks_Low_Started + r.Tasks_Low_Completed);
      const max = 3 * (r.Tasks_High_NotStarted + r.Tasks_High_Started + r.Tasks_High_Completed) + 2 * (r.Tasks_Medium_NotStarted + r.Tasks_Medium_Started + r.Tasks_Medium_Completed) + (r.Tasks_Low_NotStarted + r.Tasks_Low_Started + r.Tasks_Low_Completed);
      return divide(earned, max);
    }));
    M.k8 = avg(ae.map((r) => {
      const c = r.Trainings_Assigned > 0 ? Math.min(1, divide(r.Trainings_Completed, r.Trainings_Assigned)) : null;
      const s = r.Skills_Improved_Rating > 0 ? r.Skills_Improved_Rating / 10 : null;
      if (c === null) return s; if (s === null) return c;
      return 0.6 * c + 0.4 * s;
    }));
    M.k9 = avg(ae.map((r) => {
      const i = r.Takes_Initiative_Rating, s = r.Initiative_Success_Rating, g = r.Suggestion_Usefulness_Rating;
      const parts = (i > 0 ? i / 10 : 0) + (i > 0 && s > 0 ? s / 10 : 0) + (g > 0 ? g / 10 : 0);
      const n = (i > 0 ? 1 : 0) + (i > 0 && s > 0 ? 1 : 0) + (g > 0 ? 1 : 0);
      return divide(parts, n);
    }));
    M.escalationControl = avg(ae.map((r) => (nn(r.Escalation_Rating) ? 1 - r.Escalation_Rating / 10 : null)));
    M.k11 = M.discipline === null ? M.escalationControl : (M.escalationControl === null ? M.discipline : 0.5 * M.discipline + 0.5 * M.escalationControl);
    M.netCredit = 0;                                                         // FACT_Student_Status is empty in the model
    M.outcome = M.studentsHandled === 0 ? null : clamp01(0.7 + 1 * (M.netCredit / M.studentsHandled));
    M.riskMgmt = M.atRiskPct === null ? null : 1 - M.atRiskPct;
    M.k12 = M.outcome === null ? M.riskMgmt : (M.riskMgmt === null ? M.outcome : 0.6 * M.outcome + 0.4 * M.riskMgmt);

    const hasData = ae.length > 0;
    const aw = [[M.k1, 7], [M.k2, 5], [M.k3, 6], [M.k4, 7], [M.k5, 6], [M.k6, 6], [M.k7, 9], [M.k8, 4], [M.k9, 3], [M.outcome, 12], [M.escalationControl, 10]];
    const awDen = aw.reduce((s, [v, w]) => s + (nn(v) ? w : 0), 0);
    M.advisorPool = hasData ? divide(aw.reduce((s, [v, w]) => s + num(v) * w, 0), awDen) : null;

    // ---- combined scores
    const IP = M.internScore, AP = M.advisorPool, C = M.coverage;
    const IPAdj = C === null ? IP : num(IP) * C;
    const den = (nn(IPAdj) ? 0.7 : 0) + (nn(AP) ? 0.3 : 0);
    const r2 = divide((nn(IPAdj) ? 0.7 * IPAdj : 0) + (nn(AP) ? 0.3 * AP : 0), den);
    M.cas = r2 === null ? null : Math.min(1, r2);                            // Coverage Adjusted Score
    M.eligible = ie.length > 0 && ae.length > 0;

    M.evals = { intern: ie.length, advisor: ae.length,
      onTime: ie.filter((r) => r['Evaluation Schedule Status'] === 'On-Time Evaluations').length,
      extended: ie.filter((r) => r['Evaluation Schedule Status'] === 'Extended Evaluations').length };
    M.extensionDays = sum(ie.map((r) => r['Extension Days']));
    M.poolShareIntern = IP === null ? null : 0.7 / (0.7 + (AP === null ? 0 : 0.3));
    M.poolShareAdvisor = AP === null ? null : 0.3 / (0.3 + (IP === null ? 0 : 0.7));
    return M;
  };

  // KPI Row Score by KPI_Contribution name
  Engine.rowScore = (M, name) => ({
    'Attendance Monitoring': M.attendance, 'Discipline Handling': M.discipline, 'Academic Performance': M.academic,
    'Career Readiness': M.career, 'Operational Compliance': M.compliance, 'Risk Management': M.riskScore, 'Soft Skill': M.softskill,
    'Attendance & Hours': M.k1, 'Meetings': M.k2, 'Reporting': M.k3, 'Documentation': M.k4, 'Communication': M.k5,
    'Discipline & Behaviour': M.k6, 'Task Completion': M.k7, 'Training & Skills': M.k8, 'Extra Contribution': M.k9,
    'Student Outcome': M.ae.length > 0 ? M.outcome : null, 'Escalation Control': M.escalationControl,
  }[name] ?? null);

  // Points earned / lost per KPI (KPI_Contribution rows)
  Engine.points = function (E, M) {
    const poolDen = {};
    E.kpis.forEach((k) => { poolDen[k.Pool] = (poolDen[k.Pool] || 0) + (nn(Engine.rowScore(M, k.KPI_Name)) ? k.Weight : 0); });
    return E.kpis.map((k) => {
      const score = Engine.rowScore(M, k.KPI_Name);
      const share = k.Pool === 'Intern' ? M.poolShareIntern : M.poolShareAdvisor;
      const cov = k.Pool === 'Intern' ? (M.coverage === null ? 1 : M.coverage) : 1;
      const w = divide(k.Weight, poolDen[k.Pool]);
      const ok = nn(score) && nn(share) && w !== null;
      return { name: k.KPI_Name, pool: k.Pool, weight: k.Weight, score,
        earned: ok ? share * cov * w * Math.min(1, score) : null,
        lost: ok ? share * w * Math.max(0, 1 - score) : null };
    });
  };

  // ---------- context-transition helpers ----------
  // global rank of advisors (ALL TeamLead cleared, each advisor evaluated on its own) — Advisor Rank
  Engine.advisorTable = function (E, F, opt) {
    opt = opt || {};
    const base = Engine.scope(E, F, opt);
    const rows = [];
    E.advisors.forEach((a) => {
      const Sg = Engine.scope(E, F, { ...opt, advisor: a.Advisor_ID, clearTL: true });
      const Mg = Engine.measures(Sg);
      rows.push({ adv: a, globalCAS: Mg.cas, eligible: Mg.eligible });
    });
    const ranked = rows.filter((r) => r.adv.Active === true && r.eligible && r.globalCAS !== null)
      .map((r) => ({ id: r.adv.Advisor_ID, v: Math.round(r.globalCAS * 1e4) / 1e4 }));
    const distinct = [...new Set(ranked.map((x) => x.v))].sort((a, b) => b - a);
    const rankOf = new Map(ranked.map((x) => [x.id, distinct.indexOf(x.v) + 1]));
    // rows for advisors visible under current slicers
    const out = [];
    E.advisors.forEach((a) => {
      if (!base.advisorIds.has(a.Advisor_ID)) return;
      const S = Engine.scope(E, F, { ...opt, advisor: a.Advisor_ID });
      const M = Engine.measures(S);
      out.push({ adv: a, tl: E.tlById.get(a.TeamLead_ID), M, rank: rankOf.get(a.Advisor_ID) ?? null, eligible: M.eligible });
    });
    return out;
  };

  Engine.performers = function (rows) {
    const withRank = rows.filter((r) => r.rank !== null);
    const worst = withRank.length ? Math.max(...withRank.map((r) => r.rank)) : null;
    const top = withRank.filter((r) => r.rank === 1).sort((a, b) => a.adv.Advisor_Name.localeCompare(b.adv.Advisor_Name))[0] || null;
    const bottom = worst === null ? null : withRank.filter((r) => r.rank === worst).sort((a, b) => a.adv.Advisor_Name.localeCompare(b.adv.Advisor_Name))[0];
    return { top, bottom };
  };

  // Team Lead Performance (avg CAS of eligible active advisors in the TL)
  Engine.teamLeadTable = function (E, F, opt) {
    opt = opt || {};
    const out = [];
    E.teamLeads.forEach((t) => {
      const S0 = Engine.scope(E, { ...F, tl: [t.TeamLead_ID] }, opt);
      const scores = [];
      E.advisors.forEach((a) => {
        if (a.Active !== true || !S0.advisorIds.has(a.Advisor_ID)) return;
        const S = Engine.scope(E, { ...F, tl: [t.TeamLead_ID] }, { ...opt, advisor: a.Advisor_ID });
        const M = Engine.measures(S);
        if (M.eligible && M.cas !== null) scores.push(M.cas);
      });
      out.push({ tl: t, score: avg(scores), n: scores.length });
    });
    return out;
  };

  // Per-intern table (Intern Performance Breakdown)
  Engine.internTable = function (E, F, opt) {
    opt = opt || {};
    // rank peers ignore the Intern-name slicer (ALL(Intern_Name) in the DAX) but keep batch / mode / date / advisor slicers
    const Fpeer = { ...F, intern: [] };
    const baseAll = Engine.scope(E, Fpeer, opt);
    const all = uniq(baseAll.ie.map((r) => r.Intern_ID)).map((id) => {
      const S = Engine.scope(E, Fpeer, { ...opt, intern: id });
      const M = Engine.measures(S);
      const info = E.internById.get(id) || { Intern_Name: '(unmapped)', Advisor_ID: null, Active: false };
      return { id, info, adv: E.advById.get(info.Advisor_ID), S, M };
    });
    const scoreOf = (r) => (r.M.internScore === null ? null : Math.round(r.M.internScore * 1e12) / 1e12);
    const byAdv = new Map();
    all.forEach((r) => { if (r.info.Active === true && r.info.Advisor_ID && scoreOf(r) !== null) { if (!byAdv.has(r.info.Advisor_ID)) byAdv.set(r.info.Advisor_ID, []); byAdv.get(r.info.Advisor_ID).push(scoreOf(r)); } });
    const visible = Engine.scope(E, F, opt);
    const vis = new Set(visible.ie.map((r) => r.Intern_ID));
    return all.filter((r) => vis.has(r.id)).map((r) => {
      const { M, S } = r;
      let riskEvals = 0;
      S.ie.forEach((x) => { if (K.riskStatus([x]) === 'At Risk') riskEvals++; });
      const kp = E.kpis.filter((k) => k.Pool === 'Intern').map((k) => ({ n: k.KPI_Name, s: Engine.rowScore(M, k.KPI_Name) })).filter((x) => nn(x.s)).map((x) => ({ ...x, s: Math.round(x.s * 1000) / 1000 }));
      let weakest = null;
      if (kp.length) { const mn = Math.min(...kp.map((x) => x.s)), mx = Math.max(...kp.map((x) => x.s)); weakest = kp.length > 1 && mn === mx ? 'All KPIs equal' : kp.filter((x) => x.s === mn).map((x) => x.n).sort().join(', '); }
      let rank = null;
      const sc = scoreOf(r);
      if (sc !== null && r.info.Active === true && r.info.Advisor_ID) {
        const distinct = [...new Set(byAdv.get(r.info.Advisor_ID))].sort((a, b) => b - a);
        rank = distinct.indexOf(sc) + 1;
      }
      return { id: r.id, info: r.info, adv: r.adv, M, riskEvals: M.internScore === null ? null : riskEvals, weakest, rank };
    });
  };

  // Trend: CAS per biweekly period (DIM_Date[Month_Biweekly], as in the original "Executive Time" hierarchy)
  Engine.trend = function (E, F, opt) {
    opt = opt || {};
    const base = Engine.scope(E, F, opt);
    const seen = new Map();
    [...base.ie, ...base.ae].forEach((r) => { const d = E.dateIndex.get(r.Evaluation_Date); if (d) seen.set(d.Month_Biweekly, d.Month_Biweekly_Sort); });
    return [...seen.entries()].sort((a, b) => a[1] - b[1]).map(([bucket]) => {
      const M = Engine.measures(Engine.scope(E, F, { ...opt, bucket }));
      return { bucket, cas: M.cas, ip: M.internScore, ap: M.advisorPool, evals: M.evals.intern + M.evals.advisor };
    }).filter((x) => x.cas !== null);
  };

  Engine.K = K; Engine.util = { nn, avg, sum, divide, uniq };
  root.KPIEngine = Engine;
  if (typeof module !== 'undefined') module.exports = Engine;
})(typeof window !== 'undefined' ? window : globalThis);
