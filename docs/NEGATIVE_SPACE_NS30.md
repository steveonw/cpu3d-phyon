# Negative space NS.30 — Independent illumination

Synthetic kit-side read-only radiometric experiment; no renderer runtime transition or production change.

64 scenes, 128 matched observation arms on analytic curved source anchors. Six observations each: move camera under one light, or keep camera fixed and independently change six known directions. Simulated ambient/Lambert diffuse, forward sphere-ray cast shadow, glossy half-vector lobe; sparse independently declared material readings. Source normals supplied, not recovered; exact point correspondence except explicit shift control. No JPEG/real camera validation or global illumination.

The calibrated fit recovers all 1,055 unobstructed dark/bright/thin paint anchors, 285/445 mixed paint+shadow and 259/445 occluded; zero off-mark proposals in these five families. The two exact outgoing-attenuation controls each admit 445 appearance-only false intrinsic-material hypotheses. The honest sparse material readings contradict 111; deliberately false readings incorrectly corroborate 111. Total honest corroboration 405. Novel optical agreement does not prove intrinsic paint. Fixed-light camera arm abstains; naive false calls 2,531 vs 890 for changed light. Ordinary cast shadows, gloss, raised bumps and recessed dents admit no paint candidates, but have non-diffuse residual signs. No repair or material authorization. Exact packet/replay and scoring seals.

Next NS.31: independently solved normals/albedo, curvature/concavity sign and conditioning, held-out illumination and integrability controls. Then NS.32 bounded brush integration, then temporary text→references→3D→inspection/repair→export workflow and blind operator trial. Keep inferred imagery separate from measured evidence. 10A.1 deformation stabilization remains separately queued. No Kai changes.

Public kit protocol and results: https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/d7f8788c6b6d8ba7ed7fa6594e08286e92a12cb4/docs/round2/STEP_NS30.md
