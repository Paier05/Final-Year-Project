## ls20

### Per round (seeds 1–5)

| round | version | parent | mean score | clears | tokens per clear | tokens per cleared ep. (median) | actions per cleared ep. (median) | tokens per episode (median) | Meta LLM tokens | gate | reason |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | v0 | — | 0.749 | 1/5 | 2,686,026 | 90,762 | 33 | 585,836 | 0 | baseline | v0 is the starting parent |
| 1 | v1 | v0 | 0.634 | 0/5 | no clear | — | — | 777,079 | 20,352 | rejected | no gate-score gain (-0.2104; progress -0.1143, cost +0.1923) |
| 2 | — | v0 | — | — | — | — | — | — | 48,104 | no child | every proposed edit was dropped at Validate |
| 3 | — | v0 | — | — | — | — | — | — | 51,479 | no child | every proposed edit was dropped at Validate |
| 4 | — | v0 | — | — | — | — | — | — | 50,959 | no child | every proposed edit was dropped at Validate |
| 5 | v5 | v0 | 0.474 | 0/5 | no clear | — | — | 961,184 | 26,951 | rejected | no gate-score gain (-0.4359; progress -0.2743, cost +0.3231) |
| 6 | v6 | v0 | 0.634 | 0/5 | no clear | — | — | 906,615 | 27,361 | rejected | no gate-score gain (-0.2265; progress -0.1143, cost +0.2245) |
| 7 | v7 | v0 | 0.634 | 0/5 | no clear | — | — | 831,448 | 27,491 | rejected | no gate-score gain (-0.2251; progress -0.1143, cost +0.2218) |
| 8 | v8 | v0 | 0.543 | 0/5 | no clear | — | — | 767,149 | 27,724 | rejected | no gate-score gain (-0.3127; progress -0.2057, cost +0.2140) |
| 9 | — | v0 | — | — | — | — | — | — | 57,401 | no child | every proposed edit was dropped at Validate |
| 10 | — | v0 | — | — | — | — | — | — | 60,395 | no child | every proposed edit was dropped at Validate |

### Rounds 1–5 vs rounds 6–10

| | best before → after | gain | tokens per clear of the best: before → after | accepted | edits proposed | dropped (by check) | player tokens | Meta LLM tokens | wall time (h) | gain per 1M tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| rounds 1-5 | v0 (0.7486) → v0 (0.7486) | +0.000 | 2,686,026 → 2,686,026 | 0 | 15 | 12 (skill-name check 4, fact-check 3, repeat 3, skill test 2) | 8,884,155 | 197,845 | 3.47 | 0.0 |
| rounds 6-10 | v0 (0.7486) → v0 (0.7486) | +0.000 | 2,686,026 → 2,686,026 | 0 | 11 | 7 (repeat 2, fact-check 2, skill test 1, static tests 1, skill-name check 1) | 12,328,045 | 200,372 | 4.32 | 0.0 |

### The Meta LLM, rounds 1–5 vs 6–10

| | edits proposed | dropped | share dropped | repeats dropped | repeat rate | rounds with a child | Meta input, mean / max (chars) | 'Rejected since parent' max (chars) | Meta LLM tokens |
|---|---|---|---|---|---|---|---|---|---|
| rounds 1-5 | 15 | 12 | 80% | 3 | 20% | 2/5 | 52,023 / 57,450 | 8,511 | 197,845 |
| rounds 6-10 | 11 | 7 | 64% | 2 | 18% | 3/5 | 59,585 / 60,969 | 8,783 | 200,372 |

### How the candidates' episodes ended

| | episodes | end reasons | cell errors per episode | parse failures per episode |
|---|---|---|---|---|
| rounds 0-5 | 15 | budget_actions 14, level1_solved 1 | 6.47 | 1.8 |
| rounds 6-10 | 15 | budget_actions 15 | 8.27 | 1.93 |

### best@r5 (v0) → best@r10 (v0)

Same version: nothing changed.

## ft09

### Per round (seeds 1–5)

| round | version | parent | mean score | clears | tokens per clear | tokens per cleared ep. (median) | actions per cleared ep. (median) | tokens per episode (median) | Meta LLM tokens | gate | reason |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | v0 | — | 0.450 | 0/5 | no clear | — | — | 449,078 | 0 | baseline | v0 is the starting parent |
| 1 | v1 | v0 | 0.750 | 0/5 | no clear | — | — | 842,173 | 17,085 | accepted | gate-score gain +0.2223 > 0 and drop -0.5331 <= 0.1 |
| 2 | v2 | v1 | 0.800 | 1/5 | 4,290,683 | 471,924 | 172 | 907,547 | 21,782 | accepted | gate-score gain +0.0495 > 0 and drop +0.0192 <= 0.1 |
| 3 | v3 | v2 | 0.750 | 1/5 | 2,436,982 | 51,637 | 30 | 611,266 | 21,086 | rejected | worst-episode drop +0.1349 > delta 0.1 |
| 4 | v4 | v2 | 0.750 | 1/5 | 3,721,734 | 551,648 | 149 | 663,981 | 24,661 | rejected | no gate-score gain (-0.0149; progress -0.0500, cost -0.0702) |
| 5 | v5 | v2 | 0.800 | 1/5 | 2,618,651 | 184,081 | 72 | 511,789 | 49,779 | accepted | tie on progress (|+0.0000| <= eps 0.05); child cheaper (cost -0.1964); drop -0.1029 <= 0.1 |
| 6 | v6 | v5 | 0.950 | 4/5 | 802,891 | 399,610 | 57.5 | 565,634 | 22,717 | accepted | gate-score gain +0.1835 > 0 and drop +0.0696 <= 0.1 |
| 7 | v7 | v6 | 0.900 | 3/5 | 1,199,786 | 297,311 | 101 | 906,746 | 23,377 | rejected | tie on progress (|-0.0500| <= eps 0.05); child not cheaper (cost +0.0882) |
| 8 | v8 | v6 | 1.000 | 5/5 | 372,731 | 287,306 | 51 | 287,306 | 52,308 | accepted | gate-score gain +0.1447 > 0 and drop -0.3725 <= 0.1 |
| 9 | v9 | v8 | 0.950 | 4/5 | 526,552 | 198,766 | 32.5 | 342,725 | 23,931 | rejected | no gate-score gain (-0.0529; progress -0.0500, cost +0.0059) |
| 10 | v10 | v8 | 0.900 | 3/5 | 949,098 | 161,200 | 12 | 255,279 | 27,695 | rejected | no gate-score gain (-0.1443; progress -0.1000, cost +0.0887) |

### Rounds 1–5 vs rounds 6–10

| | best before → after | gain | tokens per clear of the best: before → after | accepted | edits proposed | dropped (by check) | player tokens | Meta LLM tokens | wall time (h) | gain per 1M tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| rounds 1-5 | v0 (0.45) → v5 (0.8) | +0.350 | no clear → 2,618,651 | 3 | 28 | 15 (repeat 11, replay 3, skill-name check 1) | 17,266,538 | 134,393 | 7.27 | 0.0201 |
| rounds 6-10 | v5 (0.8) → v8 (1.0) | +0.200 | 2,618,651 → 372,731 | 2 | 30 | 19 (repeat 14, state-change 3, replay 1, skill-name check 1) | 13,628,080 | 150,028 | 4.82 | 0.0145 |

### The Meta LLM, rounds 1–5 vs 6–10

| | edits proposed | dropped | share dropped | repeats dropped | repeat rate | rounds with a child | Meta input, mean / max (chars) | 'Rejected since parent' max (chars) | Meta LLM tokens |
|---|---|---|---|---|---|---|---|---|---|
| rounds 1-5 | 28 | 15 | 54% | 11 | 39% | 5/5 | 50,398 / 62,164 | 8,567 | 134,393 |
| rounds 6-10 | 30 | 19 | 63% | 14 | 47% | 5/5 | 56,673 / 65,249 | 4,664 | 150,028 |

### How the candidates' episodes ended

| | episodes | end reasons | cell errors per episode | parse failures per episode |
|---|---|---|---|---|
| rounds 0-5 | 30 | budget_actions 23, level1_solved 4, budget_tokens 3 | 13.67 | 0.37 |
| rounds 6-10 | 25 | level1_solved 19, budget_tokens 4, budget_actions 2 | 9.28 | 0.24 |

### best@r5 (v5) → best@r10 (v8)

- Skills added: get_reference_pattern; removed: none; changed: check_blocks
- Prompts changed (chars before → after): strategy 1170 → 747
- Steps: 6 → 6
- round 6, v6 accepted: add skill get_reference_pattern (meta); edit prompt strategy (meta) → score 0.95, 4/5 clears, tokens per clear 802,891, median actions per clear 57.5
- round 8, v8 accepted: edit skill check_blocks (meta) → score 1.0, 5/5 clears, tokens per clear 372,731, median actions per clear 51.0

## vc33

### Per round (seeds 1–5)

| round | version | parent | mean score | clears | tokens per clear | tokens per cleared ep. (median) | actions per cleared ep. (median) | tokens per episode (median) | Meta LLM tokens | gate | reason |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | v0 | — | 0.000 | 0/5 | no clear | — | — | 293,440 | 0 | baseline | v0 is the starting parent |
| 1 | v1 | v0 | 0.000 | 0/5 | no clear | — | — | 219,374 | 15,908 | accepted | tie on progress (|+0.0000| <= eps 0.05); child cheaper (cost -0.0346); drop -0.0540 <= 0.1 |
| 2 | v2 | v1 | 0.133 | 0/5 | no clear | — | — | 517,209 | 19,043 | accepted | gate-score gain +0.0787 > 0 and drop +0.0495 <= 0.1 |
| 3 | v3 | v2 | 0.000 | 0/5 | no clear | — | — | 492,806 | 17,031 | rejected | no gate-score gain (-0.1181; progress -0.1333, cost -0.0305) |
| 4 | v4 | v2 | 0.200 | 1/5 | 2,080,336 | 273,911 | 138 | 417,612 | 19,498 | accepted | gate-score gain +0.1060 > 0 and drop +0.0008 <= 0.1 |
| 5 | v5 | v4 | 0.867 | 4/5 | 306,144 | 254,743 | 154.0 | 286,040 | 17,976 | accepted | gate-score gain +0.7496 > 0 and drop -0.4257 <= 0.1 |
| 6 | v6 | v5 | 0.800 | 4/5 | 229,973 | 122,800 | 58.0 | 140,138 | 18,760 | rejected | no gate-score gain (-0.0090; progress -0.0667, cost -0.1152) |
| 7 | v7 | v5 | 1.000 | 5/5 | 3,713 | 2,938 | 3 | 2,938 | 40,664 | accepted | gate-score gain +0.3188 > 0 and drop -0.9220 <= 0.1 |
| 8 | v8 | v7 | 1.000 | 5/5 | 2,966 | 2,949 | 3 | 2,949 | 13,098 | accepted | tie on progress (|+0.0000| <= eps 0.05); child cheaper (cost -0.0005); drop -0.0013 <= 0.1 |
| 9 | v9 | v8 | 1.000 | 5/5 | 2,925 | 2,932 | 3 | 2,932 | 13,487 | rejected | tie on progress (|+0.0000| <= eps 0.05); child not cheaper (cost +0.0000) |
| 10 | v10 | v8 | 1.000 | 5/5 | 2,468 | 2,464 | 3 | 2,464 | 30,786 | accepted | tie on progress (|+0.0000| <= eps 0.05); child cheaper (cost -0.0001); drop -0.0001 <= 0.1 |

### Rounds 1–5 vs rounds 6–10

| | best before → after | gain | tokens per clear of the best: before → after | accepted | edits proposed | dropped (by check) | player tokens | Meta LLM tokens | wall time (h) | gain per 1M tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| rounds 1-5 | v0 (0.0) → v5 (0.8667) | +0.867 | no clear → 306,144 | 4 | 10 | 2 (skill-name check 1, state-change 1) | 9,888,776 | 89,456 | 4.21 | 0.0869 |
| rounds 6-10 | v5 (0.8667) → v10 (1.0) | +0.133 | 306,144 → 2,468 | 3 | 17 | 9 (repeat 6, applies 1, skill-name check 1, skill test 1) | 980,258 | 116,795 | 0.72 | 0.1215 |

### The Meta LLM, rounds 1–5 vs 6–10

| | edits proposed | dropped | share dropped | repeats dropped | repeat rate | rounds with a child | Meta input, mean / max (chars) | 'Rejected since parent' max (chars) | Meta LLM tokens |
|---|---|---|---|---|---|---|---|---|---|
| rounds 1-5 | 10 | 2 | 20% | 0 | 0% | 5/5 | 40,579 / 46,132 | 2,089 | 89,456 |
| rounds 6-10 | 17 | 9 | 53% | 6 | 35% | 5/5 | 40,635 / 50,330 | 4,216 | 116,795 |

### How the candidates' episodes ended

| | episodes | end reasons | cell errors per episode | parse failures per episode |
|---|---|---|---|---|
| rounds 0-5 | 30 | budget_actions 25, level1_solved 5 | 1.2 | 0.03 |
| rounds 6-10 | 25 | level1_solved 24, budget_actions 1 | 0.12 | 0.0 |

### best@r5 (v5) → best@r10 (v10)

- Skills added: fill_bar; removed: none; changed: none
- Prompts changed (chars before → after): system 2303 → 478
- Steps: 6 → 6 (text changed)
- round 7, v7 accepted: add skill fill_bar (meta); edit step 4 (meta) → score 1.0, 5/5 clears, tokens per clear 3,713, median actions per clear 3.0
- round 8, v8 accepted: edit step 5 (meta) → score 1.0, 5/5 clears, tokens per clear 2,966, median actions per clear 3.0
- round 10, v10 accepted: edit prompt system (meta) → score 1.0, 5/5 clears, tokens per clear 2,468, median actions per clear 3.0

## Final check (seeds 6–10, from final_check.csv)

| game | label | version | mean score (min–max) | clears | tokens per clear | tokens per cleared ep. | actions per cleared ep. | tokens per episode | seeds 1–5 mean |
|---|---|---|---|---|---|---|---|---|---|
| ls20 | v0 | v0 | 0.794 (0.54–1.00) | 1/5 | 3,170,197 | 356,970 | 108.0 | 661,986 | 0.749 |
| ls20 | best@r5 (= v0, not replayed) | v0 | 0.794 (0.54–1.00) | 1/5 | 3,170,197 | 356,970 | 108.0 | 661,986 | 0.749 |
| ls20 | best@r10 (= v0, not replayed) | v0 | 0.794 (0.54–1.00) | 1/5 | 3,170,197 | 356,970 | 108.0 | 661,986 | 0.749 |
| ft09 | v0 | v0 | 0.300 (0.00–0.50) | 0/5 | no clear | — | — | 363,292 | 0.450 |
| ft09 | best@r5 | v5 | 0.700 (0.50–0.75) | 0/5 | no clear | — | — | 820,069 | 0.800 |
| ft09 | best@r10 | v8 | 0.950 (0.75–1.00) | 4/5 | 745,962 | 491,780 | 70.5 | 660,989 | 1.000 |
| vc33 | v0 | v0 | 0.000 (0.00–0.00) | 0/5 | no clear | — | — | 397,435 | 0.000 |
| vc33 | best@r5 | v5 | 0.667 (0.00–1.00) | 3/5 | 521,809 | 319,466 | 120.0 | 348,312 | 0.867 |
| vc33 | best@r10 | v10 | 1.000 (1.00–1.00) | 5/5 | 2,444 | 2,468 | 3.0 | 2,468 | 1.000 |

## Noise check: rounds 0–5, #16 vs #18 (same setting, seeds 1–5, same v0, both on 27B)

| game | round | #16 candidate: score, clears, gate | #18 candidate: score, clears, gate | #16 best after | #18 best after |
|---|---|---|---|---|---|
| ft09 | 0 | v0: 0.300, 0/5, baseline | v0: 0.450, 0/5, baseline | v0 (0.300) | v0 (0.450) |
| ft09 | 1 | v1: 0.750, 2/5, accepted | v1: 0.750, 0/5, accepted | v1 (0.750) | v1 (0.750) |
| ft09 | 2 | v2: 0.750, 0/5, rejected | v2: 0.800, 1/5, accepted | v1 (0.750) | v2 (0.800) |
| ft09 | 3 | v3: 0.550, 1/5, rejected | v3: 0.750, 1/5, rejected | v1 (0.750) | v2 (0.800) |
| ft09 | 4 | v4: 0.800, 1/5, accepted | v4: 0.750, 1/5, rejected | v4 (0.800) | v2 (0.800) |
| ft09 | 5 | v5: 0.500, 0/5, rejected | v5: 0.800, 1/5, accepted | v4 (0.800) | v5 (0.800) |
| vc33 | 0 | v0: 0.000, 0/5, baseline | v0: 0.000, 0/5, baseline | v0 (0.000) | v0 (0.000) |
| vc33 | 1 | v1: 0.333, 0/5, accepted | v1: 0.000, 0/5, accepted | v1 (0.333) | v1 (0.000) |
| vc33 | 2 | v2: 0.800, 3/5, accepted | v2: 0.133, 0/5, accepted | v2 (0.800) | v2 (0.133) |
| vc33 | 3 | v3: 0.867, 4/5, accepted | v3: 0.000, 0/5, rejected | v3 (0.867) | v2 (0.133) |
| vc33 | 4 | v4: 1.000, 5/5, accepted | v4: 0.200, 1/5, accepted | v4 (1.000) | v4 (0.200) |
| vc33 | 5 | v5: 1.000, 5/5, rejected | v5: 0.867, 4/5, accepted | v4 (1.000) | v5 (0.867) |
