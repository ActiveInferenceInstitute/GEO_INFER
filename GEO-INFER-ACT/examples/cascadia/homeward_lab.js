/* Comparison and experiment design are offline. Only the local app injects a session. */
function saveFile(name, data, type) {
  const url = URL.createObjectURL(new Blob([data], { type }));
  const link = h('a', { href: url, download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
const runs = (
  D.experiments || [
    {
      ...D,
      name: D.events.reference.comparable ? 'reference run' : 'recorded run',
      seed: D.events.process_seed,
    },
  ]
)
  .map((r) => ({
    group: D.experiments ? 'Experiment' : 'Current',
    name: r.name,
    seed: r.seed,
    distance: r.events.process_to_home ?? (r.events.process_to_home === null ? null : r.events.start_to_home),
    agent: r.agent,
    process: r.process,
    observation: r.steps.observation,
    truth: r.steps.true_state,
    posterior: r.steps.posterior,
    action: r.steps.action,
  }))
  .concat(D.comparisons || []);
const titleOf = (r) => r.group + ' · ' + r.name.replaceAll('_', ' ') + ' · seed ' + r.seed;
const rate = (r) => r.truth.indexOf(home);
const pair = () => ['left', 'right'].map((id) => runs[$(id).value]);
function refreshPair() {
  const [a, b] = pair(),
    slider = $('compare-step');
  slider.max = Math.min(a.truth.length, b.truth.length) - 1;
  const t = Number(slider.value);
  $('compare-out').textContent = t + ' · ' + hrs(t);
  const insight = ['left', 'right'].map((id, i) => {
    const run = i ? b : a,
      m = run.posterior[t],
      p = m[home],
      v = run.truth[t];
    const entropy = -m.reduce((a, x) => a + (x > 0 ? x * Math.log(x) : 0), 0);
    atlas($(id + '-svg'), m, run.truth, t);
    const law = run.process ? D.models[run.process].values : null;
    const expectation = run.agent ? D.models[run.agent].values : null;
    const odds = (mat) => pct(mat.B[v][v][run.action[t]]);
    const cueChance = (mat) => pct(mat.A[run.observation[t]][v]);
    $(id + '-text').textContent =
      cells[v].label +
      ' #' +
      v +
      ' · ' +
      actions[run.action[t]] +
      ' · home ' +
      pct(p) +
      ' · entropy ' +
      nf(entropy, 2) +
      ' nats. ' +
      (run.agent ? 'Agent ' + run.agent + ' · environment ' + run.process + '. ' : '') +
      (law
        ? 'At the true cell, cue chance ' +
          cueChance(expectation) +
          ' vs ' +
          cueChance(law) +
          ' and stay chance ' +
          odds(expectation) +
          ' vs ' +
          odds(law) +
          ' (agent vs environment). '
        : '') +
      (run.distance === null
        ? 'Home is unreachable from the starting cell.'
        : rate(run) < 0
          ? 'No arrival observed by step ' + (run.truth.length - 1) + '.'
          : 'First arrival at step ' + rate(run) + '.');
    return p;
  });
  const distance = a.truth.slice(0, t + 1).filter((x, i) => x !== b.truth[i]).length;
  const diff = rate(a) >= 0 && rate(b) >= 0 ? ' Arrival difference ' + hrs(rate(b) - rate(a)) + '.' : '';
  $('delta').textContent =
    'Right minus left · ' +
    nf(100 * (insight[1] - insight[0]), 2) +
    ' percentage points on home. ' +
    'Different cells at ' +
    distance +
    ' of ' +
    (t + 1) +
    ' observations so far.' +
    diff +
    (a.seed === b.seed ? ' Matched seeds.' : ' Different seeds.') +
    (a.truth.length === b.truth.length ? '' : ' Replay ends at their last shared observation.');
}
function compareSetup() {
  const sides = document.querySelector('.sides');
  for (const id of ['left', 'right']) {
    const select = h(
      'select',
      { id },
      runs.map((r, i) => h('option', { value: i }, titleOf(r))),
    );
    sides.append(
      h(
        'div',
        {},
        h('label', {}, id === 'left' ? 'First trajectory' : 'Second trajectory', select),
        s('svg', { id: id + '-svg', role: 'img' }),
        h('p', { id: id + '-text' }),
      ),
    );
    select.onchange = refreshPair;
  }
  const alt = runs.findIndex(
    (r) => r.group === 'Study' && r.name === 'uninformative_odor' && r.seed === runs[0].seed,
  );
  const selected = D.experiments?.[selection] ? selection : 0;
  $('left').selectedIndex = selected;
  const matched = runs.findIndex(
    (r) => r.group === 'Experiment' && r.seed === runs[selected].seed && r.name !== runs[selected].name,
  );
  $('right').selectedIndex =
    matched !== -1
      ? matched
      : D.experiments?.length > 1
        ? selected === 0
          ? 1
          : 0
        : alt > 0
          ? alt
          : Math.min(1, runs.length - 1);
  $('swap').onclick = () => {
    [$('left').value, $('right').value] = [$('right').value, $('left').value];
    refreshPair();
  };
  $('compare-step').oninput = refreshPair;
  const groups = new Map();
  const csv = [
    [
      'edition',
      'case',
      'seed',
      'observations',
      'status',
      'horizon_hours',
      'arrival_step',
      'arrival_hours',
      'final_home_probability',
      ...actions,
    ],
  ];
  for (const r of runs) {
    const key = r.group + ' · ' + r.name.replaceAll('_', ' ');
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(r);
    csv.push([
      r.group,
      r.name,
      r.seed,
      r.truth.length,
      r.distance === null ? 'unreachable' : rate(r) < 0 ? 'censored' : 'arrived',
      (r.truth.length - 1) * hours,
      rate(r) < 0 ? '' : rate(r),
      rate(r) < 0 ? '' : rate(r) * hours,
      r.posterior.at(-1)[home],
      ...actions.map((_, i) => r.action.filter((a) => a === i).length),
    ]);
  }
  const table = h(
    'table',
    { class: 'tbl' },
    h(
      'thead',
      {},
      h(
        'tr',
        {},
        [
          'Condition',
          'Arrived',
          'Horizon (h)',
          'Unreachable',
          'Mean hours among arrivals',
          'Mean final home belief',
          ...actions,
        ].map((x) => h('th', { scope: 'col' }, x)),
      ),
    ),
  );
  const tbody = h('tbody', {});
  for (const [key, group] of groups) {
    const arrived = group.filter((r) => rate(r) >= 0);
    const moves = group.flatMap((r) => r.action);
    const avg = group.reduce((n, r) => n + r.posterior.at(-1)[home], 0) / group.length;
    tbody.append(
      h(
        'tr',
        {},
        [
          key,
          arrived.length + ' / ' + group.length,
          (group[0].truth.length - 1) * hours,
          group.filter((r) => r.distance === null).length,
          arrived.length ? nf((arrived.reduce((n, r) => n + rate(r), 0) * hours) / arrived.length, 1) : '—',
          pct(avg),
          ...actions.map((_, i) => pct(moves.filter((a) => a === i).length / moves.length)),
        ].map((x) => h('td', {}, x)),
      ),
    );
  }
  table.append(tbody);
  $('aggregate').append(table);
  if (D.history_error)
    $('aggregate').prepend(h('p', {}, 'Historical comparison unavailable. ' + D.history_error));
  $('csv').onclick = () =>
    saveFile('homeward-comparison.csv', csv.map((row) => row.join(',')).join('\n') + '\n', 'text/csv');
  if (D.experiments) {
    const sel = h(
      'select',
      { 'aria-label': 'Active trajectory' },
      D.experiments.map((r, i) => h('option', { value: i }, titleOf(runs[i]))),
    );
    sel.value = D.experiments[selection] ? selection : 0;
    sel.onchange = () => {
      const url = new URL(location.href);
      url.searchParams.set('trace', sel.value);
      const view = location.hash.slice(1).split('/')[0] || 'map';
      const key = view === 'calculations' ? modelState.key : view === 'whatif' ? modelState.previewCue : null;
      url.hash = viewLink(view, state.step, key);
      location.href = url.href;
    };
    const item = D.experiments[Number(sel.value)];
    $('experiment-select').append(
      sel,
      h('a', { href: D.kind === 'study' ? 'study.json' : 'experiment.json', download: '' }, 'Design JSON'),
      location.protocol === 'file:'
        ? ''
        : h('a', { href: 'experiment.zip', download: 'experiment.zip' }, 'Full bundle'),
      h('p', { class: 'hint' }, 'Agent · ' + item.agent + '   /   Environment · ' + item.process),
    );
  }
  const proof = h(
    'details',
    {},
    h('summary', {}, 'Simulation provenance, viewer and historical archive hashes'),
    h(
      'pre',
      {},
      JSON.stringify(
        {
          simulation: D.provenance.reproduction || null,
          viewerTemplateSHA256: D.viewer_sha256,
          archives: D.archives || null,
        },
        null,
        2,
      ),
    ),
  );
  $('verdict').append(proof);
}
const schema = 'geo-infer-act/homeward-experiment/1';
const studySchema = 'geo-infer-act/homeward-study/1';
const presets = ['reference', 'uniform_habit', 'uninformative_odor'];
const habitat = ['Marine', 'Estuary', 'River', 'Creek'],
  odor = ['None', 'Faint', 'Strong'];
const parameters = [
  [
    'habitat_likelihood',
    'Habitat cues',
    habitat,
    [
      [48, 16, 0, 0],
      [8, 48, 8, 0],
      [0, 8, 48, 8],
      [0, 0, 16, 48],
    ],
  ],
  [
    'odor_likelihood',
    'Odor cues',
    odor,
    [
      [56, 8, 0],
      [8, 48, 8],
      [0, 8, 56],
    ],
  ],
  ['movement', 'Movement', ['Hold drift', 'Downstream', 'Upstream', 'Turn'], [[16, 48, 32, 32]]],
  ['habit', 'Habit', actions, [[8, 8, 32, 16]]],
  ['preferences', 'Preferences', ['No odor', 'Faint', 'Strong', 'Home'], [[-2, 1, 2, 4]]],
];
const movement = ['hold_drift', 'downstream_move', 'upstream_move', 'turn_move'];
let imported = null,
  design = null,
  busy = null;
function fieldGroups() {
  for (const [key, title, labels, rows] of parameters) {
    const field = h('fieldset', {}, h('legend', {}, title));
    rows.forEach((row, i) => {
      if (rows.length > 1) field.append(h('strong', {}, 'Actual · ' + labels[i]));
      const group = h('div', { class: 'fields' });
      row.forEach((v, j) =>
        group.append(
          h(
            'label',
            {},
            labels[j],
            h('input', {
              type: 'number',
              value: v,
              'aria-label': title + ' ' + (rows.length > 1 ? labels[i] + ' to ' : '') + labels[j],
              id: key + i + '_' + j,
              min: key === 'preferences' ? -8 : key === 'habit' ? 1 : 0,
              max: key === 'preferences' ? 8 : 64,
              step: key === 'preferences' ? 0.25 : 1,
              required: '',
            }),
          ),
        ),
      );
      field.append(group, h('output', { id: key + i }));
    });
    $('parameters').append(field);
  }
}
function readSettings() {
  const settings = {},
    errors = [],
    changes = [];
  for (const [key, title, labels, rows] of parameters) {
    const data = rows.map((row, i) => {
      const values = row.map((v, j) => {
        const input = $(key + i + '_' + j),
          value = Number(input.value);
        if (!input.validity.valid) errors.push(title + ' · check ' + labels[j] + ' bounds.');
        input.classList.toggle('changed', value !== v);
        if (value !== v)
          changes.push(
            title + ' ' + (rows.length > 1 ? labels[i] + ' → ' : '') + labels[j] + ' ' + v + ' → ' + value,
          );
        return value;
      });
      if (key !== 'preferences' && key !== 'movement') {
        const sum = values.reduce((a, b) => a + b, 0),
          node = $(key + i);
        node.textContent = sum + ' / 64';
        node.classList.toggle('invalid', sum !== 64);
        if (sum !== 64) errors.push(title + ' row ' + (i + 1) + ' must total 64.');
      }
      return key === 'preferences' ? values : values.map((v) => v + '/64');
    });
    if (key === 'preferences') {
      settings.odor_preference = data[0].slice(0, 3);
      settings.home_preference = data[0][3];
    } else if (key === 'movement') movement.forEach((k, i) => (settings[k] = data[0][i]));
    else settings[key] = rows.length === 1 ? data[0] : data;
  }
  $('changes').textContent = changes.length
    ? 'Changes from reference · ' + changes.join(', ')
    : 'All settings match the reference.';
  if (errors.length) throw Error(errors.join(' '));
  return settings;
}
function fromForm() {
  const preset = $('preset').value;
  $('changes').textContent = '';
  $('custom').hidden = preset !== 'custom';
  const names =
    preset === 'study'
      ? presets
      : preset === 'matrix'
        ? ['reference', 'uninformative_odor']
        : preset === 'custom' && $('pair').value !== 'both'
          ? ['reference', 'custom']
          : [preset];
  const models = names.map((name) =>
    name === 'custom' ? { name, preset: name, parameters: readSettings() } : { name, preset: name },
  );
  const cases = names.map((name) => ({ name: 'matched_' + name, agent: name, process: name }));
  if (preset === 'matrix' || (names.includes('custom') && names.length === 2)) {
    const other = names[1];
    if (preset === 'custom' && $('pair').value !== 'grid') cases.pop();
    if (preset === 'matrix' || $('pair').value !== 'process')
      cases.push({ name: other + '_agent', agent: other, process: 'reference' });
    if (preset === 'matrix' || $('pair').value !== 'agent')
      cases.push({ name: other + '_environment', agent: 'reference', process: other });
  }
  const raw = $('seeds')
    .value.split(',')
    .map((x) => x.trim());
  if (raw.some((x) => !/^\d+$/.test(x))) throw Error('Enter comma-separated whole-number seeds.');
  return {
    schema_version: schema,
    models,
    cases,
    run: {
      steps: $('horizon').valueAsNumber,
      seeds: raw.map(Number),
      agent_seed: $('agent-seed').valueAsNumber,
    },
  };
}
function validate(d) {
  const reject = (msg) => {
    throw Error(msg);
  };
  const integer = (x, min, max) => Number.isInteger(x) && x >= min && x <= max;
  const keys = (obj, list) =>
    obj && typeof obj === 'object' && !Array.isArray(obj) && Object.keys(obj).every((k) => list.includes(k));
  if ('run' in d && !d.run) reject('Invalid run settings.');
  const name = (x) => typeof x === 'string' && /^[a-z][a-z0-9_]{0,63}$/.test(x);
  if (
    !keys(d, [
      'schema_version',
      'models',
      'cases',
      'run',
      ...(d.schema_version === studySchema ? ['batch_size'] : []),
    ]) ||
    ![schema, studySchema].includes(d.schema_version) ||
    !Array.isArray(d.models) ||
    !Array.isArray(d.cases) ||
    !integer(d.models.length, 1, 8) ||
    !integer(d.cases.length, 1, 64)
  )
    reject('Use the Homeward schema with 1–8 models and 1–64 cases.');
  if (!keys(d.run || {}, ['steps', 'seeds', 'agent_seed'])) reject('Unexpected run fields.');
  const run = { steps: 48, seeds: [7], agent_seed: 0, ...d.run };
  if (!integer(run.steps, 1, 512) || !integer(run.agent_seed, 0, 4294966783))
    reject('Use 1–512 observations and a valid agent seed.');
  const seeds = run.seeds;
  if (
    !Array.isArray(seeds) ||
    !integer(seeds.length, 1, 64) ||
    seeds.some((v) => !integer(v, 0, 4294967295)) ||
    new Set(seeds).size !== seeds.length
  )
    reject('Choose 1–64 unique seeds from 0 to 4294967295.');
  const ids = new Set(),
    cases = new Set(),
    pairs = new Set(),
    used = new Set();
  for (const m of d.models) {
    if (!keys(m, ['name', 'preset', 'parameters']) || !name(m.name) || ids.has(m.name))
      reject('Invalid or duplicate model name.');
    ids.add(m.name);
    if (m.preset !== 'custom') {
      if (!presets.includes(m.preset) || 'parameters' in m) reject('Unexpected preset or parameters.');
      continue;
    }
    const p = m.parameters;
    if (
      !keys(p, [
        ...movement,
        'habit',
        'habitat_likelihood',
        'odor_likelihood',
        'odor_preference',
        'home_preference',
      ]) ||
      !Object.keys(p).length
    )
      reject('Choose valid custom parameters.');
    const probability = (x) => {
      if (typeof x !== 'string' || !/^(0|1|[0-9]{1,2}\/[1-9][0-9]?)$/.test(x))
        reject('Use exact fraction strings.');
      const [a, b = 1] = x.split('/').map(Number),
        v = a / b;
      if (!integer(v * 64, 0, 64)) reject('Use multiples of 1/64.');
      return v;
    };
    const size = (r, n) => {
      if (!Array.isArray(r) || r.length !== n) reject('Invalid parameter dimensions.');
      return r;
    };
    const row = (r, n, habit = false) => {
      const vals = size(r, n).map(probability);
      if (vals.reduce((a, b) => a + b, 0) !== 1 || (habit && vals.includes(0)))
        reject('Normalize rows and keep habits positive.');
    };
    for (const [key, n] of [
      ['habitat_likelihood', 4],
      ['odor_likelihood', 3],
    ])
      if (key in p) size(p[key], n).forEach((r) => row(r, n));
    if ('habit' in p) row(p.habit, 4, true);
    for (const k of movement) if (k in p) probability(p[k]);
    const pref = (x) => {
      if (typeof x !== 'number' || !integer(x * 4, -32, 32))
        reject('Use quarter-unit preferences from −8 to 8.');
    };
    if ('odor_preference' in p) size(p.odor_preference, 3).forEach(pref);
    if ('home_preference' in p) pref(p.home_preference);
  }
  for (const c of d.cases) {
    const key = c.agent + ':' + c.process;
    if (
      !keys(c, ['name', 'agent', 'process']) ||
      !name(c.name) ||
      cases.has(c.name) ||
      pairs.has(key) ||
      !ids.has(c.agent) ||
      !ids.has(c.process)
    )
      reject('Invalid or duplicate agent and environment pairing.');
    pairs.add(key);
    cases.add(c.name);
    used.add(c.agent);
    used.add(c.process);
  }
  if (used.size !== ids.size) reject('Each model must be used.');
  const count = d.cases.length * seeds.length,
    total = count * run.steps;
  if (d.schema_version === studySchema) {
    const batch = d.batch_size ?? 16;
    if (
      !d.run ||
      !integer(batch, 1, 64) ||
      ('batch_size' in d && d.batch_size === null) ||
      total > 32768 ||
      Math.min(batch, seeds.length) * d.cases.length * run.steps > 8192
    )
      reject('Use 1–64 seeds per batch, at most 8,192 observations per batch and 32,768 per study.');
  } else if (total > 8192)
    reject('This design exceeds 8,192 observations. Reduce the horizon, seeds or cases.');
  if (new Blob([JSON.stringify(d)]).size > 65536) reject('Reduce the design to 64 KiB.');
  return (
    count +
    (count === 1 ? ' trajectory' : ' trajectories') +
    ' · ' +
    total +
    (total === 1 ? ' observation' : ' total observations') +
    ' · ' +
    (run.steps - 1) * hours +
    ' hours per journey'
  );
}
const commandBase = 'uv run --no-sync python GEO-INFER-ACT/examples/cascadia/homeward.py';
function preview() {
  design = null;
  const estimate = $('estimate');
  try {
    const d = imported || fromForm();
    estimate.textContent = validate(d);
    estimate.classList.remove('invalid');
    design = d;
    $('recipe').value = JSON.stringify(d, null, 2);
    if (imported)
      $('changes').textContent = 'Using imported JSON. Editing a form setting returns to form mode.';
  } catch (e) {
    estimate.textContent = e.message;
    estimate.classList.add('invalid');
  }
  $('save').disabled = $('copy').disabled = !design;
  const custom = design?.models.some((m) => m.preset === 'custom');
  $('command').textContent =
    (custom ? commandBase + ' prepare-gnn\n' : '') +
    commandBase +
    (design?.schema_version === studySchema ? ' study' : ' run') +
    ' --design experiment.json --output results';
  $('run').disabled = !!busy || !design || (custom && !window.homeward?.gnn);
  $('copy').textContent = 'Copy command';
  if (window.homeward)
    $('availability').textContent =
      custom && !window.homeward.gnn
        ? 'Custom export needs prepare-gnn. Run it in your terminal and restart the app.'
        : 'Local execution · one experiment at a time.';
  else
    $('availability').textContent =
      'Save the design and run the command from the repository root. To launch the local app, use ' +
      commandBase +
      ' app --output experiments --port 0';
}
// JSON.parse alone silently keeps the last duplicate. Inspect keys in each
// object (including escaped spellings) before accepting a portable design.
function parseRecipe(raw) {
  if (new Blob([raw]).size > 65536) throw Error('Reduce the design to 64 KiB.');
  const parsed = JSON.parse(raw),
    stack = [];
  const tokens = /"(?:\\.|[^"\\])*"|[{}:]/g;
  let previous;
  for (const [token] of raw.matchAll(tokens)) {
    if (token === '{') stack.push(new Set());
    else if (token === '}') stack.pop();
    else if (token === ':') {
      const key = JSON.parse(previous);
      if (stack.at(-1).has(key)) throw Error('Duplicate design key · ' + key);
      stack.at(-1).add(key);
    }
    previous = token;
  }
  return parsed;
}
async function request(path, method = 'GET', body) {
  const response = await fetch(path, {
    method,
    headers: { 'Content-Type': 'application/json', 'X-Homeward-Token': window.homeward.token },
    body,
  });
  const data = await response.json();
  if (!response.ok) throw Error(data.error || 'Request failed');
  return data;
}
function resumeButton(id) {
  const button = h('button', {}, 'Resume study');
  button.disabled = !!busy;
  button.onclick = async () => {
    button.disabled = true;
    try {
      await request('/runs/' + id + '/resume', 'POST', '{}');
      await poll();
    } catch (e) {
      $('progress').textContent = e.message;
      button.disabled = false;
    }
  };
  return button;
}
async function poll() {
  try {
    const { runs: jobs } = await request('/runs');
    const active = jobs.find((j) => ['queued', 'running'].includes(j.status));
    busy = active?.id || null;
    $('cancel').disabled = !busy;
    $('progress').textContent = active
      ? active.message
      : jobs.length
        ? 'Latest job · ' + jobs[0].status
        : 'Ready to run';
    $('jobs').replaceChildren(
      ...jobs.map((j) =>
        h(
          'p',
          {},
          (j.title || j.id.slice(-8)) + ' · ' + j.status + ' ',
          j.url
            ? [h('a', { href: j.url }, 'Open journey'), h('a', { href: j.bundle }, 'Download bundle')]
            : j.message,
          ...(j.resumable ? [resumeButton(j.id)] : []),
        ),
      ),
    );
    if (busy) setTimeout(poll, 1200);
  } catch (e) {
    $('progress').textContent = e.message;
    busy = null;
  }
  $('run').disabled =
    !!busy || !design || (!window.homeward.gnn && design.models.some((m) => m.preset === 'custom'));
}
function setupLab() {
  compareSetup();
  renderEnsemble();
  for (const [id, key] of [
    ['paired-design', 'study'],
    ['sensitivity-design', 'sensitivity'],
  ]) {
    $(id).onclick = () => {
      imported = D.recipes[key];
      $('advanced').open = true;
      preview();
      $('changes').textContent =
        key === 'study'
          ? 'Six cases with the same 32 seeds in two blocks. Edit the JSON to vary them.'
          : 'One change at a time to odor, movement, habit or preference. Eight seeds per case.';
    };
  }
  fieldGroups();
  document.querySelectorAll('.designer input:not([type=file]),.designer select').forEach(
    (node) =>
      (node.oninput = () => {
        imported = null;
        preview();
      }),
  );
  $('apply').onclick = () => {
    try {
      const d = parseRecipe($('recipe').value);
      validate(d);
      imported = d;
      preview();
    } catch (e) {
      $('estimate').textContent = e.message;
      $('estimate').classList.add('invalid');
    }
  };
  $('recipe').oninput = () => {
    design = null;
    $('run').disabled = $('save').disabled = $('copy').disabled = true;
    $('estimate').textContent = 'Choose “Use this JSON” to validate edits.';
  };
  $('import').onchange = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    $('recipe').oninput();
    if (file.size > 65536) {
      $('estimate').textContent = 'Choose a JSON design under 64 KiB.';
      return;
    }
    $('recipe').value = await file.text();
    $('recipe').oninput();
    $('apply').click();
  };
  $('reset-recipe').onclick = () => {
    imported = null;
    preview();
  };
  $('save').onclick = () =>
    saveFile('experiment.json', JSON.stringify(design, null, 2) + '\n', 'application/json');
  $('copy').onclick = async () => {
    try {
      await navigator.clipboard.writeText($('command').textContent);
      $('copy').textContent = 'Copied';
    } catch {
      const range = document.createRange();
      range.selectNodeContents($('command'));
      getSelection().removeAllRanges();
      getSelection().addRange(range);
      $('copy').textContent = 'Text selected';
    }
  };
  imported = D.design || null;
  preview();
  if (!window.homeward) return;
  $('app-controls').hidden = false;
  $('run').onclick = async () => {
    $('run').disabled = true;
    try {
      const job = await request('/runs', 'POST', JSON.stringify(design));
      busy = job.id;
      await poll();
    } catch (e) {
      $('progress').textContent = e.message;
      $('run').disabled = !design;
    }
  };
  $('cancel').onclick = async () => {
    try {
      await request('/runs/' + busy + '/cancel', 'POST');
      await poll();
    } catch (e) {
      $('progress').textContent = e.message;
    }
  };
  poll();
}
