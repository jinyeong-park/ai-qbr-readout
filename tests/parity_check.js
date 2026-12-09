// Runs web/engine.js on a dataset and prints its results as JSON, for test_engine_parity.py.
const fs = require('fs'), path = require('path');
const QBR = require(path.join(__dirname, '..', 'web', 'engine.js'));
const [dir, asOf] = process.argv.slice(2);
const notesDir = path.join(dir, 'meeting_notes');
const notes = fs.existsSync(notesDir) ? fs.readdirSync(notesDir).filter(f => f.endsWith('.md')).sort()
  .map(f => [f, fs.readFileSync(path.join(notesDir, f), 'utf8')]) : [];
const r = QBR.run({trackerText: fs.readFileSync(path.join(dir, 'program_tracker.csv'), 'utf8'),
  kpiText: fs.readFileSync(path.join(dir, 'kpi_monthly.csv'), 'utf8'), notes, asOf});
process.stdout.write(JSON.stringify({facts: r.facts, findings: r.findings, narrative: r.narrative,
  aliases: r.aliases, masked: r.masked, unverified: QBR.unverified(r.narrative, r.facts)}));
