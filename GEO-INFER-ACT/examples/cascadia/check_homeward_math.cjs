#!/usr/bin/env node
'use strict';

// Run with node check_homeward_math.cjs [--all-cues] path/to/dashboard.html [...]
// Evaluate only the checkout's calculator. The dashboards supply inert JSON.
const { readFileSync } = require('node:fs');
const { basename, dirname, resolve, join } = require('node:path');
const { createHash } = require('node:crypto');
const { runInNewContext } = require('node:vm');
const sha256 = (bytes) => createHash('sha256').update(bytes).digest('hex');
const source = readFileSync(join(__dirname, 'homeward_math.js'), 'utf8');
const allCues = process.argv[2] === '--all-cues';
const { modelCalculation: calculate, cueInference } = runInNewContext(
  source + '\n({modelCalculation,cueInference})',
  {},
  { filename: 'homeward_math.js' },
);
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
const counters = [
  'runs',
  'frames',
  'environment_observations',
  'environment_moves',
  'agent_zero_likelihood_at_true_cell',
  'tied_priors',
  'tied_posteriors',
  'tied_forecasts',
  ...(allCues ? ['supported_cues', 'zero_evidence_cues'] : []),
];
const summary = () => ({
  ...Object.fromEntries(counters.map((key) => [key, 0])),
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
function tied(row) {
  const peak = Math.max(...row);
  return row.indexOf(peak) !== row.lastIndexOf(peak);
}
function checkLaws({ A, B }, cells, cues, actions, owner) {
  // Homeward's declared laws are dyadic. Their columns must sum exactly to one.
  function column(values, key) {
    check(
      values.every((p) => p >= 0 && p <= 1) && values.reduce((a, b) => a + b, 0) === 1,
      'invalid distribution for ' + owner + ' ' + key,
    );
  }
  array(A, cues, owner + ' A');
  array(B, cells, owner + ' B');
  for (const row of A) vector(row, cells, owner + ' A row', false);
  for (const row of B) {
    array(row, cells, owner + ' B row');
    for (const entry of row) vector(entry, actions, owner + ' B entry', false);
  }
  for (let j = 0; j < cells; j++) {
    column(
      A.map((row) => row[j]),
      'A column ' + j,
    );
    for (let a = 0; a < actions; a++)
      column(
        B.map((row) => row[j][a]),
        'B column ' + j + ', action ' + a,
      );
  }
}
// Integrating over every possible observation must recover the same prior.
// Include zero-evidence rows, for which there is no conditional distribution.
function checkAlternatives(stats, values, prior) {
  const recovered = prior.map(() => 0);
  let total = 0;
  for (const [cue, row] of values.A.entries()) {
    const z = row.reduce((s, p, i) => s + p * prior[i], 0);
    const frame = cueInference(values, prior, cue);
    if (z === 0) {
      check(frame === null, 'unexpected posterior for impossible cue ' + cue);
      stats.zero_evidence_cues++;
      continue;
    }
    check(frame && frame.evidence === z, 'incorrect evidence for cue ' + cue);
    const { posterior, policies, freeEnergy, complexity, inaccuracy } = frame;
    vector(posterior, prior.length, 'posterior for cue ' + cue);
    vector(
      policies.map((p) => p.probability),
      values.E.length,
      'policy for cue ' + cue,
    );
    check(Math.abs(freeEnergy - complexity - inaccuracy) <= 1e-10, 'F decomposition for cue ' + cue);
    for (const p of policies)
      check(Math.abs(p.efe - p.cost + p.gain) <= 1e-10, 'G decomposition for cue ' + cue);
    posterior.forEach((q, i) => {
      check(Math.abs(z * q - row[i] * prior[i]) <= 1e-10, 'incorrect joint for cue ' + cue);
      recovered[i] += z * q;
    });
    total += z;
    stats.supported_cues++;
  }
  check(Math.abs(total - 1) <= 1e-10, 'cue probabilities do not sum to one');
  check(
    recovered.every((p, i) => Math.abs(p - prior[i]) <= 1e-10),
    'weighted posteriors do not recover prior',
  );
}
function checkRun(stats, model, environment, steps, network, startCell, label) {
  const cells = network.length;
  const count = steps?.count;
  check(Number.isSafeInteger(count) && count > 0, 'no frames');
  const { A, C, D, E } = model.values;
  const actions = E.length,
    cues = C.length;
  check(cells > 0 && cues > 0 && actions > 0, 'empty model');
  vector(C, cues, 'C', false);
  vector(D, cells, 'D');
  vector(E, actions, 'E');
  checkLaws(model.values, cells, cues, actions, 'agent');
  const world = environment.values;
  if (environment !== model) checkLaws(world, cells, cues, actions, 'environment');
  for (const name of [
    'true_state',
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
    const current = steps.true_state[t];
    check(Number.isInteger(current) && current >= 0 && current < cells, 'invalid true state');
    if (t === 0)
      check(
        typeof startCell === 'string' && network[current].cell === startCell,
        'inconsistent starting cell',
      );
    // The environment samples the cue and the realized transition. A mismatched
    // agent may assign zero likelihood at the true cell and still update elsewhere.
    check(world.A[cue][current] > 0, 'observation has zero support under environment A');
    stats.environment_observations++;
    if (A[cue][current] === 0) stats.agent_zero_likelihood_at_true_cell++;
    if (t > 0) {
      const from = steps.true_state[t - 1],
        action = steps.action[t - 1];
      check(world.B[current][from][action] > 0, 'incoming move has zero support under environment B');
      stats.environment_moves++;
    }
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
    if (tied(steps.prior[t])) stats.tied_priors++;
    if (tied(steps.posterior[t])) stats.tied_posteriors++;
    if (tied(forecast)) stats.tied_forecasts++;
    if (allCues) checkAlternatives(stats, model.values, steps.prior[t]);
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
      check(data.models[run.agent]?.values, 'missing agent');
      check(data.models[run.process]?.values, 'missing environment');
    }
    checkRun(
      stats,
      reference ? data.model : data.models[run.agent],
      reference ? data.model : data.models[run.process],
      run.steps,
      data.network.cells,
      run.events.start_cell,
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
  const paths = process.argv.slice(allCues ? 3 : 2).map((path) => resolve(path));
  check(
    paths.length > 0 && new Set(paths).size === paths.length,
    'supply one or more distinct dashboard paths',
  );
  const sets = paths.map(inspect);
  const overall = summary();
  for (const stats of sets) {
    for (const key of counters) overall[key] += stats[key];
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
