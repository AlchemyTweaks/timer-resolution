# Retractions

Findings published here have been wrong before. Each one is listed with what was
claimed, what refuted it, and what replaced it. If you can refute something else,
open an issue with a source.

---

## "the floor is applied inside `KeSetTimeIncrement`, which a driver can call"

**Claimed.** The 0.5 ms floor is applied inside `KeSetTimeIncrement`, a real,
exported and undocumented kernel function, so a driver that calls it still meets
the floor.

**Refuted by.** Our own disassembly of `ntoskrnl.exe`, builds 19045.6466 and
26100.8737: neither has a symbol or an export of that name. The only routine that
writes `KeMinimumIncrement` is `KiSetupTimeIncrement`, and the floor there is the
constant 5000. A live kernel dump of build 26300.9457 reads 5000.

**What was true.** In the Windows Server 2003 kernel source that Microsoft
released for research (the WRK), `KeSetTimeIncrement` does
`KeMinimumIncrement = max(MinimumIncrement, 10 * 1000)` and touches no hardware.

**Replaced by.** The floor is a constant in the current kernel, in
`KiSetupTimeIncrement`, byte-identical on both builds. Both ends of Microsoft's
documented range, 5000 and 156250 units, are literal values in that routine.

**Lesson.** Source code of a 2003 kernel is evidence about that kernel. And the
correction reached the register the day it was found, but not the companion page,
which still carried the old sentence until a later sweep caught it. Every correction is
now searched for in every public file before it is closed.

---

## the granting law was published with a point value for T

**Claimed.** `n = floor(requested / T)`, `granted = floor(n * T)`, with
`T = 160/3` hns, fitting 953 of the 1001 published requests.

**The problem.** With `T` set to exactly `160/3`, that law scores **947**, not
953. It fails on exactly six rows, and they are precisely the requests that are
integer multiples of `T`: 5120, 5280, 5440, 5600, 5760 and 5920.

**The first fix was wrong.** The obvious repair is to change the law to
`n = ceil(requested / T) - 1`, the largest lattice point *strictly* below the
request. That does score 953 of 953 clean rows. It was adopted, propagated, and
then withdrawn the same day, because it **cannot** produce `granted == requested`
under any `T`, and a published reading from a third machine returns exactly
`0.500000ms`. The repair fixed one dataset by contradicting another.

**The actual finding, and it is more interesting than the law.** The dataset does
not determine `T`. It only bounds it. Every `T` in

    (160/3, 5867/110) hns = (53.333333..., 53.336363...), open at both ends = (187,489.35, 187,500.00) Hz, with the round 187,500 as the EXCLUDED supremum

reproduces all 953 clean rows under the original `floor` law. The round value
`160/3` is not a value below that interval: it **is** the interval's lower
endpoint, and the endpoint is **open**. An earlier version of this file said the
round value fell just below the interval by about seven parts in ten million.
That figure was an artefact of a sampling grid and is retracted. The exclusion is
exact, and the same holds for the round 187,500 Hz, which is the excluded
supremum of the rate range. Fitting a lattice to a quantised dataset yields an interval, never a
point, and the round number you would guess sits outside it.

**Replaced by.** The law is unchanged: `n = floor(requested / T)`,
`granted = floor(n * T)`. What changed is that **`T` is reported as an interval**.
The tool now prints the interval and refuses to present a point value as measured.
Two further readings remain open and this data cannot separate them: `T` may be
exactly `160/3` with the kernel returning the previous tick on an exact boundary,
or the kernel may be doing fixed-point arithmetic whose rounding produces the same
effect. Only a disassembly of the kernel's conversion settles it.

**Update.** It was disassembled, in two builds (19045.6466 and
26100.8737). The conversion truncates, there is no boundary rule, and the
fixed-point arithmetic is exact, so neither of the two alternative readings
survives: `T` lies inside the interval, above `160/3`. The kernel's own arithmetic
puts the step at `10^7 / f`, where `f` is a field of the clock timer that, by its
units, is the counter frequency (an inference from the arithmetic, not a symbol we
read). On that machine `f` then lies between 187,490 and 187,499 Hz, not at the
round 187,500. One question stays open: the arming routine we traced would select a
mode that rounds up, and that mode reproduces none of the 953 rows, so either the
live path passes a different parameter or a different routine runs.

**Lesson, and it is not the one we expected.** The analysis code had been right
all along: it nudged `T` by a small epsilon precisely because a boundary-exact `T`
mis-scores. The **prose** dropped that nuance and printed a clean round constant,
and then a re-derivation from the published prose produced a different number
from the published result. When a headline figure and the formula printed beside
it disagree, do not assume the formula is the survivor. **Re-derive both from the
code that actually produced the number.**

---

## "high resolution waitable timers do not raise the global tick"

**Claimed.** `CreateWaitableTimerEx` with `CREATE_WAITABLE_TIMER_HIGH_RESOLUTION`
lets an application obtain fine grained waits without raising the global clock
interrupt rate, and the Microsoft DevBlogs post about the Go runtime was cited as
the source.

**Refuted by.** Microsoft's own kernel documentation, *High-resolution timers*:
"high-resolution timers require system clock interrupts to, at least temporarily,
occur at a higher rate, which tends to increase power consumption." And on
re-reading, the Go post contains no mention of `timeBeginPeriod`, the global
clock rate, power, or interrupts at all. **The source did not contain the claim.**

**Replaced by.** The difference is duty cycle and control, not cost versus no
cost. Holding a resolution request pins the clock at its maximum for as long as
it is held. A high resolution timer lets the operating system raise the rate only
in the part of each timer period preceding an expiration, and coordinate that
across every high resolution timer in the system. Both statements are quoted from
the same Microsoft page.

**Lesson, and it is a different lesson from the others here.** Every previous
retraction on this page was an over-generalisation from real evidence. This one
was a citation to a document that sounded like it would support the claim. **A
page is not a source. A sentence is a source.** A pre-publication gate now
requires that the sentence be located and read before any citation is shown.

---

## "the 1% low column is the standard deviation"

**Claimed.** In `LuSlower/ZwTimerResolution`, the benchmark's `1%low` column
contains the standard deviation.

**Refuted in mechanism, confirmed in outcome.** The column assignment in the code
is correct: `1%low` receives the return value of `Calculate1PercentLow`. The
defect is upstream of that. An unanchored regular expression takes the first
decimal number from every line of the tool's output, including the lines of its
four-line summary block, into the sample array. `Calculate1PercentLow` computes
`Math.Max(1, (int)(Count * 0.01))`, which is 1 for any sample count below 100, and
returns the single smallest element. Since the standard deviation is smaller than
every real sleep sample, it is that minimum.

**Replaced by.** The precise statement: the number that lands in the `1%low`
column is the standard deviation the tool printed, because the parser ingests the
summary block as data. **All five numeric columns are affected**, not only that
one. Verified at commit `20029d4a41247aa591067bbd9e467aa014e84187`, 15 July 2025;
the preceding commit used an anchored regex and was correct.

**Lesson.** "The output is wrong" and "the code does the wrong thing at this line"
are different claims. The sloppy version of this one is disprovable in ten seconds
by opening the line that prints the row.

---

## "the granted resolution is always strictly shorter than requested"

**Claimed.** The kernel programs the largest whole platform tick strictly shorter
than the request, so a 0.5 ms request can never return 0.5 ms, and sub-0.5 ms
readings are mandatory rather than incidental.

**Refuted by.** valleyofdoom, `PC-Tuning/docs/research.md`, Windows 11 22H2:
`Resolution: 0.500000ms`. Independently, carpediemsystems.co.uk, Windows 10 VM:
`Current resolution: 00:00:00.0005000`, read back through
`NtQueryTimerResolution` rather than echoed.

**Replaced by.** `n = floor(requested / T)`, `granted = floor(n * T)`, the
largest whole number of platform ticks that fits inside the request. The grant
equals the request when the request is a whole multiple of the tick. `granted <=
requested` still holds; no counter-example to that was located. **The rule held
on every dataset; the constant did not.**

**Lesson.** The claim was generalised from one machine. The repository that
refutes it was already on the source list.

---

## "the unexplained sweep points come from a process holding a standing request"

**Claimed.** 48 of the 1001 points in the reference dataset fall back to one
value because another process held a standing timer request that intermittently
won.

**Refuted by.** Arithmetic on the same dataset. The system resolution is the
finest request across all processes, so a *held* request at that value would have
affected every sample whose lawful grant is coarser, 934 of the 1001, not 48.

**Replaced by.** The points are unexplained. They are roughly periodic, about one
every fifteen requests, which fits a transient requester or a set/query race.
Neither is proven. Re-running the sweep on an otherwise idle system settles it.
Our own machine cannot: with a 100 ns step it has no points outside the rule.

---

## "DisableLowQosTimerResolution performs an out-of-bounds kernel write"

**Claimed.** Proven out-of-bounds write into adjacent kernel memory on every boot.

**Weakened to.** The entry is the only one of 563 at a non-4-byte-aligned address
and the only one with no size annotation while every other non-standard target
has one. The repository that circulates it reports a bug check at boot from both
of its scripts. **The root cause is not established. Do not write this value.**

**Lesson.** The evidence supported "anomalous". It did not support "proven".

---

## "the residual in the Sleep model is NtQueryTimerResolution overhead"

**Claimed.** The 0.35-1.12 microsecond residual is the cost of the resolution
query plus `QueryPerformanceCounter`.

**Refuted by.** Reading `MeasureSleep.cpp`: the query completes at line 78, before
the start timestamp at line 84. It is outside the measured interval and cannot
contribute to it.

**Replaced by.** The residual is an unresolved mixture of tick phase, timestamp
cost and syscall entry. The model is illustrative, not a proof of the wake-up path.

---

## "these registry values do not exist"

**Claimed.** `SerializeTimerExpiration`, `MaxDynamicTickDuration` and the
interrupt-steering values were community inventions with no evidence.

**Refuted by.** The `CmControlVector` table inside `ntoskrnl.exe`, Windows 11
24H2. All four appear with named kernel globals and cross-references.

**Why the original method failed.** Export tables, driver documentation and boot
registry traces share one blind spot: none of them can see internal `Ki*` symbols
or reads that happen in Phase 0 of kernel initialisation, before tracing starts.
The same wrong method was applied three times before the blind spot was found.

**Still true.** A value existing in the kernel says nothing about whether changing
it helps. Those are two different questions and the second one needs measurement.
