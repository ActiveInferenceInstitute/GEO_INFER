// A single inspector follows both the reference replay and the currently selected experiment.
const modelState = {
  view: 'calculations',
  key: 'A',
  cell: null,
  destination: null,
  alternative: null,
  previewCue: null,
  linkedCue: null,
  row: null,
  action: null,
  frame: null,
};
const matrixNames = { A: 'Cues', B: 'Movement', C: 'Preferences', D: 'Start', E: 'Habits' };
const axes = {
  A: 'A[cue, cell] · Each column is a distribution over the 12 cues.',
  B: 'B[next cell, current cell, action] · Every column sums to one for each action.',
  C: 'C[cue] · Log preferences in nats. Higher values favor a cue.',
  D: 'D[cell] · Initial probability before the first observation.',
  E: 'E[action] · Habit weights before considering the expected free energy.',
};
const cellTitle = (i) => '#' + i + ' · ' + cells[i].label;
const cueTitle = (i) => obsLabels[i].replace('|', ' · ');
const cueReading = (i) => cueTitle(i).replace(/none$/, 'no') + ' odor';
const modelCell = () => modelState.cell ?? peak(D.steps.posterior[state.step]);
const modelAction = () => modelState.action ?? D.steps.action[state.step];
const numberText = (x, d = 6) => (x == null ? '—' : x !== 0 && Math.abs(x) < 10 ** -d ? sci(x) : nf(x, d));
const percentText = (x) => (x !== 0 && x < 0.00001 ? sci(100 * x) + '%' : Number((100 * x).toFixed(4)) + '%');
function fraction(x) {
  // All model probabilities have dyadic encodings. Never infer a
  // rational representation for a rounded floating-point posterior.
  for (let q = 1; q <= 2 ** 20; q *= 2)
    if (Number.isInteger(x * q)) return q === 1 ? String(x) : x * q + '/' + q;
  return String(x);
}
function modelSelect(id, label, options, selected, change) {
  const el = h(
    'select',
    { id, 'aria-label': label },
    options.map(([value, text]) => h('option', { value }, text)),
  );
  el.value = selected;
  el.onchange = () => {
    change(el.value);
    $(id)?.focus({ preventScroll: true });
  };
  return el;
}
function cellPicker(field = 'cell') {
  return modelSelect(
    'focus-cell',
    field === 'cell' ? 'Inspect cell' : 'Predict destination',
    [['auto', 'Follow most likely cell'], ...cells.map((_, i) => [i, cellTitle(i)])],
    modelState[field] ?? 'auto',
    (value) => {
      modelState[field] = value === 'auto' ? null : Number(value);
      renderModelStep();
    },
  );
}
function actionPicker() {
  return modelSelect(
    'focus-action',
    'Explore action',
    [['auto', 'Follow selected action'], ...actions.map((name, i) => [i, name])],
    modelState.action ?? 'auto',
    (value) => {
      modelState.action = value === 'auto' ? null : Number(value);
      renderModelStep();
    },
  );
}
function modelButton(label, fn, attrs = {}) {
  const b = h('button', { type: 'button', ...attrs }, label);
  b.onclick = fn;
  return b;
}
function selectMatrix(key) {
  const k = key in matrixNames ? key : 'A';
  modelState.key = k;
  modelState.row = null;
  if (!['A', 'B'].includes(k)) $('matrix-owner').value = 'agent';
}
function matrixCSV(key, m) {
  if (key === 'A')
    return [['cue', ...cells.map((_, i) => 'cell_' + i)], ...m.A.map((r, i) => [obsLabels[i], ...r])];
  if (key === 'B')
    return [
      ['action', 'next_cell', 'current_cell', 'probability'],
      ...actions.flatMap((a, k) => m.B.flatMap((row, i) => row.map((v, j) => [a, i, j, v[k]]))),
    ];
  const labels = key === 'C' ? obsLabels : key === 'D' ? cells.map((_, i) => 'cell_' + i) : actions;
  return [['index', 'label', key], ...m[key].map((x, i) => [i, labels[i], x])];
}
function inspectMatrices() {
  const owner = $('matrix-owner');
  owner.hidden = !D.environment;
  owner.onchange = () => {
    if (owner.value === 'process' && !['A', 'B'].includes(modelState.key)) selectMatrix('A');
    renderModelStep();
  };
  for (const [k, name] of Object.entries(matrixNames)) {
    $('matrix-keys').append(
      modelButton(
        k + ' · ' + name,
        () => {
          selectMatrix(k);
          renderModelStep();
        },
        { 'data-key': k },
      ),
    );
  }
  $('matrix-download').onclick = () => {
    const m = owner.value === 'process' ? D.environment : D.model;
    const k = modelState.key;
    saveFile(
      'homeward-' + owner.value + '-' + k + '.csv',
      matrixCSV(k, m.values)
        .map((row) => row.join(','))
        .join('\n') + '\n',
      'text/csv',
    );
  };
  $('step-download').onclick = () => {
    const f = modelState.frame;
    if (!f || f.step !== state.step) return;
    const t = f.step;
    const packet = {
      schema: 'homeward-step/1',
      viewerTemplateSHA256: D.viewer_sha256,
      case: D.name ?? D.model_name,
      agent: D.agent ?? 'reference',
      environment: D.process ?? 'reference',
      processSeed: D.events.process_seed,
      agentSeed: D.events.agent_seed,
      states: cells.map((c) => c.cell),
      cues: obsLabels,
      actions,
      agentMatrices: D.model.values,
      recorded: {
        observation: D.steps.observation[t],
        prior: D.steps.prior[t],
        previousPosterior: t ? D.steps.posterior[t - 1] : null,
        previousAction: t ? D.steps.action[t - 1] : null,
        posteriorEntropy: D.steps.posterior_entropy[t],
        followingPrior: t + 1 < N ? D.steps.prior[t + 1] : null,
        action: D.steps.action[t],
        posterior: D.steps.posterior[t],
        freeEnergy: D.steps.free_energy[t],
        policies: D.steps.policies[t],
        nextPrior: D.steps.next_prior[t],
        backendScores: D.steps.backend_scores[t],
        identityGap: D.steps.identity_gap[t],
      },
      reconstructed: f,
    };
    if (D.environment) packet.environmentMatrices = { A: D.environment.values.A, B: D.environment.values.B };
    const preview = modelState.view === 'whatif';
    if (preview) {
      packet.schema = 'homeward-cue-preview/1';
      packet.preview = cuePreview(f, modelState.previewCue);
    }
    const filename = preview ? 'homeward-preview-' + t + '-' + modelState.previewCue : 'homeward-step-' + t;
    saveFile(filename + '.json', JSON.stringify(packet, null, 2) + '\n', 'application/json');
  };
  $('calc-step').max = N - 1;
  $('calc-step').oninput = (e) => setStep(Number(e.target.value));
  $('calc-prev').onclick = () => setStep(Math.max(0, state.step - 1));
  $('calc-next').onclick = () => setStep(Math.min(N - 1, state.step + 1));
  // Use the diagram's six positions to open the corresponding working.
  const diagram = document.querySelector('.loop svg');
  diagram.setAttribute('role', 'group');
  diagram.querySelectorAll('text, circle').forEach((el) => {
    el.style.pointerEvents = 'none';
  });
  diagram.querySelectorAll('rect.lp-box').forEach((node, i) => {
    const key = ['D', 'A', 'A', 'C', 'E', 'B'][i];
    if (!key) return;
    const process = D.environment && (i === 1 || i === 5);
    node.setAttribute('tabindex', '0');
    node.setAttribute('role', 'link');
    node.setAttribute(
      'aria-label',
      'Open ' + (process ? 'environment' : 'agent') + ' matrix ' + key + ' · ' + matrixNames[key],
    );
    node.style.cursor = 'pointer';
    node.onkeydown = (event) => {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      event.preventDefault();
      node.onclick();
    };
    node.onclick = () => {
      owner.value = process ? 'process' : 'agent';
      selectMatrix(key);
      location.hash = 'calculations';
    };
  });
}
function renderModelStep() {
  const t = state.step,
    k = modelState.key,
    view = modelState.view;
  $('calc-index').textContent = 'Step ' + t + ' / ' + (N - 1);
  $('calc-step').value = t;
  $('calc-step').disabled = N === 1;
  $('calc-step').setAttribute('aria-valuetext', 'Step ' + t + ', ' + hrs(t));
  $('calc-prev').disabled = t === 0;
  $('calc-next').disabled = t === N - 1;
  $('calc-hours').textContent = hrs(t);
  const preview = view === 'whatif';
  $('calc-cue').replaceChildren(
    h('strong', {}, preview ? 'Recorded ' : 'Cue '),
    cueReading(D.steps.observation[t]),
  );
  $('calc-action').replaceChildren(
    h('strong', {}, preview ? 'Taken ' : 'Action '),
    actions[D.steps.action[t]],
  );
  for (const a of document.querySelectorAll('.model-tabs a')) {
    if (a.hash === '#' + view) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  }
  const matrix = view === 'calculations';

  $('step-link').href = viewLink(view, t, matrix ? k : null);
  $('step-download').textContent = preview ? 'Download preview JSON' : 'Download calculation JSON';
  $('model-error').hidden = true;
  $('matrix-inspector').hidden = !matrix;
  $('workings').hidden = matrix;
  $('step-download').disabled = true;
  try {
    if (modelState.frame?.step !== t) {
      modelState.row = null;
      modelState.frame = modelCalculation(D.model.values, D.steps, t);
    }
    const f = modelState.frame;
    if (matrix) {
      $('workings').replaceChildren();
      if (modelState.linkedCue !== null) {
        modelState.row = modelState.linkedCue;
        modelState.linkedCue = null;
      }
      renderMatrix(f);
    } else {
      for (const id of ['matrix-layer', 'matrix-pickers', 'matrix-grid']) $(id).replaceChildren();
      if (preview) renderCueExperiment(f);
      else renderWorkings(f, view);
    }
    $('model-caption').textContent =
      (f.agrees
        ? 'Reconstructed values agree with the recorded step.'
        : 'Check the discrepancies at this step.') +
      (preview
        ? ' Only the recorded cue is checked against the trace. The preview uses the same prior and agent model for one step.'
        : ' Calculations use the agent’s model. Inspecting another cell or action leaves the recorded journey unchanged.');
    $('step-download').disabled = false;
    if (!f.agrees) {
      $('model-error').hidden = false;
      $('model-error').textContent =
        'Some reconstructed values differ from the trace. Inspect numerical checks before interpreting this step.';
    }
  } catch (error) {
    $('matrix-inspector').hidden = $('workings').hidden = true;
    $('model-caption').textContent = '';
    $('model-error').hidden = false;
    $('model-error').textContent =
      'Unable to reconstruct step ' + t + '. ' + error.message + ' Check the saved run in Evidence.';
  }
}
function heatColor(v) {
  return (
    '--heat:' +
    100 * v +
    '%;--pct:' +
    200 * (v > 0.5 ? v - 0.5 : v) +
    '%;' +
    (v > 0.5 ? '--from:var(--mid);--to:var(--high)' : '')
  );
}

/* ---------- Matrices tab: every array of the generative model at once ---------- */
// Read-only. Drawn once, on first visit, from the same embedded values as the Model inspector.
let allMatricesDrawn = false;
// Point each Inspect link at the current replay step. routeView sets the step from the hash
// before it calls renderAllMatrices, and the step keys belong to the hidden map, so every
// visit leaves the links current for hovering, copying or opening in a new tab.
function refreshMatrixLinks() {
  for (const a of $('matrices').querySelectorAll('a[data-inspect]'))
    a.setAttribute('href', viewLink('calculations', state.step, a.dataset.inspect));
}
function columnSums(rows) {
  return rows[0].map((_, j) => rows.reduce((sum, r) => sum + r[j], 0));
}
function sumNote(sums, what) {
  const off = sums.filter((x) => Math.abs(x - 1) > 1e-9).length;
  return off
    ? off + ' of ' + sums.length + ' ' + what + ' do not sum to one.'
    : 'All ' + sums.length + ' ' + what + ' sum to one.';
}
function heatTable(label, rows, rowTitle, colTitle, entry) {
  const head = h(
    'tr',
    {},
    h('th', { scope: 'col' }, ''),
    rows[0].map((_, j) => h('th', { scope: 'col', title: colTitle(j) }, String(j))),
  );
  const body = rows.map((r, i) =>
    h(
      'tr',
      {},
      h('th', { scope: 'row', title: rowTitle(i) }, rowTitle(i)),
      r.map((v, j) =>
        h(
          'td',
          { style: heatColor(v), 'data-zero': v === 0 ? '' : null, title: entry(i, j, v) },
          h('span', { class: 'sr-only' }, fraction(v)),
        ),
      ),
    ),
  );
  return h(
    'div',
    { class: 'matrix-scroll all-scroll', tabindex: '0', role: 'region', 'aria-label': label },
    h('table', { class: 'all-heat', 'aria-label': label }, h('thead', {}, head), h('tbody', {}, body)),
  );
}
function vectorTable(label, head, rows) {
  return h(
    'div',
    { class: 'all-wide' },
    h(
      'table',
      { class: 'all-vector', 'aria-label': label },
      h('thead', {}, h('tr', {}, head.map((x) => h('th', { scope: 'col' }, x)))),
      h(
        'tbody',
        {},
        rows.map(([name, ...values]) =>
          h('tr', {}, h('th', { scope: 'row' }, name), values.map((x) => h('td', {}, x))),
        ),
      ),
    ),
  );
}
const probabilityBar = (v) =>
  h(
    'span',
    { class: 'all-bar' },
    h('i', { style: heatColor(v) + ';width:' + Math.max(1, 120 * v) + 'px' }),
    percentText(v),
  );
function matrixBlock(ownerId, owner, values, key, agentValues) {
  const m = values[key];
  const shape =
    key === 'B' ? [m.length, m[0].length, m[0][0].length] : key === 'A' ? [m.length, m[0].length] : [m.length];
  const csv = h('button', { type: 'button' }, 'Download CSV');
  csv.onclick = () =>
    saveFile(
      'homeward-' + ownerId + '-' + key + '.csv',
      matrixCSV(key, values)
        .map((row) => row.join(','))
        .join('\n') + '\n',
      'text/csv',
    );
  const tools = [csv];
  if (ownerId === 'agent') {
    tools.push(h('a', { 'data-inspect': key }, 'Inspect one entry in Model'));
  }
  const notes = [h('p', { class: 'hint' }, axes[key])];
  if (agentValues) {
    // The environment shares the agent's axes, so entries align one to one.
    const flat = (x) => (Array.isArray(x) ? x.flatMap(flat) : [x]);
    const mine = flat(m),
      theirs = flat(agentValues[key]);
    const changed = mine.filter((v, i) => v !== theirs[i]).length;
    notes.push(
      h(
        'p',
        { class: 'all-diff' },
        changed
          ? 'Differs from the agent’s ' + key + ' in ' + changed + ' of ' + mine.length + ' entries.'
          : 'Identical to the agent’s ' + key + '.',
      ),
    );
  }
  let body;
  if (key === 'A')
    body = [
      heatTable(owner + ' · A · cue by cell', m, cueTitle, cellTitle, (i, j, v) =>
        'A[' + i + ', ' + j + '] = ' + fraction(v) + ' · ' + cueReading(i) + ' given ' + cellTitle(j),
      ),
      h('p', { class: 'hint' }, sumNote(columnSums(m), 'cell columns')),
    ];
  else if (key === 'B')
    body = actions.map((a, k) => {
      const slice = m.map((r) => r.map((v) => v[k]));
      return h(
        'div',
        { class: 'all-slice' },
        h('h4', {}, 'B[:, :, ' + k + '] · ' + a),
        heatTable(owner + ' · B · ' + a + ' · next cell by current cell', slice, cellTitle, cellTitle, (i, j, v) =>
          'B[' + i + ', ' + j + ', ' + k + '] = ' + fraction(v) + ' · ' + cellTitle(j) + ' → ' + cellTitle(i) + ' when choosing ' + a,
        ),
        h('p', { class: 'hint' }, sumNote(columnSums(slice), 'origin columns')),
      );
    });
  else if (key === 'C') {
    // Preferred probabilities are softmax(C), as in the policy scores.
    const top = Math.max(...m);
    const weights = m.map((c) => Math.exp(c - top));
    const total = weights.reduce((sum, x) => sum + x, 0);
    body = [
      vectorTable(
        owner + ' · C',
        ['Cue', 'Log preference · nats', 'Preferred probability'],
        m.map((c, i) => [cueTitle(i), String(c), probabilityBar(weights[i] / total)]),
      ),
    ];
  } else {
    const total = m.reduce((sum, x) => sum + x, 0);
    body = [
      vectorTable(
        owner + ' · ' + key,
        [key === 'D' ? 'Cell' : 'Action', 'Probability', 'Exact'],
        m.map((v, i) => [key === 'D' ? cellTitle(i) : actions[i], probabilityBar(v), fraction(v)]),
      ),
      h(
        'p',
        { class: 'hint' },
        Math.abs(total - 1) > 1e-9 ? 'Entries sum to ' + numberText(total) + '.' : 'Entries sum to one.',
      ),
    ];
  }
  return h(
    'section',
    { class: 'model-paper all-block', id: 'matrices-' + ownerId + '-' + key },
    h(
      'div',
      { class: 'all-head' },
      h('h3', {}, key + ' · ' + matrixNames[key]),
      h('span', { class: 'all-shape' }, owner + ' · ' + shape.join(' × ')),
    ),
    notes,
    body,
    h('div', { class: 'all-tools' }, tools),
  );
}
function renderAllMatrices() {
  if (allMatricesDrawn) return refreshMatrixLinks();
  const owners = [['agent', 'Agent', D.model.values, Object.keys(matrixNames)]];
  if (D.environment) owners.push(['process', 'Environment', D.environment.values, ['A', 'B']]);
  const jump = h('div', { class: 'all-index', role: 'group', 'aria-label': 'Jump to a matrix' });
  for (const [id, owner, , keys] of owners) {
    jump.append(h('span', {}, owner));
    for (const k of keys) {
      // Buttons, not hash links: the hash selects the view.
      const b = h('button', { type: 'button', title: owner + ' · ' + matrixNames[k] }, k);
      b.onclick = () => $('matrices-' + id + '-' + k).scrollIntoView();
      jump.append(b);
    }
  }
  const legend = h(
    'div',
    { class: 'all-legend', 'aria-hidden': 'true' },
    '0',
    [0, 0.25, 0.5, 0.75, 1].map((v) => h('i', { style: heatColor(v) })),
    '1',
  );
  const parts = [
    h('div', { class: 'all-top' }, jump, legend),
    h(
      'p',
      { class: 'hint' },
      'Shading shows probability from 0 to 1; outlined squares are exactly zero. Hover a square for its value and meaning. ' +
        'C is in nats, so it is listed with its preferred probabilities rather than shaded. ' +
        'To follow one entry through a recorded step, use Model → Matrices.',
    ),
    D.model.name
      ? h('p', { class: 'all-source' }, 'GNN model ' + D.model.name + (D.model.format ? ' · ' + D.model.format : ''))
      : null,
    owners.map(([id, owner, values, keys]) =>
      h(
        'div',
        { class: 'all-owner' },
        h('h2', {}, owner + ' · ' + keys.join(', ')),
        keys.map((k) => matrixBlock(id, owner, values, k, id === 'process' ? D.model.values : null)),
      ),
    ),
  ];
  $('matrices').replaceChildren(...parts.flat().filter(Boolean));
  allMatricesDrawn = true;
  refreshMatrixLinks();
}
function renderMatrix(f) {
  const key = modelState.key,
    process = $('matrix-owner').value === 'process';
  const model = process ? D.environment : D.model,
    m = model.values,
    a = modelAction();
  for (const btn of $('matrix-keys').children) {
    btn.disabled = process && !['A', 'B'].includes(btn.dataset.key);
    btn.setAttribute('aria-pressed', String(key === btn.dataset.key));
  }
  $('matrix-inspector').dataset.active = key;
  const layer = $('matrix-layer');
  layer.hidden = key !== 'B';
  layer.replaceChildren();
  if (!layer.hidden) layer.append('Action slice ', actionPicker(), h('strong', {}, a + ' · ' + actions[a]));
  const grid = $('matrix-grid');
  const scalar = key !== 'A' && key !== 'B';
  const rows =
    key === 'A' ? m.A : key === 'B' ? m.B.map((row) => row.map((v) => v[a])) : m[key].map((x) => [x]);
  const label = (i) => (key === 'A' || key === 'C' ? cueTitle(i) : key === 'E' ? actions[i] : cellTitle(i));
  let row = modelState.row ?? { A: f.cue, B: modelCell(), C: f.cue, D: modelCell(), E: a }[key];
  let col = scalar ? 0 : modelCell();
  const target = $('matrix-detail'),
    pickers = $('matrix-pickers');
  const axis = key === 'A' ? 'Cue ↓ / Cell →' : 'Next ↓ / From →';
  const owner = process ? 'Environment' : 'Agent';
  grid.setAttribute('title', 'Use arrow keys to inspect adjacent entries.');
  $('matrix-axes').textContent =
    owner + ' · ' + axes[key] + (key === 'B' ? ' CSV and array include all four action slices.' : '');
  $('matrix-raw').querySelector('pre').textContent = m[key]
    .map((r, i) => i + '   ' + JSON.stringify(r))
    .join('\n');
  const desc =
    key === 'A'
      ? 'Chance of this cue if the fish is in the selected cell.'
      : key === 'B'
        ? 'Chance of moving to this row from the selected column.'
        : axes[key];
  const table = h('table', {
    class: scalar ? 'vector-grid' : 'heat-grid',
    'aria-label': owner + ' · ' + axes[key],
  });
  const head = scalar
    ? [
        key === 'E' ? 'Action' : key === 'D' ? 'Cell' : 'Cue',
        key === 'C' ? 'Log preference' : 'Probability',
        key === 'C' ? 'Preferred probability' : 'Exact',
      ]
    : [axis, ...cells.map((_, i) => String(i))];
  const thead = h(
    'tr',
    {},
    head.map((x) => h('th', { scope: 'col' }, x)),
  );
  table.append(h('thead', {}, thead));
  const body = h('tbody');
  const strength = Math.max(1, ...m.C.map(Math.abs));
  function describe() {
    // The origin and destination of a transition are different axes.
    if (key === 'B') modelState.destination = row;
    const value = rows[row][col];
    $('matrix-info-owner').textContent =
      owner +
      ' · ' +
      key +
      ' · ' +
      (scalar
        ? rows.length
        : rows.length + ' × ' + rows[0].length + (key === 'B' ? ' × ' + actions.length : ''));
    const idx = scalar ? [row] : key === 'B' ? [row, col, a] : [row, col];
    const at = (values) => idx.reduce((v, i) => v[i], values[key]);
    const position = key + '[' + idx.join(', ') + ']';
    $('matrix-mobile').textContent =
      position + ' · ' + (key === 'C' ? value + ' nats' : percentText(value) + ' = ' + fraction(value));
    target.replaceChildren(
      h('div', { class: 'matrix-symbol' }, position),
      h(
        'div',
        { class: 'matrix-value' },
        key === 'C' ? value + ' nats' : percentText(value),
        key === 'C' ? null : h('span', {}, ' = ' + fraction(value)),
      ),
    );
    const phrase = {
      A: () => cueReading(row) + ' given ' + cellTitle(col),
      B: () => cellTitle(col) + ' → ' + cellTitle(row) + ' when choosing ' + actions[a],
      C: () => cueReading(row) + ' · preferred probability ' + percentText(f.preferred[row]),
      D: () => 'Initial belief in ' + cellTitle(row),
      E: () => 'Prior weight for ' + actions[row],
    }[key]();
    target.append(h('p', { class: 'matrix-reading' }, phrase), h('p', { class: 'hint' }, desc));
    if (!scalar && key === 'A' && row !== f.cue)
      target.append(
        h('small', {}, 'Exploring another cue. Belief update always uses the observed cue #' + f.cue + '.'),
      );
    if (!scalar || key === 'D')
      target.append(h('code', { class: 'model-h3' }, 'H3 · ' + cells[scalar ? row : col].cell));
    if (D.environment && !scalar) {
      const av = at(D.model.values),
        ev = at(D.environment.values);
      target.append(
        h(
          'div',
          { class: 'law-pair' },
          h('div', {}, 'Agent ', h('b', {}, percentText(av))),
          h('div', {}, 'Environment ', h('b', {}, percentText(ev))),
          h('small', {}, av === ev ? 'Same probability here.' : 'Different probabilities at the same entry.'),
        ),
      );
    }
    const total = scalar ? rows.reduce((x, r) => x + r[0], 0) : rows.reduce((x, r) => x + r[col], 0);
    target.append(
      h(
        'p',
        { class: 'hint' },
        key === 'C'
          ? 'Preferred probabilities use softmax(C).'
          : (scalar ? 'Vector' : 'Column ' + col) + ' sum = ' + numberText(total, 5),
      ),
    );
    if (key === 'A' && !process && modelState.row !== null)
      $('step-link').href = viewLink('calculations', f.step, 'A/' + row);
    pickers.replaceChildren();
    if (key === 'A' || key === 'B' || key === 'D') pickers.append(cellPicker());
    if (!scalar)
      pickers.append(
        modelSelect(
          'focus-row',
          key === 'A' ? 'Inspect cue' : 'Inspect destination',
          [
            ['auto', key === 'A' ? 'Follow observed cue' : 'Same as origin'],
            ...rows.map((_, i) => [i, label(i)]),
          ],
          modelState.row ?? 'auto',
          (v) => {
            modelState.row = v === 'auto' ? null : Number(v);
            renderModelStep();
          },
        ),
      );
    const links = {
      A: ['belief', 'Belief update'],
      B: ['forecast', 'Next move'],
      C: ['policy', 'Policy scores'],
      D: ['belief', 'Belief update'],
      E: ['policy', 'Policy scores'],
    };
    pickers.append(h('a', { href: '#' + links[key][0] }, links[key][1] + ' →'));
    if (key === 'A')
      pickers.append(h('a', { href: viewLink('whatif', f.step, row) }, 'Try cue ' + row + ' →'));
  }
  const controls = [];
  function mark(i, j, focus) {
    const old = controls[row][col];
    old.tabIndex = -1;
    old.setAttribute('aria-pressed', 'false');
    body.rows[row].classList.remove('active-row');
    thead.cells[col + 1].classList.remove('active-col');
    row = i;
    col = j;
    const current = controls[row][col];
    current.tabIndex = 0;
    current.setAttribute('aria-pressed', 'true');
    body.rows[row].classList.add('active-row');
    if (!scalar) thead.cells[col + 1].classList.add('active-col');
    if (focus) {
      modelState.row = key === 'D' || key === 'E' ? null : row;
      if (!scalar) modelState.cell = col;
      if (key === 'D') modelState.cell = row;
      if (key === 'E') modelState.action = row;
      current.focus({ preventScroll: true });
    }
    describe();
    const b = current.getBoundingClientRect(),
      box = grid.getBoundingClientRect();
    const left = box.left + thead.cells[0].offsetWidth;
    if (!scalar && (b.left < left || b.right > box.right))
      grid.scrollLeft += b.left - left - (box.right - left - b.width) / 2;
    if (b.top < box.top + thead.offsetHeight || b.bottom > box.bottom)
      grid.scrollTop += b.top - box.top - (box.height - b.height) / 2;
  }
  rows.forEach((values, i) => {
    const tr = h('tr', {}, h('th', { scope: 'row' }, label(i)));
    controls.push(
      values.map((v, j) => {
        const name =
          label(i) +
          (scalar ? '' : ' · from ' + cellTitle(j)) +
          ' · ' +
          (key === 'C' ? v + ' nats' : percentText(v));
        const btn = modelButton(scalar ? numberText(v, 5) : '', () => mark(i, j, true), {
          'aria-label': name,
          title: name,
          tabindex: -1,
          'aria-pressed': 'false',
          'data-value': v,
        });
        btn.onkeydown = (e) => {
          const move = {
            ArrowUp: [-1, 0],
            ArrowDown: [1, 0],
            ArrowLeft: [0, -1],
            ArrowRight: [0, 1],
            Home: [0, -j],
            End: [0, values.length - 1 - j],
          }[e.key];
          if (!move) return;
          e.preventDefault();
          mark(
            Math.max(0, Math.min(rows.length - 1, i + move[0])),
            Math.max(0, Math.min(values.length - 1, j + move[1])),
            true,
          );
        };
        if (scalar) {
          const signed = key === 'C',
            width = signed ? (50 * Math.abs(v)) / strength : v * 100;
          btn.prepend(
            h(
              'span',
              { class: 'model-bar' + (signed ? ' signed' : '') },
              h('i', {
                style:
                  'width:' +
                  width +
                  '%;left:' +
                  (signed ? (v < 0 ? 50 - width : 50) : 0) +
                  '%;background:' +
                  (v < 0 ? 'var(--natal)' : 'var(--main)'),
              }),
            ),
          );
        } else btn.style.cssText = heatColor(v);
        tr.append(h('td', {}, btn));
        return btn;
      }),
    );
    if (scalar) tr.append(h('td', {}, key === 'C' ? percentText(f.preferred[i]) : fraction(values[0])));
    body.append(tr);
  });
  table.append(body);
  grid.replaceChildren(table);
  $('matrix-scale').replaceChildren(
    scalar
      ? h('p', { class: 'hint' }, axes[key])
      : h(
          'div',
          { class: 'model-scale' },
          h('b', {}, key === 'A' ? 'P(cue | cell)' : 'P(next | cell, action)'),
          [0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1].map((v) =>
            h('span', {}, h('i', { style: heatColor(v) }), nf(v, 2)),
          ),
        ),
  );
  mark(row, col, false);
}
