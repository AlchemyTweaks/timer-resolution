# Protocol amendment 1: captures per window

Created 2026-10-15, text final at 2026-10-15T16:15Z, before the first benchmark boot (B01). At that time the run kit
(`Desktop\TIMER ΣΕΝΑΡΙΑ`) held no capture, no registry write and no X0 file, so no benchmark
data had been seen. It amends the capture plan of `protocol.json`
(SHA256 2c2d161bff19cc393004f4f346b7b88a879b2ea9e9aa9d0792493e242c938430, frozen 2026-10-13T17:26:23Z)
and of `protocol_addendum.md`
(SHA256 035844d925e1e6eeca718d039b6a9b7181929957bab512eb5fe47e9a663770f1). Both files stay as
they were frozen; where they disagree with this file, this file wins.

Decided by Bill on 2026-10-15: more captures per condition, each shorter, and a fixed click
count for OSLTT.

## 1. What changes

| Item | Before | From this amendment |
|---|---|---|
| FPS captures in one TIMER window ("pass") | 1 CAP141 of 120 s, 1 UNCAP of 60 s | 4 CAP141 and 4 UNCAP, 90 s each |
| FPS captures per TIMER per boot (two passes) | 2 CAP141, 2 UNCAP | 8 CAP141, 8 UNCAP |
| Warm-up before a capture | 60 s in the scene at the capture's own cap | 5 s before every capture |
| File numbers | `_1` first pass, `_2` second pass | `_1` to `_4` first pass, `_5` to `_8` second pass |
| LAT (ETW), extras of B01 to B03 | 1 capture of 60 s per TIMER | 5 captures of 60 s per TIMER, 5 s before each, at cap 141, `_LAT_1` to `_LAT_5` |
| OSLTT, extras of B01 to B03 | 100 or more clicks | 100 to 200 clicks, 3 s apart, one capture at cap 141 and one uncapped, `_1` |
| A capture spoiled | the step redone | that capture redone at once in the same window, the spoiled file renamed `_FAIL` (`_FAIL2` a second time) |
| A window spoiled (global wrong, WARNING, TIMER closed early) | the step redone, its files `_FAIL` | the whole pass redone in a new window, every file of the old pass renamed `_FAILALL` (`_FAILALL2` a second time) |
| A boot redone (CHECK, control, update, crash, restart) | its files `_FAIL` | every file of that boot attempt renamed `_FAILALL` |

## 2. What does not change

Primary endpoint (`frametime_p99`), primary comparison (`S1.r5146` vs `S0.none`), SESOI
(p99 0.5 ms, mean 0.3 ms), the 18-boot schedule and its 6 blocks, the step order inside a boot
(NONE, 0.500, 0.5146, 0.5146, 0.500, NONE), the positive control and its thresholds, build and
VBS per boot, exclusion rules, stopping rule, multiplicity, the 2 min idle after login and the
3 min in the scene at fps_max 141 at the start of every boot, and every definition of
`protocol_addendum.md` not named in section 1.

## 3. Analysis

Each FPS capture is one run, with its own `frametime_p99`. `analyze_runs.py` takes the
estimand per block over all valid runs of a state, so it needs no change: a state now has 48
runs (8 per boot, 6 boots) instead of 12, and `min_runs` (5) is met per state as before.
`build_run_log.py` maps the files to their pass by number (1 to 4, 5 to 8), checks 90 s
captures (under 90 % of the length is rejected, the rule of 2.5 section 3b), expects 5 LAT
files per extra window, and reads the redo from the name the operator gives: `_FAIL` is one
capture redone inside its window, `_FAILALL` a pass (or a boot) redone in a new window. A count
of files would misread a pass stopped after its first capture, or two captures redone in one pass.

The unit of the paired bootstrap is the block. More captures per boot narrow the noise inside
a boot; they do not narrow the variation between boots, which the 6 blocks bound.

## 4. Time, as planned

One pass: 8 x (5 s + 90 s) = 12 min 40 s of capture, about 15 min with the handling. One boot:
about 1 h 45 min (14 min before the first pass, 6 passes of 15 min). B01 to B03 add 56 to 86 min
each for LAT and OSLTT (the click count decides). The whole series: about 34 h 20 min to
35 h 50 min. Detail in `TIMER ΣΕΝΑΡΙΑ\1_ΟΔΗΓΙΕΣ.txt`.
