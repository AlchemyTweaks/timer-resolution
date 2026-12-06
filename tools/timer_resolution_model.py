#!/usr/bin/env python3
"""
Windows timer resolution -- a periodic-tick QUANTIZATION MODEL for Sleep().

    REV 2  (2026-08-01) -- rewritten after external QA audit.
    See RETRACTIONS.md. Rev 1 contained a reproducibility failure and an
    over-strong causal claim. Both are corrected here.

--------------------------------------------------------------------------
WHAT THIS IS
--------------------------------------------------------------------------
An ILLUSTRATIVE model, valid only under periodic-tick assumptions, of why
Sleep(N) overshoots. It reproduces valleyofdoom's three published Sleep(1)
means to within ~0.4-1.1 us.

WHAT THIS IS NOT
--------------------------------------------------------------------------
* NOT a proof that Windows' wake-up path is "exactly ceil()".
* NOT a unique model -- other models can fit the same three points.
* NOT a decomposition of the residual. The residual lumps together phase
  offset, syscall cost, and scheduler dispatch delay. It CANNOT be
  attributed to any single one of them from this data.
* NOT a source of publishable "optimal" resolutions (see below).

--------------------------------------------------------------------------
THE MODEL
--------------------------------------------------------------------------
    T_observed = ceil((phi + c_pre + N) / R) * R - phi + d_sched + c_post

    R       granted resolution (NOT requested -- the kernel quantizes)
    N       requested sleep
    phi     unknown phase of the start timestamp against the tick grid
    c_pre   time from start timestamp to the actual Sleep() entry
    d_sched delay from timer expiry to thread dispatch
    c_post  cost to the end timestamp

The simplified form below collapses (phi + c_pre) into a single term `eps`
and sets d_sched = c_post = 0. That is an ASSUMPTION, not a finding.

    delta = n*R - N - eps,   n = ceil((N + eps) / R)

--------------------------------------------------------------------------
CORRECTION TO REV 1 -- what eps is NOT
--------------------------------------------------------------------------
Rev 1 attributed eps to "NtQueryTimerResolution + QPC overhead".
That is WRONG, and MeasureSleep.cpp disproves it:

    line 78   NtQueryTimerResolution(...)        <-- OUTSIDE the interval
    line 84   QueryPerformanceCounter(&start)    <-- interval starts HERE
    line 85   Sleep(sleep_duration)
    line 86   QueryPerformanceCounter(&end)      <-- interval ends here

NtQueryTimerResolution completes BEFORE the start timestamp, so it cannot
contribute to measured elapsed time. eps is an unresolved mixture of tick
phase, QPC cost and Sleep() syscall entry -- not a named API's cost.

--------------------------------------------------------------------------
ON "OPTIMAL" RESOLUTIONS -- REMOVED
--------------------------------------------------------------------------
Rev 1 printed per-target "optimal R" values over a continuous grid, and the
prose documents quoted DIFFERENT values from an undeclared narrower grid.
That was a reproducibility failure. Two problems, both fatal:

  1. The answer depends entirely on the (previously undeclared) search domain.
     Grid 0.4950-0.8449 gives 60fps -> 0.6173; grid 0.495-0.530 gives 0.5051.
  2. The search ran over CONTINUOUS hypothetical R. Real requested->granted
     mapping is DISCRETE, platform-specific and demonstrably non-monotonic
     (djdallmann: requests 5000-5013 all return 4960). A mathematically
     "optimal" R may not be grantable on any real machine.

Any optimum must be searched ONLY over values your machine actually grants,
with the domain, step, objective and tie-rule stated. Use --sweep for that.
"""

import argparse
import math

# valleyofdoom, PC-Tuning/docs/research.md sec.7 -- (requested, granted, measured mean)
PUBLISHED = [(1.000, 0.999600, 1.99885),
             (0.507, 0.506800, 1.01248),
             (0.500, 0.499200, 1.49701)]


def sleep_actual(N, R, eps=0.0):
    """Simplified quantization model. Returns (elapsed_ms, tick_count)."""
    n = math.ceil((N + eps) / R)
    return n * R - eps, n


def overshoot_us(N, R, eps=0.0):
    return (sleep_actual(N, R, eps)[0] - N) * 1000.0


def fit_published():
    print("=" * 78)
    print("1. FIT AGAINST valleyofdoom's PUBLISHED Sleep(1) MEANS")
    print("=" * 78)
    print(f"{'requested':>10} {'GRANTED':>10} {'ticks':>6} {'model':>10} {'measured':>10} {'residual':>10}")
    res = []
    for req, granted, meas in PUBLISHED:
        model, n = sleep_actual(1.0, granted)
        r = (model - meas) * 1000
        res.append(r)
        print(f"{req:>10.4f} {granted:>10.6f} {n:>6d} {model:>10.5f} {meas:>10.5f} {r:>9.2f}us")
    print(f"\n  Residuals span {min(res):.2f} to {max(res):.2f} us.")
    print("  READ THIS CORRECTLY:")
    print("    A periodic-tick quantization model reproduces the published means to")
    print("    ~1 us. That is strong evidence quantization explains most of the effect.")
    print("    It is NOT proof of the complete Windows wake-up path, and the residual")
    print("    CANNOT be attributed to any single named API from this data.\n")


def the_cliff():
    print("=" * 78)
    print("2. THE BRANCH BOUNDARY -- why 0.500 can lose to 0.507")
    print("=" * 78)
    for R in [0.4980, 0.4990, 0.4992, 0.4998, 0.5002, 0.5010, 0.5020,
              0.5040, 0.5060, 0.5068, 0.5100]:
        m, n = sleep_actual(1.0, R)
        print(f"  R={R:.4f}  ticks={n}  Sleep(1)={m:.5f} ms   overshoot={(m-1)*1000:8.1f} us")
    print("\n  On the machine valleyofdoom measured, a 0.5000 request was GRANTED 0.4992.")
    print("  Two ticks = 0.9984 ms -- 1.6 us short of 1 ms -- forcing a third tick.")
    print("  The arithmetic is exact and reproducible. It is CONSISTENT WITH the")
    print("  model that the granted value, not the requested one, sets the tick")
    print("  boundary. It does not by itself establish that cause: the sweep tooling")
    print("  does not record the granted value, so the alternative explanations")
    print("  have not been excluded here. To establish cause, record granted and")
    print("  re-run.\n")


def generalization(eps_us=0.0):
    """Fixed candidate R values only. No optimum search -- see module docstring."""
    eps = eps_us / 1000.0
    print("=" * 78)
    print(f"3. THE SAME R AT DIFFERENT TARGETS   (eps = {eps_us:.2f} us)")
    print("=" * 78)
    targets = {"Sleep(1)": 1.0, "60fps 16.667ms": 16.6667,
               "144fps 6.944ms": 6.9444, "240fps 4.167ms": 4.1667}
    print(f"{'granted R':>10}" + "".join(f"{k:>20}" for k in targets))
    for R in [0.4992, 0.5000, 0.5068, 0.5120]:
        row = f"{R:>10.4f}"
        for N in targets.values():
            row += f"{overshoot_us(N, R, eps):>17.1f}us"
        print(row)
    print("\n  The value that minimises Sleep(1) does NOT minimise the others.")
    print("  This is the load-bearing point, and it needs no optimum search:")
    print("  tuning to one sleep duration mis-tunes the rest.")
    print("\n  NOTE: a naive Sleep(frame_interval) is NOT how modern engines pace")
    print("  frames. These rows illustrate the arithmetic, not real game behaviour.\n")


def eps_sensitivity():
    print("=" * 78)
    print("4. THE BRANCH POINT MOVES WITH THE MEASURING PROGRAM")
    print("=" * 78)
    print(f"{'eps (us)':>10} {'flip point R':>14} {'ticks @0.5000':>15} {'Sleep(1) @0.5000':>19}")
    for e in [0.0, 0.35, 0.59, 1.12, 2.0, 5.0]:
        m, n = sleep_actual(1.0, 0.5000, e / 1000.0)
        print(f"{e:>10.2f} {(1.0+e/1000.0)/2:>14.6f} {n:>15d} {m:>16.5f} ms")
    print("\n  Same machine, same granted R, opposite verdict -- decided by whatever")
    print("  the measuring program does between its timestamp and its Sleep() call.\n")


def interrupt_rate():
    print("=" * 78)
    print("5. DIRECTION OF EFFECT")
    print("=" * 78)
    print("  The figures below are the NOMINAL RECIPROCAL FREQUENCY of the granted")
    print("  interval, 1000/R. They are NOT measured interrupts, not a per-core")
    print("  count, and not a duty cycle. Modern Windows programs the clock rather")
    print("  than running it free, so actual interrupt activity must be captured")
    print("  with ETW, xperf or WPR before any interrupt claim is made.")
    print()
    for R in [0.4992, 0.5000, 0.5068, 0.5120]:
        print(f"  R={R:.4f} ms -> nominal 1000/R = {1000/R:8.1f} /s")
    print(f"\n  0.4992 -> 0.5068 lowers the NOMINAL figure by "
          f"{(1000/0.4992 - 1000/0.5068):.1f} /s"
          f" ({(1-0.4992/0.5068)*100:.2f}% COARSER).")
    print("  Micro-adjusting upward makes the granted interval coarser, not finer.")
    print("  Whether the real interrupt rate follows is a measurement, not a")
    print("  division.\n")


def sweep(measured_csv, target_ms, eps_us):
    """Rank ONLY empirically granted values from a measured CSV.

    Accepts EITHER schema, because the PowerShell sweep emits hundred-nanosecond
    units while this tool works in milliseconds:
        granted_ms   milliseconds, as SetTimerResolution.exe prints them
        granted      hundred-nanosecond units, as Sweep-TimerResolution.ps1
                     and NtSetTimerResolution report them
    Recording the GRANTED value is the only defensible way to talk about an
    'optimum'; a requested value is not evidence of anything.
    """
    import csv as _csv
    eps = eps_us / 1000.0
    with open(measured_csv, newline='', encoding='utf-8') as f:
        rows = list(_csv.DictReader(f))
    if not rows:
        print("empty CSV."); return
    cols = rows[0].keys()
    if 'granted_ms' in cols:
        col, scale, unit = 'granted_ms', 1.0, 'ms'
    elif 'granted' in cols:
        col, scale, unit = 'granted', 1e-4, 'hns'
    elif 'granted_hns' in cols:
        col, scale, unit = 'granted_hns', 1e-4, 'hns'
    else:
        print("CSV needs one of: granted_ms, granted, granted_hns."); return
    vals = []
    for i, r in enumerate(rows, 2):
        raw = (r.get(col) or '').strip()
        if not raw:
            print(f"row {i}: empty {col}. Refusing to guess."); return
        try:
            v = float(raw) * scale
        except ValueError:
            print(f"row {i}: {col}={raw!r} is not a number. Refusing to guess."); return
        if v <= 0:
            print(f"row {i}: {col}={raw!r} is not positive. Refusing to continue."); return
        vals.append(round(v, 6))
    granted = sorted(set(vals))
    print(f"  read {len(rows)} rows from column '{col}' ({unit})")
    if not granted:
        print("No granted values found."); return
    print("=" * 78)
    print("SWEEP OVER EMPIRICALLY GRANTED VALUES ONLY")
    print("=" * 78)
    print(f"  source        : {measured_csv}")
    print(f"  target        : Sleep({target_ms}) ms")
    print(f"  eps assumed   : {eps_us} us   (ASSUMPTION -- state it)")
    print(f"  domain        : {len(granted)} distinct granted values, "
          f"{min(granted):.6f} .. {max(granted):.6f} ms")
    print(f"  objective     : minimise modelled overshoot")
    print(f"  tie rule      : smallest granted R wins\n")
    ranked = sorted(granted, key=lambda R: (round(overshoot_us(target_ms, R, eps), 3), R))
    print(f"{'rank':>5} {'granted R':>12} {'ticks':>6} {'overshoot':>12}")
    for i, R in enumerate(ranked[:15], 1):
        print(f"{i:>5} {R:>12.6f} {sleep_actual(target_ms,R,eps)[1]:>6} "
              f"{overshoot_us(target_ms,R,eps):>10.1f}us")
    print("\n  Valid ONLY for this machine, this build, this eps assumption,")
    print("  and this target. Do not generalise it.\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Sleep() quantization model (illustrative).")
    p.add_argument("--eps-us", type=float, default=0.0,
                   help="assumed phase+overhead term in microseconds (default 0)")
    p.add_argument("--sweep", metavar="CSV",
                   help="rank empirically granted values from a CSV with a granted_ms column")
    p.add_argument("--target-ms", type=float, default=1.0,
                   help="sleep target for --sweep (default 1.0)")
    a = p.parse_args()

    if a.sweep:
        sweep(a.sweep, a.target_ms, a.eps_us)
    else:
        fit_published()
        the_cliff()
        generalization(a.eps_us)
        eps_sensitivity()
        interrupt_rate()
        print("=" * 78)
        print("NO 'OPTIMAL R' IS PRINTED BY DESIGN.")
        print("Use --sweep with a CSV of values your machine actually granted.")
        print("=" * 78)
