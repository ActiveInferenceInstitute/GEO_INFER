#!/usr/bin/env node
'use strict';

// Run with node check_homeward_math.cjs path/to/dashboard.html [...]
// Evaluate only the checkout's calculator. The dashboards supply inert JSON.
const { readFileSync } = require('node:fs');
const { basename, dirname, resolve, join } = require('node:path');
const { createHash } = require('node:crypto');
const { runInNewContext } = require('node:vm');
const sha256 = (bytes) => createHash('sha256').update(bytes).digest('hex');
const source = readFileSync(join(__dirname, 'homeward_math.js'), 'utf8');
const calculate = runInNewContext(source + '\nmodelCalculation', {}, { filename: 'homeward_math.js' });
const metrics = [
  'prior',
  'posterior',
  'freeEnergy',
  'entropy',
  'terms',
  'nextPrior',
  'nextFrame',
  'identityGap',
  'backend',
  'policy',
];
const tolerances = Object.fromEntries(
  metrics.map((name) => [name, name === 'backend' ? '<1e-5' : name === 'policy' ? '<=1e-5' : '<=1e-10']),
);
const summary = () => ({
  runs: 0,
  frames: 0,
  tied_forecasts: 0,
  max_absolute_error: Object.fromEntries(metrics.map((name) => [name, null])),
});
let context = 'inputs';
function check(ok, message) {
  if (!ok) throw Error(message);
}
function array(x, n, key) {
  check(Array.isArray(x) && x.length === n, 'invalid length for ' + key);
}
function vector(x, n, key, distribution = true) {
  array(x, n, key);
  check(x.every(Number.isFinite), 'non-numeric ' + key);
  if (distribution)
    check(
      x.every((p) => p >= 0 && p <= 1 + 1e-10) && Math.abs(x.reduce((a, b) => a + b, 0) - 1) <= 1e-5,
      'invalid distribution for ' + key,
    );
}
function record(stats, key, value) {
  if (value !== null) stats.max_absolute_error[key] = Math.max(stats.max_absolute_error[key] ?? 0, value);
}
function checkRun(stats, model, steps, cells, label) {
  const count = steps?.count;
  check(Number.isSafeInteger(count) && count > 0, 'no frames');
  const { A, B, C, D, E } = model.values;
  const actions = E.length,
    cues = C.length;
  check(cells > 0 && cues > 0 && actions > 0, 'empty model');
  vector(C, cues, 'C', false);
  vector(D, cells, 'D');
  vector(E, actions, 'E');
  array(A, cues, 'A');
  array(B, cells, 'B');
  for (const row of A) vector(row, cells, 'A row', false);
  for (const row of B) {
    array(row, cells, 'B row');
    for (const entry of row) vector(entry, actions, 'B entry', false);
  }
  for (let j = 0; j < cells; j++) {
    vector(
      A.map((row) => row[j]),
      cues,
      'A column',
    );
    for (let a = 0; a < actions; a++)
      vector(
        B.map((row) => row[j][a]),
        cells,
        'B column',
      );
  }
  for (const name of [
    'action',
    'observation',
    'policies',
    'prior',
    'posterior',
    'next_prior',
    'backend_scores',
    'identity_gap',
    'posterior_entropy',
    'free_energy',
  ])
    array(steps[name], count, name);
  for (let t = 0; t < count; t++) {
    context = label + ' step ' + t;
    const a = steps.action[t],
      cue = steps.observation[t];
    check(Number.isInteger(a) && a >= 0 && a < actions, 'invalid action');
    check(Number.isInteger(cue) && cue >= 0 && cue < cues, 'invalid cue');
    for (const name of ['prior', 'posterior', 'next_prior']) vector(steps[name][t], cells, name);
    for (const name of ['identity_gap', 'posterior_entropy', 'free_energy'])
      check(Number.isFinite(steps[name][t]), 'non-numeric ' + name);
    vector(steps.backend_scores[t], actions, 'backend scores', false);
    const policies = steps.policies[t];
    array(policies, actions, 'policies');
    for (const key of ['risk', 'ambiguity', 'efe', 'epistemic_value', 'pragmatic_cost', 'probability'])
      vector(
        policies.map((p) => p[key]),
        actions,
        key,
        key === 'probability',
      );
    const probabilities = policies.map((p) => p.probability);
    check(a === probabilities.indexOf(Math.max(...probabilities)), 'action disagrees with recorded policy');
    const result = calculate(model.values, steps, t);
    for (const key of metrics) {
      const x = result.errors[key];
      if (key === 'nextFrame' && t === count - 1) {
        check(x === null, 'unexpected next frame');
        continue;
      }
      check(
        Number.isFinite(x) &&
          x >= 0 &&
          (key === 'backend' ? x < 1e-5 : key === 'policy' ? x <= 1e-5 : x <= 1e-10),
        key + ' discrepancy ' + x + ' must be ' + tolerances[key],
      );
      record(stats, key, x);
    }
    check(result.agrees === true && result.selected === a && result.cue === cue, 'reconstruction disagrees');
    const forecast = result.policies[a].states;
    vector(forecast, cells, 'forecast');
    const peak = Math.max(...forecast);
    if (forecast.filter((p) => p === peak).length > 1) stats.tied_forecasts++;
    stats.frames++;
  }
  stats.runs++;
}
function inspect(path) {
  const set = basename(dirname(path));
  context = set;
  const bytes = readFileSync(path);
  const html = bytes.toString('utf8');
  const marker = 'id="homeward-data">';
  const start = html.indexOf(marker),
    end = html.indexOf('</script>', start + marker.length);
  check(
    start >= 0 && start === html.lastIndexOf(marker) && end > start,
    'missing or duplicate dashboard data',
  );
  check(html.includes(source.trim()), 'dashboard does not embed the current calculator');
  const data = JSON.parse(html.slice(start + marker.length, end));
  const reference = data.kind === 'reference';
  check(reference || ['experiment', 'study'].includes(data.kind), 'unknown dashboard kind');
  const runs = reference ? [data] : data.experiments;
  check(Array.isArray(runs) && runs.length > 0, 'empty or absent runs');
  check(/^[a-f0-9]{64}$/.test(data.viewer_sha256), 'missing viewer fingerprint');
  const stats = {
    set,
    dashboard_sha256: sha256(bytes),
    viewer_template_sha256: data.viewer_sha256,
    ...summary(),
  };
  const expected = new Set();
  if (!reference) {
    for (const c of data.design.cases)
      for (const seed of data.design.run.seeds)
        expected.add(JSON.stringify([c.name, c.agent, c.process, seed]));
    check(expected.size === runs.length && data.analysis.trajectories === runs.length, 'run count mismatch');
  }
  for (const [i, run] of runs.entries()) {
    context = set + ' run ' + i;
    if (!reference) {
      check(
        expected.delete(JSON.stringify([run.name, run.agent, run.process, run.seed])),
        'unexpected or duplicate run',
      );
      check(run.steps.count === data.design.run.steps, 'incorrect horizon');
      check(data.models[run.process]?.values, 'missing environment');
    }
    checkRun(
      stats,
      reference ? data.model : data.models[run.agent],
      run.steps,
      data.network.cells.length,
      context,
    );
  }
  context = set;
  check(
    !expected.size && (reference || stats.frames === data.analysis.observations),
    'missing runs or frames',
  );
  return stats;
}
try {
  const paths = process.argv.slice(2).map((path) => resolve(path));
  check(
    paths.length > 0 && new Set(paths).size === paths.length,
    'supply one or more distinct dashboard paths',
  );
  const sets = paths.map(inspect);
  const overall = summary();
  for (const stats of sets) {
    for (const key of ['runs', 'frames', 'tied_forecasts']) overall[key] += stats[key];
    for (const key of metrics) record(overall, key, stats.max_absolute_error[key]);
  }
  console.log(
    JSON.stringify({ ok: true, calculator_sha256: sha256(source), tolerances, sets, overall }, null, 2),
  );
} catch (error) {
  const message = error.code || (error instanceof SyntaxError ? 'invalid JSON' : error.message);
  console.log(JSON.stringify({ ok: false, context, error: message }));
  process.exitCode = 1;
}
