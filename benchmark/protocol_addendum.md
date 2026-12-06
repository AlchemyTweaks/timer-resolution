# Protocol addendum: operational definitions and exploratory measurements

Created 2026-10-13T18:14:37Z, before the first benchmark run (B01). It does not modify `protocol.json`
(SHA256 2c2d161bff19cc393004f4f346b7b88a879b2ea9e9aa9d0792493e242c938430, frozen 2026-10-13T17:26:23Z).
It pins definitions the frozen protocol leaves to the run kit, and declares the exploratory
measurements in advance. None of it changes the primary or the secondary comparisons.

## 1. Operational definitions for the 18-boot benchmark (Desktop\TIMER ΣΕΝΑΡΙΑ)

| Item | Definition |
|---|---|
| Positive control, per boot | SLEEP_CHECK.cmd (MeasureSleep, 200 samples, a process that requests nothing) while TIMER_0.5146.cmd holds 5146 hns. Pass: S1 (KEY) Avg below 1.0 ms; S0 (STOCK) and S0p (SHAM) Avg above 10.0 ms. Anything else: the boot fails and is repeated in the same position (failed_run_replacement). |
| Build and VBS, per boot | First line of the LOGS\sleep file of the boot. Pass: build 26300.9457 and Win32_DeviceGuard VirtualizationBasedSecurityStatus 2. A change of build stops the series. |
| Registry state, per boot | CHECK.cmd after login: scenario equal to the boot's state, restart after the last registry write, Kernel-Boot event 27 boot type 0x0, global timer 156250 hns. |
| granted_hns, per step | The LOGS\timer file of the step (TIMER_NONE.cmd, TIMER_0.500.cmd or TIMER_0.5146.cmd, 200 ms sampling). r5000: every sample 5000. r5146: every sample 5146. none: every sample is 156250 or the single value the game requests on its own, as measured by X0 below. Any other value, or a WARNING from the Hold script: the step fails and is repeated in place. |
| none | Implemented by TIMER_NONE.cmd in monitor-only mode (Hold-TimerResolution.ps1 -MonitorOnly), so every step runs the same background process. |
| Failed captures | Kept with the suffix _FAIL and reported with the reason. |
| Operating window | protocol.json valid_operating_window, read from the preflight log of the boot. |

## 2. Exploratory measurements (outside the 18 boots, never pooled with them)

| ID | When | What | Answers |
|---|---|---|---|
| X0 | Before B01, STOCK | powercfg /energy (REQUESTERS.cmd) with CS2 in the benchmark scene | Does CS2 request a resolution itself, and which value. Defines the accepted none value above |
| X1 | Any time | TIMER_CUSTOM 0.25 and 0.06 ms | Camera demonstration of the clamp already measured in 03_sweep/clamp.txt (AF011) |
| X2 | After B18, STOCK | Sweep-SleepPrecision.ps1, 0.500 to 1.000 ms every 0.002 ms plus anchors to 15.625 ms, idle and Prime95 | Whether every value follows the tick law, so that three game values cover all regimes |
| X3 | After B18, STOCK | Sweep-SleepPrecision.ps1 with the 11/10 grid, idle and game loads | The two loads 2.12 requires and the 11/10 run did not have; may confirm or move the recommended value. The benchmark keeps 0.5146 either way |
| X4 | Before B01 or after B18, STOCK | REQUESTERS.cmd for every installed modern game, plus idle and Steam only | Which modern games request a resolution themselves and at what value |
| X5 | After B18, STOCK | Test-FrameLimiter.ps1, resolutions 0, 10000, 7500, 6000, 5500, 5146, 5070, 5000, idle and Prime95 | Where a value changes frame pacing (Sleep-based limiter) and where it cannot (hybrid, high-resolution waits) |
| X8 | After B18, STOCK | ETW clock interrupts per core and package power, idle, none / 0.500 / 0.5146 | The cost side (2.9 section 5, AF044) |
| X9 | After B18, one KEY boot | micro-adjust-benchmark.ps1 as on 11/10 | The community method with the key, paired with the flat STOCK line (AF107) |
| 3h | After X9 | One boot with hypervisorlaunchtype off (ΡΟΗ 3h) | Platform dependence of the clock source and wake-up cost (AF067, AF094) |

Every exploratory result is reported with its own interval and its own label, and is never used
to select a winner (protocol.json multiplicity).
