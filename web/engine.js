// QBR Readout engine: a browser port of src/qbr_readout (ingest → analyze → QA → report).
// Pure functions, no DOM. Mirrors the Python pipeline; parity is checked by test_parity.js.
const QBR = (() => {
  // ---------- CSV ----------
  function parseCSV(text) {
    text = String(text).replace(/^﻿/, '');
    const rows = []; let row = [], cell = '', q = false;
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (q) {
        if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; }
        else cell += c;
      } else if (c === '"') q = true;
      else if (c === ',') { row.push(cell); cell = ''; }
      else if (c === '\n' || c === '\r') {
        if (c === '\r' && text[i + 1] === '\n') i++;
        row.push(cell); rows.push(row); row = []; cell = '';
      } else cell += c;
    }
    if (cell !== '' || row.length) { row.push(cell); rows.push(row); }
    const nonEmpty = rows.filter(r => r.some(v => v.trim() !== ''));
    if (!nonEmpty.length) return {header: [], records: []};
    const header = nonEmpty[0].map(h => h.trim());
    const records = nonEmpty.slice(1).map(r => Object.fromEntries(header.map((h, i) => [h, (r[i] ?? '').trim()])));
    return {header, records};
  }

  // ---------- dates (UTC day numbers) ----------
  const MON = ['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'];
  const MONTH_ABBR = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  function mk(y, m, d) {
    const t = Date.UTC(y, m - 1, d), dt = new Date(t);
    if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== m - 1 || dt.getUTCDate() !== d) return null;
    return t / 86400000;
  }
  function monIdx(s) { const i = MON.indexOf(s.slice(0, 3).toLowerCase()); return i < 0 ? null : i + 1; }
  function parseDate(s) {
    if (!s) return null;
    let m;
    if ((m = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/))) return mk(+m[1], +m[2], +m[3]);
    if ((m = s.match(/^(\d{4})\/(\d{1,2})\/(\d{1,2})$/))) return mk(+m[1], +m[2], +m[3]);
    if ((m = s.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/))) return mk(+m[3], +m[1], +m[2]);
    if ((m = s.match(/^([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})$/))) { const mo = monIdx(m[1]); return mo ? mk(+m[3], mo, +m[2]) : null; }
    if ((m = s.match(/^(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})$/))) { const mo = monIdx(m[2]); return mo ? mk(+m[3], mo, +m[1]) : null; }
    return null;
  }
  function fmt(day) { const d = new Date(day * 86400000); return `${MONTH_ABBR[d.getUTCMonth()]} ${String(d.getUTCDate()).padStart(2, '0')}`; }
  function iso(day) { return new Date(day * 86400000).toISOString().slice(0, 10); }

  // ---------- ingest ----------
  const STATUS = {green:'Green', g:'Green', amber:'Amber', a:'Amber', yellow:'Amber', y:'Amber', red:'Red', r:'Red'};
  const TRACKER_REQUIRED = ['program_id','program','owner','milestone','planned_date','forecast_date','actual_date','reported_status'];
  const KPI_REQUIRED = ['month','program_id','kpi','unit','direction','target','actual'];
  const DATE_COLS = ['planned_date','forecast_date','actual_date'];

  function missingCols(header, required) { return required.filter(c => !header.includes(c)); }

  function loadTracker(text) {
    const {header, records} = parseCSV(text);
    const missing = missingCols(header, TRACKER_REQUIRED);
    if (missing.length) throw new Error(`Tracker is missing column(s): ${missing.join(', ')}`);
    return records.map((r, i) => {
      const row = {...r, source_row: i + 2, risk_note: r.risk_note ?? '', workstream: r.workstream ?? ''};
      row.reported_status_raw = r.reported_status;
      row.reported_status = STATUS[r.reported_status.toLowerCase()] ?? null;
      for (const c of DATE_COLS) { row[c + '_raw'] = r[c]; row[c] = parseDate(r[c]); }
      return row;
    });
  }
  const NUMRE = /^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$/;
  const toNum = s => (s && NUMRE.test(s)) ? Number(s) : null;
  function loadKpis(text) {
    if (!text) return [];
    const {header, records} = parseCSV(text);
    const missing = missingCols(header, KPI_REQUIRED);
    if (missing.length) throw new Error(`KPI file is missing column(s): ${missing.join(', ')}`);
    return records.map((r, i) => ({...r, source_row: i + 2, actual_raw: r.actual, target: toNum(r.target), actual: toNum(r.actual)}));
  }

  const NOTE_PATTERNS = [
    ['decision_needed', /^-\s*Decision needed:\s*(.+)$/i],
    ['decision', /^-\s*Decision:\s*(.+)$/i],
    ['action', /^-\s*Action:\s*(.+)$/i],
    ['blocker', /^-\s*Blocker:\s*(.+)$/i],
  ];
  function parseNotes(notes) {
    const items = [];
    for (const [name, text] of notes) {
      const dm = name.match(/(\d{4}-\d{2}-\d{2})/), date = dm ? dm[1] : '';
      for (let line of String(text).split(/\r?\n/)) {
        line = line.trim();
        for (const [kind, re] of NOTE_PATTERNS) {
          const m = line.match(re); if (!m) continue;
          const body = m[1].trim(), pid = body.match(/\b(P-\d{2})\b/);
          const owner = kind === 'action' && body.includes(' to ') ? body.split(' to ')[0].trim() : null;
          items.push({date, source: name, kind, program_id: pid ? pid[1] : null, text: body, owner});
          break;
        }
      }
    }
    return items;
  }

  // ---------- analyze ----------
  const RAG = {Green: 0, Amber: 1, Red: 2};
  function deriveSchedule(tracker, asOf, t = {amber: 0, red: 14}) {
    return tracker.map(r => {
      const {planned_date: p, forecast_date: f, actual_date: a} = r;
      const out = {...r};
      if (p == null) return Object.assign(out, {slip_days: null, derived_status: 'Unknown', evidence: 'Planned date missing or unreadable'});
      if (a != null) {
        const slip = a - p;
        return Object.assign(out, {slip_days: slip, derived_status: 'Complete',
          evidence: slip > 0 ? `Done ${fmt(a)}, ${slip} days late` : `Done ${fmt(a)}, on time`});
      }
      let expected = f != null ? f : p;
      if (p < asOf) expected = Math.max(expected, asOf);
      const slip = expected - p;
      const status = slip > t.red ? 'Red' : slip > t.amber ? 'Amber' : 'Green';
      const evidence = p < asOf ? `Open, ${asOf - p} days past planned ${fmt(p)}`
        : slip > 0 ? `Forecast ${fmt(expected)}, ${slip} days after planned ${fmt(p)}` : `On plan for ${fmt(p)}`;
      return Object.assign(out, {slip_days: slip, derived_status: status, evidence});
    });
  }
  const num = x => x == null ? null : (Number.isInteger(x) ? x : Math.round(x * 10) / 10);
  const cmp = (a, b) => a < b ? -1 : a > b ? 1 : 0;
  function dedupe(rows, keyFn) { const seen = new Set(); return rows.map(r => { const k = keyFn(r), d = seen.has(k); seen.add(k); return d; }); }

  function summarizeKpis(kpis) {
    const dup = dedupe(kpis, r => JSON.stringify([r.month, r.program_id, r.kpi]));
    const clean = kpis.filter((_, i) => !dup[i]);
    const groups = new Map();
    for (const r of clean) { const k = JSON.stringify([r.program_id, r.kpi]); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(r); }
    const keys = [...groups.keys()].sort((a, b) => { const [p1, k1] = JSON.parse(a), [p2, k2] = JSON.parse(b); return cmp(p1, p2) || cmp(k1, k2); });
    const rows = [];
    for (const k of keys) {
      const g = groups.get(k).slice().sort((a, b) => cmp(a.month, b.month));
      const rep = g.filter(r => r.actual != null);
      if (!rep.length) continue;
      const latest = rep[rep.length - 1], prior = rep.length > 1 ? rep[rep.length - 2] : null;
      const higher = latest.direction === 'higher_is_better';
      const met = higher ? latest.actual >= latest.target : latest.actual <= latest.target;
      let trend = 'n/a';
      if (prior) { const d = latest.actual - prior.actual; trend = d === 0 ? 'flat' : ((higher ? d > 0 : d < 0) ? 'improving' : 'worsening'); }
      rows.push({program_id: latest.program_id, kpi: latest.kpi, unit: latest.unit, month: latest.month,
        target: num(latest.target), actual: num(latest.actual), prior: prior ? num(prior.actual) : null,
        met: !!met, trend, latest_month_missing: latest.month !== g[g.length - 1].month, source_row: latest.source_row});
    }
    return rows;
  }

  // ---------- QA ----------
  const SEV = {High: 0, Medium: 1, Low: 2};
  function runChecks(schedule, kpis, notes) {
    const found = [];
    const add = (severity, check, program_id, detail, source, suggested_fix) => found.push({severity, check, program_id, detail, source, suggested_fix});
    const rawKey = r => JSON.stringify(Object.keys(r).filter(k => k !== 'source_row').sort().map(k => [k, r[k]]));
    const dup = dedupe(schedule, rawKey);
    schedule.forEach((r, i) => { if (dup[i]) add('Low', 'Duplicate row', r.program_id, 'Exact duplicate of an earlier tracker row', `program_tracker.csv row ${r.source_row}`, 'Dropped automatically; remove from the source tracker'); });
    const kdup = dedupe(kpis, r => JSON.stringify([r.month, r.program_id, r.kpi]));
    kpis.forEach((r, i) => { if (kdup[i]) add('Low', 'Duplicate row', r.program_id, `${r.kpi} for ${r.month} appears twice`, `kpi_monthly.csv row ${r.source_row}`, 'Dropped automatically; remove from the KPI file'); });

    const unique = schedule.filter((_, i) => !dup[i]);
    for (const r of unique) {
      const pid = r.program_id, row = `program_tracker.csv row ${r.source_row}`;
      if (!r.owner) add('High', 'Missing owner', pid, `'${r.program}' has no named owner`, row, 'Name an accountable owner before the review');
      for (const c of DATE_COLS) if (r[c + '_raw'] && r[c] == null) add('Medium', 'Unreadable date', pid, `${c} = '${r[c + '_raw']}' could not be parsed`, row, 'Use YYYY-MM-DD');
      if (r.reported_status_raw && r.reported_status == null) add('Medium', 'Unknown status', pid, `Status '${r.reported_status_raw}' is not Green/Amber/Red`, row, 'Use Green, Amber or Red');
      const rep = r.reported_status, der = r.derived_status;
      if (der in RAG && rep in RAG && RAG[der] > RAG[rep]) {
        const gap = RAG[der] - RAG[rep];
        add(gap >= 2 ? 'High' : 'Medium', 'Status mismatch', pid, `Reported ${rep}, but dates say ${der} (${r.evidence})`, row, `Confirm with the owner and report ${der}, or update the forecast date`);
      }
      if (der === 'Complete' && (r.slip_days || 0) > 0 && rep === 'Green')
        add('Medium', 'Late completion reported Green', pid, `Milestone finished ${r.slip_days} days late but stayed Green`, row, 'Note the slip and its cause in the readout');
    }
    kpis.forEach((r, i) => { if (!kdup[i] && r.actual == null && !r.actual_raw) add('Medium', 'Missing KPI value', r.program_id, `${r.kpi} has no actual for ${r.month}`, `kpi_monthly.csv row ${r.source_row}`, 'Get the value from the owner, or show the prior month'); });

    const statusBy = {}; unique.forEach(r => { statusBy[r.program_id] = r.reported_status; });
    const flagged = new Set();
    for (const it of notes) {
      if (it.kind === 'blocker' && it.program_id && statusBy[it.program_id] === 'Green') {
        const key = it.program_id + '|' + it.source;
        if (!flagged.has(key)) { flagged.add(key); add('Medium', 'Notes contradict tracker', it.program_id, `Blocker logged in notes while tracker says Green: "${it.text}"`, it.source, 'Check whether the blocker is resolved; if not, downgrade status'); }
      }
    }
    found.sort((a, b) => (SEV[a.severity] - SEV[b.severity]) || cmp(a.program_id, b.program_id) || cmp(a.check, b.check));
    return found.map((f, i) => ({id: `E-${String(i + 1).padStart(2, '0')}`, ...f}));
  }

  // ---------- report ----------
  function buildFacts(schedule, kpiSummary, notes, findings, asOf) {
    const seen = new Set(), programs = [];
    for (const r of schedule) {
      const k = JSON.stringify([r.program_id, r.milestone]); if (seen.has(k)) continue; seen.add(k);
      programs.push({id: r.program_id, program: r.program, owner: r.owner || 'UNASSIGNED', milestone: r.milestone,
        reported_status: r.reported_status || 'Unknown', derived_status: r.derived_status,
        slip_days: r.slip_days, evidence: r.evidence, risk_note: r.risk_note});
    }
    const top = programs.filter(p => p.derived_status === 'Red' || p.derived_status === 'Amber')
      .sort((a, b) => ((a.derived_status !== 'Red') - (b.derived_status !== 'Red')) || ((b.slip_days || 0) - (a.slip_days || 0)));
    const counts = {}; programs.forEach(p => { counts[p.derived_status] = (counts[p.derived_status] || 0) + 1; });
    const behind = programs.filter(p => (p.derived_status === 'Red' || p.derived_status === 'Amber') && p.reported_status === 'Green').map(p => p.id);
    const d = new Date(asOf * 86400000), month = d.getUTCMonth() + 1;
    return {
      as_of: iso(asOf), quarter: `Q${Math.floor((month - 1) / 3) + 1} ${d.getUTCFullYear()}`,
      status_counts: counts, reported_green_but_behind: {count: behind.length, ids: behind},
      programs, top_risks: top.slice(0, 5), kpis: kpiSummary,
      decisions_needed: notes.filter(n => n.kind === 'decision_needed'),
      decisions: notes.filter(n => n.kind === 'decision'),
      blockers: notes.filter(n => n.kind === 'blocker'),
      actions: notes.filter(n => n.kind === 'action'),
      open_findings: findings.filter(f => f.severity === 'High' || f.severity === 'Medium'),
    };
  }
  const cap = s => s ? s[0].toUpperCase() + s.slice(1) : s;
  function ruleNarrative(f) {
    const c = f.status_counts, total = Object.values(c).reduce((a, b) => a + b, 0);
    const headline = `${c.Complete || 0} of ${total} milestones are complete; ${c.Red || 0} are Red and ${c.Amber || 0} Amber based on actual dates.`;
    const summary = f.top_risks.filter(p => p.derived_status === 'Red').slice(0, 3)
      .map(p => `[${p.id}] ${p.program}: ${p.evidence[0].toLowerCase() + p.evidence.slice(1)}. Reported ${p.reported_status}.`);
    const b = f.reported_green_but_behind;
    if (b.count) summary.push(`${b.count} programs reported Green are behind plan: ${b.ids.map(i => `[${i}]`).join(', ')}.`);
    const asks = f.decisions_needed.map(n => cap(n.text));
    f.programs.filter(p => p.owner === 'UNASSIGNED').forEach(p => asks.push(`Name an owner for ${p.program} [${p.id}].`));
    return {headline, summary, asks: asks.slice(0, 3)};
  }
  const NUM = /(?<![\w-])\d+(?:\.\d+)?/g;
  function unverified(n, facts) {
    const allowed = new Set(JSON.stringify(facts).match(NUM) || []);
    const vals = Object.values(facts.status_counts);
    vals.forEach(v => allowed.add(String(v))); allowed.add(String(vals.reduce((a, b) => a + b, 0)));
    const text = [n.headline, ...n.summary, ...n.asks].join(' ').replace(/\[P-\d{2}\]|P-\d{2}/g, '');
    return [...new Set(text.match(NUM) || [])].filter(x => !allowed.has(x)).sort();
  }

  // ---------- governance ----------
  function aliases(facts) {
    const names = [...facts.programs.map(p => p.owner), ...facts.actions.map(a => a.owner || '')];
    const clean = [...new Set(names.map(n => (n || '').trim()).filter(n => n && n !== 'UNASSIGNED'))]
      .sort((a, b) => cmp(a.toLowerCase(), b.toLowerCase()));
    const label = i => { let s = '', n = i + 1; while (n) { const r = (n - 1) % 26; s = String.fromCharCode(65 + r) + s; n = Math.floor((n - 1) / 26); } return s; };
    return Object.fromEntries(clean.map((n, i) => [n, `Owner ${label(i)}`]));
  }
  function mask(obj, map) {
    const keys = Object.keys(map).sort((a, b) => b.length - a.length);
    const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const sub = s => keys.reduce((t, k) => t.replace(new RegExp(`\\b${esc(k)}\\b`, 'g'), map[k]), s);
    const walk = o => typeof o === 'string' ? sub(o) : Array.isArray(o) ? o.map(walk) : (o && typeof o === 'object') ? Object.fromEntries(Object.entries(o).map(([k, v]) => [k, walk(v)])) : o;
    return walk(obj);
  }

  // ---------- markdown readout ----------
  function readoutMd(f, n, findings, review = {}, runId = '', source = 'Rule-based (in-browser)') {
    const L = [];
    const bad = unverified(n, f);
    L.push(`# ${f.quarter} QBR Readout: Program Portfolio`, '');
    L.push(`**As of ${f.as_of}** · Status: ${review.approved ? `**Approved by ${review.reviewer || 'reviewer'}**` : '**DRAFT (not yet reviewed)**'} · Narrative: ${source}`, '');
    L.push('## Headline', n.headline, '', ...n.summary.map(s => `- ${s}`), '');
    L.push('## Decisions and help needed', ...(n.asks.length ? n.asks.map((a, i) => `${i + 1}. ${a}`) : ['None this quarter.']), '');
    L.push('## Portfolio health', '| Status | Milestones |', '|---|---|', ...Object.entries(f.status_counts).map(([k, v]) => `| ${k} | ${v} |`), '');
    L.push('## Program status', '| ID | Program | Owner | Milestone | Reported | Actual (from dates) | Evidence |', '|---|---|---|---|---|---|---|');
    f.programs.forEach(p => { const off = (p.derived_status === 'Red' || p.derived_status === 'Amber') && p.reported_status !== p.derived_status;
      L.push(`| ${p.id} | ${p.program} | ${p.owner} | ${p.milestone} | ${p.reported_status} | ${off ? `**${p.derived_status}**` : p.derived_status} | ${p.evidence} |`); });
    L.push('', '## Top risks', ...(f.top_risks.length ? f.top_risks.map(p => `- **[${p.id}] ${p.program}** (${p.derived_status}): ${p.evidence}.${p.risk_note ? ` ${p.risk_note}.` : ''}`) : ['- No open risks.']), '');
    if (f.kpis.length) {
      L.push('## KPIs (latest reported month)', '| ID | KPI | Month | Target | Actual | Prior | Met? | Trend |', '|---|---|---|---|---|---|---|---|');
      f.kpis.forEach(k => L.push(`| ${k.program_id} | ${k.kpi} | ${k.month}${k.latest_month_missing ? ' ⚠️ latest missing' : ''} | ${k.target} ${k.unit} | ${k.actual} ${k.unit} | ${k.prior ?? '–'} | ${k.met ? 'Yes' : 'No'} | ${k.trend} |`));
      L.push('');
    }
    if (f.actions.length) L.push('## Open actions (from meeting notes)', ...f.actions.map(a => `- ${a.date}: ${a.text}`), '');
    L.push('---', '## Review log', `*Intended use: ${INTENDED_USE}*`, '', `Run \`${runId}\` · Narrative: ${source}`, '');
    L.push(bad.length ? `⚠️ **Numbers in the narrative not found in the source data: ${bad.join(', ')}.** Check before sending.` : '✅ Every number in the narrative matches the source data.', '');
    L.push(`Data quality findings (${findings.length}):`);
    findings.forEach(x => L.push(`- ${x.id} · ${x.severity} · ${x.check} · ${x.program_id}: ${x.detail} (${x.source})${review.notes && review.notes[x.id] ? ` → Reviewer: ${review.notes[x.id]}` : ''}`));
    return L.join('\n') + '\n';
  }
  const INTENDED_USE = 'Summarize program and milestone status for leadership review. Not for evaluating, ranking or making decisions about individual people.';

  // ---------- run ----------
  function run({trackerText, kpiText = '', notes = [], asOf}) {
    const asOfDay = typeof asOf === 'number' ? asOf : parseDate(asOf);
    if (asOfDay == null) throw new Error('Report date is not a valid date');
    const tracker = loadTracker(trackerText);
    if (!tracker.length) throw new Error('Tracker has no data rows');
    const kpiRaw = loadKpis(kpiText);
    const noteItems = parseNotes(notes);
    const schedule = deriveSchedule(tracker, asOfDay);
    const findings = runChecks(schedule, kpiRaw, noteItems);
    const kpiSummary = summarizeKpis(kpiRaw);
    const facts = buildFacts(schedule, kpiSummary, noteItems, findings, asOfDay);
    const narrative = ruleNarrative(facts);
    const al = aliases(facts);
    const payload = {quarter: facts.quarter, as_of: facts.as_of, status_counts: facts.status_counts,
      reported_green_but_behind: facts.reported_green_but_behind, programs: facts.programs, kpis: facts.kpis,
      decisions_needed: facts.decisions_needed.map(({source, ...x}) => x), blockers: facts.blockers.map(({source, ...x}) => x)};
    return {tracker, kpiRaw, notes: noteItems, schedule, findings, facts, narrative, aliases: al, masked: mask(payload, al)};
  }

  return {parseCSV, parseDate, run, unverified, readoutMd, mask, aliases, INTENDED_USE, TRACKER_REQUIRED, KPI_REQUIRED};
})();
if (typeof module !== 'undefined') module.exports = QBR;
