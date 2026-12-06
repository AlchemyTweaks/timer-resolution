# results

Raw measurements from this project, one folder per machine. The folder name is
the `machine_id` recorded in `../benchmark/protocol.json`.

Every file here is the sanitized copy of a private original. A machine-local
sanitizer replaced the Windows user name, the computer name, device and instance
IDs, MAC-like strings, version-1 GUIDs, custom power-scheme GUIDs, account SIDs
and serial numbers with stable placeholders such as `[USER]` and `[MACHINE]`.
Every number, timing and measured value is left untouched. What was replaced,
and how often, is listed in `SANITIZED.txt`. No raw ETW trace (`.etl`) or crash
dump (`.dmp`) is published: only tables exported from them, cleaned.

## i5-10400F_26300.9457_VBSon

One machine: Intel Core i5-10400F, Windows 11 build 26300.9457, virtualization
based security on. The method is meant to be repeated on other hardware. The
numbers are specific to this machine and do not generalise.

| Folder | What it holds |
|---|---|
| `smoke/` | Pipeline smoke tests: the capture, hold, sweep and limiter tools run once each to confirm they work before the real measurements. |
| `stage1/windbg.txt` | Live kernel dump readout: KeMinimumIncrement 5000, KeMaximumIncrement 156250, KiSerializeTimerExpiration, KiGlobalTimerResolutionRequests, per-CPU clock tick scheduling, clock timer frequency. The dump itself stays private, only this text readout is published. |
| `sweep/` | Clamp probe, the 100 ns request lattice, hold probes, and `powercfg /energy` at idle. Eleven requests from 1 to 5000 hns all returned 5000; every request from 5000 to 6000 was granted as asked. |
| `instrument/` | NtQueryTimerResolution and GetSystemTimeAdjustment read before, during and after a 5000 hns hold. In this run the ClockRes column captured the Sysinternals licence prompt rather than a reading. |
| `quarantine/` | Process timer quarantine probe: with the only requester quarantined the global value read 156250; lifting the quarantine brought 5000 back. |
| `precision/` | Sleep(1) precision sweep under Prime95, and a run of the community micro-adjust script at stock (`community_STOCK_results.txt`). |

To read the sweep lattice and reproduce the granting-rule check, use
`../tools/quantization_lattice.py`. To read the precision sweep, use
`../tools/analyze_precision_sweep.py`.
