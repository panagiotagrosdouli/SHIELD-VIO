# Prospective map correction shadow: actual next-observation evaluation

Each existing shadow correction candidate is generated without truth, then
evaluated only against the next matched map observation (strictly later with
a 200 ms separation margin and <=1.5 s age). The archived map database SHA256
must match the trial receipt. The original mapping truth anchor fixes the
world gauge; trial truth is used only for scoring, never for fitting
corrections. The frozen original alignment is the comparator on exactly
the same evaluated samples. An absent candidate is not silently replaced.
Changes within 1 mm are reported as unchanged.

| Run | Moving verdict | Later moving pairs | Fixed mean position error (m) | Shadow mean position error (m) |
|---|---|---:|---:|---:|
| [50627550483](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50627550483) strict | FAIL | 2 | 0.21018 | 0.21001 |
| [50628567567](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50628567567) bootstrap | PASS | 3 | 0.24918 | 0.21658 |
| [50632677562](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50632677562) post-motion | PASS | 3 | 0.17771 | 0.19406 |

Across the first three runs’ later pairs, including mostly stationary observations, fixed /
shadow mean errors were 0.19954/0.30270 m (59 pairs), 0.26724/0.15211 m
(51 pairs), and 0.19895/0.19385 m (208 pairs), respectively. The strict arm's
prospective correction can therefore worsen position error by about 0.11 m;
the post-motion arm has a moving pair worsening by about 0.05 m. The existing
candidate cannot be promoted to active map correction on this evidence.
No thresholds are tuned, no safety verdicts altered, no controller authority
granted. The sample counts are small and correlated; unequal durations and
selection of eligible pairs prevent population-level or causal conclusions.

For the additional [live-stop abort](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/50633827816),
the five moving holdout pairs worsen from 0.26064 m fixed to 0.29584 m
shadow mean error (zero improved, three worsened, two unchanged).
The aggregate over 239 eligible pairs improves from 0.26938 to 0.03906 m,
but is dominated by stationary observations. This reinforces the need for
motion-stratified evidence rather than promoting the shadow correction.
