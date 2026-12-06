# Windows Timer Resolution tools, data and sources

Companion repository for the Alchemy Tweaks video on Windows timer resolution.

Everything here is meant to be run, checked and disagreed with. If you find an
error, open an issue with a source and it will be corrected in a pinned update.

---

## What this is

Timer resolution is the interval between system clock ticks. Applications can
ask Windows to shorten it. Almost everything written about it online conflates
three separate things, the time source, the interrupt source, and the interval
itself, and almost every measurement records the value that was *requested*
rather than the value the kernel actually *granted*.

This repository contains the tools to measure the difference on your own
machine, the raw data behind the video, the benchmark kit and its frozen
protocol, and the full source list.

**An interactive explanation of the mechanisms is in
[`docs/index.html`](docs/index.html). The hosted copy is served at
`https://alchemytweaks.github.io/timer-resolution/` once the site is published.**

---

## Quick start

```powershell
# 1. Record what machine you are on. Nothing is comparable without this.
.\tools\Collect-SystemSnapshot.ps1 -OutFile snapshot.json

# 2. Find out which resolutions your machine can actually give you.
#    Close Chrome, Discord, launchers and overlays first - they raise the
#    timer resolution and will contaminate the sweep.
.\tools\Sweep-TimerResolution.ps1 -Start 5000 -End 6000 -Step 1 -OutFile lattice.csv

# 3. Recover the tick period and the granting rule.
python .\tools\quantization_lattice.py lattice.csv
```

Everything runs in user mode. No registry write, no BCD change, no driver, no
elevation required (elevation only adds the BCD section of the snapshot).

---

## The finding

Across every requested/granted dataset we have, published or our own, the value
the kernel grants follows one rule:

```
n       = floor(requested / T)
granted = floor(n * T)
```

You are given the largest whole number of your platform's clock-timer steps that
fits inside your request. `T` is a property of the platform's clock timer, not of
the request, and a requested/granted dataset only bounds it to an interval.

| Dataset | T | fit |
|---|---|---|
| djdallmann, 1001 points | open interval (160/3, 5867/110) hundred-ns, about 187.49 kHz; the round 160/3 (187.5 kHz) is excluded | 953 / 953 clean points |
| valleyofdoom, 3 points, different machine | about 12.8 hundred-ns (about 781 kHz); three points bound it only loosely | 3 / 3 |
| ours, 1001 points, i5-10400F, Windows 11 26H2 build 26300.9457, VBS on | 1 hundred-ns: the clock-timer counter runs at 10 MHz (live kernel dump) | 1001 / 1001, granted = requested. Consistent with the rule, but a 1 hundred-ns step cannot test it |

**The rule fits every dataset we have. The constant does not carry over.** Only two
of the three datasets can actually test the rule, so it is not yet a general law:
that needs more machines. On the first machine, 0.5 ms is not a whole number of
ticks, so a request for 0.5 ms returns 0.4960 ms. On a machine whose tick divides
5000 evenly, the same request returns exactly 0.500000 ms. Ours is one of those.

This is why sub-0.5 ms screenshots exist, and why no tool achieved them.

**Run the sweep on your machine and send the result.** A handful of machines is
not a law. See [CONTRIBUTING.md](CONTRIBUTING.md).

---

## Measured on the test machine

Intel i5-10400F, Gigabyte Z590M, Windows 11 Pro 26H2 build 26300.9457, VBS on,
Ultimate Performance plan. Raw files are in `results/`.

| What | Result |
|---|---|
| Timer bounds (live kernel dump) | finest 5000, coarsest 156250 hundred-ns |
| Requests below the floor (clamp probe) | all ten requests tried between 1 and 4999 (1, 10, 100, 500, 1000, 2500, 4000, 4882, 4960, 4999) came back as 5000 |
| Lattice, 5000 to 6000 | granted = requested on all 1001 rows |
| `Sleep(1)` sweep, 0.499 to 0.524 ms, Prime95 on all threads, 3 passes | Calls made right after a tick: 0.500 to 0.5038 ms gives 1.50 ms, a third tick in at least 99.6% of samples at every value. The step is centred near 0.5052 ms, where about half the samples take a third tick (an interpolated centre between 0.5050 ms, 60%, and 0.5054 ms, 30%). 0.507 ms: 1.013 ms, a third tick in 1.1%. From 0.5078 ms: about the 0.2% background Prime95 causes, with one later value (0.5114 ms, 0.89%) still flagged, which is why the edge is 0.5118 ms. Every two-tick point lies on `overshoot = 2R - 1 ms` within 1 microsecond. Calls made at a random point averaged 1.25 to 1.28 ms at every value, 0.500 and 0.5146 alike |
| Value picked by the rule fixed before the sweep (edge 0.5118 ms, then the first measured value at least 5 microseconds of `Sleep(1)` margin above it) | 0.5146 ms. **This machine's value under that load, not a value for yours.** It reflects a wake-up time of about 10 microseconds here, against about 1 on valleyofdoom's machine; why is not established |
| The community benchmark script, no `GlobalTimerResolutionRequests`, Prime95 | about 14.4 ms at every value from 0.500 to 0.798 ms (150 values, median 14.38 ms): a flat line, because its measuring process requests nothing. |
| Game benchmark, CS2, 18 boots, protocol frozen and amended before the first capture (build 26300.9974 during the series, VBS on) | **Capped (141 fps) frametime p99, tool 0.5 ms vs none: -0.167 to -0.125 ms (95% CI). Real (clears the sham band 0.0486 ms, 6 boots) but inside the 0.5 ms SESOI, so practically equivalent. Uncapped mean FPS: flat, 0.9% spread across all 9 states, the sham placebo highest, the tool itself -1.9 fps (CI -3.7 to -1.1). `GlobalTimerResolutionRequests`: inert, ETW shows an identical requester, tick period and DPC load to stock. 0.500 and 0.5146 indistinguishable in-game. ETW: cs2.exe requests 1.0 ms on its own, so you are never at 15.6 ms in-game; the tool only moves 1 ms to 0.5 ms, which roughly doubles the clock-interrupt rate. 318 capped + 316 uncapped captures + 14 ETW traces** |

## What was not measured, and why

- **An AMD processor, or any second machine.** The only machine available is the
  Intel one above (its graphics card is an AMD Radeon RX 5700 XT). The granting rule
  and the floor belong to the Windows kernel, not to the CPU vendor; what changes from
  machine to machine is the clock-timer frequency and the wake-up time, so the exact
  value where the step falls changes too. That is why no value from this machine is
  given as yours.
- **ARM64.** Microsoft states its 15.6 ms default and 1 ms minimum for x86
  processors, and no ARM64 reading was available.
- **VBS off in the game.** The benchmark runs with VBS on, the machine's normal
  state; the hypervisor-off case is not covered here.
- **A second game.** The benchmark covers CS2. A second title is only checked for
  whether it requests a timer resolution itself, not benchmarked.
- **Windows 10.** No clean Windows 10 baseline was measured. On builds 19041 to
  19045 `GlobalTimerResolutionRequests` is reported not to be read.

**This is where you come in.** If you have an AMD Ryzen machine, an ARM64 device, or a
machine with VBS off, the snapshot, lattice, clamp probe and idle sweep in
[CONTRIBUTING.md](CONTRIBUTING.md) take about half an hour, need no registry change,
and are exactly the data this repository is missing. One to three AMD machines would
settle the AMD question at the level of the rule.

---

## What is in here

| Path | What |
|---|---|
| `tools/Collect-SystemSnapshot.ps1` | CPU, build, VBS state, BCD, QPF, timer bounds, the two kernel timer registry values, and which known requesters are running |
| `tools/Sweep-TimerResolution.ps1` | Sweep harness. Records requested **and** granted, plus a query taken before each set so contamination is measured rather than inferred. Also has a clamp probe |
| `tools/quantization_lattice.py` | Recovers the tick period `T` as an interval and checks the granting rule |
| `tools/Sweep-SleepPrecision.ps1` | Many values, one load per run (idle, Prime95, game). Records the granted value before and after each step, keeps every `Sleep(1)` sample, two phases (right after a tick, and at a random point), several passes in random order |
| `tools/Test-FrameLimiter.ps1` | Whether the value changes frame pacing, for a `Sleep(1)`-loop limiter, a sleep-then-spin limiter and a high-resolution waitable timer |
| `tools/analyze_precision_sweep.py` | Granted axis, tail instead of mean, extra-tick rate per load, a rule declared before the data, and the community's own `results.txt` re-plotted on the granted axis |
| `tools/Hold-TimerResolution.ps1` | The resident requester of the benchmark. Holds one request, logs the global current for the whole capture, releases it in a finally block. With `-MonitorOnly` it requests nothing and only logs |
| `tools/Test-TimerQuarantine.ps1` | Whether a request that Windows is told to ignore leaves the system-wide minimum |
| `tools/Test-Instrument.ps1` | What ClockRes and `GetSystemTimeAdjustment` actually report while a request is held |
| `tools/Verify-KernelValues.ps1` | Whether a registry value name exists as a string in `ntoskrnl.exe` (weak evidence by design, it says so) |
| `tools/Run-SmokeTests.ps1` | Runs every PowerShell tool once in its cheapest safe mode, including its failure paths |
| `tools/timer_resolution_model.py` | The `Sleep()` quantization model, with its assumptions stated |
| `tools/build_run_log.py` | Builds the run log of the game benchmark from the run kit's captures and logs: maps each capture to its boot, scenario and timer log, applies the declared positive control and granted rules, and lists every rejected run with its reason |
| `tools/sanitize_for_publication.py` | Copies a data folder to a new one with the Windows user name, computer name, device IDs, MAC-like strings and machine-specific GUIDs replaced, and reports what it replaced. Binary files are listed, not cleaned |
| `benchmark/` | The run kit of the game benchmark, as it ran: `scenarios.ps1`, `Hold-TimerResolution.ps1`, the `.cmd` launchers (`CHECK`, `TIMER_NONE`, `TIMER_0.500`, `TIMER_0.5146`, `TIMER_CUSTOM`, `SLEEP_CHECK`), the requester census (`REQUESTERS.cmd`, `requesters.ps1`), the frozen `protocol.json`, its addendum and the capture-plan amendment (made before the first boot) with their SHA-256 files, and `make_boot_schedule.py`, which reproduces the 18-boot order from the states, block count and the fixed seed recorded in `protocol.json`. `MeasureSleep.exe` is valleyofdoom's and is linked, not included |
| `tools/analyze_runs.py` | Fail-closed. Paired bootstrap over boot blocks, two verdicts (estimation, equivalence against a declared SESOI), one declared primary comparison, sham repeatability band. Prints no "optimal" value, by design |
| `data/timermicroadjust.txt` | The 1001-point dataset, `CONTENT/RESEARCH/FINDINGS/timermicroadjust.txt` from djdallmann's [`GamingPCSetup`](https://github.com/djdallmann/GamingPCSetup) repository, copied byte for byte under its MIT licence (notice in `data/timermicroadjust.LICENSE.txt`). Run `python .\tools\quantization_lattice.py .\data\timermicroadjust.txt` to reproduce the fit |
| `data/README.md` | Origin and terms of each dataset, and links to material that carries no licence and is therefore not copied here: ERNW's dump of the kernel's registry-value-to-global mapping table (`CmControlVector`), Windows 11 LTSC 24H2, [`CmControlVectorData.json`](https://github.com/ernw/insinuator-snippets/tree/master/CmControlVector). It was not extracted for the benchmark build 26300.9457, where only the two values the benchmark uses were read |
| `results/<machine-id>/` | Raw captures from these measurements, one folder per stage, with user name, computer name and device IDs removed. ETW traces are published as tables exported from WPA, not as `.etl` files, because a trace cannot be cleaned reliably |
| `SOURCES.md` | Every source, with an evidence tier |

---

## How claims are graded

| Tier | Meaning |
|---|---|
| **T1** | Official Microsoft documentation, vendor specification, or first-party data |
| **T2** | Named author with a verifiable method |
| **T3** | Community report |

Where something is genuinely unknown, it says so instead of guessing.

---

## What this repository deliberately does not contain

- No `.reg` or `.bat` files
- No list of "optimal" values
- No one-click tool that changes several things at once
- No write commands for undocumented timer registry keys, outside the benchmark
  kit: its `REGISTRY_KEY.cmd` and `REGISTRY_SHAM.cmd` set one boot state at a time
  for the experiment, and `REGISTRY_STOCK.cmd` removes both values again
- No FPS claims. The only frame-time numbers will be those of the one frozen
  benchmark, on one machine, with intervals, whatever they show

There is no value that is correct for every machine, because the grantable
values and the wake-up time are properties of your platform. Tools that hand you
a number are handing you someone else's lattice.

---

## Credit

- **valleyofdoom** (formerly amitxv), `PC-Tuning`, `TimerResolution`,
  `MeasureSleep` and `micro-adjust-benchmark.ps1`, the community method re-run
  in `results/`. `TimerResolution` is GPL-3.0, so its tools are linked, not
  included. The published IDA analysis of
  `KiGlobalTimerResolutionRequests` predates this work, and the
  requested/granted pairs in `docs/research.md` are the second machine in the
  table above.
- **djdallmann** (Timecard on Overclock.net), `GamingPCSetup`, which carries the
  1001-point dataset he first posted on Overclock.net in February 2020. It is
  redistributed in `data/` under the repository's MIT licence.
- **ERNW** (Tillmann Oßwald), the extraction and dump of the CmControlVector of
  the Windows 11 LTSC 24H2 kernel, linked from `data/README.md`.
- **Clément Grégoire** (siliceum), the earliest public observation we located that
  granted values snap to a lattice (June 2025).
- **Bruce Dawson**, the measurements that documented the 2004 rule change and the
  power cost.
- **Arno Lentfer**, **armaber**, **Geoff Chappell**, see `SOURCES.md`.

---

## Corrections

Findings here have been retracted before. `RETRACTIONS.md` lists what was
claimed, what refuted it, and when. If you can refute something else, please do.

## Licence

Tools: MIT. Third-party material is copied only when its licence allows it; anything
else is linked to its official source. `data/timermicroadjust.txt` is djdallmann's, MIT, with
its notice in `data/timermicroadjust.LICENSE.txt`. Origin and terms of everything
else are in `SOURCES.md`.
