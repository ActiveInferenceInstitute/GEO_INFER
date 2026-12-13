/* A single selected frame drives the map, lesson, evidence and accessible readout. */
const home = D.network.landmarks.find((l) => l.key === 'home').index;
const beliefAt = (i) => D.steps[state.source][i];
const peak = (row) => row.indexOf(Math.max(...row));
const lesson = D.events.reference.comparable
  ? [0, 8, 13, 23, 26, 47]
  : (() => {
      const change = D.steps.posterior.map((row, t) =>
        row.reduce((v, p, i) => v + Math.abs(p - D.steps.prior[t][i]), 0),
      );
      return [
        ...new Set([
          0,
          peak(change),
          D.events.entered_river_step,
          D.events.entered_natal_step,
          D.events.reached_home_step,
          N - 1,
        ]),
      ]
        .filter((t) => Number.isInteger(t) && t >= 0 && t < N)
        .sort((a, b) => a - b);
    })();
let prediction = null;
const route = D.network.edges;
function atlas(svg, probabilities, truth, step, main = false) {
  const visible = !main || $('truth').checked;
  const compact = svg.clientWidth < 560;
  const w = compact ? 1060 : 1390;
  const x = (714 - w) / 2;
  const font = compact ? 37 : 31;
  const centre = (i) => cells[i].center;
  const path = (indices) => 'M' + indices.map((i) => centre(i).join(',')).join('L');
  clear(svg);
  svg.setAttribute('viewBox', [x, -125, w, 1020].join(' '));
  svg.setAttribute(
    'aria-label',
    'Step ' +
      step +
      (visible ? '. Fish at ' + cells[truth[step]].label : '') +
      '. Most likely cell ' +
      peak(probabilities) +
      ', ' +
      cells[peak(probabilities)].label +
      ', ' +
      pct(Math.max(...probabilities)),
  );
  // An abstract background keeps schematic context separate from measured H3 boundaries.
  const decor = s('g', { 'aria-hidden': true });
  decor.append(
    s('path', {
      d: 'M-1600 -600H-45 Q120 -200 45 16 Q-24 160 8 223 T-15 450 T-155 800 L-270 1600 H-1600Z',
      fill: '#aed7de',
    }),
  );
  for (let i = -12; i < 76; i++) {
    const y = i * 24;
    decor.append(
      s('path', {
        d: 'M-1500 ' + y + ' q340 120 560 0 t550 0 t660 0 t700 0 t700 0',
        transform: 'rotate(-31 350 450) translate(0 ' + 8 * Math.sin(i / 3) + ')',
        stroke: '#528675',
        'stroke-opacity': 0.13,
        fill: 'none',
        'stroke-width': 1.6,
      }),
    );
  }
  svg.append(decor);
  const label = (a, b, name, size = font) =>
    svg.append(
      s(
        'text',
        {
          x: a,
          y: b,
          'font-size': size,
          'text-anchor': 'middle',
          'paint-order': 'stroke',
          stroke: '#eff4e8',
          'stroke-width': 6,
          'stroke-linejoin': 'round',
        },
        name,
      ),
    );
  for (const [i, j] of route)
    svg.append(s('path', { d: path([i, j]), stroke: '#659ab1', fill: 'none', 'stroke-width': 12 }));
  cells.forEach((c, i) => {
    const p = probabilities[i],
      active = !main || !state.cone || (c.depth !== null && c.depth <= step);
    const shape = s('polygon', {
      points: c.points.join(' '),
      fill: p >= 0.5 ? '#076646' : p >= 0.1 ? '#65b5c8' : '#e6f4f7',
      stroke: '#367894',
      'stroke-width': 2.2,
      opacity: active ? 1 : 0.23,
    });
    shape.append(s('title', {}, c.label + ' · ' + pct(p)));
    if (main) {
      shape.addEventListener('pointermove', (ev) => showCellTip(c, ev));
      shape.addEventListener('pointerleave', hideTip);
      shape.addEventListener('click', () => {
        if (!visible) {
          prediction = i;
          $('predict').value = i;
        }
        $('cone-note').textContent =
          'Cell ' +
          i +
          ' · ' +
          c.label +
          ' · ' +
          state.source +
          ' belief ' +
          pct(p) +
          (visible && i === truth[step] ? ' · actual location' : '');
      });
    }
    svg.append(shape);
    if (p > 0)
      svg.append(
        s('circle', {
          cx: c.center[0],
          cy: c.center[1],
          r: 33 * Math.sqrt(p),
          fill: p >= 0.5 ? '#a0ebc5' : '#06785c',
          'pointer-events': 'none',
        }),
      );
  });
  for (const [i, j] of route) {
    const [a, b] = centre(i),
      [c, d] = centre(j);
    if (state.cone && main && (cells[i].depth === null || cells[i].depth > step)) continue;
    const angle = (Math.atan2(d - b, c - a) * 180) / Math.PI;
    svg.append(
      s('path', {
        transform: 'translate(' + (a + c) / 2 + ' ' + (b + d) / 2 + ') rotate(' + angle + ')',
        d: 'M-12 -7L5 0L-12 7',
        stroke: '#367894',
        'stroke-width': 3,
        fill: 'none',
        'pointer-events': 'none',
      }),
    );
  }
  if (visible && (!main || $('path').checked))
    svg.append(
      s('path', {
        d: path(truth.slice(0, step + 1)),
        stroke: '#aa4224',
        fill: 'none',
        'stroke-width': 5,
        'stroke-dasharray': '9 7',
        'pointer-events': 'none',
      }),
    );
  const [hx, hy] = centre(home);
  svg.append(
    s('path', {
      d: 'M' + hx + ' ' + hy + 'v-79l54 15 -54 18',
      stroke: '#104736',
      fill: '#104736',
      'stroke-width': 4,
    }),
  );
  if (visible) {
    const [a, b] = centre(truth[step]);
    svg.append(
      s('circle', {
        cx: a,
        cy: b,
        r: 22,
        fill: '#f37543',
        stroke: 'white',
        'stroke-width': 7,
        'pointer-events': 'none',
      }),
    );
  }
  label(compact ? -39 : -131, 202, 'Pacific');
  label(compact ? -39 : -131, 202 + font, 'Ocean');
  label(582, 132, 'Rowdy Creek');
  label(582, 137 + font, 'Home', font * 0.85);
  label(364, 195, 'Slough', font * 0.87);
  label(176, 635, 'Tryon Creek');
  label(434, 755, 'Smith River');
  const nx = x + w - 85;
  label(nx, 510, 'N');
  svg.append(
    s('path', { transform: 'translate(' + nx + ' 575)', d: 'M0 -46 L18 20 L0 7 L-18 20Z', fill: '#174c42' }),
  );
}
function updateMap() {
  atlas($('map-svg'), beliefAt(state.step), D.steps.true_state, state.step, true);
  $('predict-label').hidden = $('truth').checked;
  $('cone-note').textContent =
    ($('truth').checked
      ? 'Orange marks the simulated fish. '
      : 'Select a cell to predict the location, then reveal the fish. ') +
    'Circles show belief by area. Hexagons follow the H3 network. Arrows point downstream. The background is schematic. ' +
    (state.cone ? 'Faded cells are outside the prior light cone.' : '');
}

function revealPrediction() {
  if (prediction !== null && $('truth').checked) {
    const actual = D.steps.true_state[state.step];
    $('cone-note').textContent =
      (actual === prediction ? 'Correct. ' : 'Your pick was cell ' + prediction + '. ') +
      'The salmon is in cell ' +
      actual +
      ' (' +
      cells[actual].label +
      ').';
  }
}
function teach() {
  const t = state.step,
    S = D.steps,
    E = D.events,
    mass = beliefAt(t),
    top = peak(mass);
  const stopIndex = lesson.findLastIndex((x) => x <= t);
  const reveal = $('truth').checked;
  const cue = obsLabels[S.observation[t]].split('|');
  $('stop-label').textContent = 'Stop ' + (stopIndex + 1) + ' of ' + lesson.length;
  $('elapsed').textContent = hrs(t);
  const place = cells[top].label;
  const homeMass = pct(mass[home]);
  const shift =
    'Before this cue, the most likely cell was ' +
    peak(S.prior[t]) +
    '. After the cue it is ' +
    peak(S.posterior[t]) +
    '.';
  let title = 'Reading the river',
    body = shift;
  if (!reveal) {
    title = 'Where is the salmon?';
    body =
      'Pick a hexagon based on the evidence. Switch between the prior and posterior, then reveal the actual location.';
  } else if (!t) {
    title = 'At the coast';
    body =
      'The salmon starts in the Pacific with a rough idea of its location. Its prior is that first guess. The posterior is what it believes after sensing the water.';
  } else if (t === E.reached_home_step) {
    title = 'Home at last';
    body =
      'The salmon has reached home. Its belief in that exact cell after this cue is ' +
      pct(S.mass_home[t]) +
      '. Arriving and knowing it has arrived are different things.';
  } else if (t === E.entered_natal_step) {
    title = 'Entering Rowdy Creek';
    body =
      'The salmon is in its natal stream. After this cue it assigns ' +
      pct(S.mass_natal[t]) +
      ' to the entire creek and ' +
      pct(S.mass_home[t]) +
      ' to the home cell.';
  } else if (t === N - 1) {
    title = 'What did it learn?';
    body =
      (E.reached_home_step === null
        ? 'No arrival was observed by the last step.'
        : 'The salmon first reached home at step ' + E.reached_home_step + '.') +
      ' Its final belief in the home cell is ' +
      pct(S.mass_home[t]) +
      '.';
  } else if (t === E.home_lower_bound_steps) {
    title = 'The shortest path';
    body =
      'The starting belief includes the river mouth, ' +
      t +
      ' hops from home. The salmon started at sea' +
      (E.start_to_home != null ? ', ' + E.start_to_home + ' hops away' : '') +
      '. These network distances assume every move succeeds.';
  } else if (t === 8 && E.reference.comparable) {
    title = 'A change of mind';
    body = shift + ' Compare the prior and posterior to see which cells gained probability.';
  }
  $('stop-title').textContent = title;
  $('stop-body').textContent = body;
  $('cue').hidden = !$('show-cues').checked;
  $('cue').textContent = cue[0] + ' water · ' + (cue[1] === 'none' ? 'no' : cue[1]) + ' odor';
  $('cue').append(
    h(
      'span',
      {},
      state.source + ' peak · ' + place + ' #' + top + ' (' + pct(mass[top]) + ') · home ' + homeMass,
    ),
  );
  const box = $('probability');
  clear(box);
  S.policies[t].forEach((p, i) =>
    box.append(
      h(
        'div',
        { class: i === S.action[t] ? 'chosen' : '' },
        h('span', {}, actions[i]),
        h('span', { class: 'bar' }, h('i', { style: 'width:' + p.probability * 100 + '%' })),
        nf(p.probability, 3),
      ),
    ),
  );
  $('movement').textContent = !reveal
    ? 'Reveal the location to inspect actual movement.'
    : t + 1 === N
      ? 'There is no later observation of the outcome.'
      : 'The environment ' +
        (S.true_state[t] === S.true_state[t + 1]
          ? 'kept the salmon in the same cell.'
          : 'moved it from cell ' + S.true_state[t] + ' to cell ' + S.true_state[t + 1] + '.');
  const law = $('role-law');
  law.replaceChildren();
  if (D.experiments && D.agent !== D.process && reveal) {
    const cell = S.true_state[t],
      act = S.action[t],
      obs = S.observation[t];
    const describe = (m) => pct(m.A[obs][cell]) + ' for this cue · ' + pct(m.B[cell][cell][act]) + ' to stay';
    law.append(
      h('strong', {}, 'At cell ' + cell + ' · ' + actions[act]),
      h('div', {}, 'Agent expects ' + describe(D.model.values)),
      h('div', {}, 'Environment gives ' + describe(D.environment.values)),
    );
  }
  if (reveal && E.process_to_home === null) {
    $('stop-title').textContent = 'A blocked route';
    $('stop-body').textContent =
      'No sequence of moves in this environment reaches home from the starting cell. The salmon can still assign probability to being upstream.';
  }
  $('back-stop').disabled = t === 0;
  $('next-stop').querySelector('span').textContent = t === N - 1 ? 'Compare runs' : 'Next stop';
  $('jump').value = lesson[stopIndex];
}

function setStep(step) {
  if (state.step !== step) {
    prediction = null;
    $('predict').value = '';
  }
  state.step = step;
  state.hover = null;
  hideTip();
  $('step').value = step;
  $('step-out').textContent = step + ' / ' + (N - 1);
  $('step').setAttribute('aria-valuetext', 'Step ' + step + ' of ' + (N - 1) + ', ' + hrs(step));
  $('prev').disabled = step === 0;
  $('next').disabled = step === N - 1;
  $('play').disabled = N === 1;
  updateMap();
  revealPrediction();
  teach();
  renderReadout();
  updateCharts();
  $('matrix-inspector').refresh?.();
  $('ro-live').textContent =
    $('map-svg').getAttribute('aria-label') + '. Action ' + actions[D.steps.action[step]] + '.';
}
function playButton(on) {
  const b = $('play');
  state.playing = on;
  b.dataset.playing = String(on);
  b.setAttribute('aria-label', on ? 'Pause' : 'Play');
  const v = s('svg', { viewBox: '0 0 24 24', 'aria-hidden': true });
  v.append(s('path', { d: on ? 'M6 4h4v16H6zM14 4h4v16h-4z' : 'M6 3l15 9-15 9z' }));
  b.replaceChildren(v);
}
function stop() {
  clearInterval(state.timer);
  state.timer = null;
  playButton(false);
}
function play() {
  if (state.step === N - 1) setStep(0);
  playButton(true);
  const interval = matchMedia('(prefers-reduced-motion: reduce)').matches ? 1800 : 900;
  state.timer = setInterval(
    () => {
      setStep(state.step + 1);
      if (state.step === N - 1) stop();
    },
    interval / Number($('speed').value),
  );
}

function inspectMatrices() {
  const panel = $('matrix-inspector'),
    values = D.model.values;
  if (!values) return;
  const buttons = h('div', { class: 'toolbar' }),
    detail = h('pre', { tabindex: 0 });
  const explain = h('p');
  const role = h(
    'select',
    { 'aria-label': 'Matrix owner' },
    h('option', { value: 'agent' }, 'Agent · A–E'),
    h('option', { value: 'process' }, 'Environment · A and B'),
  );
  if (D.environment) panel.append(role);
  panel.append(buttons, explain, detail);
  const names = { A: 'Sense cues', B: 'Move', C: 'Prefer outcomes', D: 'Start', E: 'Weigh habits' };
  const show = (k) => {
    const process = role.value === 'process' && ['A', 'B'].includes(k);
    if (!process && role.value === 'process') {
      role.value = 'agent';
      for (const b of buttons.children) b.disabled = false;
    }
    const values = process ? D.environment.values : D.model.values;
    explain.textContent =
      (process ? 'Environment · ' : 'Agent · ') +
      D.model.matrices.find((m) => m.name === k).meaning +
      ' · ' +
      k;
    const t = state.step,
      cue = D.steps.observation[t],
      action = D.steps.action[t],
      top = process ? D.steps.true_state[t] : peak(D.steps.posterior[t]);
    const row = {
      A: 'Likelihood of the observed cue in cell ' + top + ' · ' + nf(values.A[cue][top], 5),
      B:
        'Chance to stay in cell ' +
        top +
        ' given ' +
        actions[action] +
        ' · ' +
        nf(values.B[top][top][action], 5),
      C: 'Preference for ' + obsLabels[cue] + ' · ' + values.C[cue],
      D: 'Initial belief in cell ' + top + ' · ' + values.D[top],
      E: 'Habit for ' + actions[action] + ' · ' + values.E[action],
    };
    explain.append(h('strong', {}, ' · Step ' + t + ' · ' + row[k]));
    panel.dataset.active = k;
    detail.textContent = values[k].map((r, i) => i + '   ' + JSON.stringify(r)).join('\n');
    for (const b of buttons.children) b.classList.toggle('primary', b.dataset.key === k);
  };
  role.onchange = () => {
    for (const b of buttons.children)
      b.disabled = role.value === 'process' && !['A', 'B'].includes(b.dataset.key);
    show(['A', 'B'].includes(panel.dataset.active) ? panel.dataset.active : 'A');
  };
  for (const [k, v] of Object.entries(names)) {
    const b = h('button', { 'data-key': k }, k + ' · ' + v);
    b.onclick = () => show(k);
    buttons.append(b);
  }
  document.querySelectorAll('.loop .lp-box:not(circle)').forEach((node, i) => {
    const key = ['D', 'A', 'A', 'C', 'E', 'B'][i];
    if (!key) return;
    node.style.cursor = 'pointer';
    node.onclick = () => show(key);
  });
  panel.refresh = () => show(panel.dataset.active || 'A');
  show('A');
}

function routeView() {
  const id = location.hash.slice(1) || 'map';
  const main = ['map', 'experiment', 'compare'].includes(id) ? id : 'verdict';
  stop();
  document.querySelectorAll('.masthead nav a').forEach((a) => {
    if (a.hash === '#' + main) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
  for (const section of document.querySelectorAll('main section.card'))
    section.hidden = section.id === 'map' ? main !== 'map' : main !== 'verdict';
  for (const tab of ['compare', 'experiment', 'evidence-nav'])
    $(tab).hidden = (tab === 'evidence-nav' ? 'verdict' : tab) !== main;
  $('experiment-select').hidden = !D.experiments || !['map', 'verdict'].includes(main);
  const copy = {
    map: ['How does a salmon find home?', 'Follow a simulated salmon from the Pacific to Rowdy Creek.'],
    compare: ['Compare journeys', 'Scrub through two trajectories at the same elapsed time.'],
    experiment: ['Design an experiment', 'Change one assumption and see how the journey unfolds.'],
    verdict: ['Evidence', 'Inspect the simulation, the decisions and the checks behind this run.'],
  }[main];
  document.querySelector('h1').textContent = copy[0];
  $('intro').textContent = copy[1];
  if (main === 'verdict') {
    drawCharts();
    drawJourneyBar();
  }
  if (main === 'map') updateMap();
  if (main === 'compare') refreshPair();
  if (main === 'verdict' && id !== 'verdict' && $(id)) $(id).scrollIntoView();
  else window.scrollTo(0, 0);
}
function init() {
  const v = D.verdict;
  $('quick-check').append(
    icon(v.status === 'pass' ? 'pass' : 'warn'),
    v.status === 'pass' ? 'Verified' : v.status === 'fail' ? 'Failed' : 'Unverified',
  );
  for (const fn of [
    renderHeader,
    renderVerdict,
    renderJourney,
    renderLoop,
    renderChecks,
    renderModel,
    renderStudy,
    renderFiles,
    renderScope,
    buildSeriesTable,
    bindCharts,
    inspectMatrices,
    setupLab,
  ])
    guard(fn.name, fn);
  for (const c of cells)
    $('predict').append(h('option', { value: c.index }, '#' + c.index + ' · ' + c.label));
  $('predict').onchange = () => {
    prediction = $('predict').value === '' ? null : Number($('predict').value);
  };
  $('step').max = N - 1;
  const seek = (t) => {
    stop();
    setStep(Number(t));
  };
  $('step').oninput = (e) => seek(e.target.value);
  $('prev').onclick = () => seek(state.step - 1);
  $('next').onclick = () => seek(state.step + 1);
  $('play').onclick = () => (state.playing ? stop() : play());
  $('restart').onclick = () => seek(0);
  $('speed').onchange = () => {
    if (state.playing) {
      stop();
      play();
    }
  };
  for (const t of lesson) $('jump').append(h('option', { value: t }, 'Step ' + t));
  $('jump').onchange = (e) => seek(e.target.value);
  $('back-stop').onclick = () => seek(lesson.findLast((t) => t < state.step) ?? 0);
  $('next-stop').onclick = () => {
    if (state.step === N - 1) location.hash = 'compare';
    else seek(lesson.find((t) => t > state.step));
  };
  for (const node of document.querySelectorAll('#map input:not([type=range])'))
    node.onchange = () => {
      state.source = document.querySelector('input[name="belief"]:checked').value;
      state.cone = $('cone').checked;
      $('path').disabled = !$('truth').checked;
      seek(state.step);
    };
  guard('Replay', () => {
    setStep(0);
    routeView();
  });
  window.addEventListener('hashchange', routeView);
  window.addEventListener('resize', () => {
    if (!$('map').hidden) updateMap();
    if (!$('compare').hidden) refreshPair();
    if (!$('series').hidden) {
      drawCharts();
      drawJourneyBar();
    }
  });
  document.documentElement.dataset.ready = failures ? 'partial' : 'true';
}
