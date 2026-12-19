# NS.4 — Intelligent observation and calibrated range

18 December 2026 · Independent reconstruction research addendum to plan v1.56.1. [NS.3](NEGATIVE_SPACE_NS3.md) · [Kit implementation/protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/a8020d6197cd8b2e7ab576374c774fa425b70bad/docs/round2/STEP_NS4.md) · [Published aggregate](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/a8020d6197cd8b2e7ab576374c774fa425b70bad/results/round2/ns4/measurements.json).

Two sequential requests per active policy, fixed and adaptive separately for masks and simulated calibrated first-hit range. Rank views using uncertain candidate geometry and received readings only; candidate simulations never authorize edits. First-hit intervals are DDA traversal ordinals, not measured metric depth or RGB inference. Empty prefixes and protected possible-hit intervals support a fresh remove-only transaction with at least two independent line directions per cell and at least one new source (active arms). New strokes limited to 96 cells, total 2,048, 32 attempts; retain foreground/topology/path gates and exact rollback. Disjoint held-out accurate range observations can only veto, never authorize. In a physical setting that extra review also has an acquisition cost.

62 fresh cases (52 accurate when available, 10 corrupted/misregistered). All active arms made 124 requests. Compared after the same accurate independent review:

| Policy | Valid cells, accurate sources | Valid cells, 20 visible blind recesses | Wrong cells before review, corrupted sources |
|---|---:|---:|---:|
| No edit / initial two | 0 | 0 | 0 |
| Fixed mask | 7,965 | 0 | 3,512 |
| Adaptive mask | 8,117 | 0 | 3,804 |
| Fixed range (two near-top) | 18,563 | 8,285 | 5,098 |
| Adaptive range | 18,396 | 8,118 | 5,098 |

All six wrong-path transactions in each active arm were vetoed in the corrupted cases, and no final wrong cells remained under these controlled, accurate independent review fixtures. Two missing-review cases were vetoed for each range arm (1,224 intended cells). Fixed range recovers 79.96% of 10,362 blind-recess target cells; zero with mask arms. Adaptive mask gained 152 cells (+1.91%); adaptive range chose the same unordered pair as the fixed baseline in 61/62 cases and lost 167 cells on a sloped-floor case. No general advantage for adaptive range demonstrated. Both interval fixtures preserve the uncertainty band; hidden sealed voids and unobservable pairs remain untouched. No proof of real-camera, real sensor or continuous geometry performance.

545 local kit tests passed (33 new), 372 scratch transactions including controls restored original bytes. Public-only repeat reproduced both requests and freeze bytes. Full private evidence in Library. Renderer runtime, pin, production assets, legacy PDFs and 10A.1 deformation queue unchanged.

## Next NS.5

Challenge the chooser with varied opening surfaces/orientations, blocked views, unknown pose and scale, noisy and shifted range; compare matched fixed/adaptive sparse ray or close-up budgets, including review cost. Preserve independent protected-surface checks, genuinely unknown cells, and rollback. No automatic edits to Kai or ordinary-photo claims before transfer is validated.
