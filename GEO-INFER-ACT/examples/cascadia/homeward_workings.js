// Explanations follow the active trace. A different action changes only the preview.
function modelTable(id, title, head, rows, selected = -1) {
  return h(
    'div',
    { class: 'working-scroll', tabindex: 0, 'aria-label': title, role: 'region' },
    h(
      'table',
      { id, class: 'working-table' },
      h('caption', {}, title),
      h(
        'thead',
        {},
        h(
          'tr',
          {},
          head.map((name) => h('th', { scope: 'col' }, name)),
        ),
      ),
      h(
        'tbody',
        {},
        rows.map((row, i) =>
          h(
            'tr',
            { class: i === selected ? 'picked' : null },
            row.map((v, j) => (j === 0 ? h('th', { scope: 'row' }, v) : h('td', {}, v))),
          ),
        ),
      ),
    ),
  );
}
function workingSteps(...rows) {
  return h(
    'ol',
    { class: 'worked' },
    rows.map(([label, formula, numeric, explain]) =>
      h(
        'li',
        {},
        h('h3', {}, label),
        h('div', { class: 'equation' }, formula),
        h('div', { class: 'substitute' }, numeric),
        h('p', {}, explain),
      ),
    ),
  );
}
function revealTable(label, child) {
  return h('details', {}, h('summary', {}, label), child);
}
function chooseWorking(title, field, control) {
  return h('div', { class: 'working-title' }, h('h2', {}, title), h('label', {}, field + ' ', control));
}
function magnitude(x) {
  return h(
    'span',
    { class: 'mass' },
    h('span', { 'aria-hidden': 'true' }, h('i', { style: 'width:' + Math.min(100, x * 100) + '%' })),
    percentText(x),
  );
}
function beliefWorking(f) {
  const i = modelCell(),
    t = f.step;
  const n = (x) => numberText(x, 7);
  const exact = (x) => (t === 0 ? fraction(x) : n(x));
  const posteriorChange = f.posterior[i] - f.prior[i];
  const start =
    t === 0
      ? 'Before the first observation, the prior is D.'
      : 'The preceding action was ' +
        actions[D.steps.action[t - 1]] +
        '. Its B slice carries the last posterior forward to this prior.';
  const shift =
    posteriorChange === 0
      ? 'The cue leaves this cell’s probability unchanged.'
      : 'This cell ' +
        (posteriorChange > 0 ? 'gains ' : 'loses ') +
        numberText(Math.abs(posteriorChange) * 100, 3) +
        ' percentage points.';
  const joint = exact(f.joint[i]),
    z = exact(f.evidence);
  // At the first observation both operands are dyadic. Their ratio is exact.
  function firstRatio() {
    let numerator = f.joint[i],
      denominator = f.evidence;
    for (let k = 0; k < 53 && (!Number.isInteger(numerator) || !Number.isInteger(denominator)); k++) {
      numerator *= 2;
      denominator *= 2;
    }
    if (!Number.isSafeInteger(numerator) || !Number.isSafeInteger(denominator)) return '';
    let a = numerator,
      b = denominator;
    while (b) {
      const residue = a % b;
      a = b;
      b = residue;
    }
    return numerator / a + '/' + denominator / a + ' ≈ ';
  }
  const cellsTable = modelTable(
    'belief-rows',
    'Bayesian update for every possible location',
    ['Cell', 'Prior', 'Cue likelihood', 'Joint weight', 'Posterior', 'Recorded', 'Change (pp)'],
    cells.map((_, j) => [
      cellTitle(j),
      n(f.prior[j]),
      fraction(f.likelihood[j]),
      n(f.joint[j]),
      magnitude(f.posterior[j]),
      n(D.steps.posterior[t][j]),
      numberText(100 * (f.posterior[j] - f.prior[j]), 4),
    ]),
    i,
  );
  return [
    chooseWorking('How did this cue change the belief?', 'Cell', cellPicker()),
    h(
      'p',
      { class: 'working-lead' },
      'At ' + cellTitle(i) + ' the probability changes from ',
      h('strong', {}, percentText(f.prior[i])),
      ' to ',
      h('strong', {}, percentText(f.posterior[i])),
      '. ' + shift,
    ),
    workingSteps(
      [
        'Weight this cell',
        'wᵢ = priorᵢ × A[cue, i]',
        exact(f.prior[i]) + ' × ' + fraction(f.likelihood[i]) + ' = ' + joint,
        start + ' A[' + f.cue + ', ' + i + '] gives the likelihood of the observed cue here.',
      ],
      [
        'Sum across all cells',
        'Z = Σⱼ wⱼ',
        'Z = ' + z + ' ≈ ' + percentText(f.evidence),
        'The probability of observing ' +
          cueTitle(f.cue) +
          ' odor comes from all ' +
          cells.length +
          ' possibilities.',
      ],
      [
        'Normalize the weights',
        'qᵢ = wᵢ / Z',
        joint + ' ÷ ' + z + ' → ' + (t === 0 ? firstRatio() : '') + n(f.posterior[i]),
        f.prior[i] === 0
          ? 'A cell with zero prior mass stays at zero in this update.'
          : 'The posterior is the updated distribution over locations. It sums to one.',
      ],
    ),
    h(
      'div',
      { class: 'working-line' },
      h('h3', {}, 'Free energy of the observation'),
      h('div', { class: 'equation' }, 'F = −ln Z = ' + n(f.freeEnergy) + ' nats'),
      h(
        'p',
        {},
        'Here Bayes’ rule gives the exact posterior. Free energy equals the surprise of the observed cue.',
      ),
      h(
        'div',
        { class: 'substitute' },
        'KL(q ‖ prior) + E_q[−ln A] = ' + n(f.complexity) + ' + ' + n(f.inaccuracy) + ' = ' + n(f.freeEnergy),
      ),
      h(
        'p',
        { class: 'hint' },
        'The first term measures how far belief moved. The second is the average cost of explaining the cue under the updated belief. Zero-weight terms contribute zero.',
      ),
      h(
        'p',
        {},
        'Uncertainty H = −Σ p ln p changed from ' +
          n(f.priorEntropy) +
          ' to ' +
          n(f.posteriorEntropy) +
          ' nats.',
      ),
    ),
    cellsTable,
    h('a', { href: '#policy' }, 'Next · Score the four actions →'),
  ];
}
function policyWorking(f) {
  const a = modelAction(),
    p = f.policies[a],
    n = (x) => numberText(x, 6);
  const min = Math.min(...f.policies.map((x) => x.efe)),
    best = f.policies.flatMap((x, i) => (Math.abs(x.efe - min) < 1e-12 ? [actions[i]] : []));
  const r = D.steps.policies[f.step];
  const scores = modelTable(
    'policy-rows',
    'All actions · one step ahead',
    ['Action', 'Risk', 'Ambiguity', 'G', 'Habit E', 'Weight', 'Calculated', 'Recorded'],
    f.policies.map((v, i) => [
      actions[i] + (i === f.selected ? ' · chosen' : ''),
      n(v.risk),
      n(v.ambiguity),
      n(v.efe),
      fraction(v.habit),
      n(v.weight),
      magnitude(v.probability),
      n(r[i].probability),
    ]),
    a,
  );
  const cues = modelTable(
    'policy-cues',
    'Outcomes predicted for ' + actions[a],
    ['Cue', 'Predicted P(o)', 'C (nats)', 'Preferred P(o)', 'Risk term', 'Cost term'],
    p.outcomes.map((v, i) => [
      cueTitle(i),
      magnitude(v),
      numberText(D.model.values.C[i], 3),
      n(f.preferred[i]),
      n(p.riskTerms[i]),
      n(v * (f.logZ - D.model.values.C[i])),
    ]),
  );
  const detail = modelTable(
    'policy-states',
    'Contributions to ambiguity for ' + actions[a],
    ['Next cell', 'Predicted mass', 'H(A column)', 'Weighted entropy'],
    p.states.map((v, i) => [cellTitle(i), magnitude(v), n(f.cueEntropy[i]), n(v * f.cueEntropy[i])]),
  );
  return [
    chooseWorking('Why was ' + actions[f.selected] + ' chosen?', 'Inspect', actionPicker()),
    h(
      'p',
      { class: 'working-lead' },
      'Lowest expected free energy · ',
      h('strong', {}, best.join(' and ')),
      '. The agent combines each score with its habit and takes the action with the largest recorded probability.',
    ),
    scores,
    h(
      'h3',
      { class: 'action-explainer' },
      'Working for ' + actions[a] + (a === f.selected ? ' · chosen' : ' · alternative'),
    ),
    workingSteps(
      [
        'Predict cues',
        'r = Bₐ q     u = A r',
        'H(u) = ' + n(p.outcomeEntropy) + ' nats',
        'Move the posterior q through B for this action. Apply A to the predicted locations r to get the distribution u over the next cue.',
      ],
      [
        'Score the prediction',
        'G = risk + ambiguity',
        n(p.risk) + ' + ' + n(p.ambiguity) + ' = ' + n(p.efe),
        'Risk compares predicted cues with softmax(C). Ambiguity measures how noisy sensing is in the predicted cells. Lower G favors the action.',
      ],
      [
        'Include habit',
        'P(a) ∝ Eₐ × exp(−Gₐ)',
        fraction(p.habit) + ' × exp(−' + n(p.efe) + ') / ' + n(f.weightSum) + ' = ' + n(p.probability),
        'Divide the weight by the sum across all four actions. A habit of zero makes an action unavailable.',
      ],
    ),
    h(
      'div',
      { class: 'working-line' },
      h('h3', {}, 'Two ways to compute the same score'),
      h(
        'div',
        { class: 'equation' },
        'G = pragmatic cost − information gain = ' +
          n(p.cost) +
          ' − ' +
          n(p.gain) +
          ' = ' +
          n(p.cost - p.gain),
      ),
      h(
        'p',
        {},
        'Cost averages −ln preferred probability across predicted outcomes. Information gain subtracts ambiguity from outcome entropy. All logarithms use base e.',
      ),
      h(
        'div',
        { class: 'substitute' },
        'log Σ exp(C) − G = ' + n(f.logZ) + ' − ' + n(p.efe) + ' = ' + n(p.negativeEfe),
      ),
      h(
        'p',
        { class: 'hint' },
        'The recorded pymdp negative expected free energy is ' +
          n(D.steps.backend_scores[f.step][a]) +
          '. The log partition is the common offset for every action.',
      ),
    ),
    revealTable(
      'Risk and cost by cue',
      h(
        'div',
        {},
        h(
          'p',
          {},
          'Preferred probabilities are exp(C) normalized across cues. Risk is Σ u ln(u / preferred). Individual terms can be negative.',
        ),
        cues,
      ),
    ),
    revealTable('Ambiguity by predicted cell', detail),
    h('a', { href: '#forecast' }, 'Next · Follow the movement →'),
  ];
}
function forecastWorking(f) {
  const t = f.step,
    a = modelAction(),
    p = f.policies[a],
    highest = Math.max(...p.states),
    destinations = p.states.flatMap((v, i) => (v === highest ? [i] : [])),
    j = modelState.destination ?? destinations[0],
    m = D.model.values,
    world = D.environment?.values ?? m;
  const n = (x) => numberText(x, 7),
    actual = a === f.selected,
    shown = $('truth').checked;
  const values = m.B[j].map((r) => r[a]),
    contributions = values.map((v, i) => v * f.posterior[i]);
  const terms = contributions.map((v, i) => [i, v]).filter((pair) => pair[1] > 0);
  const row = terms.map(([i, v]) => fraction(values[i]) + ' × ' + n(f.posterior[i])).join(' + ') || '0';
  const distribution = modelTable(
    'forecast-rows',
    'One-step prediction for ' + actions[a],
    ['Destination', 'Predicted', 'Recorded next prior', 'Observed next cell'],
    p.states.map((v, i) => [
      cellTitle(i),
      magnitude(v),
      actual ? n(D.steps.next_prior[t][i]) : '—',
      actual && shown && t + 1 < N ? (D.steps.true_state[t + 1] === i ? 'Yes' : '') : '—',
    ]),
    j,
  );
  const data = [
    chooseWorking('Where could the fish move?', 'Preview', actionPicker()),
    h(
      'p',
      { class: 'working-lead' },
      actual
        ? 'The selected action is ' + actions[a] + '.'
        : 'Alternative action · ' + actions[a] + '. The recorded action remains ' + actions[f.selected] + '.',
      destinations.length === 1
        ? ' The most likely next cell is '
        : ' The most likely next cells are tied at ' + percentText(highest) + ' each · ',
      h('strong', {}, destinations.map(cellTitle).join(', ')),
      '.',
    ),
    h(
      'div',
      { class: 'working-line' },
      chooseWorking('Predict a destination', 'Cell', cellPicker('destination')),
      h(
        'p',
        {},
        'The agent weights each possible starting location by its posterior, then sums the ways to reach ' +
          cellTitle(j) +
          '.',
      ),
      h('div', { class: 'equation' }, 'P(next = ' + j + ') = Σᵢ B[' + j + ', i, ' + a + '] × qᵢ'),
      h('div', { class: 'substitute' }, row + ' = ' + n(p.states[j])),
      h(
        'p',
        { class: 'hint' },
        terms.length +
          ' nonzero contributions. ' +
          (actual
            ? 'Recorded next prior for this cell · ' + n(D.steps.next_prior[t][j])
            : 'There is no recorded outcome for this alternative.'),
      ),
    ),
  ];
  if (shown) {
    const from = D.steps.true_state[t];
    data.push(
      h(
        'div',
        { class: 'working-line' },
        h('h3', {}, 'If the starting cell is known'),
        h(
          'p',
          {},
          'The simulator is at ' +
            cellTitle(from) +
            '. Conditioning on this one location gives a different question from averaging over the fish’s belief.',
        ),
        h(
          'div',
          { class: 'law-pair' },
          h('div', {}, 'Agent · reach #' + j + ' ', h('b', {}, percentText(m.B[j][from][a]))),
          h('div', {}, 'Environment · reach #' + j + ' ', h('b', {}, percentText(world.B[j][from][a]))),
        ),
        h(
          'p',
          {},
          !actual
            ? 'This is a preview only.'
            : t + 1 < N
              ? 'The recorded next cell is ' + cellTitle(D.steps.true_state[t + 1]) + '.'
              : 'This is the last observation. A next prior was calculated, but no later location was observed.',
        ),
      ),
    );
  } else
    data.push(
      h('p', {}, 'Reveal the location in Journey to compare environment movement with the observed path.'),
    );
  data.push(distribution, h('a', { href: '#map' }, 'Return to the recorded journey →'));
  return data;
}
function renderWorkings(f, view) {
  const body = $('workings');
  const rows = Object.entries(f.errors).map(([name, x]) => [
    name,
    x === null ? 'No further frame' : sci(x),
    name === 'backend' ? '< 1e−5' : name === 'policy' ? '≤ 1e−5' : '≤ 1e−10',
  ]);
  const fn = { belief: beliefWorking, policy: policyWorking, forecast: forecastWorking }[view];
  const opened = new Set(Array.from(body.querySelectorAll('details[open]'), (d) => d.firstChild.textContent));
  body.replaceChildren(
    ...fn(f),
    revealTable(
      'Numerical checks for this step',
      modelTable(
        'calculation-checks',
        'Maximum absolute discrepancies between reconstruction and record',
        ['Quantity', 'Difference', 'Tolerance'],
        rows,
      ),
    ),
  );
  for (const d of body.querySelectorAll('details')) d.open = opened.has(d.firstChild.textContent);
}
