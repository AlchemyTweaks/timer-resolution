# Protocol amendment 2: restart of the series, captures per pass

Written 2026-10-28, text final at 2026-10-28T10:16Z, before any boot of the restarted series. Replaces the
first version of this file (09:55Z the same day, never acted on). Amends
`protocol_amendment_15-10.md` (SHA256 afc5e8fc4479df6051e84c66fca1282a1d693022ad2a9491eca7687733a8ab76);
`protocol.json` and `protocol_addendum.md` stay as frozen. Reason: time only. Run sheet:
`TIMER ΣΕΝΑΡΙΑ\0_ΠΛΑΝΟ_ΜΕΤΡΗΣΕΩΝ.png`, labels and command: `TIMER ΣΕΝΑΡΙΑ\FPS_ΕΝΤΟΛΗ.txt`.

## 1. The earlier attempts are void

The boots of 2026-10-19 and 2026-10-25 (B01 KEY, B02 STOCK; B02's ETW and OSLTT folders were
named `B02_KEY_*` but the boot was STOCK) ran without CHECK, SLEEP_CHECK, TIMER_NONE and X0. On
2026-10-28 at 10:02Z the operator deleted their FPS, ETW and OSLTT results. Their timer logs and
registry log were moved to `TIMER ΣΕΝΑΡΙΑ\LOGS\_άκυρα_19-25_10\`, which the analysis does not read.
Whether any FPS number was looked at before deletion is not recorded. The series restarts at B01
with the frozen 18-boot schedule.

## 2. Captures

| Item | Amendment 1 | From the restart |
|---|---|---|
| FPS captures per pass | 4 CAP141 + 4 UNCAP, 90 s | 3 CAP141 + 3 UNCAP, 60 s analysed, 5 s warm-up captured and trimmed |
| Per TIMER per boot | 8 + 8 | 6 + 6; per combination over 6 boots 36 + 36 |
| Capture tool | PresentMon | the operator's `Capture-FPS.ps1` (PresentMon 2.6.0, `-NoUpdate`), MsBetweenPresents of cs2.exe |
| Cap | fps_max 141 (F9) | unchanged: fps_max 141 (F9) only, `-CapFps 0` keeps RTSS closed |
| LAT (ETW) and OSLTT | B01 to B03 | B01 (KEY), B04 (STOCK), B07 (SHAM), after pass 6, orders NONE/500/5146, 500/5146/NONE, 5146/NONE/500. ETW-GameTrace preset Timer, 3 x 60 s; OSLTT 100 clicks, 3 s apart |
| X0 | before B01 | at the start of B01, before pass 1 |
| Names | `..._<0.500|0.5146|NONE>_<CAP141|UNCAP>_<n>` | label `B##_<REG>_<NONE|500|5146>_<CAP141|UNCAP>_<P1|P2>`, P1 = passes 1 to 3, P2 = passes 4 to 6; tool files `<label>__run<N>__<ts>.csv`; extras `..._ETW`, `..._OSLTT` |
| Redo | `_FAIL` one capture, `_FAILALL` a pass or boot | one sample: the tool's own re-capture, same label. A pass or a boot: new labels with `R` appended (`R2` a second time); the R labels supersede |

Sample rejection, decided now: a sample the tool marks as having lost ETW events, a sample it
flags as touched (`-FlagTouchedSamples`), and a sample shorter than 90 % of 60 s are rejected; a
sample the tool replaced by a re-capture is superseded by it. Unchanged: primary endpoint and
comparison, SESOI, schedule and blocks, the 6 passes per boot (NONE, 0.500, 0.5146, 0.5146, 0.500,
NONE), positive control and thresholds, CHECK before every boot, a TIMER window for every pass,
exclusion and stopping rules.

## 3. Time, as planned

Sample about 1 min 45 s (with the tool's countdown, warm-up, 0 to 45 s jitter and gate), pass about
13 min, boot about 1 h 35 min, extras about 1 h 15 min each. Blocks 1 to 3 about 6 h, blocks 4 to 6
about 4 h 45 min. All 18 boots: about 32 h.
