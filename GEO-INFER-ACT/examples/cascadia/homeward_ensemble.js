/* Curves use one common clock. The adjacent text and the CSV carry the exact values. */
function renderEnsemble() {
  const report = D.analysis;
  if (!report) return;
  const panel = $('ensemble');
  panel.hidden = false;
  const friendly = (value) => value.replaceAll('_', ' ');
  const rateText = (x) => (100 * x).toFixed(1) + '%';
  const signed = (x, d = 1) => (x > 0 ? '+' : '') + nf(x, d);
  panel.append(
    h('h3', {}, 'How often did the salmon get home?'),
    h(
      'p',
      {},
      report.trajectories +
        ' simulated journeys · ' +
        report.cases[0].seeds +
        ' seeds per condition · ' +
        report.horizon_hours +
        ' hours of follow-up. Each line counts first visits.',
    ),
  );
  const cards = h('div', { class: 'curves' });
  const control = h('input', {
    type: 'range',
    id: 'followup',
    min: 0,
    max: N - 1,
    value: N - 1,
    'aria-label': 'Arrival curve step',
  });
  const readout = h('output', { for: 'followup' });
  panel.append(
    h('div', { class: 'toolbar' }, h('label', { for: 'followup' }, 'Follow-up ', readout), control),
    cards,
  );
  const refresh = [];
  const body = h('tbody');
  const head = [
    'Condition',
    'Arrived',
    '95% interval',
    'Censored',
    'Unreachable',
    'Mean capped hours',
    'Δ hours',
    'Δ arrival (pp)',
    'Brier',
    'Δ Brier',
    'Entropy (nats)',
    'Zero-mass steps',
  ];
  const table = h(
    'table',
    { class: 'tbl' },
    h(
      'thead',
      {},
      h(
        'tr',
        {},
        head.map((x) => h('th', { scope: 'col' }, x)),
      ),
    ),
    body,
  );
  for (const [index, c] of report.cases.entries()) {
    const graph = s('svg', {
      viewBox: '0 0 300 94',
      role: 'img',
      'aria-label':
        friendly(c.name) +
        ' · cumulative first arrivals, from ' +
        c.cumulative[0] +
        ' to ' +
        c.arrivals +
        ' of ' +
        c.seeds,
    });
    const x = (t) => 7 + (286 * t) / Math.max(N - 1, 1),
      y = (n) => 86 - (77 * n) / c.seeds;
    for (const n of [0, c.seeds / 2, c.seeds])
      graph.append(
        s('path', { d: 'M7 ' + y(n) + 'H293', stroke: 'var(--line)', 'stroke-dasharray': n ? '3 3' : '' }),
      );
    const curve = c.cumulative.map((n, t) => (t ? 'H' + x(t) + 'V' : 'M7 ') + y(n)).join(' ');
    const mark = s('circle', { r: 5, fill: 'currentColor', stroke: 'var(--surface)', 'stroke-width': 1.5 });
    graph.append(s('path', { d: curve, stroke: 'currentColor', 'stroke-width': 3, fill: 'none' }), mark);
    const label = h('strong', { class: 'curve-count' });
    const button = h('button', {}, index ? 'Compare with baseline' : 'Replay first seed');
    button.onclick = () => {
      if (!index) {
        const url = new URL(location.href);
        url.searchParams.set('trace', '0');
        url.hash = 'map';
        location.href = url.href;
        return;
      }
      const seed = runs[Number($('left').value)].seed;
      const useSeed = D.experiments.some((r) => r.seed === seed) ? seed : D.experiments[0].seed;
      for (const [side, name] of [
        ['left', report.baseline],
        ['right', c.name],
      ])
        $(side).value = String(D.experiments.findIndex((r) => r.name === name && r.seed === useSeed));
      $('compare-step').max = N - 1;
      $('compare-step').value = control.value;
      refreshPair();
      $('left').focus();
    };
    const card = h(
      'article',
      { class: 'curve' },
      h('h4', {}, friendly(c.name)),
      label,
      graph,
      h('div', { class: 'curve-axis' }, '0 h', h('span', {}, report.horizon_hours + ' h')),
      h(
        'p',
        {},
        c.unreachable
          ? 'Home is unreachable under this movement law.'
          : 'Final 95% Wilson interval · ' + c.interval.map(rateText).join(' – '),
      ),
      button,
    );
    cards.append(card);
    refresh.push((t) => {
      const n = c.cumulative[t];
      label.textContent = n + ' / ' + c.seeds + ' arrived · ' + rateText(n / c.seeds);
      mark.setAttribute('cx', x(t));
      mark.setAttribute('cy', y(n));
    });
    body.append(
      h(
        'tr',
        {},
        h('th', { scope: 'row' }, friendly(c.name)),
        [
          c.arrivals + ' / ' + c.seeds,
          c.unreachable ? 'Fixed at zero' : c.interval.map(rateText).join(' – '),
          c.censored,
          c.unreachable,
          nf(c.restricted_hours, 1),
          signed(c.restricted_hours_difference),
          signed(100 * c.arrival_difference),
          nf(c.brier, 4),
          signed(c.brier_difference, 4),
          nf(c.posterior_entropy_nats, 3),
          c.zero_mass_steps,
        ].map((x) => h('td', {}, x)),
      ),
    );
  }
  control.disabled = N === 1;
  control.oninput = () => {
    const step = Number(control.value);
    readout.textContent = hrs(step);
    for (const fn of refresh) fn(step);
  };
  control.oninput();
  panel.append(
    h(
      'details',
      {},
      h('summary', {}, 'Paired differences and diagnostics'),
      h(
        'p',
        {},
        'Each Δ compares the same seeds with ' +
          friendly(report.baseline) +
          '. Capped time counts a non-arrival at the last observation. Shorter is faster. The Brier score measures the squared error of the location probabilities. Lower is better. Entropy measures uncertainty.',
      ),
      h('div', { class: 'scroll', tabindex: 0 }, table),
      h(
        'p',
        { class: 'hint' },
        'Censoring means the route exists but the run ended before arrival. Unreachable means that no permitted movement connects the start to home. Intervals describe simulated seed variation only. Matching seeds does not force identical paths.',
      ),
    ),
    h(
      'div',
      { class: 'toolbar' },
      h('a', { href: 'outcomes.csv', download: 'outcomes.csv' }, 'Paired outcomes CSV'),
      h('a', { href: 'analysis.json', download: 'analysis.json' }, 'Analysis JSON'),
    ),
  );
}
