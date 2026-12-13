const D = JSON.parse(document.getElementById('homeward-data').textContent);
const selection = Number(new URLSearchParams(location.search).get('trace') || 0);
if (D.experiments) {
  const run = D.experiments[selection] || D.experiments[0];
  Object.assign(D, run, {
    model: D.models[run.agent],
    environment: D.models[run.process],
    model_name: run.name.replaceAll('_', ' '),
  });
}
const $ = (id) => document.getElementById(id);
const SVGNS = $('map-svg').namespaceURI;
const N = D.steps.count;
const cells = D.network.cells;
if (D.events.agent_depths) cells.forEach((cell, i) => (cell.depth = D.events.agent_depths[i]));
const hours = D.steps.step_hours;

/* ---------- DOM helpers: dynamic text always goes through textContent ---------- */
function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined) continue;
    if (k === 'class') e.className = v;
    else e.setAttribute(k, String(v));
  }
  for (const c of kids.flat()) {
    if (c === null || c === undefined || c === false) continue;
    e.append(c.nodeType ? c : document.createTextNode(String(c)));
  }
  return e;
}
function s(tag, attrs, text) {
  const e = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs || {}))
    if (v !== null && v !== undefined) e.setAttribute(k, String(v));
  if (text !== undefined) e.textContent = text;
  return e;
}
function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}
function safeHref(v) {
  return typeof v === 'string' && /^[A-Za-z0-9_.~%\/-]+$/.test(v) && v[0] !== '/' ? v : null;
}
function safeImage(v) {
  const p = 'data:image/png;base64,';
  return typeof v === 'string' && v.startsWith(p) && /^[A-Za-z0-9+\/=]+$/.test(v.slice(p.length)) ? v : null;
}
function td(label, cls, ...kids) {
  return h('td', { 'data-label': label, class: cls || null }, h('div', {}, ...kids));
}
const stamp = (ts) => (ts || '').replace('T', ' ').replace('+00:00', ' UTC');
const nf = (x, d = 3) => (x === null || x === undefined || !Number.isFinite(x) ? '—' : x.toFixed(d));
const pct = (x) =>
  x === null || x === undefined || !Number.isFinite(x) ? '—' : (x * 100).toFixed(x >= 0.99 ? 3 : 1) + '%';
const sci = (x) => (x === null || x === undefined || !Number.isFinite(x) ? '—' : x.toExponential(2));
const hrs = (steps) =>
  steps === null || steps === undefined || hours === null ? '' : Math.round(steps * hours * 10) / 10 + ' h';
function timesPhrase(r) {
  return r >= 1.8 && r <= 2.2 ? 'about twice' : r.toFixed(1) + ' times';
}
function bytes(n) {
  return n < 1024 ? n + ' B' : n < 1048576 ? (n / 1024).toFixed(1) + ' KB' : (n / 1048576).toFixed(2) + ' MB';
}
function icon(kind) {
  const svg = s('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true', focusable: 'false' });
  const common = {
    fill: 'none',
    stroke: 'currentColor',
    'stroke-width': 2.6,
    'stroke-linecap': 'round',
    'stroke-linejoin': 'round',
  };
  if (kind === 'pass') svg.append(s('path', { d: 'M4 12.5 9.5 18 20 6.5', ...common }));
  else if (kind === 'fail') svg.append(s('path', { d: 'M6 6l12 12M18 6 6 18', ...common }));
  else if (kind === 'warn')
    svg.append(s('path', { d: 'M12 4 22 20H2zM12 10v5M12 17.5v.5', ...common, 'stroke-width': 2 }));
  else svg.append(s('path', { d: 'M6 12h12', ...common }));
  return svg;
}
function status(state, word) {
  return h(
    'span',
    { class: 'status', 'data-state': state },
    icon(state === 'na' ? 'na' : state),
    h('span', {}, word),
  );
}

const ROLE = {
  sea: { name: 'Sea', color: '#338ced', hatch: null },
  main: { name: 'Main stem', color: '#00a888', hatch: null },
  slough: { name: 'Estuary slough', color: '#00a888', hatch: 45 },
  tributary: { name: 'Tributary', color: '#e76624', hatch: 135 },
  natal: { name: 'Natal stream', color: '#e76624', hatch: null },
};
const roleName = (r) => (ROLE[r] || { name: r }).name;
const cellName = (c) => c.label + ' (' + roleName(c.role).toLowerCase() + ')';
const labelsFor = (role) => [...new Set(cells.filter((c) => c.role === role).map((c) => c.label))];
const natalName = labelsFor('natal')[0] || 'the natal stream';
const actions = D.model.action_labels;
const obsLabels = D.model.observation_labels;

const state = { step: 0, hover: null, playing: false, timer: null, source: 'posterior', cone: false };

/* ---------- header and verdict ---------- */
function renderHeader() {
  $('subtitle').textContent =
    (D.model_name || 'Cascadia river homing') +
    '. ' +
    N +
    ' steps of ' +
    (hours === null ? '?' : hours) +
    ' hours from a simulated start at ' +
    (stamp(D.run.start) || 'an unrecorded time') +
    '. Run directory: ' +
    D.run.directory_name +
    '.';
  $('foot').textContent =
    'Schema ' +
    D.schema +
    (window.homeward ? ' · Local application · Process seed ' : ' · Offline replay · Process seed ') +
    D.events.process_seed +
    ', agent seed ' +
    D.events.agent_seed +
    '.';
}

function renderVerdict() {
  const v = D.verdict;
  const badge = $('verdict-badge');
  badge.dataset.state = v.status;
  clear($('verdict-icon'));
  $('verdict-icon').append(icon(v.status === 'pass' ? 'pass' : 'fail'));
  $('verdict-label').textContent =
    v.status === 'pass' ? 'Check passed' : v.status === 'fail' ? 'Check failed' : 'Unverified';
  const parts = [v.passed + ' of ' + v.total + ' checks passed'];
  if (D.experiments)
    parts.push(
      'These checks cover model identities, policy scores and matrix integrity. Use check --replay to repeat execution.',
    );
  if (v.failed.length) parts.push('Failed: ' + v.failed.join('; '));
  if (!v.local_checks_given && !D.experiments)
    parts.push('The local_check stages were not supplied, so this covers the run’s own checks only.');
  if (v.local_checks_given && !v.dashboard_stage_counted)
    parts.push(
      'This page was built before its own dashboard stage was recorded; rebuilding from local_check.json adds it.',
    );
  $('verdict-detail').textContent = parts.map((x) => x.replace(/\.$/, '')).join('. ') + '.';

  const e = D.events;
  const ref = e.reference;
  const refText = (key) => {
    if (!ref.comparable) return 'reference expectations do not apply';
    return 'reference run: ' + ref.events[key] + (ref.matches[key] ? ' (matches)' : ' (differs)');
  };
  const tile = (k, value, unit, sub, refKey, extra) =>
    h(
      'li',
      { class: 'tile' },
      h('div', { class: 'k' }, k),
      h(
        'div',
        { class: 'v' },
        value === null || value === undefined
          ? 'not reached'
          : (unit === 'step' ? 'Step ' : '') + String(value),
        value === null || value === undefined || unit === 'step' ? '' : h('small', {}, ' ' + unit),
      ),
      h('div', { class: 's' }, sub),
      extra ? h('div', { class: 's' }, extra) : null,
      refKey ? h('div', { class: 's' }, refText(refKey)) : null,
    );
  const tiles = $('event-tiles');
  clear(tiles);
  tiles.append(
    tile(
      'Entered ' + natalName,
      e.entered_natal_step,
      'step',
      e.entered_natal_step === null ? '' : hrs(e.entered_natal_step) + ' after the start',
      'entered_natal_step',
    ),
    tile(
      'Reached home',
      e.reached_home_step,
      'step',
      e.reached_home_step === null ? 'by step ' + (N - 1) : hrs(e.reached_home_step) + ' after the start',
      'reached_home_step',
    ),
    tile(
      D.experiments ? 'Agent lower bound' : 'Network lower bound',
      e.home_lower_bound_steps ?? 'Unreachable',
      e.home_lower_bound_steps === null ? '' : 'steps',
      'From initial prior support. ' +
        (e.start_to_home == null
          ? 'No path from the actual start.'
          : 'From the actual start · ' + e.start_to_home + ' hops'),
      'home_lower_bound_steps',
      'recomputed from the network: ' +
        (D.network.home_depth === null ? 'unreachable' : D.network.home_depth),
    ),
    h(
      'li',
      { class: 'tile' },
      h('div', { class: 'k' }, 'Final belief on home'),
      h('div', { class: 'v' }, pct(e.final_posterior_home)),
      h('div', { class: 's' }, 'on ' + natalName + ' as a whole: ' + pct(e.final_posterior_natal)),
    ),
  );
  if ('process_to_home' in e)
    tiles.append(
      tile(
        'Environment from start',
        e.process_to_home ?? 'Unreachable',
        e.process_to_home === null ? '' : 'steps',
        'Minimum using positive movement probabilities',
      ),
    );
  const r = e.ratio_to_bound;
  const note = $('ratio-note');
  if (e.process_to_home === null) {
    note.textContent =
      'Home is unreachable under these movement probabilities. The geometric lower bound ignores zero-probability moves.';
  } else if (r === null) {
    note.textContent =
      e.reached_home_step === null
        ? 'The fish had not reached home by the last recorded step, so no comparison with the lower bound is possible.'
        : 'No lower bound was recorded for this run.';
  } else {
    note.textContent =
      'No path along the network reaches home in fewer than ' +
      e.home_lower_bound_steps +
      ' steps (' +
      hrs(e.home_lower_bound_steps) +
      '). The fish took ' +
      e.reached_home_step +
      ' steps, ' +
      timesPhrase(r) +
      ' that minimum. The bound is for the fastest possible path; this fish does not know where it is and must infer its position from noisy habitat and odor cues, so more steps are expected. ' +
      'The bound is recomputed here from the network. This page does not say how much of the extra time the cues explain, and it does not check the Lean proof of the bound.';
  }

  const mk = (chip) => {
    const st =
      chip.state === 'match'
        ? ['match', 'matches repository pin']
        : chip.state === 'differs'
          ? ['differs', 'differs from repository pin']
          : chip.state === 'unknown'
            ? ['unknown', 'pin verdict not recorded']
            : null;
    return h(
      'li',
      { class: 'chip', 'data-state': st ? st[0] : null, title: chip.title },
      h('span', { class: 'l' }, chip.label),
      h('span', { class: 'v' }, chip.value),
      st
        ? h(
            'span',
            { class: 'st' },
            st[0] === 'unknown' ? icon('na') : icon(st[0] === 'match' ? 'pass' : 'warn'),
            st[1],
          )
        : null,
    );
  };
  const software = $('chips-software'),
    digests = $('chips-digests');
  clear(software);
  clear(digests);
  for (const chip of D.provenance.chips) (chip.group === 'digests' ? digests : software).append(mk(chip));
  const dl = $('digests');
  clear(dl);
  for (const d of D.provenance.digests)
    dl.append(h('dt', {}, d.label), h('dd', {}, d.sha256 || 'not recorded'));
  const fl = D.provenance.flowlines;
  if (fl && fl.source_url)
    dl.append(
      h('dt', {}, 'flow-line source'),
      h('dd', {}, fl.source_url + ' (' + fl.feature_count + ' features, acquired ' + fl.acquired_at + ')'),
    );
  const g = D.provenance.gnn;
  dl.append(h('dt', {}, 'GNN revision'), h('dd', {}, g.revision || 'not recorded'));
  if (g.pin)
    dl.append(h('dt', {}, 'repository pin'), h('dd', {}, (g.pin.tag || 'untagged') + ' ' + g.pin.revision));
  if (g.problems && g.problems.length)
    dl.append(h('dt', {}, 'pin problems'), h('dd', {}, g.problems.join('; ')));
}

function chosenTerms(step) {
  return D.steps.policies[step][D.steps.action[step]];
}

function policiesAt(step) {
  return D.steps.policies[step];
}
function lowestEfe(step) {
  return Math.min(...policiesAt(step).map((p) => p.efe));
}
function whyThisAction(step) {
  const taken = D.steps.action[step],
    P = policiesAt(step),
    low = lowestEfe(step);
  const minima = actions.filter((_, i) => P[i].efe === low).join(' and ');
  const most = Math.max(...P.map((p) => p.probability));
  const winners = actions.filter((_, i) => P[i].probability === most);
  const effect =
    P[taken].efe === low
      ? 'Both rankings include this action.'
      : 'The habit weights change the ranking. The selected action has a habit weight of ' +
        D.model.habit[taken].fraction +
        '.';
  return (
    'The lowest expected free energy is ' +
    minima +
    ' (' +
    nf(low, 6) +
    '). ' +
    'The fish balances that score with its habit. ' +
    winners.join(' and ') +
    (winners.length > 1 ? ' tie for the highest probability. ' : ' ranks first. ') +
    'It chose ' +
    actions[taken] +
    ' (' +
    pct(P[taken].probability) +
    '). ' +
    effect +
    ' Scores use full precision before display rounding.'
  );
}

function renderReadout() {
  const step = state.step,
    S = D.steps;
  const mass = beliefAt(step);
  const trueIndex = S.true_state[step],
    leaders = maxima(mass);
  $('ro-title').textContent = 'Step ' + step + ' of ' + (N - 1);
  $('ro-when').textContent =
    hrs(step) + ' after the start' + (S.timestamps[step] ? ' (' + stamp(S.timestamps[step]) + ')' : '');
  const reached = cells.reduce((n, c) => n + (c.depth !== null && c.depth <= step ? 1 : 0), 0);
  const kv = $('ro-kv');
  clear(kv);
  const row = (k, v) => kv.append(h('dt', {}, k), h('dd', {}, v));
  row('Cue observed', obsLabels[S.observation[step]] + ' (habitat | odor)');
  if ($('truth').checked)
    row('True position', cellName(cells[trueIndex]) + ', ' + cells[trueIndex].hops + ' hops from the sea');
  row(
    leaders.length > 1 ? 'Most probable cells · tied' : 'Most probable cell',
    leaders.map((i) => cellName(cells[i]) + ' · cell ' + i + ', ' + nf(mass[i], 3)).join(' and '),
  );
  row('Belief on home', nf(mass[home], 4));
  row(
    'Belief on ' + natalName,
    nf(
      mass.reduce((a, b, i) => a + (cells[i].role === 'natal' ? b : 0), 0),
      4,
    ),
  );
  if ($('truth').checked) {
    row('Belief on true cell', nf(mass[trueIndex], 4));
    row('Posterior Brier score', nf(S.brier?.[step], 5));
    if (S.posterior[step][trueIndex] === 0) row('Why zero posterior?', exclusionReason(S, step, trueIndex));
    row(
      'True-state surprisal',
      S.surprisal?.[step] === null ? 'Infinite' : nf(S.surprisal?.[step], 4) + ' nats',
    );
  }
  row('Posterior entropy', nf(S.posterior_entropy[step], 4) + ' nats');
  row('Pragmatic cost', nf(chosenTerms(step).pragmatic_cost, 5));
  row('Epistemic value', nf(chosenTerms(step).epistemic_value, 5));
  row('Free energy', nf(S.free_energy[step], 3) + ' nats');
  row('Light cone', reached + ' of ' + cells.length + ' cells reachable');
  row('Action chosen', actions[S.action[step]]);
  const body = $('ro-actions').tBodies[0];
  clear(body);
  S.policies[step].forEach((p, a) => {
    const chosen = a === S.action[step];
    body.append(
      h(
        'tr',
        { class: chosen ? 'chosen' : null },
        h('td', {}, actions[a], chosen ? ' (taken)' : ''),
        h('td', { class: 'num' }, nf(p.risk, 3)),
        h('td', { class: 'num' }, nf(p.ambiguity, 3)),
        h('td', { class: 'num' }, nf(p.efe, 3)),
        h('td', { class: 'num' }, nf(p.probability, 3)),
      ),
    );
  });
  $('ro-why').textContent = whyThisAction(step);
  const tbody = $('cell-table').tBodies[0];
  clear(tbody);
  for (const c of cells) {
    tbody.append(
      h(
        'tr',
        {},
        h('td', {}, c.label + ' ', h('code', {}, c.cell.slice(-7))),
        h('td', {}, roleName(c.role)),
        h('td', { class: 'num' }, nf(mass[c.index], 4)),
        h('td', { class: 'num' }, c.depth === null ? 'never' : String(c.depth)),
        h(
          'td',
          {},
          [
            $('truth').checked && c.index === trueIndex ? 'true position' : '',
            leaders.includes(c.index)
              ? $('truth').checked && c.index === trueIndex
                ? ', most probable'
                : 'most probable'
              : '',
          ].join(''),
        ),
      ),
    );
  }
}

function renderSeriesReadout(step) {
  const S = D.steps,
    t = chosenTerms(step);
  const dl = $('series-readout');
  clear(dl);
  const item = (k, v) => dl.append(h('div', {}, h('dt', {}, k), h('dd', {}, v)));
  item('Step', step + ' (' + hrs(step) + ')');
  item('Cue', obsLabels[S.observation[step]]);
  item('Action', actions[S.action[step]]);
  item('Home', nf(S.mass_home[step], 4));
  item('Natal', nf(S.mass_natal[step], 4));
  item('True cell', nf(S.mass_true[step], 4));
  item('Free energy', nf(S.free_energy[step], 3));
  item('Risk', nf(t.risk, 3));
  item('Ambiguity', nf(t.ambiguity, 3));
}

/* ---------- charts ---------- */
const COLORS = {
  home: 'var(--ink)',
  natal: '#e76624',
  trueMass: '#8f8f98',
  fe: '#d28e05',
  entropy: '#9887ef',
  risk: '#e24d8b',
  ambiguity: '#0aac23',
};
const charts = { panels: [], width: 0 };
function niceMax(m) {
  if (!(m > 0)) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(m))),
    f = m / p;
  return ([1, 1.5, 2, 3, 4, 5, 6, 8, 10].find((step) => f <= step + 1e-9) || 10) * p;
}
function keyList(id, items) {
  const ul = $(id);
  clear(ul);
  for (const it of items) {
    const svg = s('svg', { viewBox: '0 0 20 10', 'aria-hidden': 'true' });
    svg.append(
      s('line', {
        x1: 1,
        y1: 5,
        x2: 19,
        y2: 5,
        stroke: it.color,
        'stroke-width': 2.4,
        'stroke-linecap': 'round',
      }),
    );
    ul.append(h('li', {}, svg, it.label));
  }
}

function drawCharts() {
  const box = $('charts');
  const w = Math.max(280, Math.floor(box.getBoundingClientRect().width));
  charts.width = w;
  const S = D.steps;
  const wide = w >= 560;
  const margin = { l: wide ? 84 : 46, r: 12, t: 8, b: 6 };
  const x = (i) => margin.l + (N === 1 ? 0 : (i / (N - 1)) * (w - margin.l - margin.r));
  charts.x = x;
  charts.margin = margin;
  charts.panels = [];
  const events = [
    {
      step: D.events.home_lower_bound_steps,
      label: (D.experiments ? 'agent bound ' : 'bound ') + D.events.home_lower_bound_steps,
      anchor: 'end',
      dash: '2 3',
    },
    {
      step: D.events.entered_natal_step,
      label: 'creek ' + D.events.entered_natal_step,
      anchor: 'end',
      dash: '5 3',
    },
    {
      step: D.events.reached_home_step,
      label: 'home ' + D.events.reached_home_step,
      anchor: 'start',
      dash: null,
    },
  ].filter((e) => Number.isInteger(e.step) && e.step >= 0 && e.step < N);
  // Event labels sit above the first chart. Where two would overlap, the later one moves up a row.
  const labelRows = [];
  for (const e of events) {
    const width = e.label.length * 6.8 + 6;
    if (x(e.step) + width > w - 6) e.anchor = 'end';
    if (x(e.step) - width < 6) e.anchor = 'start';
    const from = e.anchor === 'end' ? x(e.step) - 4 - width : x(e.step) + 4;
    e.span = [from, from + width];
    let row = 0;
    while (labelRows.some((o) => o.row === row && e.span[0] < o.span[1] + 4 && o.span[0] < e.span[1] + 4))
      row += 1;
    e.row = row;
    labelRows.push(e);
  }
  const rowGap = 14;
  const extraTop = events.length ? Math.max(...events.map((e) => e.row)) * rowGap : 0;
  const chosen = (key) => S.policies.map((p, i) => p[S.action[i]][key]);
  const defs = [
    {
      id: 'chart-a',
      h: 150 + extraTop,
      max: 1,
      ticks: [0, 0.5, 1],
      fmt: (v) => v.toFixed(1),
      label: true,
      series: [
        { key: 'home', color: COLORS.home, width: 2.4, values: S.mass_home, name: 'home' },
        { key: 'natal', color: COLORS.natal, width: 2.4, values: S.mass_natal, name: natalName },
        { key: 'trueMass', color: COLORS.trueMass, width: 1.6, values: S.mass_true, name: 'true cell' },
      ],
    },
    {
      id: 'chart-b',
      h: 130,
      series: [
        { key: 'fe', color: COLORS.fe, width: 2.4, values: S.free_energy, name: 'free energy' },
        {
          key: 'entropy',
          color: COLORS.entropy,
          width: 2.4,
          values: S.posterior_entropy,
          name: 'belief entropy',
        },
      ],
    },
    {
      id: 'chart-c',
      h: 130,
      series: [
        { key: 'risk', color: COLORS.risk, width: 2.4, values: chosen('risk'), name: 'risk' },
        {
          key: 'ambiguity',
          color: COLORS.ambiguity,
          width: 2.4,
          values: chosen('ambiguity'),
          name: 'ambiguity',
        },
      ],
    },
  ];
  for (const def of defs) {
    const svg = $(def.id);
    clear(svg);
    svg.setAttribute('width', w);
    svg.setAttribute('height', def.h);
    svg.setAttribute('viewBox', '0 0 ' + w + ' ' + def.h);
    const top = margin.t + (def.label ? 16 + extraTop : 0),
      bottom = def.h - margin.b;
    const maxValue =
      def.max !== undefined
        ? def.max
        : niceMax(Math.max(...def.series.flatMap((q) => q.values.filter(Number.isFinite))));
    const ticks = def.ticks || [0, maxValue / 2, maxValue];
    const y = (v) => bottom - (v / maxValue) * (bottom - top);
    for (const t of ticks) {
      svg.append(
        s('line', {
          x1: margin.l,
          x2: w - margin.r,
          y1: y(t),
          y2: y(t),
          stroke: 'var(--line)',
          'stroke-width': 1,
        }),
      );
      svg.append(
        s(
          'text',
          { x: margin.l - 6, y: y(t), 'text-anchor': 'end', 'dominant-baseline': 'middle' },
          def.fmt ? def.fmt(t) : (Math.round(t * 100) / 100).toString(),
        ),
      );
    }
    for (const e of events) {
      const labelY = top - 8 - e.row * rowGap;
      svg.append(
        s('line', {
          x1: x(e.step),
          x2: x(e.step),
          y1: def.label ? labelY - 6 : top,
          y2: bottom,
          stroke: '#5a5a62',
          'stroke-width': 1,
          'stroke-dasharray': e.dash,
        }),
      );
      if (def.label)
        svg.append(
          s(
            'text',
            { x: x(e.step) + (e.anchor === 'end' ? -4 : 4), y: labelY, 'text-anchor': e.anchor },
            e.label,
          ),
        );
    }
    const dots = [];
    for (const q of def.series) {
      let d = '',
        pen = false;
      q.values.forEach((v, i) => {
        if (Number.isFinite(v)) {
          d += (pen ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(v).toFixed(1);
          pen = true;
        } else pen = false;
      });
      svg.append(
        s('path', {
          d,
          fill: 'none',
          stroke: q.color,
          'stroke-width': q.width,
          'stroke-linejoin': 'round',
          'stroke-linecap': 'round',
        }),
      );
      const dot = s('circle', { r: 4.5, fill: q.color, stroke: '#000', 'stroke-width': 2 });
      dots.push({ dot, q });
    }
    const sel = s('line', {
      y1: top - (def.label ? 14 + extraTop : 0),
      y2: bottom,
      stroke: 'var(--ink)',
      'stroke-width': 1.5,
    });
    const hov = s('line', {
      y1: top - (def.label ? 14 + extraTop : 0),
      y2: bottom,
      stroke: '#b9b9c0',
      'stroke-width': 1,
      display: 'none',
    });
    svg.append(sel, hov);
    for (const d of dots) svg.append(d.dot);
    charts.panels.push({ sel, hov, dots, y });
  }
  // Action strip: one row per action, a dot where it was taken.
  const svg = $('chart-d');
  clear(svg);
  const rowH = 22,
    hD = actions.length * rowH + 40;
  svg.setAttribute('width', w);
  svg.setAttribute('height', hD);
  svg.setAttribute('viewBox', '0 0 ' + w + ' ' + hD);
  actions.forEach((name, a) => {
    const yy = 8 + a * rowH + rowH / 2;
    svg.append(s('line', { x1: margin.l, x2: w - margin.r, y1: yy, y2: yy, stroke: 'var(--line)' }));
    svg.append(
      s(
        'text',
        { x: margin.l - 6, y: yy, 'text-anchor': 'end', 'dominant-baseline': 'middle' },
        wide ? name : name.replace('stream', ''),
      ),
    );
  });
  const tickEvery = Math.max(1, Math.ceil((N * 42) / (w - margin.l - margin.r)));
  for (let i = 0; i < N; i += tickEvery) {
    svg.append(s('text', { x: x(i), y: hD - 22, 'text-anchor': 'middle' }, String(i)));
  }
  svg.append(
    s(
      'text',
      { x: (margin.l + w - margin.r) / 2, y: hD - 5, 'text-anchor': 'middle' },
      'step number (each step is ' + (hours === null ? '?' : hours) + ' hours)',
    ),
  );
  const strip = [];
  for (let i = 0; i < N; i++) {
    const yy = 8 + S.action[i] * rowH + rowH / 2;
    strip.push(s('circle', { cx: x(i), cy: yy, r: 3.2, fill: '#b9b9c0' }));
  }
  svg.append(...strip);
  const selA = s('line', { y1: 4, y2: 8 + actions.length * rowH, stroke: 'var(--ink)', 'stroke-width': 1.5 });
  const hovA = s('line', {
    y1: 4,
    y2: 8 + actions.length * rowH,
    stroke: '#b9b9c0',
    'stroke-width': 1,
    display: 'none',
  });
  svg.append(selA, hovA);
  charts.strip = { sel: selA, hov: hovA };
  keyList('keys-a', [
    { color: COLORS.home, label: 'home' },
    { color: COLORS.natal, label: natalName + ' (all its cells)' },
    { color: COLORS.trueMass, label: 'the true cell' },
  ]);
  keyList('keys-b', [
    { color: COLORS.fe, label: 'free energy (negative log evidence of the cue)' },
    { color: COLORS.entropy, label: 'entropy of the posterior' },
  ]);
  keyList('keys-c', [
    { color: COLORS.risk, label: 'risk' },
    { color: COLORS.ambiguity, label: 'ambiguity' },
  ]);
  updateCharts();
}

function updateCharts() {
  if (!charts.strip) return;
  const place = (line, step) => {
    if (step === null || step === undefined) {
      line.setAttribute('display', 'none');
      return;
    }
    line.setAttribute('x1', charts.x(step));
    line.setAttribute('x2', charts.x(step));
    line.setAttribute('display', 'inline');
  };
  for (const p of charts.panels) {
    place(p.sel, state.step);
    place(p.hov, state.hover);
    for (const d of p.dots) {
      const v = d.q.values[state.step];
      if (Number.isFinite(v)) {
        d.dot.setAttribute('cx', charts.x(state.step));
        d.dot.setAttribute('cy', p.y(v));
        d.dot.setAttribute('display', 'inline');
      } else d.dot.setAttribute('display', 'none');
    }
  }
  place(charts.strip.sel, state.step);
  place(charts.strip.hov, state.hover);
  renderSeriesReadout(state.hover === null ? state.step : state.hover);
}

function stepFromPointer(ev) {
  const svg = $('chart-a');
  const r = svg.getBoundingClientRect();
  const px = ev.clientX - r.left;
  const { l, r: right } = charts.margin;
  if (px < l - 12 || px > r.width - right + 12) return null;
  const f = (px - l) / (r.width - l - right);
  return Math.max(0, Math.min(N - 1, Math.round(f * (N - 1))));
}

function bindCharts() {
  const box = $('charts');
  box.addEventListener('pointermove', (ev) => {
    if (ev.pointerType !== 'mouse') return;
    state.hover = stepFromPointer(ev);
    updateCharts();
  });
  box.addEventListener('pointerleave', () => {
    state.hover = null;
    updateCharts();
  });
  box.addEventListener('click', (ev) => {
    const st = stepFromPointer(ev);
    if (st !== null) {
      state.hover = null;
      stop();
      setStep(st, true);
    }
  });
  box.addEventListener('keydown', (ev) => {
    const key = ev.key;
    let next = null;
    if (key === 'ArrowLeft') next = state.step - 1;
    else if (key === 'ArrowRight') next = state.step + 1;
    else if (key === 'PageDown') next = state.step - 6;
    else if (key === 'PageUp') next = state.step + 6;
    else if (key === 'Home') next = 0;
    else if (key === 'End') next = N - 1;
    if (next !== null) {
      ev.preventDefault();
      stop();
      setStep(Math.max(0, Math.min(N - 1, next)), true);
    }
  });
}

function buildSeriesTable() {
  const S = D.steps;
  const body = $('series-table').tBodies[0];
  clear(body);
  for (let i = 0; i < N; i++) {
    const t = chosenTerms(i);
    body.append(
      h(
        'tr',
        {},
        h('td', { class: 'num' }, i),
        h('td', {}, obsLabels[S.observation[i]]),
        h('td', {}, actions[S.action[i]]),
        h('td', { class: 'num' }, nf(S.mass_home[i], 4)),
        h('td', { class: 'num' }, nf(S.mass_natal[i], 4)),
        h('td', { class: 'num' }, nf(S.mass_true[i], 4)),
        h('td', { class: 'num' }, nf(S.free_energy[i], 3)),
        h('td', { class: 'num' }, nf(S.posterior_entropy[i], 3)),
        h('td', { class: 'num' }, nf(t.risk, 3)),
        h('td', { class: 'num' }, nf(t.ambiguity, 3)),
      ),
    );
  }
}

/* ---------- tooltip on the map ---------- */
const tip = $('tip');
function showCellTip(c, ev) {
  const mass = beliefAt(state.step);
  clear(tip);
  tip.append(
    h('strong', {}, c.label),
    roleName(c.role) + ' cell ' + c.cell.slice(-7),
    h('br'),
    'Belief ' + nf(mass[c.index], 4) + ' (' + state.source + ')',
    h('br'),
    c.depth === null ? 'Never reachable' : 'Prior can reach it from step ' + c.depth,
  );
  tip.style.display = 'block';
  moveTip(ev);
}
function moveTip(ev) {
  const pad = 12,
    w = tip.offsetWidth,
    hgt = tip.offsetHeight;
  let x = ev.clientX + pad,
    y = ev.clientY + pad;
  if (x + w > window.innerWidth - 8) x = ev.clientX - w - pad;
  if (y + hgt > window.innerHeight - 8) y = ev.clientY - hgt - pad;
  tip.style.left = Math.max(8, x) + 'px';
  tip.style.top = Math.max(8, y) + 'px';
}
function hideTip() {
  tip.style.display = 'none';
}

/* ---------- checks ---------- */
function statusFor(passed) {
  return passed === true
    ? status('pass', 'Pass')
    : passed === false
      ? status('fail', 'Fail')
      : status('na', 'Not compared');
}
function renderChecks() {
  for (const [id, group] of [
    ['checks-run', 'run'],
    ['checks-files', 'files'],
  ]) {
    const body = $(id).tBodies[0];
    clear(body);
    for (const c of D.checks.filter((x) => x.group === group)) {
      body.append(
        h(
          'tr',
          {},
          td('Result', null, statusFor(c.passed)),
          td('Check', null, c.label, c.detail ? h('span', { class: 'detail' }, c.detail) : null),
          td(
            'Observed',
            null,
            c.observed,
            c.meter === null || c.meter === undefined
              ? null
              : h(
                  'span',
                  {
                    class: 'meter',
                    role: 'img',
                    'aria-label': Math.round(c.meter * 100) + ' percent of the limit',
                  },
                  h('i', { style: 'width:' + Math.max(1, c.meter * 100) + '%' }),
                ),
          ),
          td('Rule', null, c.rule),
          td('Source', null, h('code', {}, c.source)),
        ),
      );
    }
  }
  const body = $('checks-local').tBodies[0];
  clear(body);
  if (!D.local_checks) {
    $('checks-local').style.display = 'none';
    $('local-none').textContent = D.experiments
      ? 'Experimental runs have separate matrix checks.'
      : 'No local_check stages were supplied. Run local_check.py and pass its local_check.json with --checks to show them here.';
    return;
  }
  $('local-none').textContent = '';
  for (const st of D.local_checks) {
    const problems = st.problems.length
      ? h(
          'ul',
          { class: 'problems' },
          st.problems.map((p) => h('li', {}, p)),
        )
      : h('span', { class: 'muted' }, 'none');
    body.append(
      h(
        'tr',
        {},
        td('Result', null, statusFor(st.passed)),
        td('Stage', null, h('code', {}, st.stage)),
        td('Seconds', 'num', nf(st.seconds, 2)),
        td('Problems', null, problems),
      ),
    );
  }
}

/* ---------- model ---------- */
function bars(id, items, domain, signed) {
  const ul = $(id);
  clear(ul);
  const [lo, hi] = domain;
  const span = hi - lo;
  for (const it of items) {
    const v = it.value;
    const a = Math.max(lo, Math.min(hi, v === null ? 0 : v));
    const from = signed ? Math.min(a, 0) : lo,
      to = signed ? Math.max(a, 0) : a;
    const left = ((from - lo) / span) * 100,
      width = Math.max(0.8, ((to - from) / span) * 100);
    const track = h(
      'span',
      { class: 'track', 'aria-hidden': 'true' },
      h('span', { class: 'fill', style: 'left:' + left + '%;width:' + width + '%' }),
      signed ? h('span', { class: 'zero', style: 'left:' + ((0 - lo) / span) * 100 + '%' }) : null,
    );
    ul.append(h('li', {}, h('span', {}, it.label), track, h('span', { class: 'val' }, it.text)));
  }
}
function renderModel() {
  const m = D.model;
  const k = $('model-kpis');
  clear(k);
  const kpi = (a, b) => k.append(h('li', {}, h('div', { class: 'k' }, a), h('div', { class: 'v' }, b)));
  kpi('Specification', m.format || m.header || 'GNN');
  kpi('Hidden states (H3 cells)', m.counts.states === null ? '—' : m.counts.states);
  kpi('Observations (habitat x odor)', m.counts.observations === null ? '—' : m.counts.observations);
  kpi('Actions', m.counts.actions === null ? '—' : m.counts.actions);
  kpi('Step length', m.step_hours === null ? '—' : m.step_hours + ' h');
  const body = $('model-matrices').tBodies[0];
  clear(body);
  for (const q of m.matrices) {
    body.append(
      h(
        'tr',
        {},
        td('Name', null, h('code', {}, q.name)),
        td('Shape', null, q.shape.length ? q.shape.join(' x ') : 'not declared'),
        td('Meaning', null, q.meaning || '—'),
        td('Denominator', 'num', q.denominator === null || q.denominator === undefined ? '—' : q.denominator),
      ),
    );
  }
  const prefs = m.preferences.filter((p) => p.value !== null);
  const bound = Math.max(1, ...prefs.map((p) => Math.abs(p.value)));
  bars(
    'bars-c',
    m.preferences.map((p) => ({ label: p.label, value: p.value, text: nf(p.value, 1) })),
    [-bound, bound],
    true,
  );
  const best = prefs.reduce((a, p) => (a === null || p.value > a.value ? p : a), null);
  $('c-hint').textContent =
    'Natural-log units; ' +
    (best
      ? 'the cue the fish prefers most is ' + best.label + ' (' + nf(best.value, 1) + ').'
      : 'no preferences were recorded.');
  bars(
    'bars-e',
    m.habit.map((p) => ({ label: p.label, value: p.value, text: p.fraction })),
    [0, 1],
    false,
  );
  const links = $('model-links');
  clear(links);
  const href = safeHref(
    D.files.find((f) => f.name === m.source_file) ? D.files.find((f) => f.name === m.source_file).href : null,
  );
  links.append(
    'Rendered source: ',
    href ? h('a', { href }, m.source_file) : h('code', {}, m.source_file),
    ' (' + m.source_lines + ' lines). ',
  );
  links.append(
    m.consistent
      ? 'Its sizes agree with the run.'
      : 'Its sizes differ from the run: ' + m.problems.join('; ') + '.',
  );
}

/* ---------- journey: the true cell's kind of water, step by step ---------- */
function legFill(role) {
  const r = ROLE[role] || { color: '#8f8f98', hatch: null };
  if (r.hatch === null) return r.color;
  return 'repeating-linear-gradient(' + r.hatch + 'deg,' + r.color + ' 0 3px,#000 3px 6px)';
}
function journeyLegs() {
  const roles = D.steps.true_state.map((i) => cells[i].role);
  const legs = [];
  roles.forEach((role, i) => {
    const last = legs[legs.length - 1];
    if (last && last.role === role) last.end = i;
    else legs.push({ role, start: i, end: i });
  });
  return legs;
}
function journeyEvents() {
  const E = D.events;
  return [
    { step: E.home_lower_bound_steps, text: D.experiments ? 'agent bound · ' : 'network bound: ' },
    { step: E.entered_natal_step, text: 'natal stream: ' },
    { step: E.reached_home_step, text: 'home: ' },
  ].filter((e) => e.step !== null && e.step !== undefined && e.step >= 0 && e.step < N);
}
function drawJourneyBar() {
  const bar = $('journey-bar'),
    box = $('journey-events');
  clear(bar);
  clear(box);
  for (const leg of journeyLegs())
    bar.append(
      h('i', {
        style: 'width:' + ((leg.end - leg.start + 1) / N) * 100 + '%;background:' + legFill(leg.role),
      }),
    );
  const width = Math.max(240, box.getBoundingClientRect().width || bar.getBoundingClientRect().width);
  const events = journeyEvents().sort((a, b) => b.step - a.step);
  const rowH = 18;
  events.forEach((e, row) => {
    const left = ((e.step + 0.5) / N) * width;
    const label = e.text + e.step;
    const room = label.length * 6.6 + 14;
    const flip = left + room > width && left - room >= 0;
    box.append(
      h(
        'div',
        {
          class: 'ev' + (flip ? ' flip' : ''),
          style: 'left:' + ((e.step + 0.5) / N) * 100 + '%;height:' + (row + 1) * rowH + 'px',
        },
        h('span', {}, label),
      ),
    );
  });
  box.style.height = events.length * rowH + 2 + 'px';
}
function renderJourney() {
  const S = D.steps,
    E = D.events;
  const list = $('journey-list');
  clear(list);
  for (const leg of journeyLegs()) {
    const count = leg.end - leg.start + 1;
    const counts = actions
      .map((name, a) => [name, S.action.slice(leg.start, leg.end + 1).filter((x) => x === a).length])
      .filter((x) => x[1] > 0);
    const range = count === 1 ? 'Step ' + leg.start : 'Steps ' + leg.start + ' to ' + leg.end;
    const clock =
      hours === null ? '' : ' (' + hrs(leg.start) + (count === 1 ? '' : ' to ' + hrs(leg.end)) + ')';
    const notes = [];
    if (leg.start === 0) notes.push('The run starts here, in ' + cellName(cells[S.true_state[0]]) + '.');
    if (
      E.home_lower_bound_steps !== null &&
      E.home_lower_bound_steps >= leg.start &&
      E.home_lower_bound_steps <= leg.end
    )
      notes.push(
        'Step ' +
          E.home_lower_bound_steps +
          ' is the earliest step allowed by the agent’s initial belief and movement model.',
      );
    if (leg.start > 0 && E.entered_natal_step === leg.start)
      notes.push('The fish enters the natal stream at step ' + leg.start + '.');
    else if (leg.start > 0 && E.entered_river_step === leg.start)
      notes.push('The fish leaves the sea at step ' + leg.start + '.');
    if (E.reached_home_step !== null && E.reached_home_step >= leg.start && E.reached_home_step <= leg.end)
      notes.push(
        'It reaches home at step ' +
          E.reached_home_step +
          (hours === null ? '' : ' (' + hrs(E.reached_home_step) + ')') +
          '.',
      );
    const text =
      count +
      (count === 1 ? ' step' : ' steps') +
      '. Actions taken: ' +
      counts.map((x) => x[0] + ' ' + x[1]).join(', ') +
      (count === 1 ? '. At this step' : '. At the last of these steps') +
      ' the fish put ' +
      pct(S.mass_true[leg.end]) +
      ' of its belief on its true cell.';
    list.append(
      h(
        'li',
        {},
        h('span', { class: 'sw', style: 'background:' + legFill(leg.role), 'aria-hidden': 'true' }),
        h(
          'div',
          {},
          h('div', { class: 'when' }, roleName(leg.role), ' ', h('span', {}, range + clock)),
          h('p', {}, text + (notes.length ? ' ' + notes.join(' ') : '')),
        ),
      ),
    );
  }
}

/* ---------- the decision loop, in words ---------- */
function renderLoop() {
  const m = D.model,
    c = m.counts;
  const num = (x, word) => (x === null || x === undefined ? 'several ' + word : x + ' ' + word);
  const habit = m.habit
    .filter((p) => p.fraction)
    .map((p) => p.label + ' ' + p.fraction)
    .join(', ');
  const items = [
    [
      'Where the fish is. ',
      'One of ' +
        num(c.states, 'H3 cells') +
        ' of the river network. Only the simulation knows which; the fish never reads it.',
    ],
    [
      'What it senses. ',
      'One of ' +
        num(c.observations, 'cues') +
        ': a habitat reading and an odor reading, both noisy. The environment draws cues from its A matrix. The agent interprets them using its own A.',
    ],
    [
      'What it believes. ',
      'The prior is the last belief moved through the agent’s movement matrix B by the action taken (the first prior is D). The posterior reweighs the prior by how well each cell explains the cue. The free energy on the charts is how surprising the cue was.',
    ],
    [
      'How it scores actions. ',
      'For each of the ' +
        (c.actions === null || c.actions === undefined ? 'available' : c.actions) +
        ' actions it predicts the next cell through B and the cue through A, then adds risk (predicted cues against the preferences C) and ambiguity (how uninformative those cues are). Lower expected free energy is better.',
    ],
    [
      'How it weighs them. ',
      'The scores and the habit prior E' +
        (habit ? ' (' + habit + ')' : '') +
        ' together give each action a probability: the Prob. column beside the map.',
    ],
    [
      'What it does. ',
      'It takes the most probable action. The environment uses its own B to move the true fish, with chance set by the process seed, and the loop repeats for ' +
        N +
        ' steps.',
    ],
  ];
  const list = $('loop-list');
  clear(list);
  for (const [lead, body] of items) list.append(h('li', {}, h('b', {}, lead), body));
}

/* ---------- study ---------- */
function renderStudy() {
  const body = $('study-body');
  clear(body);
  const st = D.study;
  if (!st) {
    body.append(
      h(
        'p',
        { class: 'hint' },
        'No retained study summary was found next to this example, so none is shown.',
      ),
    );
    return;
  }
  const d = st.design;
  const grid = [];
  if (d.conditions) grid.push(d.conditions.length + ' conditions');
  if (d.seeds)
    grid.push(d.seeds.length + ' process seeds (' + d.seeds[0] + ' to ' + d.seeds[d.seeds.length - 1] + ')');
  if (d.steps) grid.push(d.steps + ' steps per run');
  if (d.agent_seed !== null && d.agent_seed !== undefined) grid.push('agent seed ' + d.agent_seed);
  body.append(
    h(
      'p',
      { class: 'note', style: 'margin-top:0' },
      'Edition ',
      h('code', {}, st.edition),
      grid.length ? ': ' + grid.join(', ') + '.' : '.',
    ),
  );
  const t = h(
    'table',
    { class: 'tbl stack' },
    h('caption', {}, 'Outcome summary per condition, as recorded in ' + st.summary_file),
    h(
      'thead',
      {},
      h(
        'tr',
        {},
        [
          'Condition',
          'Runs',
          'Reached home',
          'Right-censored',
          'Arrival fraction',
          'Restricted mean first-home step',
          'Largest identity gap',
          'Smallest decision margin',
        ].map((x, i) => h('th', { scope: 'col', class: i ? 'num' : null }, x)),
      ),
    ),
  );
  const tb = h('tbody');
  for (const r of st.rows) {
    tb.append(
      h(
        'tr',
        {},
        td('Condition', null, h('code', {}, r.condition)),
        td('Runs', 'num', r.runs),
        td('Reached home', 'num', r.home_arrivals),
        td('Censored', 'num', r.home_censored),
        td(
          'Arrival fraction',
          'num',
          nf(r.arrival_fraction, 3),
          h(
            'span',
            { class: 'meter', role: 'img', 'aria-label': 'arrival fraction ' + nf(r.arrival_fraction, 3) },
            h('i', { style: 'width:' + Math.max(0, (r.arrival_fraction || 0) * 100) + '%' }),
          ),
        ),
        td('Mean first-home step', 'num', nf(r.restricted_mean_first_home_steps, 3)),
        td('Identity gap', 'num', sci(r.max_pymdp_identity_gap)),
        td('Decision margin', 'num', sci(r.min_decision_margin)),
      ),
    );
  }
  t.append(tb);
  const notes = st.condition_notes || {};
  const described = st.rows.filter((r) => notes[r.condition]);
  if (described.length) {
    body.append(h('h3', { class: 'group-title' }, 'What each condition changes'));
    const dl = h('dl', { class: 'conditions' });
    for (const r of described) {
      const note = notes[r.condition];
      dl.append(
        h(
          'div',
          {},
          h('dt', {}, h('code', {}, r.condition)),
          h('dd', {}, note.summary),
          h('dd', { class: 'chg' }, 'Changes: ' + note.changes + '.'),
        ),
      );
    }
    body.append(dl);
  }
  body.append(t);
  body.append(
    h(
      'p',
      { class: 'hint' },
      'Largest identity gap: the biggest difference, in nats, between pymdp’s expected free energy and risk plus ambiguity computed independently; a study run qualifies only below 1e-5. Smallest decision margin: the smallest gap at any step between the two most probable actions, so a value near zero means the fish was almost undecided at some step.',
    ),
  );
  body.append(
    h(
      'p',
      { class: 'hint' },
      'Runs that never reached home are right-censored: they count at the last observed step, so the restricted mean is a floor, not an estimate of the true mean.',
    ),
  );
  const v = st.versions || {};
  const rec = ['native_claim_ready', 'qualified', 'complete']
    .filter((k) => st[k] !== null && st[k] !== undefined)
    .map((k) => k + ' = ' + st[k]);
  if (rec.length)
    body.append(h('p', { class: 'hint' }, 'Recorded in the retained manifest: ' + rec.join(', ') + '.'));
  if (st.native_claim_ready === false) {
    body.append(
      h(
        'p',
        { class: 'caveat' },
        h('b', {}, 'Retained caveat: '),
        'the retained manifest records native_claim_ready = false. These conditions support no native proof claim, and with ' +
          (d.seeds ? d.seeds.length : 'a few') +
          ' seeds per condition they give no ecological rate.',
      ),
    );
  }
  const used = Object.entries(v)
    .map(([k, val]) => k + ' ' + val)
    .join(', ');
  const now = D.provenance.versions || {};
  const nowText = ['inferactively-pymdp', 'jax', 'h3', 'numpy', 'python']
    .filter((k) => now[k])
    .map((k) => k + ' ' + now[k])
    .join(', ');
  body.append(
    h(
      'p',
      { class: 'hint' },
      'Retained edition ran with ' +
        (used || 'versions not recorded') +
        (st.geo_infer_revision
          ? ' at GEO-INFER revision ' + String(st.geo_infer_revision).slice(0, 12)
          : '') +
        '. This run used ' +
        (nowText || 'versions not recorded') +
        '.',
    ),
  );
}

/* ---------- files and figures ---------- */
function renderFiles() {
  const body = $('files-table').tBodies[0];
  clear(body);
  for (const f of D.files) {
    const href = safeHref(f.href);
    const st =
      f.status === 'verified'
        ? status('pass', 'matches manifest')
        : f.status === 'mismatch'
          ? status('fail', 'differs from manifest')
          : f.status === 'manifest'
            ? status('na', 'is the manifest')
            : status('na', 'not listed in manifest');
    body.append(
      h(
        'tr',
        {},
        td('File', null, href ? h('a', { href }, f.name) : f.name),
        td('Size', 'num', bytes(f.bytes)),
        h(
          'td',
          { class: 'hash', 'data-label': 'SHA-256', title: f.sha256 },
          h('span', { class: 'full' }, f.sha256),
          h('span', { class: 'short' }, f.sha256.slice(0, 20) + '\u2026'),
        ),
        td('Manifest', null, st),
      ),
    );
  }
  const figs = $('figs'),
    links = $('fig-links');
  clear(figs);
  clear(links);
  const embedded = D.figures_mode === 'embedded';
  $('figs-note').textContent =
    D.figures.length === 0
      ? 'The run wrote no figures.'
      : embedded
        ? 'Static figures from the run are embedded below; open one to see it on its original white background. Animations are linked, not embedded, to keep this file small.'
        : 'The figures are linked with relative paths, not embedded, because embedding them would make this page larger than its size budget. They open only while the dashboard sits next to the run directory.';
  for (const f of D.figures) {
    const src = embedded ? safeImage(f.data_uri) : null;
    const href = safeHref(f.href);
    if (src)
      figs.append(
        h(
          'details',
          {},
          h('summary', {}, f.name + ': ' + f.caption),
          h('img', { src, alt: f.caption, loading: 'lazy' }),
        ),
      );
    else
      links.append(
        h('li', {}, href ? h('a', { href }, f.name) : f.name, ' (' + bytes(f.bytes) + '): ' + f.caption),
      );
  }
}

/* ---------- scope ---------- */
function renderScope() {
  const yes = $('scope-yes'),
    no = $('scope-no');
  clear(yes);
  clear(no);
  const m = D.model,
    v = D.provenance.versions || {};
  const applicable = D.checks.filter((c) => c.passed !== null);
  const held = applicable.filter((c) => c.passed === true);
  const failed = applicable.filter((c) => c.passed === false).map((c) => c.label);
  yes.append(
    h(
      'li',
      {},
      'A closed loop of ' +
        N +
        ' steps ran on a compiled finite model with ' +
        (m.counts.states || '?') +
        ' cells, ' +
        (m.counts.observations || '?') +
        ' cues and ' +
        (m.counts.actions || '?') +
        ' actions' +
        (v['inferactively-pymdp'] ? ', scored by pymdp ' + v['inferactively-pymdp'] : '') +
        ', for process seed ' +
        D.events.process_seed +
        ' and agent seed ' +
        D.events.agent_seed +
        '.',
    ),
    h(
      'li',
      {},
      held.length +
        ' of ' +
        applicable.length +
        ' recomputed checks held in this run (see Checks); a check that held says the property held here, not that the model is right.',
    ),
    ...(failed.length ? [h('li', {}, 'Did not hold in this run: ' + failed.join('; ') + '.')] : []),
    h(
      'li',
      {},
      'The events and series above are what this one simulated fish did; every number comes from the run files.',
    ),
  );
  no.append(
    h(
      'li',
      {},
      'Anything about real salmon. The habitat and odor rules and every probability are declared assumptions applied to real river geometry; none is fitted to fish telemetry.',
    ),
    h(
      'li',
      {},
      'Anything about float32 arithmetic, or about other JAX builds. pymdp scores policies in float32' +
        (v.jax ? '; this run recorded JAX ' + v.jax : '') +
        ', and a different build can move the diagnostics slightly.',
    ),
    h(
      'li',
      {},
      'The Lean formalization. The page recomputes the light-cone depth from the saved network; it checks no proof.',
    ),
    h(
      'li',
      {},
      'That the result generalises. One process seed is one trajectory, and the retained seed study is descriptive' +
        (D.study && D.study.native_claim_ready === false ? ' and records native_claim_ready = false' : '') +
        '.',
    ),
    h(
      'li',
      {},
      'That the route was optimal or that the fish should have been faster. ' +
        (D.experiments || D.events.ratio_to_bound === null
          ? 'The reference proof does not establish optimal behavior for this run.'
          : 'It took ' +
            timesPhrase(D.events.ratio_to_bound) +
            ' the proven minimum, and this page does not apportion the extra steps among cue noise, the habit prior and the policy.'),
    ),
  );
}

/* ---------- start ---------- */
let failures = 0;
function guard(name, fn) {
  try {
    fn();
  } catch (error) {
    failures += 1;
    const note = h(
      'p',
      { class: 'render-error', role: 'alert' },
      'The ' +
        name +
        ' section could not be drawn: ' +
        (error && error.message ? error.message : String(error)) +
        '. The rest of the page is unaffected; the run files are the record.',
    );
    const main = document.querySelector('main');
    if (main) main.prepend(note);
  }
}
