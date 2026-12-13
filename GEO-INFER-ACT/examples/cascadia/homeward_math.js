// One mathematical kernel for recorded frames and single-observation previews.
// All inputs are read-only. Neither function has access to the simulated position.
function maxima(row) {
  const high = Math.max(...row);
  return row.flatMap((p, i) => (p === high ? [i] : []));
}
function modelPrediction(B, posterior, action) {
  return B.map((row) => row.reduce((sum, entry, i) => sum + entry[action] * posterior[i], 0));
}
function cueEvidence(likelihood, prior) {
  return prior.reduce((z, p, i) => z + likelihood[i] * p, 0);
}
function cueInference(values, prior, cue) {
  const { A, B, C, E } = values;
  const sum = (xs) => xs.reduce((a, b) => a + b, 0);
  const dot = (xs, ys) => sum(xs.map((x, i) => x * ys[i]));
  const entropy = (xs) => -sum(xs.map((x) => (x === 0 ? 0 : x * Math.log(x))));
  const likelihood = A[cue],
    joint = prior.map((p, i) => p * likelihood[i]),
    evidence = cueEvidence(likelihood, prior);
  if (evidence === 0) return null;
  if (!(evidence > 0) || !Number.isFinite(evidence)) throw new Error('Invalid cue probability.');
  const posterior = joint.map((x) => x / evidence);
  const complexity = sum(posterior.map((q, i) => (q === 0 ? 0 : q * Math.log(q / prior[i]))));
  const inaccuracy = -sum(posterior.map((q, i) => (q === 0 ? 0 : q * Math.log(likelihood[i]))));
  const freeEnergy = -Math.log(evidence);
  const maxC = Math.max(...C),
    logZ = maxC + Math.log(sum(C.map((c) => Math.exp(c - maxC))));
  const preferred = C.map((c) => Math.exp(c - logZ));
  const cueEntropy = prior.map((_, i) => entropy(A.map((row) => row[i])));
  const policies = E.map((habit, a) => {
    const states = modelPrediction(B, posterior, a),
      outcomes = A.map((row) => dot(row, states));
    const ambiguity = dot(states, cueEntropy),
      outcomeEntropy = entropy(outcomes);
    const riskTerms = outcomes.map((p, i) => (p === 0 ? 0 : p * (Math.log(p) - C[i] + logZ)));
    const risk = sum(riskTerms),
      cost = logZ - dot(outcomes, C),
      gain = outcomeEntropy - ambiguity;
    const efe = risk + ambiguity;
    return {
      states,
      outcomes,
      riskTerms,
      ambiguity,
      outcomeEntropy,
      risk,
      cost,
      gain,
      efe,
      habit,
      weight: habit * Math.exp(-efe),
      negativeEfe: logZ - efe,
    };
  });
  const weightSum = sum(policies.map((p) => p.weight));
  if (!(weightSum > 0)) throw new Error('No action has a positive finite weight.');
  policies.forEach((p) => {
    p.probability = p.weight / weightSum;
  });
  return {
    cue,
    prior,
    likelihood,
    joint,
    evidence,
    posterior,
    freeEnergy,
    complexity,
    inaccuracy,
    priorEntropy: entropy(prior),
    posteriorEntropy: entropy(posterior),
    logZ,
    preferred,
    cueEntropy,
    policies,
    weightSum,
  };
}

// Only a recorded observation can be checked against the simulation.
function modelCalculation(values, steps, t) {
  const prior = steps.prior[t],
    selected = steps.action[t],
    cue = steps.observation[t];
  const frame = cueInference(values, prior, cue);
  if (!frame) throw new Error('This cue has zero evidence under the agent’s prior.');
  const { policies, posterior, freeEnergy, complexity, inaccuracy, posteriorEntropy } = frame;
  const largestError = (xs, ys) => Math.max(...xs.map((x, i) => Math.abs(x - ys[i])));
  const predictedPrior =
    t === 0 ? values.D : modelPrediction(values.B, steps.posterior[t - 1], steps.action[t - 1]);
  const recorded = steps.policies[t];
  const negativeScores = steps.backend_scores[t];
  const backendError = Math.max(...policies.map((p, i) => Math.abs(p.negativeEfe - negativeScores[i])));
  const scores = policies.map((p, i) => {
    const r = recorded[i];
    return largestError(
      [p.efe, p.risk, p.ambiguity, p.gain, p.cost, p.cost - p.gain],
      [r.efe, r.risk, r.ambiguity, r.epistemic_value, r.pragmatic_cost, r.efe],
    );
  });
  const errors = {
    prior: largestError(predictedPrior, prior),
    posterior: largestError(posterior, steps.posterior[t]),
    freeEnergy: Math.max(
      Math.abs(freeEnergy - steps.free_energy[t]),
      Math.abs(freeEnergy - complexity - inaccuracy),
    ),
    entropy: Math.abs(posteriorEntropy - steps.posterior_entropy[t]),
    terms: Math.max(...scores),
    nextPrior: largestError(policies[selected].states, steps.next_prior[t]),
    nextFrame: t + 1 < steps.count ? largestError(policies[selected].states, steps.prior[t + 1]) : null,
    identityGap: Math.abs(backendError - steps.identity_gap[t]),
    backend: backendError,
    policy: largestError(
      policies.map((p) => p.probability),
      recorded.map((r) => r.probability),
    ),
  };
  const agrees =
    Object.entries(errors).every(
      ([name, x]) =>
        x === null ||
        (Number.isFinite(x) && (name === 'backend' ? x < 1e-5 : name === 'policy' ? x <= 1e-5 : x <= 1e-10)),
    ) &&
    selected === recorded.findIndex((p) => p.probability === Math.max(...recorded.map((r) => r.probability)));
  return { ...frame, step: t, selected, predictedPrior, errors, agrees };
}
