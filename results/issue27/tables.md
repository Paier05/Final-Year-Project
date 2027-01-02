# Issue #27: tables

Made by `python -m analysis.issue27_report`. Seeds 1–5 in the rounds, 6–10 in the final check.

## Rounds

| game | round | version | decision | progress | cost | Level 1 | cleared at move | reached Level 2: moves there | turns there | edits proposed / dropped |
|---|---|---|---|---|---|---|---|---|---|---|
| ls20 | 0 | v0 | baseline | 0.52 | 0.419 | 0/5 | — | — | — | 0 / 0 |
| ls20 | 1 | v1 | rejected | 0.59 | 0.390 | 0/5 | — | — | — | 3 / 2 |
| ls20 | 2 | v2 | accepted | 0.58 | 0.371 | 1/5 | 281 | 0 | 1 | 3 / 1 |
| ls20 | 3 | v3 | rejected | 0.50 | 0.455 | 0/5 | — | — | — | 3 / 0 |
| ls20 | 4 | — | no valid edits | | | | | | | 4 / 4 |
| ls20 | 5 | v5 | accepted | 0.67 | 0.430 | 0/5 | — | — | — | 3 / 1 |
| ft09 | 0 | v0 | baseline | 0.80 | 0.310 | 1/5 | 51 | 0 | 179 | 0 / 0 |
| ft09 | 1 | v1 | rejected | 0.85 | 0.321 | 3/5 | 6, 64, 116 | 17, 27, 43 | 53, 113, 163 | 7 / 2 |
| ft09 | 2 | v2 | accepted | 0.95 | 0.325 | 4/5 | 8, 33, 45, 109 | 0, 0, 0, 2 | 76, 95, 195, 226 | 7 / 6 |
| ft09 | 3 | v3 | rejected | 0.85 | 0.328 | 3/5 | 23, 31, 65 | 0, 0, 0 | 57, 143, 304 | 6 / 3 |
| ft09 | 4 | v4 | rejected | 0.90 | 0.352 | 3/5 | 8, 47, 236 | 0, 31, 36 | 2, 109, 161 | 7 / 6 |
| ft09 | 5 | — | no valid edits | | | | | | | 9 / 9 |
| vc33 | 0 | v0 | baseline | 1.00 | 0.302 | 5/5 | 5, 7, 11, 20, 32 | 25, 50, 60, 147, 158 | 94, 126, 141, 144, 146 | 0 / 0 |
| vc33 | 1 | v1 | rejected | 1.00 | 0.308 | 5/5 | 9, 13, 13, 15, 17 | 6, 16, 19, 23, 222 | 119, 132, 132, 136, 256 | 5 / 2 |
| vc33 | 2 | v2 | rejected | 0.93 | 0.299 | 4/5 | 7, 13, 21, 34 | 8, 14, 33, 174 | 87, 116, 148, 179 | 7 / 4 |
| vc33 | 3 | v3 | accepted | 1.00 | 0.283 | 5/5 | 5, 7, 7, 9, 14 | 11, 15, 79, 100, 184 | 109, 139, 144, 157, 159 | 10 / 9 |
| vc33 | 4 | v4 | rejected | 1.00 | 0.305 | 5/5 | 7, 11, 13, 21, 45 | 52, 60, 72, 92, 228 | 63, 74, 119, 130, 154 | 8 / 6 |
| vc33 | 5 | — | no valid edits | | | | | | | 8 / 8 |

## Final check

| game | version | progress | cost | Level 1 | cleared at move | moves on Level 2 | turns on Level 2 |
|---|---|---|---|---|---|---|---|
| ls20 | v0 | 0.54 | 0.385 | 0/5 | — | — | — |
| ls20 | v5 | 0.59 | 0.438 | 0/5 | — | — | — |
| ft09 | v0 | 0.95 | 0.316 | 4/5 | 8, 18, 21, 280 | 0, 0, 3, 26 | 18, 129, 179, 198 |
| ft09 | v2 | 0.90 | 0.323 | 3/5 | 59, 71, 73 | 0, 1, 21 | 41, 42, 136 |
| vc33 | v0 | 1.00 | 0.287 | 5/5 | 7, 7, 18, 24, 29 | 11, 19, 46, 100, 180 | 63, 112, 117, 138, 168 |
| vc33 | v3 | 1.00 | 0.257 | 5/5 | 7, 11, 11, 12, 15 | 6, 6, 9, 13, 28 | 126, 129, 136, 172, 184 |

## G1: protected text

| game | round | protected lines | appends proposed / passed | dropped as `protected_text` |
|---|---|---|---|---|
| ls20 | 1 | 0 | 0 / 0 | 0 |
| ls20 | 2 | 0 | 1 / 1 | 0 |
| ls20 | 3 | 0 | 1 / 1 | 0 |
| ls20 | 4 | 0 | 2 / 0 | 0 |
| ls20 | 5 | 0 | 1 / 1 | 0 |
| ft09 | 1 | 0 | 1 / 1 | 0 |
| ft09 | 2 | 0 | 1 / 0 | 0 |
| ft09 | 3 | 8 | 0 / 0 | 0 |
| ft09 | 4 | 8 | 1 / 1 | 0 |
| ft09 | 5 | 8 | 0 / 0 | 0 |
| vc33 | 1 | 5 | 0 / 0 | 0 |
| vc33 | 2 | 5 | 0 / 0 | 0 |
| vc33 | 3 | 5 | 1 / 1 | 0 |
| vc33 | 4 | 11 | 1 / 0 | 0 |
| vc33 | 5 | 11 | 0 / 0 | 0 |

vc33, Level 1 clears of the versions after the best one: 19 of 20 here, 20 of 35 in #25 (v6, v7, v8, v9, v11, v13, v15); one-sided Fisher p = 0.0023.

## G2: the KEY CHANGES block

| game | version | turns | block listed something | player answered | notes mention it |
|---|---|---|---|---|---|
| ls20 | v0 | 773 | 464 | 464 | 462 |
| ls20 | v1 | 851 | 657 | 657 | 652 |
| ls20 | v2 | 737 | 544 | 544 | 544 |
| ls20 | v3 | 841 | 677 | 677 | 677 |
| ls20 | v5 | 799 | 661 | 661 | 660 |
| ft09 | v0 | 825 | 0 | 0 | 0 |
| ft09 | v1 | 783 | 0 | 0 | 0 |
| ft09 | v2 | 976 | 0 | 0 | 0 |
| ft09 | v3 | 1134 | 0 | 0 | 0 |
| ft09 | v4 | 862 | 0 | 0 | 0 |
| vc33 | v0 | 766 | 604 | 604 | 604 |
| vc33 | v1 | 880 | 738 | 738 | 735 |
| vc33 | v2 | 794 | 470 | 470 | 468 |
| vc33 | v3 | 797 | 681 | 681 | 679 |
| vc33 | v4 | 775 | 509 | 509 | 508 |

### ls20: the switch

| episodes | touched it | touches | Level 1 cleared | moves from first touch to the end | turns listing: any / the switch's pattern / only the lives counter | lines on the lives counter that name a goal, target, exit or something to collect |
|---|---|---|---|---|---|---|
| v0 in #23 | 9 of 10 | 40 | 1 | 136, 143, 147, 211, 223, 278, 282, 295, 308 | 0 / 0 / 0 | 0 of 0 |
| v0 in #25 | 9 of 10 | 26 | 1 | 2, 35, 68, 122, 127, 128, 188, 294, 329 | 0 / 0 / 0 | 0 of 0 |
| v0 here (round 0 + final check) | 3 of 10 | 7 | 0 | 2, 286, 348 | 1062 / 444 / 618 | 608 of 618 |
| round 0 | 1 of 5 | 1 | 0 | 348 | 464 / 132 / 332 | 331 of 332 |
| round 1 | 3 of 5 | 34 | 0 | 6, 242, 349 | 657 / 451 / 206 | 130 of 206 |
| round 2 | 1 of 5 | 2 | 1 | 163 | 544 / 72 / 472 | 455 of 472 |
| round 3 | 1 of 5 | 1 | 0 | 235 | 677 / 176 / 501 | 468 of 501 |
| round 5 | 3 of 5 | 10 | 0 | 23, 343, 362 | 661 / 329 / 332 | 222 of 332 |
| final check v0 | 2 of 5 | 6 | 0 | 2, 286 | 598 / 312 / 286 | 277 of 286 |
| final check v5 | 4 of 5 | 10 | 0 | 357, 359, 387, 388 | 673 / 527 / 146 | 146 of 146 |

v0 here against #23 and #25 together: one-sided Fisher p = 0.0017; the final check alone: p = 0.038. Same harness files: True.

### The same start versions before

| game | where | Level 1 | Level 2 | moves on Level 2 | turns on Level 2 |
|---|---|---|---|---|---|
| vc33 | #25, v5 (seeds 1-5 and 6-10) | 10 of 10 | 3 of 10 | 16, 48, 48, 81, 82, 83, 101, 106, 114, 122 | 9, 57, 104, 106, 132, 136, 140, 166, 167, 204 |
| vc33 | here, v0 (round 0 + final check) | 10 of 10 | 0 of 10 | 11, 19, 25, 46, 50, 60, 100, 147, 158, 180 | 63, 94, 112, 117, 126, 138, 141, 144, 146, 168 |
| ft09 | #23's control of #18's v8 (seeds 6-10) | 5 of 5 | 0 of 5 | 1, 1, 2, 3, 10 | 73, 89, 110, 114, 120 |
| ft09 | here, v0 (round 0 + final check) | 5 of 10 | 0 of 10 | 0, 0, 0, 3, 26 | 18, 129, 179, 179, 198 |

vc33, Level 2: one-sided Fisher p = 0.11. Same harness files: True.

## Follow-up: vc33's start version with G2 off

| episodes | Level 1 | Level 2 | Level 2 cleared in turn (move) | turns per episode | moves on Level 2 |
|---|---|---|---|---|---|
| #25, before G2 existed | 10 of 10 | 3 of 10 | 26 (27), 64 (53), 163 (99) | 142, 159, 159, 169, 176, 195, 202, 213, 215, 219 | 16, 48, 48, 81, 82, 83, 101, 106, 114, 122 |
| #27, G2 on | 10 of 10 | 0 of 10 | — | 138, 145, 145, 149, 151, 153, 154, 159, 176, 176 | 11, 19, 25, 46, 50, 60, 100, 147, 158, 180 |
| follow-up, G2 off | 10 of 10 | 3 of 10 | 129 (76), 180 (134), 184 (121) | 171, 176, 182, 190, 204, 206, 207, 210, 212, 217 | 1, 50, 82, 87, 100, 101, 102, 103, 127, 163 |

One-sided Fisher, planned test (G2 on against the follow-up): p = 0.11. Not planned: with #25's episodes added (6 of 20) p = 0.065; all vc33 episodes with G2, any version (0 of 35), p = 0.0013. The longest G2 episode had 176 turns; 1 of the follow-up's clears came by then. Same harness files: True.

## G3: general skills (ft09)

| round.attempt | edit | what happened |
|---|---|---|
| 1.1 | edit skill check_blocks | passed |
| 1.1 | edit skill apply_pattern | passed |
| 1.1 | append prompt strategy | passed |
| 1.1 | edit skill get_reference_pattern | skill test |
| 2.1 | edit skill check_blocks | repeat |
| 2.1 | edit skill apply_pattern | repeat |
| 2.1 | append prompt strategy | repeat |
| 3.1 | edit skill check_blocks | skill test |
| 3.1 | edit skill get_reference_pattern | skill test |
| 3.1 | edit skill apply_pattern | skill test |
| 4.1 | append prompt strategy | passed |
| 4.1 | edit skill check_blocks | level1_broken |
| 4.1 | edit skill get_reference_pattern | level1_broken |
| 4.1 | edit skill apply_pattern | level1_broken |
| 5.1 | edit skill check_blocks | level1_broken |
| 5.1 | edit skill get_reference_pattern | replay |
| 5.1 | edit skill apply_pattern | state-change |
| 5.2 | edit skill check_blocks | level1_broken |
| 5.2 | edit skill get_reference_pattern | level1_broken |
| 5.2 | edit skill apply_pattern | level1_broken |
