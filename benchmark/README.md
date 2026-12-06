# benchmark

The frozen protocol and the exact scripts used to run the 18-boot game
benchmark. The protocol is published alongside the design, so the analysis plan
is on record independently of the outcome. That is what makes it a
pre-registration.

## Pre-registration

- `protocol.json` is the analysis protocol, frozen before the first benchmark
  boot. It fixes the primary endpoint, the primary comparison, the smallest
  effect of interest, the estimand, the random seed and the stopping rule while
  the outcome was still unknown.
- `protocol_hash.txt` holds its SHA-256. `analyze_runs.py` records the same hash
  in its output, so a protocol edited after the data was seen is detectable.
- `protocol_addendum.md` pins the operational definitions and declares the
  exploratory measurements in advance. `protocol_amendment_15-10.md` and
  `protocol_amendment_28-10.md` are the two amendments, each with its own hash
  file and each written before the boot it applies to. None of them change the
  primary or secondary comparisons.

Verify any of them, for example:

    sha256sum protocol.json          # compare against protocol_hash.txt

## The kit

Run on Windows. The states, block order, endpoints and stopping rule are defined
in `protocol.json` and its addendum; the scripts below are the mechanism.

| File | Role |
|---|---|
| `make_boot_schedule.py` | Reproduces the exact B01 to B18 schedule from the states, block count and random seed recorded in `protocol.json`. |
| `scenarios.ps1` | Applies and reads back the per-boot registry scenario, holds the runtime timer resolution, and checks boot state. The engine behind the `.cmd` launchers. |
| `REGISTRY_STOCK.cmd`, `REGISTRY_KEY.cmd`, `REGISTRY_SHAM.cmd` | Set the persistent state for the boot. They write only the two experiment values, `GlobalTimerResolutionRequests` and `SerializeTimerExpiration`; STOCK clears them. They are included on purpose: without them the benchmark cannot be reproduced. |
| `Hold-TimerResolution.ps1`, `TIMER_NONE.cmd`, `TIMER_0.500.cmd`, `TIMER_0.5146.cmd`, `TIMER_CUSTOM.cmd` | Hold the runtime timer resolution for a pass, or monitor only. |
| `CHECK.cmd` | Confirms the registry state and the boot type before a boot. |
| `SLEEP_CHECK.cmd` | Per-boot positive control: MeasureSleep over a non-requesting process, expected below 1 ms with the key and about 14 ms without it. |
| `EXTRA/REQUESTERS.cmd`, `EXTRA/requesters.ps1` | Read which processes request a timer resolution, via `powercfg /energy`. |

`MeasureSleep.exe` is called from a local `bin\` by the kit. It belongs to
valleyofdoom and is GPL-3.0, so it is not redistributed here. Get it from
https://github.com/valleyofdoom/TimerResolution.
