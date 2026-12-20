# Confirmation family: registered claims and the Holm sensitivity

_Generated 2026-12-18 23:03 UTC · commit `8625561` · from `research/reports/confirmation-family.json`, written by the confirmation runners._

Addendum V, section 4. Each primary keeps its own registered claim rule; that rule decides. Holm's step-down adjustment across the 18 primaries (family-wise 5%, two-sided bootstrap p-values; for a primary that needs two intervals, the larger p) is a sensitivity. A primary not yet run counts with p = 1. Analysis of retrospective reconstructions, not betting advice.

| Study   | Primary                                            | Addendum | Estimate (95% CI)                                                        | p      | Registered rule     | Holm     |
| ------- | -------------------------------------------------- | -------- | ------------------------------------------------------------------------ | ------ | ------------------- | -------- |
| MS-043  | S1 Pinnacle lead share                             | C        | +0.7414 (+0.6913 to +0.7885)                                             | 0.0000 | claim               | survives |
| MS-043  | S2 stale-retail CLV                                | C        | +0.4737 (+0.3822 to +0.5718)                                             | 0.0000 | claim               | survives |
| MS-043  | S3 steam continuation                              | C        | +0.1684 (+0.0763 to +0.2735)                                             | 0.0000 | claim               | survives |
| MS-043  | S2b CLV at −110 or better                          | D        | +0.5097 (+0.3782 to +0.6520)                                             | 0.0000 | claim               | survives |
| MS-043  | S2c price-aware value                              | H        | -0.0079 (-0.0172 to +0.0021)                                             | 0.1080 | no claim            | –        |
| MS-046  | G1 log-loss difference                             | G        | +0.4065 (+0.2386 to +0.5757)                                             | 0.0000 | no claim            | –        |
| MS-046  | G2 value of predicted-positive positions           | G        | +0.0171 (-0.0174 to +0.0566)                                             | 0.3852 | no claim            | –        |
| MS-047  | I1 news priced inside the window                   | I        | +0.0553 (-0.0312 to +0.1648)                                             | 0.2648 | no claim            | –        |
| MS-047  | I2 retail lag value                                | I        | +0.0506 (-0.0009 to +0.0978)                                             | 0.0532 | no claim            | –        |
| MS-050  | J1 openers                                         | J        | -0.0177 (-0.0452 to +0.0124)                                             | 0.2400 | no claim            | –        |
| MS-050  | J2 stale totals                                    | J        | -0.0116 (-0.0197 to -0.0028)                                             | 0.0072 | no claim            | –        |
| MS-051  | K1 stale exchange prices                           | K        | -0.0138 (-0.0186 to -0.0091)                                             | 0.0000 | no claim            | –        |
| MS-051  | K1n Novig                                          | L        | +0.0006 (-0.0049 to +0.0060)                                             | 0.8164 | no claim            | –        |
| MS-057  | slope of the move to the close on the disagreement | O        | +0.1223 (-0.0027 to +0.2294)                                             | 0.0548 | no claim            | –        |
| MS-054  | A moneyline versus own spread                      | P (R)    | -0.0319 (-0.0541 to -0.0108)                                             | 0.0044 | no claim            | –        |
| MS-054  | B corroborated, engine and direct                  | S        | engine +0.0031 (-0.0102 to +0.0316); direct -0.0541 (-0.0827 to +0.0373) | 0.7348 | no claim            | –        |
| MS-055b | alternates, engine and direct                      | Q (R)    | engine +0.0360 (+0.0260 to +0.0456); direct -0.0621 (-0.0748 to -0.0485) | 0.0000 | no claim            | –        |
| MS-056  | wind-revision positions                            | U        | –                                                                        | –      | not run yet (p = 1) | –        |

**Registered claims:** 4 of 17 primaries run (MS-043 S1, MS-043 S2, MS-043 S3, MS-043 S2b). **Surviving Holm:** 4 (MS-043 S1, MS-043 S2, MS-043 S3, MS-043 S2b).

MS-043's S4 and S5 are registered as descriptive (no test) and are not in the family.

**Not run yet:** MS-056 wind. This summary is provisional until they are.
