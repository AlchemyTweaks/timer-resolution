#!/usr/bin/env python3
"""
quantization_lattice.py - recover the fitted lattice quantum and the granting
law from a log of requested/granted timer-resolution pairs.

THE LAW

    n       = floor(requested / T)
    granted = floor(n * T)

    You are given the largest lattice point at or below your request.

    T is the FITTED LATTICE QUANTUM of one machine on one build. It is not
    called "the hardware tick" anywhere in this tool, because this tool cannot
    see hardware. It fits a step to observed requested/granted pairs. Whether
    that step is 10^7 divided by the clock timer's counter frequency is a
    separate claim. The kernel's conversion (R22) says it is; --freq tests it
    on your machine against the frequency field read from a kernel dump.

WHAT THE DATA CAN AND CANNOT SAY ABOUT T

    A requested/granted dataset BOUNDS T. It never determines it.

    For each row (r, g), n = floor(r/T) and floor(n*T) = g together give

        r/(n+1) <  T <= r/n          and          g/n <= T < (g+1)/n

    Intersecting those over all retained rows yields an interval with exact
    rational endpoints, and the interval is typically OPEN at the end where the
    round number you would have guessed sits. This tool computes that
    intersection analytically. It does not sample a grid, because a grid can
    only ever report a sub-interval of the true one and invites a false
    precision claim.

    On the djdallmann dataset the result is

        T in (160/3, 5867/110) hns   =   (53.333333..., 53.336363...) hns

    both ends OPEN. The lower endpoint is EXACTLY 160/3, contributed by the
    row 5120 -> 5066. So 160/3 does not "fall just below" the interval; it is
    the excluded infimum. At exactly 160/3 the law scores 947 of 953, failing
    on precisely the six requests that are integer multiples of it.

    The reciprocal of the lower endpoint is exactly 187,500 Hz. That round
    number is likewise the EXCLUDED supremum of the admissible rate range,
    not a measurement.

WHICH IS WHY THE RECIPROCAL IS LABELLED AS IT IS

    1e7 / T is printed as an INFERRED RECIPROCAL of the fitted interval. It is
    not a measured clock rate, not an interrupt rate, and not interrupts per
    second. Nothing in a requested/granted log observes an interrupt.

THREE READINGS THIS DATA CANNOT SEPARATE

    A  T is strictly inside the interval and the law is plain floor.
    B  T is exactly 160/3 and the kernel returns the previous lattice point
       when the request lands exactly on one.
    C  The kernel does fixed-point arithmetic whose rounding has the same
       effect.

    All three reproduce every retained row. Only a disassembly settles it.
    Reading B additionally has to explain a published third-machine result of
    exactly 0.500000 ms, which it cannot; that is evidence, not proof.

THE EXCLUSION RULE IS DECLARED BEFORE THE MODEL, AND IS MODEL-FREE

    Rows are excluded by MONOTONICITY, not by disagreement with the fit: in a
    sweep of increasing requests, granted must be non-decreasing, because a
    coarser request cannot lawfully yield a finer grant under any granting
    law. Any row whose granted value is below the running maximum is evidence
    that something outside the sweep lowered the system resolution during the
    sample.

    On the djdallmann dataset this rule flags 48 rows, all reporting 5013, and
    that set is IDENTICAL to the set the fitted model misses. The agreement is
    a result, not an assumption: the rule is stated first and applied blind.

    --keep-all disables the rule and reports the interval over every row.

WHAT THIS DOES NOT DO
    - It does not identify a crystal, a divider, or an interrupt source.
    - It does not say which lattice point is "best". That is a benchmark
      question and this tool prints no optimum.
    - It does not generalise to another machine. T is machine and build
      specific. The FORM of the law is what carries across; the constant
      does not.
    - It does not prove the kernel's algorithm. It is the simplest rule
      consistent with the retained data, and it is falsifiable: one machine
      whose grants exceed the request refutes it.

INPUT
    djdallmann format:   Desired Resolution: 5000 Got: 4960
    or CSV:              requested,granted as the first two columns, quoted
                         or not, so the lattice.csv that
                         Sweep-TimerResolution.ps1 writes is read as is

F CHECK (--freq)
    The kernel converts a request with the clock timer's counter frequency f,
    the runtime field [HalpClockTimer + 0xc0] (R22):

        ticks   = floor((f * r + bias) / 10^7)    bias = 9,999,999 on mode 3, else 0
        granted = floor(floor(ticks * 10^10 / f) / 1000)

    Mode 2 is exactly the law above with T = 10^7 / f. --freq takes f as read
    in WinDbg (decimal from '?', 0x hex, or the dq form 00000000`0002dc6c) and
    counts the retained rows each mode reproduces. Last line printed:

        F CHECK: MATCH          mode 2 with this f reproduces every retained row
        F CHECK: WEAK MATCH     it does, but the sweep is granted == requested,
                                which any multiple of 10 MHz also produces
        F CHECK: MATCH, MODE 3  only the rounding-up path does. R22 found mode 2
        F CHECK: NO MATCH       neither mode does. The field is not the frequency
                                the conversion uses, or the arithmetic differs

USAGE
    python quantization_lattice.py djdallmann_timermicroadjust.txt
    python quantization_lattice.py mydata.csv --keep-all
    python quantization_lattice.py lattice.csv --freq 187496
    python quantization_lattice.py --selftest
"""

import argparse
import math
import re
import sys
from collections import Counter
from fractions import Fraction

LINE_RE = re.compile(r"Desired Resolution:\s*(\d+)\s*Got:\s*(\d+)", re.I)


def load(path):
    pairs = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.strip()
            if not line:
                continue
            m = LINE_RE.search(line)
            if m:
                pairs.append((int(m.group(1)), int(m.group(2))))
                continue
            # Windows PowerShell's Export-Csv quotes every field: "5000","4960"
            parts = [p.strip().strip('"').strip() for p in line.replace("\t", ",").split(",")]
            if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                pairs.append((int(parts[0]), int(parts[1])))
    if not pairs:
        sys.exit(f"no requested/granted pairs found in {path}")
    return sorted(pairs)


def granted_under_law(req, T):
    """n = floor(req/T) ; granted = floor(n*T). The largest lattice point at
    or below the request. T must be a Fraction for exact arithmetic."""
    n = math.floor(Fraction(req, 1) / T)
    return int(math.floor(n * T)), n


def monotonicity_outliers(pairs):
    """MODEL-FREE exclusion rule, declared before any fit.

    In a sweep of increasing requests granted must be non-decreasing. A row
    below the running maximum indicates the system resolution was lowered by
    something outside the sweep while that sample was taken."""
    run, bad = None, []
    for r, g in sorted(pairs):
        if run is not None and g < run:
            bad.append((r, g))
        else:
            run = g if run is None else max(run, g)
    return bad


def interval_for_assignment(pairs, n_of):
    """EXACT analytical intersection of the per-row constraints, given an
    integer assignment n_of[granted].

    For row (r, g) with tick index n:
        n = floor(r/T)   <=>  r/(n+1) <  T <= r/n
        floor(n*T) = g   <=>  g/n     <= T <  (g+1)/n

    Returns (lo, lo_open, hi, hi_open, binding_lo_row, binding_hi_row) with
    exact Fraction endpoints, or None if the constraints are inconsistent.
    No grid, no sampling, no tolerance."""
    lo, lo_open, blo = Fraction(0), True, None
    hi, hi_open, bhi = None, True, None
    for r, g in pairs:
        n = n_of.get(g)
        if n is None or n <= 0:
            return None
        for cand, is_open in ((Fraction(r, n + 1), True), (Fraction(g, n), False)):
            if cand > lo or (cand == lo and is_open and not lo_open):
                lo, lo_open, blo = cand, is_open, (r, g, n)
        for cand, is_open in ((Fraction(r, n), False), (Fraction(g + 1, n), True)):
            if hi is None or cand < hi or (cand == hi and is_open and not hi_open):
                hi, hi_open, bhi = cand, is_open, (r, g, n)
        if hi is not None and (lo > hi or (lo == hi and (lo_open or hi_open))):
            return None
    if hi is None:
        return None
    return lo, lo_open, hi, hi_open, blo, bhi


def admissible_interval(pairs):
    """Recover the tick index of each distinct granted value, then intersect.

    A contiguous sweep visits consecutive lattice points, so the k-th distinct
    granted value has index n0 + k. Only n0 is unknown, and it is bounded: with
    a mean step of about s hns the first value g0 sits near index g0/s. Every
    candidate n0 in a generous window is tried and the ones that yield a
    consistent interval are kept.

    If more than one n0 is consistent the data does not determine the indexing
    and that is reported rather than silently resolved. In practice the window
    of consistent n0 is a single value once the sweep spans several ticks."""
    vals = sorted({g for _, g in pairs})
    if len(vals) < 2:
        return None
    gaps = [b - a for a, b in zip(vals, vals[1:])]
    # a contiguous run of lattice points: each gap is floor(T) or ceil(T)
    if max(gaps) - min(gaps) > 1:
        return None                      # not a contiguous single-step sweep
    mean_step = Fraction(vals[-1] - vals[0], len(vals) - 1)
    n0_guess = int(round(vals[0] / float(mean_step)))
    found = []
    for n0 in range(max(1, n0_guess - 3), n0_guess + 4):
        n_of = {g: n0 + k for k, g in enumerate(vals)}
        iv = interval_for_assignment(pairs, n_of)
        if iv is not None:
            found.append((n0, iv))
    if not found:
        return None
    if len(found) > 1:
        return ("AMBIGUOUS", [n0 for n0, _ in found])
    return found[0][1]


def score(pairs, T):
    return sum(1 for r, g in pairs if granted_under_law(r, T)[0] == g)


def granted_kernel(req, f, mode=2):
    """The kernel's own conversion (R22). f is the integer counter frequency in
    Hz, the runtime field [HalpClockTimer + 0xc0]. Integer arithmetic only, so
    every floor is exact. Mode 2 equals granted_under_law(req, 10^7/f)."""
    bias = 9_999_999 if mode == 3 else 0
    ticks = (f * req + bias) // 10**7
    return (ticks * 10**10 // f) // 1000


def parse_freq(text):
    """f as WinDbg prints it. '?' gives decimal; dq gives hex with a backtick
    (00000000`0002dc6c); a 0x prefix is accepted too."""
    raw = text.strip()
    s = raw.replace("`", "").replace("_", "").lower()
    if s.startswith("0x"):
        val = int(s, 16)
    elif "`" in raw or len(s) == 16 or any(c in "abcdef" for c in s):
        val = int(s, 16)
    else:
        val = int(s, 10)
    if val <= 0:
        raise ValueError("the frequency must be a positive integer")
    return val


def _freq_arg(text):
    try:
        return parse_freq(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"cannot read a frequency from {text!r}: {exc}")


def freq_check(retained, iv, f, quiet=False):
    """Does the frequency read from the kernel reproduce this sweep? Uses the
    rows the monotonicity rule retained. Returns the verdict string."""
    say = (lambda *a: None) if quiet else print
    n = len(retained)
    T = Fraction(10**7, f)
    mode2 = [(r, g, granted_kernel(r, f, 2)) for r, g in retained]
    hit2 = sum(1 for r, g, p in mode2 if p == g)
    hit3 = sum(1 for r, g in retained if granted_kernel(r, f, 3) == g)
    identity = all(g == r for r, g in retained)

    say("F CHECK: is [HalpClockTimer + 0xc0] the frequency this lattice was cut with?")
    say(f"  f, as read in WinDbg                   : {f:,} Hz")
    say(f"  10^7 / f, the step this f predicts     : {float(T):.6f} hns")
    if isinstance(iv, tuple) and len(iv) == 6:
        lo, lo_open, hi, hi_open = iv[0], iv[1], iv[2], iv[3]
        if lo < T < hi or (T == lo and not lo_open) or (T == hi and not hi_open):
            where = "inside the fitted interval"
        elif T == lo or T == hi:
            where = f"EXACTLY the {'lower' if T == lo else 'upper'} endpoint, which is EXCLUDED"
        else:
            where = f"outside the fitted interval, {'below' if T < lo else 'above'} it"
        say(f"  position of that step                  : {where}")
    say(f"  kernel arithmetic, mode 2 (truncates)  : {hit2}/{n} retained rows")
    say(f"  kernel arithmetic, mode 3 (rounds up)  : {hit3}/{n} retained rows")

    if n and hit2 == n and identity:
        verdict = "WEAK MATCH"
        say("  The sweep is granted == requested on every row. Any f that is a")
        say("  multiple of 10 MHz produces that, so it cannot single out this f.")
    elif n and hit2 == n:
        verdict = "MATCH"
        say("  The kernel's arithmetic with this f reproduces every retained row:")
        say("  the field is the frequency the conversion uses, and it truncates.")
    elif n and hit3 == n:
        verdict = "MATCH, MODE 3"
        say("  Only the rounding-up path reproduces the sweep. R22 found mode 2 on")
        say("  the published machines, so this is a finding. Record it.")
    else:
        verdict = "NO MATCH"
        say("  Neither mode reproduces the sweep with this f. The field is not the")
        say("  frequency the conversion uses, or the arithmetic differs. A finding,")
        say("  not a failure. First mode 2 mismatches (requested -> observed, predicted):")
        for r, g, p in [x for x in mode2 if x[2] != x[1]][:8]:
            say(f"    {r} -> {g}, predicted {p}")
    say(f"F CHECK: {verdict}")
    return verdict


def selftest():
    """Boundary regression vectors. These are the cases a naive implementation
    gets wrong, and every one of them was an actual defect at some point."""
    T = Fraction(160, 3)
    checks = [
        # request exactly on a lattice point: plain floor returns it, ceil-1
        # would return the previous one. This is the case that separates the
        # two candidate forms and the case the published prose got wrong.
        ("exact multiple, plain floor", granted_under_law(5120, T)[0], 5120),
        ("exact multiple, n", granted_under_law(5120, T)[1], 96),
        # just inside the interval the same request yields the previous point
        ("inside interval, 5120", granted_under_law(5120, Fraction(533334, 10000))[0], 5066),
        ("first point of the djdallmann lattice", granted_under_law(5000, Fraction(533334, 10000))[0], 4960),
        # a machine whose quantum divides the request returns it exactly
        ("T divides request", granted_under_law(5000, Fraction(25, 2))[0], 5000),
        ("second machine, 5000 -> 4992", granted_under_law(5000, Fraction(64, 5))[0], 4992),
        ("second machine, 10000 -> 9996", granted_under_law(10000, Fraction(64, 5))[0], 9996),
        ("second machine, 5070 -> 5068", granted_under_law(5070, Fraction(64, 5))[0], 5068),
    ]
    ok = True
    for name, got, want in checks:
        good = got == want
        ok &= good
        print(f"  [{'ok ' if good else 'FAIL'}] {name}: got {got}, want {want}")
    # the interval machinery on a synthetic exact lattice
    syn = [(r, granted_under_law(r, Fraction(533334, 10000))[0]) for r in range(5000, 6001)]
    iv = admissible_interval(syn)
    good = (iv is not None and not (isinstance(iv[0], str))
            and iv[0] <= Fraction(533334, 10000) <= iv[2])
    ok &= good
    print(f"  [{'ok ' if good else 'FAIL'}] synthetic lattice: seed lies inside the recovered interval")
    good = monotonicity_outliers(syn) == []
    ok &= good
    print(f"  [{'ok ' if good else 'FAIL'}] clean synthetic sweep has no monotonicity outlier")
    contaminated = syn[:400] + [(r, min(g, 5013)) for r, g in syn[400:450]] + syn[450:]
    flagged = monotonicity_outliers(contaminated)
    good = len(flagged) > 0 and all(g == 5013 for _, g in flagged)
    ok &= good
    print(f"  [{'ok ' if good else 'FAIL'}] injected contamination is caught by the monotonicity rule "
          f"({len(flagged)} rows)")

    # the kernel conversion (R22) and the f check
    kchecks = [
        ("kernel mode 2, f=187495, 5120 -> 5066", granted_kernel(5120, 187495), 5066),
        ("kernel mode 2, f=187500, 5120 -> 5120, the round f fails here", granted_kernel(5120, 187500), 5120),
        ("kernel mode 2, f=781250, 5000 -> 4992", granted_kernel(5000, 781250), 4992),
        ("kernel mode 2, f=781250, 5070 -> 5068", granted_kernel(5070, 781250), 5068),
        ("kernel mode 2, f=781250, 10000 -> 9996", granted_kernel(10000, 781250), 9996),
        ("kernel mode 2, f=781250, 156250 -> 156249", granted_kernel(156250, 781250), 156249),
        ("kernel mode 2, f=10 MHz is the identity", granted_kernel(5070, 10_000_000), 5070),
        ("kernel mode 3, f=187495, 5000 -> 5013", granted_kernel(5000, 187495, 3), 5013),
        ("parse_freq, decimal", parse_freq("187500"), 187500),
        ("parse_freq, 0x hex", parse_freq("0x2dc6c"), 187500),
        ("parse_freq, dq form with backtick", parse_freq("00000000`0002dc6c"), 187500),
        ("parse_freq, dq form without backtick", parse_freq("000000000002dc6c"), 187500),
    ]
    for name, got, want in kchecks:
        good = got == want
        ok &= good
        print(f"  [{'ok ' if good else 'FAIL'}] {name}: got {got}, want {want}")
    good = all(granted_kernel(r, f) == granted_under_law(r, Fraction(10**7, f))[0]
               for f in (187495, 187500, 781250, 3579545, 14318180) for r in range(5000, 6001))
    ok &= good
    print(f"  [{'ok ' if good else 'FAIL'}] kernel mode 2 equals the lattice law with T = 10^7/f, 5 timers x 1001 requests")

    syn_f = [(r, granted_kernel(r, 187496)) for r in range(5000, 6001)]
    iv_f = admissible_interval(syn_f)
    for name, got, want in (
            ("f check, the f that cut the lattice", freq_check(syn_f, iv_f, 187496, quiet=True), "MATCH"),
            ("f check, the round 187500 on that lattice", freq_check(syn_f, iv_f, 187500, quiet=True), "NO MATCH"),
            ("f check, identity lattice at 10 MHz",
             freq_check([(r, r) for r in range(5000, 6001)], None, 10_000_000, quiet=True), "WEAK MATCH")):
        good = got == want
        ok &= good
        print(f"  [{'ok ' if good else 'FAIL'}] {name}: got {got}, want {want}")

    # 2026-10-13: the degenerate interval of a 10 MHz sweep reads as one value, without contradiction
    import contextlib, io
    ident = [(r, r) for r in range(5000, 6001)]
    iv_i = admissible_interval(ident)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        report_interval(ident, ident, [], sorted({g for _, g in ident}), iv_i, argparse.Namespace(keep_all=False))
    txt = buf.getvalue()
    good = ("T = 1 hns, a single value" in txt and "EXCLUDED" not in txt and "none of the usual" not in txt
            and "1 (10 MHz) is T itself, and the law scores 1001/1001" in txt and "1e7/T = 10,000,000.00 Hz" in txt)
    ok &= good
    print(f"  [{'ok ' if good else 'FAIL'}] identity lattice (f = 10 MHz): T = 1 reported as one value, no EXCLUDED, "
          "the round value named")

    # the file format Sweep-TimerResolution.ps1 writes on Windows PowerShell 5.1
    import os, tempfile
    fd, tmp = tempfile.mkstemp(suffix=".csv")
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as fh:
            fh.write('"requested","granted","before_set","set_status"\r\n'
                     '"5000","4960","156250","0x00000000"\r\n'
                     '"5001","4960","156250","0x00000000"\r\n')
        got = load(tmp)
    finally:
        os.remove(tmp)
    good = got == [(5000, 4960), (5001, 4960)]
    ok &= good
    print(f"  [{'ok ' if good else 'FAIL'}] Export-Csv format, every field quoted, is read: {got}")
    print()
    print("SELFTEST:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", nargs="?", help="log of requested/granted pairs")
    ap.add_argument("--keep-all", action="store_true",
                    help="do not apply the monotonicity exclusion rule")
    ap.add_argument("--selftest", action="store_true",
                    help="run the boundary regression vectors and exit")
    ap.add_argument("--freq", type=_freq_arg, metavar="F",
                    help="counter frequency read in WinDbg from [HalpClockTimer + 0xc0]: "
                         "decimal, 0x hex, or the dq form 00000000`0002dc6c. Adds the F CHECK")
    args = ap.parse_args()

    if args.selftest:
        sys.exit(selftest())
    if not args.path:
        ap.error("a data file is required unless --selftest is given")

    pairs = load(args.path)
    granted = sorted({g for _, g in pairs})
    print(f"samples                 : {len(pairs)}")
    print(f"requested range         : {min(r for r,_ in pairs)} - {max(r for r,_ in pairs)} hns")
    print(f"distinct granted values : {len(granted)}  ({granted[0]} - {granted[-1]} hns)")
    below = [g for g in granted if g < 5000]
    if below:
        print(f"BELOW 5000 hns (0.5 ms) : {below}   "
              f"-> {', '.join(f'{g/10000:.4f} ms' for g in below)}")
    print()

    # ---- exclusion, declared first, applied blind ----
    outliers = monotonicity_outliers(pairs)
    print("EXCLUSION RULE (model-free, applied before any fit)")
    print("  granted must be non-decreasing in requested; a coarser request")
    print("  cannot lawfully yield a finer grant under any granting law.")
    if outliers:
        c = Counter(g for _, g in outliers)
        print(f"  flagged: {len(outliers)} of {len(pairs)} rows, "
              f"granted values {', '.join(f'{v} x{n}' for v, n in c.most_common())}")
    else:
        print(f"  flagged: none. The sweep is monotone.")
    retained = pairs if args.keep_all else [p for p in pairs if p not in set(outliers)]
    if args.keep_all and outliers:
        print("  --keep-all given: the flagged rows are RETAINED for this run.")
    print(f"  retained: {len(retained)} rows")
    print()

    iv = admissible_interval(retained)
    report_interval(pairs, retained, outliers, granted, iv, args)
    if args.freq is not None:
        print()
        freq_check(retained, iv, args.freq)


def report_interval(pairs, retained, outliers, granted, iv, args):
    """The interval, the round candidates, the law and the lattice table."""
    if isinstance(iv, tuple) and iv and iv[0] == "AMBIGUOUS":
        print(f"  The tick INDEXING is not determined by this sweep: candidate")
        print(f"  starting indices {iv[1]} are all consistent. Widen the sweep.")
        return
    if iv is None:
        print("  NO single T reproduces every retained row.")
        print("  That is a finding, not a failure. Either the law does not hold on")
        print("  this machine, or the sweep is contaminated beyond the monotonicity")
        print("  rule. Publish it either way.")
        return
    lo, lo_open, hi, hi_open, blo, bhi = iv
    L = "(" if lo_open else "["
    R = ")" if hi_open else "]"
    # 2026-10-13: a closed interval of width zero (every 10 MHz sweep: T in [1, 1]) is a single
    # value. The text below used to call its endpoints EXCLUDED and say that no round value
    # touches it, which contradicted the line above it.
    point = lo == hi and not lo_open and not hi_open

    print("FITTED LATTICE QUANTUM T, AS AN INTERVAL")
    if point:
        print(f"  exact   : T = {lo} hns, a single value: [{lo}, {hi}] is closed and has zero width")
    else:
        print(f"  exact   : T in {L}{lo}, {hi}{R} hns")
        print(f"  decimal : {L}{float(lo):.9f}, {float(hi):.9f}{R} hns")
        print(f"  width   : {float(hi-lo):.3e} hns  ({float((hi-lo)/lo):.2e} relative)")
    print(f"  lower endpoint set by row requested={blo[0]} granted={blo[1]} (n={blo[2]})")
    print(f"  upper endpoint set by row requested={bhi[0]} granted={bhi[1]} (n={bhi[2]})")
    print()
    print("INFERRED RECIPROCAL (not a measured clock or interrupt rate)")
    if point:
        print(f"  1e7/T = {1e7/float(lo):,.2f} Hz")
    else:
        print(f"  1e7/T in {'(' if hi_open else '['}{1e7/float(hi):,.2f}, {1e7/float(lo):,.2f}{')' if lo_open else ']'} Hz")
        print("  an endpoint is excluded here exactly when it is excluded for T")
    print()
    print("ROUND CANDIDATES")
    any_round = False
    for name, cand in (("160/3", Fraction(160, 3)), ("64/5 (12.8)", Fraction(64, 5)),
                       ("25/2 (12.5)", Fraction(25, 2)), ("10", Fraction(10)),
                       ("5867/110", Fraction(5867, 110)), ("1 (10 MHz)", Fraction(1))):
        inside = (lo < cand < hi) or (cand == lo and not lo_open) or (cand == hi and not hi_open)
        if point:
            if cand == lo:
                any_round = True
                print(f"  {name} is T itself, and the law scores {score(retained, cand)}/{len(retained)} there.")
            continue
        if cand == lo or cand == hi:
            any_round = True
            end = "lower" if cand == lo else "upper"
            excl = "EXCLUDED" if (lo_open if cand == lo else hi_open) else "included"
            s = score(retained, cand)
            print(f"  {name} = {float(cand):.9f} is EXACTLY the {end} endpoint and is {excl}.")
            print(f"    At exactly this value the law scores {s}/{len(retained)}.")
            if s < len(retained):
                bad = [r for r, g in retained if granted_under_law(r, cand)[0] != g]
                print(f"    It fails on {len(bad)} rows, all integer multiples of it: "
                      f"{', '.join(str(b) for b in bad[:8])}")
        elif inside:
            any_round = True
            print(f"  {name} = {float(cand):.9f} lies strictly INSIDE the interval.")
    if not any_round:
        print("  none of the usual round values touch this interval.")
    print()
    if point:
        print("  Here the data pin T to one value, so the point value IS what they support.")
    else:
        print("  Report the interval. A point value here is a claim the data does not")
        print("  support, and the round number is usually the endpoint the data excludes.")
    print()

    mid = (lo + hi) / 2
    hits = score(retained, mid)
    print("LAW:  n = floor(requested/T) ;  granted = floor(n*T)")
    print("      the largest lattice point at or below the request")
    print(f"      exact agreement on retained rows : {hits}/{len(retained)} "
          f"({100*hits/len(retained):.1f}%)")
    print(f"      exact agreement on all rows      : {score(pairs, mid)}/{len(pairs)} "
          f"({100*score(pairs, mid)/len(pairs):.1f}%)")

    if outliers and not args.keep_all:
        c = Counter(g for _, g in outliers)
        print()
        print(f"      excluded rows: {len(outliers)}, granted values "
              f"{', '.join(f'{v} x{n}' for v, n in c.most_common())}")
        if len(c) == 1:
            v = next(iter(c))
            print(f"      -> all excluded rows report ONE value ({v}), and it "
                  f"{'IS' if v in granted else 'is NOT'} a lattice point.")
            coarser = sum(1 for r, g in pairs if granted_under_law(r, mid)[0] > v)
            print(f"      -> a process HOLDING a standing request at {v} would depress")
            print(f"         every sample whose lawful grant is coarser: {coarser} of")
            print(f"         {len(pairs)}. Only {len(outliers)} are, so a HELD request is")
            print(f"         ruled out. A transient or periodic requester fits.")
            print("      -> NOT proven. A set/query race looks the same. Re-run the")
            print("         sweep in Safe Mode to settle it.")
        else:
            print("      -> excluded rows spread over several values: NOT a clean")
            print("         single-requester signature. Investigate before trusting the fit.")

    print()
    print(f"{'n':>5} {'n*T (hns)':>15} {'granted':>9} {'ms':>9}")
    for g in granted:
        n = round(g / float(mid))
        print(f"{n:>5} {float(n*mid):>15.4f} {g:>9} {g/10000:>9.4f}")

    g5000, n5000 = granted_under_law(5000, mid)
    print()
    print(f"PREDICTION for this machine: a request clamped to 5000 hns yields "
          f"n={n5000} -> {g5000} hns = {g5000/10000:.4f} ms.")
    print("Assumes the clamp sets the request to KeMinimumIncrement before the")
    print("lattice truncation is applied. NOT VERIFIED: this dataset contains no")
    print("request below 5000, so the clamp never fires in it. Run")
    print("NtSetTimerResolution(1, TRUE, &out) and read the OUT parameter.")
    print("No published result of that was located.")


if __name__ == "__main__":
    main()
