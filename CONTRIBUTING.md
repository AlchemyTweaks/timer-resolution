# Contribute a measurement

The video tests one machine. One machine is not a general result. There are two
ways to help, and the first one is quick.

- **Path A (this video): reproduce the in-game test.** Does your game raise the timer
  itself, and does forcing 0.5 ms change your FPS? This is what the video measured, on
  one machine and one game. The light version takes about 15 minutes.
- **Path B (the follow-up): send your machine's lattice.** What resolutions your machine
  actually grants when you ask. About half an hour, no reboots, no risk. **Most wanted:
  AMD Ryzen machines**, we have no AMD processor to test on.

Both paths need the cleaning step under "Before you send anything". Nothing here writes
to the registry or changes your system outside the benchmark kit's own boot states.

---

# Path A: reproduce the in-game test (this video)

## A1. The 15-minute version: does your game ask for its own timer?

This is the single most useful quick contribution, because the video's strongest point,
that you are never sitting at 15.6 ms in-game because the game raises the timer itself,
was only shown for CS2. Every game you check widens that.

```powershell
# Launch your game, get into a match or the main menu, then from the repo:
.\benchmark\REQUESTERS.cmd
```

It prints every process that currently holds a timer-resolution request and the value it
asked for. Report: your game's name and build, whether it appears, and the value (for CS2
it is 1.0 ms). If your game does not appear, say so, that is also a result. Close Chrome,
Discord, launchers and overlays first, or note which ones you left open, since they raise
the timer too.

## A2. The 60-minute version: does 0.5 ms add FPS, uncapped?

This tests the "more FPS" claim directly. You need [PresentMon](https://github.com/GameTechDev/PresentMon)
and the repo's `Hold-TimerResolution.ps1`. No reboot: the 0.5 ms tool is a runtime request.

```powershell
# A) baseline, no tool. Run your game UNCAPPED, same scene, ~60 s.
#    Capture frames with PresentMon to baseline.csv
# B) with the tool holding 0.5 ms, repeat the SAME scene, ~60 s:
.\benchmark\Hold-TimerResolution.ps1 -ResolutionMs 0.5     # leave running during capture B
#    Capture to tool.csv, then stop the tool.
# Do A and B at least 3 times each, alternating, same scene each time.
```

Report the mean FPS of each capture (PresentMon prints it, or average 1000/MsBetweenPresents).
On the video's machine the tool did not add FPS, it cost about 0.5%. If yours is different,
that is a finding.

## A3. The full version: the 18-boot A/B (for the committed)

This reproduces the whole study, sham control and reboots included. It is hours of work and
only worth it if you want the rigorous version. Everything is in `benchmark/`:

```powershell
# The 18-boot order. The seed is recorded in protocol.json (field "seed");
# pass that value as --seed to reproduce the exact B01-B18 order:
python .\tools\make_boot_schedule.py --states S0 S0p S1 --blocks 6 --seed SEED_FROM_PROTOCOL
# Per boot, set the registry state once (reboot to apply), then within the boot run the
# TIMER_NONE / TIMER_0.500 / TIMER_0.5146 launchers and capture CS2 (or your game) with PresentMon.
# S0 = stock, S0p = sham (REGISTRY_SHAM.cmd), S1 = key (REGISTRY_KEY.cmd). REGISTRY_STOCK.cmd reverts.
# The frozen protocol and the exact per-boot steps are in benchmark/ (Greek instructions included).
python .\tools\build_run_log.py <your captures>   # maps captures to boots, applies the gates
python .\tools\analyze_runs.py <run log>           # paired bootstrap, two verdicts, sham band
```

A valid full contribution has the three things most online tests skip: a **sham** registry
state, a **reboot** per registry state, and the **same scene** every capture. Without those
three it is not comparable and will not go in the table.

## Submit (Path A)

Open an issue titled `in-game: <CPU> / <GPU> / <game>` and attach, cleaned per below:
- `snapshot.json` (`.\tools\Collect-SystemSnapshot.ps1 -OutFile snapshot.json`)
- A1: the `REQUESTERS` output (text).
- A2: `baseline.csv` and `tool.csv` for each pass, or just the mean FPS per capture in the issue.
- A3: the run log and the `analyze_runs.py` output.

---

# Path B: send your machine's lattice (the granting rule)

A handful of machines is not a law. Four runs, about half an hour, most of it
waiting, no risk.

**Most wanted: AMD Ryzen machines.** The machine in the video is an Intel i5-10400F,
and we have no AMD processor to test on. One to three AMD machines would close that
gap at the level of the rule.

## What to run

```powershell
# Close Chrome, Discord, launchers, overlays and anything that plays sound first.
# They raise the timer resolution and will contaminate the sweep.

.\tools\Collect-SystemSnapshot.ps1 -OutFile snapshot.json
.\tools\Sweep-TimerResolution.ps1  -Start 5000 -End 6000 -Step 1 -OutFile lattice.csv
.\tools\Sweep-TimerResolution.ps1  -ClampProbe -OutFile clamp.txt
.\tools\Sweep-SleepPrecision.ps1   -Load idle -Start 4990 -End 5100 -Step 2 -OutDir results
```

If something already holds a raised resolution when you start, the sweeps stop
and tell you so. `powercfg /energy`, run elevated, names the process holding it.
Close it and run the sweep again.

## Before you send anything: remove what identifies you

Open every file you are about to attach in a text editor and replace, with
`<removed>`:

- your **Windows user name**, wherever it appears (for example in a file path);
- your **computer name**;
- **device and boot identifiers**: the GUIDs in the `bcd` section of
  `snapshot.json` (some GUID formats embed a network adapter address), the power
  scheme GUID, and any serial number.

Do not send ETW trace files (`.etl`). A trace records process names, paths and
machine details, and cannot be cleaned reliably. If you captured one, export the
table you used from WPA as CSV, clean it as above, and send that.

Change nothing else: the numbers are the data. Then open an issue and attach
`snapshot.json`, `lattice.csv`, `clamp.txt`, and the `precision_idle_*_raw.csv` and
`precision_idle_*_meta.json` files from `results`.

## Optional: find your own value, and send it

About 30 more minutes. It answers the question the Prime95 method asks, on the granted axis and
under the load you actually run, and it tells you whether the answer matters for your limiter.

```powershell
.\tools\Sweep-SleepPrecision.ps1 -Load prime95 -Start 4990 -End 5100 -Step 2 -OutDir results   # Prime95 Small FFTs running
.\tools\Sweep-SleepPrecision.ps1 -Load game    -Start 4990 -End 5100 -Step 2 -OutDir results -AllowContaminated   # your game running
.\tools\Test-FrameLimiter.ps1    -Load idle    -Resolutions 0,10000,5000,5070 -OutDir results
python .\tools\analyze_precision_sweep.py "results\precision_*_raw.csv" --limiter "results\limiter_*_raw.csv" --out-dir results
```

Open `results\precision_report.html`. Attach the `*_raw.csv` and `*_meta.json` files to the
issue together with the snapshot, cleaned as above. The rule that picks the value is printed in the report and
was fixed before any data was collected.

Three things to know before you use the number:

- **It is your machine's number, under that load.** On the machine in the video the rule
  picked 0.5146 ms under Prime95. That reflects a wake-up time of about 10 microseconds
  there; on another machine it will differ. Do not copy ours, and do not publish yours as
  a value for anyone else.
- **The sweep makes the request itself**, so it measures what a program that asks for a
  resolution gets. On Windows 11, a program that asks for nothing does not receive another
  program's request unless `GlobalTimerResolutionRequests` is set: the community benchmark
  script, whose measuring program asks for nothing, read about 14.4 ms at every value on
  that machine without it.
- **It is a `Sleep(1)` edge, not a frame-time result.** Only a limiter that waits with a
  `Sleep(1)` loop inherits it. The limiter command above measures three kinds of
  limiter at no request (0), 1 ms (10000), 0.500 ms (5000) and 0.507 ms (5070), in
  hundred-nanosecond units; add your own value to that list, for example
  `-Resolutions 0,10000,5000,5070,<yours>`.

The sweep commands above cover 0.499 to 0.510 ms in steps of 0.0002 ms (`-Start 4990 -End 5100
-Step 2`), plus the script's anchors from 0.515 ms up. If the report places your edge above
0.510 ms, run it again with `-Start 4990 -End 5240 -Step 4`, the grid used for the video.

## What it does and does not do

Everything runs in user mode. **No registry write, no BCD change, no driver, no
elevation required**, elevation only adds the BCD section of the snapshot, and
without it that section is recorded as "requires elevation" rather than silently
omitted.

The scripts do not ask for your name and do not collect files. The snapshot
records CPU model and core counts, motherboard and BIOS version, OS build, install
and last boot time and the five most recent update IDs, VBS and hypervisor state,
the QPC frequency, the BCD entry of the current boot (elevated only), power scheme,
timer bounds, the two kernel timer registry values, and which known timer-raising
processes are running. Some of that can identify a machine, which is why the
cleaning step above comes before sending. Open the script and check before you run
it.

## Especially wanted

- **AMD machines**, the two published datasets are of unknown make and ours is an
  Intel i5-10400F; we have no AMD machine to test on
- **ARM64 Windows**, where no reading is available at all
- **Virtual machines**, and machines with **VBS off**: ours runs with VBS on and its
  clock timer counts at 10 MHz, and we do not yet know whether the hypervisor is why
- Windows Server
- Any machine reporting a timer floor other than 5000 hundred-nanosecond units
- Any machine where a granted value comes back **larger than** the requested one,
  that would refute the model outright, and it is the single most useful thing
  you could send

## What happens to it

Your files go into `results/<machine-id>/` with attribution, and the machine
table in the README is updated. If your machine breaks the model, that is a
finding and it gets published as one.
