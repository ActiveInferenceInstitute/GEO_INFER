// A one-observation comparison. The agent's A matrix is the only source of preview cues.
function exclusionReason(steps, t, i) {
  if (steps.prior[t][i] === 0)
    return (
      'Cell ' +
      i +
      ' already had zero prior probability. Multiplying by a likelihood cannot restore it in this update.'
    );
  const cue = steps.observation[t];
  if (D.model.values.A[cue][i] === 0)
    return (
      'The agent gives this cue zero probability in cell ' +
      i +
      '. The environment can emit it there (' +
      percentText((D.environment ?? D.model).values.A[cue][i]) +
      '). Other locations still explain the cue.'
    );
  return 'The recorded posterior for cell ' + i + ' is zero at the stored precision.';
}
function cuePreview(frame, cue) {
  const result = cueInference(D.model.values, frame.prior, cue);
  return {
    cue,
    scope: 'single-observation',
    status: !result ? 'zero-evidence' : cue === frame.cue ? 'recorded-cue' : 'hypothetical',
    evidence: result?.evidence ?? 0,
    result,
  };
}
function cuePicker(frame, selected, probabilities) {
  const names = obsLabels.map((name) => name.split('|'));
  const habitats = [...new Set(names.map((n) => n[0]))];
  const odors = [...new Set(names.map((n) => n[1]))];
  const buttons = h(
    'table',
    { id: 'cue-choices', 'aria-label': 'Probability of each possible cue under this prior' },
    h(
      'thead',
      {},
      h(
        'tr',
        {},
        h('th', { scope: 'col' }, 'Water'),
        odors.map((name) => h('th', { scope: 'col' }, name === 'none' ? 'No odor' : name + ' odor')),
      ),
    ),
  );
  const rows = h('tbody');
  for (const water of habitats) {
    const tr = h('tr', {}, h('th', { scope: 'row' }, water));
    for (const odor of odors) {
      const i = obsLabels.indexOf(water + '|' + odor);
      const value = probabilities[i],
        recorded = i === frame.cue;
      const button = modelButton(
        [h('strong', {}, percentText(value)), h('span', {}, 'Cue ' + i + (recorded ? ' · Seen' : ''))],
        () => {
          modelState.alternative = i;
          renderModelStep();
          $('cue-option-' + i).focus({ preventScroll: true });
        },
        {
          id: 'cue-option-' + i,
          'aria-label':
            'Cue ' +
            i +
            ', ' +
            cueReading(i) +
            ', ' +
            percentText(value) +
            (recorded ? ', recorded' : value === 0 ? ', impossible under this prior' : ''),
          'aria-pressed': String(i === selected),
          class: recorded ? 'observed' : value === 0 ? 'unsupported' : '',
        },
      );
      tr.append(h('td', {}, button));
    }
    rows.append(tr);
  }
  buttons.append(rows);
  return buttons;
}
function cueResult(frame, preview) {
  const obs = frame.cue;
  const candidate = preview.result;
  const title = h('h3', {}, 'If the cue were ', h('em', {}, cueReading(preview.cue)));
  if (!candidate)
    return h(
      'div',
      { class: 'cue-result', role: 'status' },
      title,
      h('p', { class: 'cue-verdict' }, 'This cue has zero evidence.'),
      h(
        'p',
        {},
        'Every cell the agent considers possible gives this cue probability zero. The update would divide by zero. No posterior, action or next position can be calculated.',
      ),
      h(
        'a',
        { href: viewLink('calculations', frame.step, 'A/' + preview.cue) },
        'Inspect the cue likelihoods →',
      ),
    );
  const distance = frame.posterior.reduce((d, p, i) => d + Math.abs(p - candidate.posterior[i]) / 2, 0);
  const leader = (state) =>
    maxima(state.posterior)
      .map((i) => '#' + i)
      .join(' & ');
  const choice = (state) =>
    maxima(state.policies.map((p) => p.probability))
      .map((a) => actions[a])
      .join(' & ');
  const outcome =
    obs === preview.cue
      ? 'You selected the recorded cue.'
      : distance < 1e-12
        ? 'The two cues give the same belief to numerical precision.'
        : choice(candidate) !== choice(frame)
          ? 'The highest-weight action changes.'
          : leader(frame) !== leader(candidate)
            ? 'The leading location changes, but the leading action stays the same.'
            : 'The leading location and action stay the same.';
  const rows = [
    ['Evidence', (x) => percentText(x.evidence)],
    ['Most likely cell', leader],
    ['Belief in home', (x) => percentText(x.posterior[home])],
    ['Entropy · nats', (x) => numberText(x.posteriorEntropy, 4)],
    ['Free energy F · nats', (x) => numberText(x.freeEnergy, 4)],
    ['Leading action', choice],
  ];
  return h(
    'div',
    { class: 'cue-result', role: 'status' },
    title,
    h('p', { class: 'cue-verdict' }, outcome),
    h(
      'table',
      { id: 'cue-summary', 'aria-label': 'Recorded and preview calculations' },
      h(
        'thead',
        {},
        h(
          'tr',
          {},
          h('th', { scope: 'col' }, 'Measure'),
          h('th', { scope: 'col' }, 'Recorded'),
          h('th', { scope: 'col' }, 'Preview'),
        ),
      ),
      h(
        'tbody',
        {},
        rows.map(([label, fn]) =>
          h('tr', {}, h('th', { scope: 'row' }, label), h('td', {}, fn(frame)), h('td', {}, fn(candidate))),
        ),
      ),
    ),
    h(
      'p',
      { class: 'hint' },
      'The two beliefs differ by ',
      h('b', {}, percentText(distance)),
      ' of the probability mass. This is half the sum of the absolute changes across cells.',
    ),
  );
}
function cueDistributions(frame, other) {
  const movement = frame.posterior.map((v, i) => ({ i, change: other.posterior[i] - v }));
  const sorted = movement
    .slice()
    .sort((a, b) => Math.abs(b.change) - Math.abs(a.change) || other.posterior[b.i] - other.posterior[a.i]);
  const bars = (label, before, after) => {
    const row = (kind, v) =>
      h(
        'div',
        { class: 'cue-stripe ' + kind },
        h('span', {}, kind === 'recorded' ? 'Recorded' : 'Preview'),
        h('span', { class: 'cue-track', 'aria-hidden': 'true' }, h('i', { style: 'width:' + 100 * v + '%' })),
        h('b', {}, percentText(v)),
      );
    return h(
      'div',
      { class: 'cue-pair' },
      h('strong', {}, label),
      row('recorded', before),
      row('hypothesis', after),
    );
  };
  const prior = frame.prior;
  const cellRows = movement.map(({ i, change }) => [
    cellTitle(i),
    numberText(prior[i]),
    numberText(frame.likelihood[i]),
    numberText(other.likelihood[i]),
    numberText(frame.posterior[i]),
    numberText(other.posterior[i]),
    numberText(100 * change, 4),
  ]);
  const policyRows = other.policies.map((p, i) => [
    actions[i],
    fraction(p.habit),
    numberText(frame.policies[i].efe),
    numberText(p.risk),
    numberText(p.ambiguity),
    numberText(p.efe),
    numberText(p.weight),
    percentText(p.probability),
  ]);
  return [
    h(
      'div',
      { class: 'cue-plots' },
      h(
        'div',
        {},
        h('h3', {}, 'Where did belief change?'),
        h('p', { class: 'hint' }, 'Up to four cells with the largest absolute changes.'),
        sorted
          .filter(({ i }) => other.posterior[i] || frame.posterior[i])
          .slice(0, 4)
          .map(({ i }) => bars(cellTitle(i), frame.posterior[i], other.posterior[i])),
      ),
      h(
        'div',
        {},
        h('h3', {}, 'Would the action change?'),
        h('p', { class: 'hint' }, 'Same habits and preferences. Only the cue changes.'),
        actions.map((name, i) => bars(name, frame.policies[i].probability, other.policies[i].probability)),
      ),
    ),
    revealTable(
      'Likelihood and posterior by location',
      modelTable(
        'cue-rows',
        'Multiply the same prior by each likelihood, then normalize each result separately.',
        ['Location', 'Prior', 'A recorded', 'A preview', 'Recorded q', 'Preview q', 'Change (pp)'],
        cellRows,
      ),
    ),
    revealTable(
      'How the preview scores all four actions',
      modelTable(
        'cue-policies',
        'Preview weights use E × exp(−G). Divide each by the sum of all four weights.',
        ['Action', 'E', 'Recorded G', 'Preview risk', 'Ambiguity', 'Preview G', 'Weight', 'Preview P'],
        policyRows,
      ),
    ),
  ];
}
function renderCueExperiment(frame) {
  const probabilities = D.model.values.A.map((row) => cueEvidence(row, frame.prior));
  const others = probabilities.map((v, i) => (i === frame.cue ? 0 : v));
  const suggested = Math.max(...others) > 0 ? peak(others) : frame.cue;
  const index = modelState.alternative ?? suggested;
  modelState.previewCue = index;
  $('step-link').href = viewLink('whatif', frame.step, index);
  const preview = cuePreview(frame, index);
  const follow = modelButton(
    'Most likely alternative',
    () => {
      modelState.alternative = null;
      renderModelStep();
      $('cue-suggest').focus({ preventScroll: true });
    },
    { id: 'cue-suggest' },
  );
  const body = $('workings');
  const opened = Array.from(body.querySelectorAll('details'), (d) => d.open);
  body.replaceChildren(
    h('div', { class: 'cue-heading' }, h('h2', {}, 'What if the fish sensed something else?'), follow),
    h(
      'p',
      { class: 'cue-intro' },
      'Keep the same starting belief at step ' +
        frame.step +
        '. Choose one cue to preview its effect. The recorded journey stays unchanged.',
    ),
    h(
      'div',
      { class: 'cue-layout' },
      h(
        'div',
        {},
        h('h3', {}, 'How likely is each cue?'),
        h(
          'p',
          { class: 'hint' },
          'These predictions add to 100% before rounding. The outline marks the recorded cue. Dashed cells have zero probability under this prior.',
        ),
        cuePicker(frame, index, probabilities),
        h(
          'p',
          { class: 'hint' },
          modelState.alternative === null
            ? 'Following the most likely alternative.'
            : 'This preview cue stays selected when you change steps.',
        ),
      ),
      cueResult(frame, preview),
    ),
    ...(preview.result ? cueDistributions(frame, preview.result) : []),
    h('p', {}, h('a', { href: '#belief' }, 'Return to the recorded update →')),
  );
  body.querySelectorAll('details').forEach((d, i) => (d.open = !!opened[i]));
}
