#!/usr/bin/env python3
"""
build_run_log.py - RUN_LOG.csv from what was recorded, never by hand.

TWO SOURCES
    --kit    the benchmark kit: Desktop\\timer_kit (the run procedure,
             protocol.json), CAPTURES\\ and LOGS\\. See KIT MODE below.
    default  an earlier staging layout, kept for its own stages; the benchmark
             itself runs from the kit above.

WHAT IT READS (default staging layout)

    capture/output/06_benchmark/conditions.csv
        one row per run: condition, granted value verified inside the capture
        window from the Hold log, temperature, exclusion reason, raw file
    capture/output/06_benchmark/rejections.csv
        later exclusions (an interrupted boot, an operator stop), with reasons
    the raw files the rows point to
        MeasureSleep output: the "Avg:" line is sleep1_delta_ms
        a game capture: a PresentMon CSV, or a sidecar <capture>.metrics.json

WHAT IT WRITES

    capture/forms/RUN_LOG.csv     the analyzer's input, same 39 columns
    capture/output/06_benchmark/run_log_build.json   what went in, what is missing

    The previous RUN_LOG.csv is copied next to run_log_build.json first.
    Exploratory passes are never written to RUN_LOG: they are not part of the
    frozen analysis.

GAME METRICS, PINNED

    frametime        MsBetweenPresents, every present of the game's process in the
                     capture: the column protocol.json's one_pct_low_definition names
                     (PresentMon 1.x, or 2.x with --v1_metrics). PresentMon 2.x
                     FrameTime is the interval between the CPU starts of two frames,
                     another quantity: a capture that has only FrameTime is REFUSED
                     (kit mode: exit 5, nothing written). --accept-frametime (kit mode
                     only) accepts it as a declared protocol deviation, written into
                     operator_notes of every row it produces, into protocol_deviations
                     of run_log_build.json and into the printed summary
    frametime_p99    99th percentile, linear interpolation between closest ranks
                     (Hyndman and Fan type 7, the numpy default)
    frametime_mean   arithmetic mean
    fps_1pct_low     1000 / frametime_p99, the protocol's one_pct_low_definition
    stutter_count    frames longer than twice the run's median frametime

    A sidecar <capture>.metrics.json from the operator's own pipeline wins over
    the CSV for every metric it names, e.g.
        {"frametime_p99": 7.41, "frametime_mean": 7.09, "dpc_max_us": 212}

KIT MODE (--kit), the rules of forms/protocol_addendum.md

    CAPTURES\\B<boot>_<REG>_<TIMER>_<KIND>_<n>[_FAIL|_FAILALL].<ext>, the operator's PresentMon
        REG STOCK/KEY/SHAM -> S0/S1/S0p, TIMER NONE/0.500/0.5146 -> none/r5000/r5146,
        KIND CAP141 -> workload cs2_static_cap141, UNCAP -> cs2_static_uncap.
        The amendment (forms/protocol_amendment_15-10.md, before B01):
        every TIMER window ("pass") holds 4 CAP141 and 4 UNCAP captures of 90 s;
        n 1-4 is the TIMER's first pass in the boot, 5-8 its second, so 8 + 8 per
        TIMER per boot. LAT n 1-5, OSLTT n 1.
        A failed capture is kept, rejected, with the reason. _FAIL (_FAIL2 ...) = one
        capture redone at once inside the same window; _FAILALL (_FAILALL2 ...) = every
        file of a pass (or of a boot) redone in a new window. LAT and OSLTT files are
        counted and checked, never written to
        RUN_LOG. Any other name (a PresentMon -stats.csv, a readme) is listed as
        unrecognised.
        Frames: MsBetweenPresents only (GAME METRICS above); the capture span from
        TimeInSeconds or CPUStartTime, its unit read from the data. A capture spanning
        less than 90 % of its protocol length (90 s, amendment of 15/10) is rejected:
        an analysis rule of this script (2.5 section 3b), not of protocol.json or the
        addendum.
    LOGS\\timer\\timer_<tag>_<local yyyyMMdd_HHmmss>.csv  (utc,current_hns)
        A step's log is judged whole, every sample (the addendum's rule, and what
        the operator reads as "global while run"): granted_hns of both captures of
        the step = its most frequent value (every capture of the pass). r5000
        allows only 5000, r5146 only 5146, none only 156250 and the value cs2.exe
        requests by itself in X0 (LOGS\\requesters\\cs2_*.txt, the last one before
        B01; with no X0 file the most frequent other value of the NONE windows is
        used and the build report says so). The granted value must also equal the
        state's value (protocol.json exclusion rule 4). No covering log: the run is
        void and listed, never written with an invented value.
    LOGS\\sleep\\sleep_<local stamp>.txt   SLEEP_CHECK, UTF-16 (Tee-Object) or UTF-8.
        First line "build X, VBS status N (2 = running), hypervisor B" -> os_build,
        vbs_state, hypervisor_present; the boot needs protocol.json's build and VBS
        status 2. "Avg:" inside the TIMER_0.5146 window before the first step is the
        positive control: KEY below 1.0 ms, STOCK and SHAM above 10.0 ms, anything
        else fails the boot. Also written as sleep1_delta_ms, workload MeasureSleep.
    LOGS\\check_log.csv, LOGS\\registry_log.csv   the boot (LastBootUpTime) every capture
        ran in; the last CHECK before the positive control must be green (scenario
        of the schedule, boot type 0, timer 156250) and the last REGISTRY_ write
        before the boot its scenario. A boot repeated after a restart: only its
        last attempt counts.
    revert_verified: a window that requested h is released when a later reading of
        the global current in the same boot (later timer logs, then CHECK rows) is
        coarser than h; with no later reading in that boot, the next boot's CHECK
        (a restart drops every request). TIMER_NONE requests nothing. Not verified
        means rejected (protocol.json exclusion rule 3).
    block and run_index come from the boot number and the 18-boot schedule:
        block = (boot - 1) // 3 + 1, run_index = boot * 100 + step * 10 + position
        of the capture in its pass (1-4); 0 = control.
    Which log belongs to which capture: first by the CSV file times (end of the
    capture minus its span), after the whole quarter-hour shift that a zip moved
    across time zones gives every file (found and reported, never assumed). They
    are trusted for a boot only if every capture of it sits in a log of its own
    TIMER, inside one boot window, in the planned step order, on a log no other
    step claims, in a boot whose CHECK is the schedule's scenario and in boot
    order. Otherwise that boot is mapped by SEQUENCE: its logs (their own UTC
    times) after the positive control, walked against the plan (NONE, 0.500,
    0.5146, 0.5146, 0.500, NONE, the B01-B03 extras), one extra window before
    every pass redone (its files renamed _FAILALL), the earlier window to the _FAILALL
    files. A _FAIL file is a capture redone in the same window. A run of same-TIMER
    logs whose count differs from the plan (an aborted try without a _FAILALL file)
    is left for MANUAL REVIEW, never assigned. Both ways give the same rows;
    timestamp_utc is the start of the step's window.
    Not read: the preflight logs (valid_operating_window). Check them by hand.
    Everything decided is in output\\06_benchmark\\run_log_build.json.

USAGE
    python build_run_log.py --kit "..\\capture\\output\\06_benchmark\\scenarios" --root ".."
    python build_run_log.py --kit ... --root ".." --accept-frametime   (only to accept FrameTime
        captures as a declared protocol deviation; see GAME METRICS)
    python build_run_log.py --root "C:\\...\\project-root"   (the earlier staging layout)
    python build_run_log.py --selftest
"""

import argparse
import bisect
import contextlib
import csv
import datetime
import io
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict

RUN_LOG_COLUMNS = [
    "run_id", "block_id", "machine_id", "timestamp_utc", "state", "state_description",
    "run_index", "requested_hns", "granted_hns", "tool_request_hns", "workload_self_requests",
    "granted_source", "coarsest_hns", "finest_hns", "resolution_before_set", "other_requesters",
    "os_build", "vbs_state", "hypervisor_present", "bcd_hash", "power_scheme", "qpf_hz",
    "visibility", "warmup_idle_s", "warmup_load_s", "workload", "metric", "value", "samples_n",
    "cpu_temp_median_c", "package_power_median_w", "positive_control_passed", "revert_verified",
    "raw_file", "trace_file", "rejected", "rejection_reason", "operator_notes", "analysis_excluded",
]

PERSISTENT = {
    "S0": "stock",
    "S0p": "sham S0', SerializeTimerExpiration = 1, the default",
    "S1": "key, GlobalTimerResolutionRequests = 1",
}
RUNTIME = {
    "none": "no timer tool",
    "r5000": "resident tool at 0.500 ms",
    "r5070": "resident tool at 0.507 ms",
    "r5146": "resident tool at 0.5146 ms, the machine's own value",
}
FRAME_COLUMNS = ("MsBetweenPresents", "msBetweenPresents", "FrameTime", "frametime")
# protocol.json one_pct_low_definition: "MsBetweenPresents of every present". PresentMon 2.x
# FrameTime is another quantity (CPU start to CPU start): refused unless declared a deviation
FRAMETIME_COLUMNS = ("FrameTime", "frametime")
FRAMETIME_REFUSED = "FrameTime only"
FRAMETIME_DEVIATION = ("PROTOCOL DEVIATION: frames from PresentMon 2.x FrameTime, not MsBetweenPresents "
                       "(protocol.json one_pct_low_definition), accepted with --accept-frametime")
# relative present time, for the capture span. The unit is not assumed (PresentMon 1.x
# writes seconds, 2.x documents milliseconds): it is read from the data, see presentmon_read
TIME_COLUMNS = ("TimeInSeconds", "CPUStartTime", "CPUStartQPCTime")
GAME_METRICS = ("frametime_p99", "frametime_mean", "fps_1pct_low", "stutter_count")


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def read_text(path):
    """A text file whatever wrote it. Windows PowerShell 5.1 Tee-Object writes
    UTF-16 LE with a BOM (SLEEP_CHECK.cmd); Set-Content -Encoding UTF8 a UTF-8 BOM."""
    with open(path, "rb") as fh:
        raw = fh.read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig", errors="replace")


def sleep_avg(text):
    """MeasureSleep output -> (Avg in ms or None, samples or '')."""
    avg, n = None, ""
    for line in text.splitlines():
        line = line.strip().lstrip("\ufeff")
        m = re.match(r"Avg:\s*([-+0-9.eE]+)", line)
        if m:
            avg = float(m.group(1))
        m = re.match(r"Results from\s+(\d+)", line)
        if m:
            n = m.group(1)
    return avg, n


def pct(sorted_values, q):
    """Type 7 percentile. q in [0, 100]."""
    n = len(sorted_values)
    if n == 0:
        return None
    pos = (n - 1) * q / 100.0
    lo, hi = math.floor(pos), math.ceil(pos)
    if lo == hi:
        return sorted_values[int(pos)]
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def frame_metrics(times):
    s = sorted(times)
    if len(s) < 100:
        return None, f"only {len(s)} frames"
    p99 = pct(s, 99)
    med = pct(s, 50)
    return {
        "frametime_p99": p99,
        "frametime_mean": sum(s) / len(s),
        "fps_1pct_low": 1000.0 / p99 if p99 else None,
        "stutter_count": sum(1 for x in s if x > 2 * med),
        "_n": len(s),
    }, None


def presentmon_read(path, process, strict=False, allow_frametime=False):
    """The game's presents in a PresentMon CSV.
    -> ({"times", "column", "span_s", "columns"}, None) or (None, problem).
    strict: an Application column with no row of the process is a problem,
    not a reason to take every process in the file.
    allow_frametime: a CSV with FrameTime and no MsBetweenPresents is read instead of
    refused (the caller declares the deviation)."""
    rd = csv.DictReader(io.StringIO(read_text(path), newline=""))
    cols = [(c or "").strip() for c in (rd.fieldnames or [])]
    rd.fieldnames = cols
    col = next((c for c in FRAME_COLUMNS if c in cols), None)
    if col is None:
        return None, (f"no frametime column (MsBetweenPresents or FrameTime) in {os.path.basename(path)}; "
                      f"columns found: {', '.join(cols[:40]) or 'none'}")
    if col in FRAMETIME_COLUMNS and not allow_frametime:
        return None, (f"{FRAMETIME_REFUSED} (PresentMon 2.x) in {os.path.basename(path)}, no MsBetweenPresents: "
                      "protocol.json measures frames as MsBetweenPresents. Capture with PresentMon --v1_metrics, "
                      "or rerun build_run_log.py --kit with --accept-frametime to accept it as a declared "
                      "protocol deviation")
    rows = list(rd)
    app = "Application" if "Application" in cols else None
    if app and process:
        names = (process.lower(), process.lower() + ".exe", process.lower().replace(".exe", ""))
        mine = [r for r in rows if (r.get(app) or "").strip().lower() in names]
        if mine:
            rows = mine
        elif strict:
            seen = sorted({(r.get(app) or "").strip() for r in rows} - {""})
            return None, f"no presents of {process} in {os.path.basename(path)} (applications: {', '.join(seen[:10]) or 'none'})"
    out, stamps = [], []
    tcol = next((c for c in TIME_COLUMNS if c in cols), None)
    for r in rows:
        try:
            v = float(r[col])
        except (TypeError, ValueError):
            continue
        if math.isfinite(v) and v > 0:
            out.append(v)
        if tcol:
            try:
                stamps.append(float(r[tcol]))
            except (TypeError, ValueError):
                pass
    # capture span in seconds: the time column read as seconds or as milliseconds,
    # whichever agrees with the sum of the frametimes (always milliseconds) within 1.5x.
    # Neither agrees: the span is unknown and the capture length is not checked.
    span, unit = None, ""
    raw = (max(stamps) - min(stamps)) if len(stamps) > 1 else 0.0
    total_s = sum(out) / 1000.0
    if raw > 0 and total_s > 0:
        r, k, u = min((abs(math.log(raw * k / total_s)), k, u) for k, u in ((1.0, "s"), (0.001, "ms")))
        if r < math.log(1.5):
            span, unit = raw * k, u
    return {"times": out, "column": col, "span_s": span, "time_column": tcol or "", "time_unit": unit,
            "columns": cols}, None


def presentmon_times(path, process):
    pm, err = presentmon_read(path, process)
    return (None, err) if err else (pm["times"], None)


def sidecar_for(path):
    base = os.path.splitext(path)[0]
    for cand in (base + ".metrics.json", path + ".metrics.json"):
        if os.path.exists(cand):
            with open(cand, encoding="utf-8-sig") as fh:
                return json.load(fh), cand
    return None, None


def measuresleep_value(row, root):
    if (row.get("measured_value") or "").strip():
        return float(row["measured_value"]), row.get("samples_n") or ""
    p = os.path.join(root, row.get("raw_file") or "")
    if not row.get("raw_file") or not os.path.exists(p):
        return None, ""
    return sleep_avg(read_text(p))


def describe(state):
    p, _, r = state.partition(".")
    return f"{PERSISTENT.get(p, p)}; {RUNTIME.get(r, r)}"


def game_values(row, root, process):
    """{metric: value}, samples_n, problem"""
    files = [f for f in (row.get("raw_files") or row.get("raw_file") or "").split(";") if f]
    for rel in files:
        path = os.path.join(root, rel)
        side, _ = sidecar_for(path)
        if side:
            vals = {k: float(v) for k, v in side.items()
                    if isinstance(v, (int, float)) and not isinstance(v, bool)
                    and k != "samples_n" and not k.startswith("_")}
            return vals, side.get("samples_n", ""), None
    last_err = None
    for rel in files:
        path = os.path.join(root, rel)
        if not path.lower().endswith(".csv") or not os.path.exists(path):
            continue
        times, err = presentmon_times(path, process)
        if err:
            last_err = err
            continue
        m, err = frame_metrics(times)
        if err:
            return {}, "", err
        n = m.pop("_n")
        return m, n, None
    return {}, "", last_err or ("no capture file with frames" if files else "no capture file")


def fmt(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return repr(round(v, 6))
    return str(v)


def build(root, out_path=None, quiet=False):
    kat = os.path.join(root, "capture")
    bench = os.path.join(kat, "output", "06_benchmark")
    forms = os.path.join(kat, "forms")
    out_path = out_path or os.path.join(forms, "RUN_LOG.csv")
    cond_path = os.path.join(bench, "conditions.csv")
    if not os.path.exists(cond_path):
        print(f"no conditions.csv in {bench}")
        return 3
    conds = read_csv(cond_path)
    rejections = {}
    rp = os.path.join(bench, "rejections.csv")
    if os.path.exists(rp):
        for r in read_csv(rp):
            rejections.setdefault(r["run_id"], []).append(r.get("rejection_reason") or "rejected")
    processes = {}
    cp = os.path.join(forms, "study_config.json")
    if os.path.exists(cp):
        with open(cp, encoding="utf-8-sig") as fh:
            cfg = json.load(fh)
        for w in cfg.get("game_workloads") or []:
            processes[w.get("id")] = w.get("process")

    rows, missing, counts = [], [], {"runs": 0, "rejected_runs": 0, "rows": 0, "exploratory_skipped": 0}
    for c in conds:
        kind = c.get("kind", "")
        if kind not in ("measuresleep", "capture"):
            counts["exploratory_skipped"] += 1
            continue
        counts["runs"] += 1
        reasons = [x for x in [(c.get("rejection_reason") or "").strip()] + rejections.get(c["run_id"], []) if x]
        rejected = (c.get("rejected", "").lower() == "true") or bool(rejections.get(c["run_id"]))
        if rejected:
            counts["rejected_runs"] += 1
        base = {
            "run_id": c["run_id"], "block_id": c.get("block_id", ""), "machine_id": c.get("machine_id", ""),
            "timestamp_utc": c.get("window_start_utc", ""), "state": c.get("state", ""),
            "state_description": describe(c.get("state", "")), "run_index": c.get("run_index", ""),
            "requested_hns": c.get("requested_hns", ""), "granted_hns": c.get("granted_hns", ""),
            "tool_request_hns": c.get("tool_request_hns", ""),
            "workload_self_requests": c.get("workload_self_requests", ""),
            "granted_source": "NtQueryTimerResolution global current, Hold log inside the capture window",
            "coarsest_hns": c.get("coarsest_hns", ""), "finest_hns": c.get("finest_hns", ""),
            "resolution_before_set": c.get("before_hns", ""), "other_requesters": c.get("other_requesters", ""),
            "os_build": c.get("os_build", ""), "vbs_state": c.get("vbs_state", ""),
            "hypervisor_present": (c.get("hypervisor_present", "") or "").lower(),
            "bcd_hash": c.get("bcd_hash", ""), "power_scheme": c.get("power_scheme", ""),
            "qpf_hz": c.get("qpf_hz", ""), "visibility": c.get("visibility", ""),
            "warmup_idle_s": c.get("warmup_idle_s", ""), "warmup_load_s": c.get("warmup_load_s", ""),
            "workload": c.get("workload", ""),
            "cpu_temp_median_c": c.get("cpu_temp_median_c", ""),
            "package_power_median_w": c.get("package_power_median_w", ""),
            "positive_control_passed": (c.get("positive_control_passed", "") or "").lower(),
            "revert_verified": (c.get("revert_verified", "") or "").lower(),
            "raw_file": c.get("raw_file", ""), "trace_file": "",
            "rejected": "true" if rejected else "false",
            "rejection_reason": "; ".join(dict.fromkeys(reasons)) if rejected else "",
            "operator_notes": c.get("operator_notes", ""), "analysis_excluded": "false",
        }
        if kind == "measuresleep":
            v, n = measuresleep_value(c, root)
            if v is None:
                missing.append({"run_id": c["run_id"], "why": "no MeasureSleep Avg"})
                if not rejected:
                    continue
            vals, samples = {"sleep1_delta_ms": v}, n
        else:
            vals, samples, err = game_values(c, root, processes.get(c.get("workload")))
            if err and not rejected:
                missing.append({"run_id": c["run_id"], "why": err})
        for metric, v in vals.items():
            if v is None:
                continue
            r = dict(base, metric=metric, value=fmt(v), samples_n=str(samples))
            rows.append(r)
    counts["rows"] = len(rows)

    if os.path.exists(out_path):
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        shutil.copy2(out_path, os.path.join(bench, f"RUN_LOG_before_build_{stamp}.csv"))
    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=RUN_LOG_COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in RUN_LOG_COLUMNS})
    report = {"built_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "counts": counts,
              "missing_metrics": missing, "out": out_path}
    with open(os.path.join(bench, "run_log_build.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    if not quiet:
        print(f"runs              : {counts['runs']} ({counts['rejected_runs']} rejected, kept in the log)")
        print(f"RUN_LOG rows      : {counts['rows']}")
        print(f"exploratory runs  : {counts['exploratory_skipped']} (not in RUN_LOG by design)")
        if missing:
            print(f"MISSING METRICS   : {len(missing)} valid runs have no value")
            for m in missing[:20]:
                print(f"  ! {m['run_id']}: {m['why']}")
        print(f"written           : {out_path}")
    return 0


# ================================================================== kit mode
# The benchmark runs from Desktop\timer_kit (the kit layout).
# The rules are pinned by capture/forms/protocol_addendum.md (frozen
# before B01) and protocol.json; KIT_RULES below is written into run_log_build.json.
KIT_REG = {"STOCK": "S0", "KEY": "S1", "SHAM": "S0p"}
KIT_TIMER = {"NONE": ("none", None), "0.500": ("r5000", 5000), "0.5146": ("r5146", 5146)}
# protocol.json, B01..B18; = protocol.json run_kit "Block order"
KIT_SCHEDULE = ("KEY STOCK SHAM STOCK SHAM KEY SHAM KEY STOCK "
                "SHAM STOCK KEY KEY SHAM STOCK STOCK KEY SHAM").split()
KIT_STEPS = (("NONE", 1), ("0.500", 1), ("0.5146", 1), ("0.5146", 2), ("0.500", 2), ("NONE", 2))
KIT_KINDS = {"CAP141": ("cs2_static_cap141", 90.0), "UNCAP": ("cs2_static_uncap", 90.0)}
# amendment (before B01): 4 captures per kind in every pass, so n 1-4 = the
# TIMER's first pass in the boot, 5-8 its second; LAT n 1-5, OSLTT n 1
KIT_PER_PASS = 4
EXTRA_N = {"LAT": 5, "OSLTT_CAP141": 1, "OSLTT_UNCAP": 1}
KIT_EXTRAS = {1: ("NONE", "0.500", "0.5146"), 2: ("0.500", "0.5146", "NONE"), 3: ("0.5146", "NONE", "0.500")}
EXTRA_KINDS = ("LAT", "OSLTT_CAP141", "OSLTT_UNCAP")
KIT_PROCESS = "cs2.exe"
COARSEST_HNS = 156250
EXPECTED_BUILD = "26300.9457"   # used only when protocol.json is absent; its "build" wins
PC_KEY_MAX_MS = 1.0             # addendum: S1 (KEY) Avg below 1.0 ms
PC_NOKEY_MIN_MS = 10.0          # addendum: S0 (STOCK) and S0p (SHAM) Avg above 10.0 ms
EDGE_TOL_S = 2.0                # file times of a zip are rounded to 2 s
SHORT_CAPTURE = 0.9             # a capture spanning less than 90 % of its protocol length is rejected
CAPTURE_RX = re.compile(r"^B(\d{2})_(STOCK|KEY|SHAM)_(NONE|0\.500|0\.5146)_"
                        r"(OSLTT_CAP141|OSLTT_UNCAP|CAP141|UNCAP|LAT)_(\d+)(_FAIL\w*)?(\.[^.]+)?$", re.I)
TIMERLOG_RX = re.compile(r"^timer_(.+)_(\d{8}_\d{6})\.csv$", re.I)
SLEEP_RX = re.compile(r"^sleep_(\d{8}_\d{6})\.txt$", re.I)
REQ_RX = re.compile(r"^(.+)_(\d{8}_\d{6})\.(txt|html)$", re.I)
ENV_RX = re.compile(r"build\s+([^,\s]+)\s*,\s*VBS status\s+([^\s,(]+)[^,]*,\s*hypervisor\s+(\S+)", re.I)
REQ_LINE_RX = re.compile(r"^request\s+(\d+)\s+hns(?:\s*\([^)]*\))?\s*,\s*pid\s+([^,]*),\s*([^,]*),\s*(.*)$", re.I)
VBS_NAMES = {"0": "disabled", "1": "enabled_not_running", "2": "enabled_running"}
KIT_RULES = {
    "positive_control": f"SLEEP_CHECK (MeasureSleep Avg) inside a TIMER_0.5146 window, between the boot and its "
                        f"first step: KEY below {PC_KEY_MAX_MS:g} ms, STOCK and SHAM above {PC_NOKEY_MIN_MS:g} ms; "
                        "anything else fails the boot. Every SLEEP_CHECK of the boot must pass (none is chosen)",
    "build_vbs": "first line of the boot's SLEEP_CHECK file: build equal to protocol.json build, VBS status 2",
    "check": "last CHECK row of the boot before the control: scenario of the schedule, boot type 0, timer 156250; "
             "the last REGISTRY_ write before the boot is the scenario, none after it",
    "granted": "every sample of the step's timer log (protocol_addendum: the step's LOGS/timer file). r5000: "
               "only 5000. r5146: only 5146. none: only 156250 and the value cs2.exe requested in X0 "
               "(LOGS/requesters/cs2_*.txt). granted_hns = the most frequent sample; it must equal the "
               "state's value (protocol.json exclusion rule 4)",
    "mapping": "a capture is placed in its step's timer log by its file time (after a whole quarter-hour zip "
               "shift) only if every capture of its boot is inside a log of its own TIMER, inside one boot "
               "window, in the planned order, on a log no other step claims. Otherwise the boot is mapped by "
               "SEQUENCE: its logs (by their own UTC times) after the positive control, walked against the "
               "plan, one extra window before every pass redone (its files tagged _FAILALL); a _FAIL file is a "
               "capture redone in the same window. A run of same-TIMER "
               "logs whose count differs from the plan is left for manual review, never assigned. "
               "timestamp_utc = start of the step window",
    "passes": "amendment: n 1-4 = the TIMER's first pass in the boot, 5-8 its second; 4 CAP141 "
              "and 4 UNCAP of 90 s per pass, 8 + 8 per TIMER per boot. LAT n 1-5, OSLTT n 1. Any other n is "
              "rejected",
    "revert": "a window requesting h is released when a later reading of the global current in the same boot "
              "(the next timer windows, then CHECK rows) is coarser than h, since the global is the finest "
              "active request. Later readings that never exceed h: not verified. No later reading in the "
              "boot: the next boot's CHECK row (a restart drops every request). TIMER_NONE requests nothing",
    "repeated_boot": "a boot repeated after a restart: only its last attempt counts (the run procedure section 5)",
    "frames": "MsBetweenPresents of the game's process, every present (protocol.json one_pct_low_definition). "
              "A capture with only PresentMon 2.x FrameTime is refused (exit 5, nothing written) unless "
              "--accept-frametime declares the deviation, which is then written into operator_notes of every "
              "row it produces and into protocol_deviations",
    "capture_length": "a capture whose span (TimeInSeconds or CPUStartTime) is under 90 % of its protocol length "
                      "(90 s, amendment of 15/10) is rejected. An analysis rule of this script, declared in "
                      "2.5 section 3b on 13/10/2026; it is in neither protocol.json nor protocol_addendum.md",
    "block": "block = (boot - 1) // 3 + 1",
    "not_checked": "valid_operating_window (package temperature, throttling, AC power): the preflight logs are "
                   "the operator's own format and are not read here; check them by hand against protocol.json",
}


def pc_pass(scenario, avg):
    """protocol_addendum: KEY below 1.0 ms, STOCK and SHAM above 10.0 ms, both strict."""
    return avg < PC_KEY_MAX_MS if scenario == "KEY" else avg > PC_NOKEY_MIN_MS


def parse_utc(text):
    """ISO 8601 as PowerShell's ToString('o') writes it (7 fraction digits, Z) -> epoch s."""
    s = (text or "").strip().lstrip("﻿")
    m = re.match(r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(?:\.(\d+))?\s*(Z|[+-]\d{2}:?\d{2})?$", s)
    if not m:
        return None
    frac = (m.group(3) or "0")[:6].ljust(6, "0")
    dt = datetime.datetime.strptime(f"{m.group(1)}T{m.group(2)}.{frac}", "%Y-%m-%dT%H:%M:%S.%f")
    tz = m.group(4)
    if tz and tz != "Z":
        sign = 1 if tz[0] == "+" else -1
        dt -= sign * datetime.timedelta(hours=int(tz[1:3]), minutes=int(tz[-2:]))
    return dt.replace(tzinfo=datetime.timezone.utc).timestamp()


def iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def stamp_epoch(stamp):
    """yyyyMMdd_HHmmss of a file name (local wall clock), read as if it were UTC."""
    return datetime.datetime.strptime(stamp, "%Y%m%d_%H%M%S").replace(
        tzinfo=datetime.timezone.utc).timestamp()


def timer_label(tag):
    """File tag -> (label, hns). scenarios.ps1 writes the ms value with '.' -> 'p'
    (0p500, 0p5146, 0p5, 0p25 of TIMER_CUSTOM); TIMER_NONE.cmd writes NONE."""
    if tag.upper() == "NONE":
        return "NONE", None
    try:
        hns = int(round(float(tag.replace("p", ".").replace("P", ".")) * 10000))
    except ValueError:
        return None, None
    for lab, (_, h) in KIT_TIMER.items():
        if h == hns:
            return lab, hns
    return f"custom_{hns}", hns


def counts_text(cnt):
    return ", ".join(f"{v} x{n}" for v, n in sorted(cnt.items()))


def same_exe(a, b):
    def norm(x):
        x = (x or "").strip().lower()
        return x[:-4] if x.endswith(".exe") else x
    return norm(a) == norm(b)


def sleep_env(text):
    """First line of SLEEP_CHECK.cmd since 13/10/2026: 'build 26300.9457, VBS status 2
    (2 = running), hypervisor True' -> {'build', 'vbs', 'hypervisor'}, or None."""
    for line in text.replace("﻿", "").splitlines()[:5]:
        m = ENV_RX.search(line)
        if m:
            hv = m.group(3).strip().lower()
            return {"build": m.group(1), "vbs": m.group(2),
                    "hypervisor": hv if hv in ("true", "false") else ""}
    return None


def kit_schedule_check(protocol):
    """The schedule in this file against the frozen protocol's run_kit text."""
    m = re.search(r"Block order:\s*([^.]+)\.", str(protocol.get("run_kit", "")))
    if not m:
        return None
    back = {v: k for k, v in KIT_REG.items()}
    toks = [back.get(t) for t in m.group(1).replace("|", " ").split()]
    return toks == KIT_SCHEDULE


def read_kit_logs(tdir, report):
    logs = []
    for name in sorted(os.listdir(tdir)) if os.path.isdir(tdir) else []:
        m = TIMERLOG_RX.match(name)
        if not m:
            report["unrecognised_files"].append("LOGS/timer/" + name)
            continue
        label, hns = timer_label(m.group(1))
        samples = []
        lines = read_text(os.path.join(tdir, name)).replace("﻿", "").splitlines()
        for line in lines[1:]:
            parts = line.strip().split(",")
            if len(parts) < 2:
                continue
            t = parse_utc(parts[0])
            try:
                v = int(float(parts[1]))
            except ValueError:
                continue
            if t is not None:
                samples.append((t, v))
        samples.sort()
        if not samples or label is None:
            report["problems"].append(f"LOGS/timer/{name}: no samples or unreadable tag, not used")
            continue
        logs.append({"name": name, "label": label, "hns": hns, "start": samples[0][0],
                     "end": samples[-1][0], "samples": samples, "stamp": stamp_epoch(m.group(2)),
                     "role": "", "boot": None})
    logs.sort(key=lambda l: l["start"])
    return logs


def read_requesters(rdir, report):
    """LOGS/requesters/<label>_<stamp>.txt of EXTRA/requesters.ps1 (X0, X4): lines
    'label <l>, utc <iso>', 'current timer resolution <n> hns',
    'request <hns> hns (<ms> ms), pid <n>, <exe>, <path>'."""
    out = []
    for name in sorted(os.listdir(rdir)) if os.path.isdir(rdir) else []:
        m = REQ_RX.match(name)
        if not m:
            report["unrecognised_files"].append("LOGS/requesters/" + name)
            continue
        if m.group(3).lower() != "txt":
            continue                        # the powercfg report; the .txt beside it is its summary
        f = {"name": name, "label": m.group(1), "stamp": stamp_epoch(m.group(2)), "utc": None,
             "current": None, "requests": []}
        for line in read_text(os.path.join(rdir, name)).replace("﻿", "").splitlines():
            line = line.strip()
            mm = re.match(r"^label\s+.*?,\s*utc\s+(\S+)$", line)
            if mm:
                f["utc"] = parse_utc(mm.group(1))
            mm = re.match(r"^current timer resolution\s+(\d+)\s+hns", line)
            if mm:
                f["current"] = int(mm.group(1))
            mm = REQ_LINE_RX.match(line)
            if mm:
                f["requests"].append({"hns": int(mm.group(1)), "pid": mm.group(2).strip(),
                                      "exe": mm.group(3).strip(), "path": mm.group(4).strip()})
        out.append(f)
    return out


def fail_rank(tag):
    """'' (the valid capture) last; _FAIL, _FAIL2 ... (or _FAILALL, _FAILALL2 ...) in that order before it."""
    if not tag:
        return 10 ** 6
    d = re.sub(r"\D", "", tag)
    return int(d) if d else 1


def pass_of(kind, n):
    """amendment 15/10: n 1-4 -> pass 1, 5-8 -> pass 2 (KIT_KINDS); extras: 1 if n is in range.
    0 = a number outside the plan."""
    if kind in KIT_KINDS:
        return (n - 1) // KIT_PER_PASS + 1 if 1 <= n <= 2 * KIT_PER_PASS else 0
    return 1 if 1 <= n <= EXTRA_N.get(kind, 1) else 0


def step_key(c):
    """The planned step a capture belongs to: one of KIT_STEPS (TIMER, pass), or an extra window of B01-B03."""
    return ("S", c["timer"], c["pass"]) if c["kind"] in KIT_KINDS else ("X", c["timer"])


def step_pos(b, key):
    if key[0] == "S":
        return KIT_STEPS.index(key[1:]) if key[1:] in KIT_STEPS else 99
    ex = KIT_EXTRAS.get(b, ())
    return 6 + ex.index(key[1]) if key[1] in ex else 99


def slot_key(c):
    """Planned order of the captures of one boot: step, failed attempts before the redo,
    then CAP141 before UNCAP (LAT, OSLTT CAP141, OSLTT UNCAP in an extra window)."""
    kinds = ("CAP141", "UNCAP") if c["kind"] in KIT_KINDS else EXTRA_KINDS
    return (step_pos(c["boot"], step_key(c)), fail_rank(c["wtag"]),
            kinds.index(c["kind"]) if c["kind"] in kinds else 9, c["rep"],
            fail_rank(c["fail_tag"]) if not c["wtag"] else 0, c["name"])


def step_slot(c):
    """(step, window tag): '' = the window that holds the valid captures (and any capture redone in it)."""
    return (step_key(c), c["wtag"])


def mark_window_tags(cs):
    """_FAILALL (_FAILALL2 ...) = every file of a pass redone in a new window (the run procedure
    section 5). _FAIL (_FAIL2 ...) = one capture redone inside its window, however many
    captures of the pass were redone. The operator names which, so a pass stopped after one
    capture and two captures redone in one pass are both read right. Sets c['wtag'] (the
    window's tag, '' for the valid window)."""
    for c in cs:
        t = c["fail_tag"].upper() if c["fail"] else ""
        c["wtag"] = t if t.startswith("_FAILALL") else ""


def boot_plan(b, cs):
    """[(TIMER, slot)] in the order the windows were opened: the six steps, the extras of
    B01-B03 in their rotated order, one extra window before the redo of every pass redone."""
    steps = [("S",) + s for s in KIT_STEPS] + [("X", t) for t in KIT_EXTRAS.get(b, ())]
    out = []
    for key in steps:
        tags = sorted({c["wtag"] for c in cs if step_key(c) == key and c["wtag"]}, key=fail_rank)
        out += [(key[1], (key, tag)) for tag in tags + [""]]
    return out


def runs(seq):
    """[(label, item)] -> [(label, [items])], consecutive equal labels together."""
    out = []
    for lab, item in seq:
        if out and out[-1][0] == lab:
            out[-1][1].append(item)
        else:
            out.append((lab, [item]))
    return out


def covering(logs, start, end, tol=EDGE_TOL_S):
    return [l for l in logs if l["start"] - tol <= start and end <= l["end"] + tol]


def align_offset(caps, logs, prefer=0.0):
    """The whole quarter-hour shift of the capture file times that puts the most
    captures inside a timer window of their own TIMER. The shift nearest to
    `prefer` wins ties."""
    by = defaultdict(list)
    for l in logs:
        by[l["label"]].append(l)
    starts = {k: [l["start"] for l in v] for k, v in by.items()}
    cands = sorted(range(-56, 57), key=lambda k: (abs(k * 900.0 - prefer), k))
    best, best_n = prefer, -1
    for k in cands:
        off, n = k * 900.0, 0
        for c in caps:
            ls = by.get(c["timer"])
            if not ls:
                continue
            s, e = c["end_raw"] + off - c["dur"], c["end_raw"] + off
            i = bisect.bisect_right(starts[c["timer"]], s + EDGE_TOL_S) - 1
            if i >= 0 and e <= ls[i]["end"] + EDGE_TOL_S:
                n += 1
        if n > best_n:
            best, best_n = off, n
    return best, best_n


def build_kit(kit, root, out_path=None, process=KIT_PROCESS, quiet=False, accept_frametime=False):
    caps_dir, logs_dir = os.path.join(kit, "CAPTURES"), os.path.join(kit, "LOGS")
    if not os.path.isdir(caps_dir) or not os.path.isdir(logs_dir):
        print(f"no CAPTURES\\ and LOGS\\ in {kit}")
        return 3
    kat = os.path.join(root, "capture")
    bench = os.path.join(kat, "output", "06_benchmark")
    out_path = out_path or os.path.join(kat, "forms", "RUN_LOG.csv")
    protocol = {}
    pp = os.path.join(kat, "forms", "protocol.json")
    if os.path.exists(pp):
        with open(pp, encoding="utf-8-sig") as fh:
            protocol = json.load(fh)
        if kit_schedule_check(protocol) is False:
            print("the 18-boot schedule in build_run_log.py does not match protocol.json run_kit. Nothing written.")
            return 3
    expected_build = str(protocol.get("build") or EXPECTED_BUILD)
    machine = str(protocol.get("machine_id", ""))
    rep = {"kit": os.path.abspath(kit), "protocol": pp if protocol else "not found, defaults used",
           "rules": KIT_RULES, "problems": [], "unrecognised_files": [], "void_runs": [],
           "missing_metrics": [], "missing_captures": [], "missing_extras": [], "rejected": [], "boots": {}, "extras": [],
           "unattributed_timer_logs": [], "unattributed_sleep_files": [],
           "boot_instances_without_captures": [], "notes": [], "revert": {}, "protocol_deviations": []}
    if not protocol:
        rep["problems"].append(f"no protocol.json under {kat}: machine_id is empty and the build is checked "
                               f"against {EXPECTED_BUILD}. Is --root the project root folder?")

    # ---- timer logs, sleep files, requesters, CHECK and REGISTRY logs
    logs = read_kit_logs(os.path.join(logs_dir, "timer"), rep)
    for l in logs:                       # local wall clock minus UTC, per file: a daylight
        l["local_off"] = int(round((l["stamp"] - l["start"]) / 900.0)) * 900   # saving change moves it
    rep["local_minus_utc_h"] = sorted({l["local_off"] / 3600.0 for l in logs})

    def local_to_utc(stamp):
        near = min(logs, key=lambda l: abs(l["stamp"] - stamp)) if logs else None
        return stamp - (near["local_off"] if near else 0)

    sleeps = []
    sdir = os.path.join(logs_dir, "sleep")
    for name in sorted(os.listdir(sdir)) if os.path.isdir(sdir) else []:
        m = SLEEP_RX.match(name)
        if not m:
            rep["unrecognised_files"].append("LOGS/sleep/" + name)
            continue
        text = read_text(os.path.join(sdir, name))
        avg, n = sleep_avg(text)
        sleeps.append({"name": name, "t": local_to_utc(stamp_epoch(m.group(1))), "avg": avg, "n": n,
                       "env": sleep_env(text)})
    reqs = read_requesters(os.path.join(logs_dir, "requesters"), rep)
    for f in reqs:
        f["t"] = f["utc"] if f["utc"] is not None else local_to_utc(f["stamp"])
    checks, regs = [], []
    for fname, dest in (("check_log.csv", checks), ("registry_log.csv", regs)):
        p = os.path.join(logs_dir, fname)
        if not os.path.exists(p):
            rep["problems"].append(f"LOGS/{fname} missing")
            continue
        for r in csv.DictReader(io.StringIO(read_text(p).replace("﻿", ""), newline="")):
            r = {k.strip(): (v or "").strip() for k, v in r.items() if k}
            r["t"] = parse_utc(r.get("utc"))
            if fname == "check_log.csv":
                r["boot_t"] = parse_utc(r.get("last_boot_utc"))
            if r["t"] is not None:
                dest.append(r)
    checks.sort(key=lambda r: r["t"])
    regs.sort(key=lambda r: r["t"])
    instances = []                       # boot times, from CHECK.cmd (LastBootUpTime)
    for bt in sorted(r["boot_t"] for r in checks if r.get("boot_t") is not None):
        if not instances or bt - instances[-1] > 120:
            instances.append(bt)

    def inst_of(t):
        return max((s for s in instances if s <= t + EDGE_TOL_S), default=None)

    def next_inst(t):
        return min((s for s in instances if s > t + EDGE_TOL_S), default=None)

    # ---- captures
    caps, extras = [], []
    for dirpath, _, files in os.walk(caps_dir):
        for name in sorted(files):
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, kit).replace(os.sep, "/")
            m = CAPTURE_RX.match(name)
            if not m or not 1 <= int(m.group(1)) <= 18:
                rep["unrecognised_files"].append(rel)
                continue
            ext = m.group(7) or ""
            c = {"name": name, "rel": rel, "path": path, "boot": int(m.group(1)), "reg": m.group(2).upper(),
                 "timer": m.group(3), "kind": m.group(4).upper(), "rep": int(m.group(5)),
                 "pass": pass_of(m.group(4).upper(), int(m.group(5))),
                 "fail": bool(m.group(6)), "fail_tag": m.group(6) or "", "end_raw": os.path.getmtime(path),
                 "run_id": name[:len(name) - len(ext)], "reasons": [], "notes": []}
            if c["kind"] in KIT_KINDS:
                c["dur"] = KIT_KINDS[c["kind"]][1]
                c["pm"], c["err"] = (None, "not a CSV file") if ext.lower() != ".csv" else \
                    presentmon_read(path, process, strict=True, allow_frametime=accept_frametime)
                if c["pm"] and c["pm"]["span_s"]:
                    c["dur"] = c["pm"]["span_s"]
                caps.append(c)
            else:
                c["dur"] = 0.0
                extras.append(c)
    mark_window_tags(caps + extras)
    for c in caps + extras:
        if not c["pass"]:
            lim = f"1 to {2 * KIT_PER_PASS}" if c["kind"] in KIT_KINDS else f"1 to {EXTRA_N.get(c['kind'], 1)}"
            c["reasons"].append(f"number {c['rep']} is outside the plan ({c['kind']}: {lim}, amendment of 15/10)")
    refused = [c["rel"] for c in caps if c["err"] and c["err"].startswith(FRAMETIME_REFUSED)]
    if refused:
        print(f"REFUSED: {len(refused)} captures have only PresentMon 2.x FrameTime, not the MsBetweenPresents that "
              f"protocol.json defines (e.g. {', '.join(refused[:3])}). Nothing written. Capture again with "
              "PresentMon --v1_metrics, or rerun with --accept-frametime to accept them as a declared protocol "
              "deviation, written into every row they produce and into run_log_build.json")
        return 5

    # ---- one clock: capture file times against the timer logs. One shift for
    # the whole return, refined per boot only where it covers more of that boot
    # (a zip of local file times across a daylight saving change has two shifts)
    off, n_cov = align_offset(caps, logs)
    rep["capture_clock_shift_h"] = off / 3600.0

    def n_at(cs, o):
        return sum(1 for c in cs if any(l["label"] == c["timer"] for l in
                                        covering(logs, c["end_raw"] + o - c["dur"], c["end_raw"] + o)))
    shift = {}
    for b in sorted({c["boot"] for c in caps}):
        cb = [c for c in caps if c["boot"] == b]
        for ob in (off - 3600.0, off + 3600.0):   # only the one hour of a daylight saving change
            if n_at(cb, ob) > n_at(cb, shift.get(b, off)):
                shift[b] = ob
        if b in shift:
            rep["notes"].append(f"B{b:02d}: capture file times shifted {shift[b] / 3600:+.2f} h, not "
                                f"{off / 3600:+.2f} h (daylight saving change between boots?)")
    for c in caps + extras:
        c["end"] = c["end_raw"] + shift.get(c["boot"], off)
        c["start"] = c["end"] - c["dur"]
    n_cov = sum(n_at([c for c in caps if c["boot"] == b], shift.get(b, off)) for b in {c["boot"] for c in caps})
    rep["captures_covered_at_shift"] = f"{n_cov} of {len(caps)}"

    def cover(c):
        cov = covering(logs, c["start"], c["end"])
        same = [l for l in cov if l["label"] == c["timer"]]
        if len(same) == 1:
            return same[0], None
        if len(same) > 1:
            return None, f"{len(same)} TIMER_{c['timer']} logs cover the capture: " + ", ".join(l["name"] for l in same)
        if cov:
            return None, f"inside a TIMER_{cov[-1]['label']} window ({cov[-1]['name']}), the name says {c['timer']}"
        return None, f"no timer log covers {iso(c['start'])} to {iso(c['end'])}"

    # ---- 1. validate the file times of every boot. A boot whose captures are not each inside
    # a timer log of their own TIMER, inside one boot window, in the planned order, and on logs
    # no other step claims, is mapped by SEQUENCE instead (step 2): never by a doubtful time
    for c in caps + extras:
        c["log"], c["cover_why"] = cover(c)
    claims = defaultdict(set)
    for c in caps + extras:
        if c["log"] is not None:
            claims[c["log"]["name"]].add((c["boot"], step_key(c)))
    mode, why_seq = {}, defaultdict(list)
    for b in sorted({c["boot"] for c in caps + extras}):
        cs = [c for c in caps + extras if c["boot"] == b]
        for c in cs:
            if c["log"] is None:
                why_seq[b].append(f"{c['name']}: {c['cover_why']}")
            elif len({bb for bb, _ in claims[c["log"]["name"]]}) > 1 or len(claims[c["log"]["name"]]) > 1:
                why_seq[b].append(f"{c['name']}: {c['log']['name']} is claimed by another step too")
            i0 = inst_of(c["start"])
            n1 = next_inst(c["start"])
            if i0 is None or (n1 is not None and c["end"] > n1 + EDGE_TOL_S):
                why_seq[b].append(f"{c['name']}: not inside one boot window (check_log last_boot_utc)")
        if len({inst_of(c["start"]) for c in cs if not c["fail"]}) > 1:
            why_seq[b].append("the valid captures fall in more than one boot window")
        planned = sorted(cs, key=slot_key)
        ends = [c["end"] for c in planned]
        if any(e2 < e1 - EDGE_TOL_S for e1, e2 in zip(ends, ends[1:])):
            why_seq[b].append("file times are not in the planned step order")
    scen_of = {}
    for s_ in instances:
        rows_i = [r for r in checks if r.get("boot_t") is not None and abs(r["boot_t"] - s_) <= 120]
        scen_of[s_] = (rows_i[-1].get("scenario", "").upper() if rows_i else "")
    # the boot the file times point to: its CHECK scenario must be the schedule's, and the boots
    # must follow each other in boot-number order (a longest increasing run; the others are suspect)
    home = {}
    for b in sorted({c["boot"] for c in caps + extras}):
        ins = {inst_of(c["start"]) for c in caps + extras if c["boot"] == b and not c["fail"]} - {None}
        if len(ins) == 1:
            home[b] = ins.pop()
            if scen_of.get(home[b], "") != KIT_SCHEDULE[b - 1]:
                why_seq[b].append(f"the file times put it in the boot of {iso(home[b])}, whose CHECK says "
                                  f"{scen_of.get(home[b]) or '?'}, the schedule {KIT_SCHEDULE[b - 1]}")
    order = [b for b in sorted(home) if not why_seq[b]]

    def lis(bs):                                # longest strictly increasing run of boot times
        best = []
        for b in bs:
            best.append(1 + max((n for x, n in zip(bs, best) if home[x] < home[b]), default=0))
        return max(best, default=0)
    full = lis(order)
    for b in order:                             # a boot the run can do without is suspect: on a tie
        if lis([x for x in order if x != b]) == full:   # both candidates are, never a guess
            why_seq[b].append(f"its file times put it at {iso(home[b])}, out of the boot order")
    for b in sorted({c["boot"] for c in caps + extras}):
        mode[b] = "sequence" if why_seq[b] else "file times"
    for c in caps + extras:
        if mode[c["boot"]] == "sequence":
            c["log"], c["start"], c["end"] = None, None, None
        elif c["cover_why"] and c["log"] is None:
            c["void"] = c["cover_why"]

    # ---- 2. SEQUENCE mapping, from the logs' own UTC times and the plan only
    seq_boots = [b for b in sorted(mode) if mode[b] == "sequence"]
    rep["mapping"] = {f"B{b:02d}": ({"mode": "sequence", "why": why_seq[b][:12]} if mode[b] == "sequence"
                                     else {"mode": "file times"}) for b in sorted(mode)}
    rep["manual_review"] = []
    if seq_boots:
        def logs_of(s):
            nxt = next_inst(s)
            return [l for l in logs if l["start"] >= s - EDGE_TOL_S and (nxt is None or l["start"] < nxt - EDGE_TOL_S)]

        def steps_of(s):
            """The logs of one boot after its positive control: the first 0.5146 log that holds
            or precedes the boot's first SLEEP_CHECK (without a sleep file: a 0.5146 log before
            any NONE log). Logs before it and custom TIMERs are not steps."""
            ls = logs_of(s)
            nxt = next_inst(s)
            st = sorted(x["t"] for x in sleeps if x["t"] >= s and (nxt is None or x["t"] < nxt))
            pc = None
            if st:
                pc = next((l for l in ls if l["label"] == "0.5146" and l["start"] <= st[0] + EDGE_TOL_S), None)
            elif ls and ls[0]["label"] == "0.5146":
                pc = ls[0]
            after = [l for l in ls if pc is None or l["start"] > pc["start"]]
            return [l for l in after if l["label"] in KIT_TIMER and l is not pc]

        used = set()                                      # boots placed by file times
        for c in caps + extras:
            if mode[c["boot"]] == "file times" and c["log"] is not None:
                used.add(inst_of(c["log"]["start"]))
        ptr = float("-inf")
        for b in seq_boots:
            exp = KIT_SCHEDULE[b - 1]
            before = [c["log"]["end"] for c in caps + extras
                      if c["boot"] < b and mode[c["boot"]] == "file times" and c["log"] is not None]
            after = [inst_of(c["log"]["start"]) for c in caps + extras
                     if c["boot"] > b and mode[c["boot"]] == "file times" and c["log"] is not None]
            lo = max(before + [ptr])
            hi = min([x for x in after if x is not None] + [float("inf")])
            cands = [s for s in instances if lo < s < hi and s not in used]
            cs = [c for c in caps + extras if c["boot"] == b]
            plan = boot_plan(b, cs)
            obs, took, started = [], [], False
            for s in cands:
                if scen_of[s] != exp:
                    if started:
                        break
                    continue
                started = True
                took.append(s)
                obs += steps_of(s)
                if len(obs) >= len(plan):
                    break
            if took:
                ptr = took[-1]
                used.update(took)
            rep["mapping"][f"B{b:02d}"]["boots_utc"] = [iso(s) for s in took]
            if not took:
                seen = ", ".join(f"{iso(s_)} {scen_of[s_] or '?'}" for s_ in cands) or "none"
                why = (f"sequence mapping: no boot with CHECK scenario {exp} between "
                       f"{iso(lo) if lo > float('-inf') else 'the start'} and {iso(hi) if hi < float('inf') else 'the end'} "
                       f"(boots there: {seen})")
                for c in cs:
                    c["void"] = "manual review: " + why
                rep["manual_review"].append({"boot": f"B{b:02d}", "why": why})
                continue
            # run-length alignment: same TIMER in a row (0.5146, 0.5146 and their redos) is one run;
            # a run is assigned only when the number of logs equals what the plan and the _FAILALL files expect
            eruns, oruns = runs([(lab, slot) for lab, slot in plan]), runs([(l["label"], l) for l in obs])
            assigned = {}
            for i, (lab, olist) in enumerate(oruns):
                if i >= len(eruns) or eruns[i][0] != lab:
                    why = (f"sequence breaks at {olist[0]['name']} (TIMER {lab}), the plan expects "
                           f"{'TIMER ' + eruns[i][0] if i < len(eruns) else 'no further window'}")
                    rep["manual_review"].append({"boot": f"B{b:02d}", "why": why})
                    for _, slot in [x for er in eruns[i:] for x in zip([er[0]] * len(er[1]), er[1])]:
                        assigned.setdefault(slot, ("void", "manual review: " + why))
                    break
                elist = eruns[i][1]
                if len(olist) != len(elist):
                    why = (f"{len(olist)} TIMER_{lab} logs in a row ({', '.join(l['name'] for l in olist)}) where the "
                           f"plan and the _FAILALL files expect {len(elist)}: which log is which step is ambiguous")
                    rep["manual_review"].append({"boot": f"B{b:02d}", "why": why})
                    for slot in elist:
                        assigned[slot] = ("void", "manual review: " + why)
                    continue
                for slot, l in zip(elist, olist):        # in time order: the earlier log is the _FAILALL attempt
                    assigned[slot] = ("log", l)
            for c in cs:
                kind, val = assigned.get(step_slot(c), ("void", "sequence mapping: no timer log left for this step"))
                if kind == "log":
                    c["log"] = val
                else:
                    c["void"] = val
    for c in caps + extras:
        if c.get("log") is not None:
            c["log"]["role"] = c["log"]["role"] or "step"
            # protocol_addendum: the step's timer log is judged whole, every sample
            c["inside"] = Counter(v for _, v in c["log"]["samples"])
    if caps and all(m == "sequence" for m in mode.values()):
        rep["notes"].append("no boot's file times could be used: every boot was mapped by sequence")

    # ---- boot attempts: a capture belongs to the boot (CHECK's LastBootUpTime) it ran in
    groups_att = defaultdict(list)
    for c in caps + extras:
        t0 = c["log"]["start"] if c.get("log") else c["start"]
        c["inst"] = inst_of(t0) if t0 is not None else None
        if t0 is not None:                       # a capture left for manual review has no time: no attempt
            groups_att[(c["boot"], c["inst"])].append(c)

    def t_first(cs):
        ts = [(c["log"]["start"] if c.get("log") else c["start"]) for c in cs]
        return min([t for t in ts if t is not None] or [float("inf")])

    def t_last(cs):
        ts = [(c["log"]["end"] if c.get("log") else c["end"]) for c in cs]
        return max([t for t in ts if t is not None] or [float("-inf")])
    akeys = sorted(groups_att, key=lambda k: (t_first(groups_att[k]), k[0]))
    per_boot = defaultdict(list)
    for k in akeys:
        per_boot[k[0]].append(k)

    # ---- the value cs2.exe requests by itself: X0 (LOGS/requesters/cs2_*.txt, before B01)
    series_start = min((k[1] if k[1] is not None else t_first(groups_att[k])) for k in akeys) if akeys else None
    cs2 = sorted((f for f in reqs if f["label"].lower() == "cs2"), key=lambda f: f["t"])
    before = [f for f in cs2 if series_start is None or f["t"] < series_start]
    x0 = before[-1] if before else (cs2[0] if cs2 else None)
    game, game_src = None, ""
    if x0:
        vals = sorted({r["hns"] for r in x0["requests"] if same_exe(r["exe"], process)})
        others = [f"{r['exe']} {r['hns']}" for r in x0["requests"] if not same_exe(r["exe"], process)]
        game = min(vals) if vals else None
        game_src = f"X0 LOGS/requesters/{x0['name']}"
        rep["x0"] = {"file": x0["name"], "utc": iso(x0["t"]), f"{process}_requests_hns": vals,
                     "other_requests": others, "current_hns": x0["current"]}
        if not before:
            rep["problems"].append(f"X0 {x0['name']} is not before B01: the accepted none value was "
                                   "measured after the series started")
        if len(vals) > 1:
            rep["problems"].append(f"X0 {x0['name']}: {process} holds {len(vals)} requests {vals}; "
                                   f"the finest, {min(vals)}, is the one that sets the global")
        if others:
            rep["notes"].append(f"X0 {x0['name']} also lists {', '.join(others)}: the run procedure asks for X0 "
                                "again once they are closed")
        if len(cs2) > 1:
            rep["notes"].append(f"{len(cs2)} cs2_*.txt files; X0 is the last one before B01: {x0['name']}")
    else:
        pool = Counter()
        for c in caps:
            if c["timer"] == "NONE" and not c["fail"] and not c.get("void") and not c["reasons"]:
                pool.update({v: n for v, n in c["inside"].items() if v != COARSEST_HNS})
        game = pool.most_common(1)[0][0] if pool else None
        game_src = f"most frequent non-{COARSEST_HNS} value of the NONE capture windows (no X0 file)"
        rep["game_values_in_none_windows"] = dict(pool)
        rep["problems"].append("no X0 file (LOGS/requesters/cs2_*.txt): the none value accepted is not a "
                               f"pre-measured one but the most frequent value of the NONE windows, {game}. "
                               "Run X0 (EXTRA/REQUESTERS.cmd, label cs2) and build again")
    rep["game_own_request_hns"] = game
    rep["game_own_request_source"] = game_src
    self_req = "yes" if game else ("no" if x0 else ("no" if any(c["timer"] == "NONE" for c in caps) else "unknown"))

    # ---- granted per step (addendum) and the state's value (protocol.json exclusion rule 4)
    for c in caps + extras:
        if c.get("void"):
            continue
        cnt = c["inside"]
        hns = KIT_TIMER[c["timer"]][1]
        want = hns if hns is not None else (game or COARSEST_HNS)
        allowed = {hns} if hns is not None else ({COARSEST_HNS} | ({game} if game else set()))
        c["granted"] = max(cnt, key=lambda v: (cnt[v], v == want))
        bad = {v: n for v, n in cnt.items() if v not in allowed}
        if bad:
            c["reasons"].append(f"granted in the step window {counts_text(cnt)}; TIMER {c['timer']} allows "
                                f"{', '.join(str(v) for v in sorted(allowed))}")
        elif c["granted"] != want:
            c["reasons"].append(f"granted {c['granted']} in the step window ({counts_text(cnt)}), "
                                f"the value of its state is {want}")
        elif len(cnt) > 1:
            c["notes"].append(f"{counts_text(cnt)} in the step window: the game's request dropped for "
                              f"{cnt.get(COARSEST_HNS, 0)} samples (Alt+Tab or focus)")

    # ---- every boot attempt: schedule, CHECK, REGISTRY, positive control, build and VBS
    attempts, prev_last = {}, float("-inf")
    for k in akeys:
        b, inst = k
        cs = groups_att[k]
        first, last = t_first(cs), t_last(cs)
        exp = KIT_SCHEDULE[b - 1]
        a = {"boot": b, "schedule": exp, "block": (b - 1) // 3 + 1, "attempt": per_boot[b].index(k) + 1,
             "attempts": len(per_boot[b]), "boot_utc": iso(inst) if inst is not None else "",
             "first_window_utc": iso(first) if first != float("inf") else "",
             "captures": sum(1 for c in cs if c["kind"] in KIT_KINDS),
             "reasons": [], "notes": [], "pc_passed": None, "pc_avg_ms": [], "sleep_files": []}
        attempts[k] = a
        if first == float("inf"):
            a.update(first_window_utc="", measured=[], valid=False,
                     reasons=["no capture of this boot could be placed in a timer window (manual review)"])
            continue
        lower = prev_last if inst is None else max(prev_last, inst)
        prev_last = max(prev_last, last)
        if a["attempt"] < a["attempts"] and any(not c["fail"] for c in cs):
            a["reasons"].append(f"the boot was repeated: attempt {a['attempt']} of {a['attempts']}, only the last "
                                "counts (the run procedure section 5)")
        for c in cs:
            if c["reg"] != exp:
                c["reasons"].append(f"the name says {c['reg']}, the schedule says {exp} for B{b:02d}")
        # positive control
        pcs = [l for l in logs if l["label"] == "0.5146" and not l["role"] and lower - EDGE_TOL_S <= l["start"] < first]
        cands = [s for s in sleeps if "att" not in s and lower <= s["t"] < first]
        for s in cands:
            s["att"] = k
            s["win"] = next((l for l in pcs if l["start"] - EDGE_TOL_S <= s["t"] <= l["end"] + EDGE_TOL_S), None)
        inside = [s for s in cands if s["win"]]
        measured = [s for s in inside if s["avg"] is not None]
        a["sleep_files"] = [s["name"] for s in cands]
        a["measured"] = measured
        if not cands:
            a["reasons"].append("no SLEEP_CHECK output between the boot and its first step")
        elif not inside:
            a["pc_passed"] = False
            a["reasons"].append(f"{', '.join(s['name'] for s in cands)} not run inside a TIMER_0.5146 window: "
                                "not a positive control")
        elif not measured:
            a["reasons"].append(f"{', '.join(s['name'] for s in inside)} has no Avg: line")
        else:
            a["pc_passed"] = True
            for s in measured:
                a["pc_avg_ms"].append(s["avg"])
                if not pc_pass(exp, s["avg"]):
                    a["pc_passed"] = False
                    need = f"below {PC_KEY_MAX_MS:g}" if exp == "KEY" else f"above {PC_NOKEY_MIN_MS:g}"
                    a["reasons"].append(f"positive control failed: Avg {s['avg']:g} ms in {exp} ({s['name']}), "
                                        f"needs {need} ms")
            if len(measured) > 1:
                a["notes"].append(f"{len(measured)} SLEEP_CHECK runs before the steps: every one must pass, none is chosen")
        for s in inside:
            s["win"]["role"], s["win"]["boot"] = "positive control", k
        a["pc_logs"] = sorted({s["win"]["name"] for s in inside})
        # build and VBS: the first line of the boot's SLEEP_CHECK file
        envs = [(s["name"], s["env"]) for s in (inside or cands) if s.get("env")]
        if cands and not envs:
            a["reasons"].append(f"{cands[0]['name']} has no 'build ..., VBS status ...' line: build and VBS "
                                "of this boot are not verified")
        if envs:
            env = envs[0][1]
            a["os_build"], a["vbs_status"] = env["build"], env["vbs"]
            a["vbs_state"] = VBS_NAMES.get(env["vbs"], f"status {env['vbs']}")
            a["hypervisor"] = env["hypervisor"]
            if env["build"] != expected_build:
                a["reasons"].append(f"build {env['build']}, the protocol's is {expected_build}")
                rep["problems"].append(f"B{b:02d}: build {env['build']} instead of {expected_build}. "
                                       "The addendum stops the series at a change of build")
            if env["vbs"] != "2":
                a["reasons"].append(f"VBS status {env['vbs']}, the addendum requires 2 (running)")
            if len({(e["build"], e["vbs"], e["hypervisor"]) for _, e in envs}) > 1:
                a["notes"].append("the SLEEP_CHECK files of this boot disagree on build/VBS: " +
                                  "; ".join(f"{n}: {e['build']} {e['vbs']} {e['hypervisor']}" for n, e in envs))
        # CHECK: the last row of this boot before the positive control (or the steps)
        until = min([s["win"]["start"] for s in inside] or [first])
        mine = [r for r in checks if inst is not None and r.get("boot_t") is not None
                and abs(r["boot_t"] - inst) <= 120]
        a["check_rows"] = len(mine)
        rows_before = [r for r in mine if r["t"] < until]
        ck = rows_before[-1] if rows_before else None
        if ck is None:
            a["reasons"].append("no CHECK row of this boot before the positive control")
        else:
            a["check_utc"] = ck.get("utc")
            if ck.get("scenario", "").upper() != exp:
                a["reasons"].append(f"CHECK says {ck.get('scenario')}, the schedule says {exp}")
            if ck.get("boot_type", "") != "0":
                a["reasons"].append(f"CHECK boot type {ck.get('boot_type') or 'unknown'}, not a full boot (0)")
            if ck.get("timer_current_hns", "") != str(COARSEST_HNS):
                a["reasons"].append(f"CHECK timer {ck.get('timer_current_hns') or '?'} hns, not {COARSEST_HNS}")
            w = [r for r in regs if r["t"] < inst]
            if not w:
                a["reasons"].append("no REGISTRY_ write before this boot in registry_log.csv")
            elif w[-1].get("scenario", "").upper() != exp:
                a["reasons"].append(f"last REGISTRY_ write before this boot was {w[-1].get('scenario')}, not {exp}")
            if any(inst <= r["t"] < first for r in regs):
                a["reasons"].append("REGISTRY_ written after this boot started: the kernel has not read it")
        a["valid"] = not a["reasons"]
        # order of the steps inside the boot, against the schedule
        seen = []
        for c in sorted((c for c in cs if c["kind"] in KIT_KINDS and not c["fail"] and c.get("log")),
                        key=lambda c: c["log"]["start"]):
            if (c["timer"], c["pass"]) not in seen:
                seen.append((c["timer"], c["pass"]))
        if seen != [s for s in KIT_STEPS if s in seen]:
            a["notes"].append("steps not in the order of the schedule: " + ", ".join(f"{t}_{r}" for t, r in seen))
    for b in sorted(per_boot):
        ks = per_boot[b]
        rep["boots"][f"B{b:02d}"] = {
            "schedule": KIT_SCHEDULE[b - 1], "block": (b - 1) // 3 + 1, "valid": attempts[ks[-1]]["valid"],
            "attempts": [{x: v for x, v in attempts[k].items() if x not in ("boot", "schedule", "block", "measured")}
                         for k in ks]}
    used = {k[1] for k in akeys}
    for i, s in enumerate(instances):
        if s in used:
            continue
        nxt = instances[i + 1] if i + 1 < len(instances) else float("inf")
        rep["boot_instances_without_captures"].append({
            "boot_utc": iso(s),
            "check": [f"{r.get('utc')}: {r.get('scenario')}, timer {r.get('timer_current_hns')}" for r in checks
                      if r.get("boot_t") is not None and abs(r["boot_t"] - s) <= 120],
            "sleep_check": [f"{x['name']}: Avg {x['avg']}" for x in sleeps if s <= x["t"] < nxt],
            "requesters": [f["name"] for f in reqs if s <= f["t"] < nxt]})
    for l in logs:
        if not l["role"]:
            rep["unattributed_timer_logs"].append(f"{l['name']} ({l['label']}, {iso(l['start'])})")
    for s in sleeps:
        if "att" not in s:
            rep["unattributed_sleep_files"].append(s["name"])
    if checks and akeys:
        end_all = max(t_last(groups_att[k]) for k in akeys)
        tail = [r for r in checks if r.get("boot_t") is not None and r["boot_t"] > end_all]
        if tail:
            fr = tail[-1]
            rep["final_check"] = f"{fr.get('utc')}: {fr.get('scenario')} (boot {fr.get('last_boot_utc')})"
        else:
            rep["notes"].append("no CHECK after the last boot: the run procedure section 7 ends with REGISTRY_STOCK, "
                                "RESTART and CHECK = STOCK")

    # ---- revert: was each held request released? (KIT_RULES["revert"])
    def revert_of(l):
        if l["hns"] is None:
            return True, "TIMER_NONE requests nothing"
        h, stop = l["hns"], next_inst(l["end"])
        readings = [(t, v, x["name"]) for x in logs if x is not l for t, v in x["samples"]
                    if t > l["end"] and (stop is None or t < stop)]
        readings += [(r["t"], int(r["timer_current_hns"]), "check_log.csv")
                     for r in checks if r["t"] > l["end"] and (stop is None or r["t"] < stop)
                     and r.get("timer_current_hns", "").isdigit()]
        readings.sort()
        if readings:
            hit = next(((t, v, src) for t, v, src in readings if v > h), None)
            if hit:
                return True, f"{hit[2]} reads {hit[1]} hns at {iso(hit[0])}, coarser than {h}"
            return False, (f"{len(readings)} later readings in this boot, none coarser than {h} "
                           f"(finest {min(v for _, v, _ in readings)}): the request was not seen released")
        if stop is not None:
            ck = next((r for r in checks if r.get("boot_t") is not None and abs(r["boot_t"] - stop) <= 120), None)
            if ck:
                return True, (f"no later reading in this boot; the next boot's CHECK ({ck.get('utc')}, "
                              f"{ck.get('timer_current_hns')} hns) follows a restart")
        return False, "no reading of the global current after this window closed"

    revert = {}
    for l in logs:
        if l["role"]:
            revert[l["name"]] = revert_of(l)
            rep["revert"][l["name"]] = {"verified": revert[l["name"]][0], "evidence": revert[l["name"]][1]}

    # ---- duplicates and gaps
    groups = defaultdict(list)
    for c in caps:
        if not c["fail"]:
            groups[(c["boot"], c["timer"], c["kind"], c["rep"])].append(c)
    for key, cs in groups.items():
        live = [c for c in cs if (c["boot"], c["inst"]) in attempts
                and attempts[(c["boot"], c["inst"])]["attempt"] == attempts[(c["boot"], c["inst"])]["attempts"]]
        if len(live) > 1:
            for c in live:
                c["reasons"].append(f"{len(live)} files for the same step: " + ", ".join(x["name"] for x in live))
    for b in range(1, 19):
        for t, ps in KIT_STEPS:
            for k in KIT_KINDS:
                for r in range((ps - 1) * KIT_PER_PASS + 1, ps * KIT_PER_PASS + 1):
                    if (b, t, k, r) not in groups:
                        rep["missing_captures"].append(f"B{b:02d}_{KIT_SCHEDULE[b - 1]}_{t}_{k}_{r}")
    have_x = {(c["boot"], c["timer"], c["kind"], c["rep"]) for c in extras if not c["fail"]}
    for b, order in KIT_EXTRAS.items():
        for t in order:
            for k, nmax in EXTRA_N.items():
                for r in range(1, nmax + 1):
                    if (b, t, k, r) not in have_x:
                        rep["missing_extras"].append(f"B{b:02d}_{KIT_SCHEDULE[b - 1]}_{t}_{k}_{r}")

    # ---- rows
    frame_cols, units = Counter(), Counter()
    rows = []

    def base_row(a, reg, timer, workload, run_id, run_index, t_start, granted, src, raw, reasons, notes, rv):
        b = a["boot"]
        tag = f"B{b:02d}" + (f" attempt {a['attempt']} of {a['attempts']}" if a["attempts"] > 1 else "")
        reasons = list(reasons) + [f"boot {tag}: {x}" for x in a["reasons"]]
        if not rv[0]:
            reasons.append(f"revert not verified: {rv[1]}")
        state = f"{KIT_REG[reg]}.{KIT_TIMER[timer][0]}"
        hns = KIT_TIMER[timer][1]
        return {
            "run_id": run_id, "block_id": f"block{(b - 1) // 3 + 1:02d}", "machine_id": machine,
            "timestamp_utc": iso(t_start) if t_start is not None else "", "state": state,
            "state_description": describe(state), "run_index": str(run_index),
            "requested_hns": "" if hns is None else str(hns), "granted_hns": str(granted),
            "tool_request_hns": "none" if hns is None else str(hns),
            "workload_self_requests": self_req if workload != "MeasureSleep" else "no",
            "granted_source": src, "workload": workload,
            "os_build": a.get("os_build", ""), "vbs_state": a.get("vbs_state", ""),
            "hypervisor_present": a.get("hypervisor", ""),
            "positive_control_passed": "true" if a["pc_passed"] else "false",
            "revert_verified": "true" if rv[0] else "false", "raw_file": raw, "trace_file": "",
            "rejected": "true" if reasons else "false",
            "rejection_reason": "; ".join(dict.fromkeys(reasons)),
            "operator_notes": "; ".join([f"{tag} {reg}, block {(b - 1) // 3 + 1} position {(b - 1) % 3 + 1}"]
                                        + notes + [f"revert: {rv[1]}"]),
            "analysis_excluded": "false",
        }

    for c in sorted(caps, key=lambda c: (c["boot"], KIT_STEPS.index((c["timer"], c["pass"]))
                                         if (c["timer"], c["pass"]) in KIT_STEPS else 9, c["kind"], c["rep"],
                                         c["fail"], c["name"])):
        step = KIT_STEPS.index((c["timer"], c["pass"])) + 1 if (c["timer"], c["pass"]) in KIT_STEPS else 9
        if step == 9 and c["pass"]:
            c["reasons"].append(f"step {c['timer']} pass {c['pass']} is not in the schedule")
        if c["fail"]:
            c["reasons"].insert(0, f"operator marked the capture {c['fail_tag']}")
        if c.get("void"):
            rep["void_runs"].append({"run_id": c["run_id"], "why": c["void"]})
            continue
        if c["err"]:
            if not c["fail"]:
                rep["missing_metrics"].append({"run_id": c["run_id"], "why": c["err"]})
            continue
        m, err = frame_metrics(c["pm"]["times"])
        if err:
            if not c["fail"]:
                rep["missing_metrics"].append({"run_id": c["run_id"], "why": err})
            continue
        n = m.pop("_n")
        frame_cols[c["pm"]["column"]] += 1
        notes = list(c["notes"]) + [f"frames from {c['pm']['column']}"]
        if c["pm"]["column"] in FRAMETIME_COLUMNS:
            notes.insert(0, FRAMETIME_DEVIATION)
        if c["pm"]["span_s"] is None:
            notes.append(f"capture length unknown ({c['pm']['time_column'] or 'no time column'}), "
                         f"taken as {KIT_KINDS[c['kind']][1]:g} s")
        else:
            units[f"{c['pm']['time_column']} in {c['pm']['time_unit']}"] += 1
            if c["pm"]["span_s"] < SHORT_CAPTURE * KIT_KINDS[c["kind"]][1]:
                c["reasons"].append(f"capture spans {c['pm']['span_s']:.1f} s, the protocol's is "
                                    f"{KIT_KINDS[c['kind']][1]:g} s")
        src = (f"LOGS/timer/{c['log']['name']}: global current (NtQueryTimerResolution), "
               f"{sum(c['inside'].values())} samples, the whole step window (protocol_addendum)")
        base = base_row(attempts[(c["boot"], c["inst"])], c["reg"], c["timer"], KIT_KINDS[c["kind"]][0],
                        c["run_id"], c["boot"] * 100 + step * 10 + ((c["rep"] - 1) % KIT_PER_PASS + 1),
                        c["log"]["start"], c["granted"], src, c["rel"],
                        c["reasons"], notes, revert[c["log"]["name"]])
        if base["rejected"] == "true":
            rep["rejected"].append({"run_id": c["run_id"], "why": base["rejection_reason"]})
        for metric, v in m.items():
            rows.append(dict(base, metric=metric, value=fmt(v), samples_n=str(n)))
    for k in akeys:                      # the positive control itself, sleep1_delta_ms (exploratory)
        a = attempts[k]
        b = a["boot"]
        for i, s in enumerate(a.pop("measured")):
            pcc = Counter(v for _, v in s["win"]["samples"])
            g = max(pcc, key=lambda v: (pcc[v], v == 5146))
            reasons = [] if set(pcc) == {5146} else [f"positive control window granted {counts_text(pcc)}"]
            rid = (f"B{b:02d}_{a['schedule']}_0.5146_SLEEPCHECK" + (f"_{i + 1}" if i else "")
                   + (f"_attempt{a['attempt']}" if a["attempts"] > 1 else ""))
            r = base_row(a, a["schedule"], "0.5146", "MeasureSleep", rid, b * 100, s["t"], g,
                         f"LOGS/timer/{s['win']['name']}: global current, whole window", f"LOGS/sleep/{s['name']}",
                         reasons, ["positive control, SLEEP_CHECK.cmd"], revert[s["win"]["name"]])
            if r["rejected"] == "true":
                rep["rejected"].append({"run_id": rid, "why": r["rejection_reason"]})
            rows.append(dict(r, metric="sleep1_delta_ms", value=fmt(s["avg"]), samples_n=str(s["n"])))
    for c in extras:
        rep["extras"].append({"file": c["rel"], "log": c["log"]["name"] if c.get("log") else "",
                              "granted": c.get("granted", ""), "flags": c["reasons"] + ([c["void"]] if c.get("void") else [])})
    if len(frame_cols) > 1:
        rep["problems"].append(f"captures use different frame columns {dict(frame_cols)}: PresentMon 1.x and 2.x "
                               "define them differently. Re-export with one version")
    n_ft = sum(n for col, n in frame_cols.items() if col in FRAMETIME_COLUMNS)
    if n_ft:
        rep["protocol_deviations"].append(
            f"{n_ft} captures measured with PresentMon 2.x FrameTime (the interval between the CPU starts of two "
            "frames) instead of MsBetweenPresents, which protocol.json one_pct_low_definition names; accepted "
            "with --accept-frametime. Every row from them carries it in operator_notes")
    rep["frame_columns"], rep["time_columns"] = dict(frame_cols), dict(units)
    valid = defaultdict(lambda: defaultdict(set))
    for r in rows:
        if r["rejected"] == "false":
            valid[r["workload"]][r["state"]].add((r["run_id"], r["block_id"]))
    rep["valid_runs"] = {w: {s: {"runs": len(v), "blocks": len({bl for _, bl in v})} for s, v in sorted(st.items())}
                         for w, st in sorted(valid.items())}

    # ---- write
    os.makedirs(bench, exist_ok=True)
    if os.path.exists(out_path):
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        shutil.copy2(out_path, os.path.join(bench, f"RUN_LOG_before_build_{stamp}.csv"))
    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=RUN_LOG_COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in RUN_LOG_COLUMNS})
    rep["counts"] = {"captures": len(caps), "captures_fail": sum(c["fail"] for c in caps),
                     "extras_lat_osltt": len(extras), "timer_logs": len(logs), "sleep_files": len(sleeps),
                     "boots": len(rep["boots"]), "boot_attempts": len(akeys),
                     "boots_valid": sum(1 for i in rep["boots"].values() if i["valid"]),
                     "rows": len(rows), "rejected_runs": len(rep["rejected"]), "void_runs": len(rep["void_runs"])}
    rep["built_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    rep["out"] = out_path
    with open(os.path.join(bench, "run_log_build.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, indent=2, ensure_ascii=False)
    if not quiet:
        k = rep["counts"]
        print(f"kit               : {rep['kit']}")
        print(f"captures          : {k['captures']} CAP141/UNCAP ({k['captures_fail']} _FAIL), "
              f"{k['extras_lat_osltt']} LAT/OSLTT (checked, not in RUN_LOG), "
              f"{len(rep['unrecognised_files'])} unrecognised files")
        print(f"timer logs        : {k['timer_logs']}, {len(rep['unattributed_timer_logs'])} not attributed to a boot")
        print(f"capture clock     : file times shifted {off / 3600:+.2f} h to meet the timer logs, "
              f"{rep['captures_covered_at_shift']} covered")
        seqs = [k for k, v in rep["mapping"].items() if v["mode"] == "sequence"]
        print(f"mapping           : {len(rep['mapping']) - len(seqs)} boots by file times, {len(seqs)} by SEQUENCE "
              f"(their file times failed the check){': ' + ', '.join(seqs) if seqs else ''}")
        for bk in seqs:
            print(f"  {bk} by sequence: {rep['mapping'][bk]['why'][0]}"
                  + (f" (+{len(rep['mapping'][bk]['why']) - 1} more)" if len(rep["mapping"][bk]["why"]) > 1 else ""))
        for x in rep["manual_review"]:
            print(f"  MANUAL REVIEW {x['boot']}: {x['why']}")
        print(f"frame column      : {', '.join(f'{c} x{n}' for c, n in frame_cols.items()) or 'none'}"
              f"; time column {', '.join(f'{c} x{n}' for c, n in units.items()) or 'none'}")
        print(f"none accepts      : {COARSEST_HNS} and {game if game else 'nothing else'} "
              f"({game_src}) -> workload_self_requests = {self_req}")
        print(f"boots             : {k['boots']} with captures ({k['boot_attempts']} attempts), "
              f"{k['boots_valid']} valid (CHECK green, build/VBS, positive control passed)")
        for key, info in sorted(rep["boots"].items()):
            for a in info["attempts"]:
                avg = ", ".join(f"{x:.3f}" for x in a["pc_avg_ms"]) or "-"
                att = f" {a['attempt']}/{a['attempts']}" if a["attempts"] > 1 else ""
                print(f"  {key}{att:<4} {info['schedule']:<5} control Avg {avg:>7} ms  build {a.get('os_build', '?')} "
                      f"VBS {a.get('vbs_status', '?')}  {'OK' if a['valid'] else 'INVALID: ' + '; '.join(a['reasons'])}")
        for x in rep["boot_instances_without_captures"]:
            print(f"  boot {x['boot_utc']} without captures: {'; '.join(x['check'] + x['sleep_check'] + x['requesters'])}")
        if rep.get("final_check"):
            print(f"after the last boot: CHECK {rep['final_check']}")
        for title, items in (("REJECTED, kept in RUN_LOG with the reason", rep["rejected"]),
                             ("VOID, no granted value, not in RUN_LOG", rep["void_runs"]),
                             ("MISSING METRICS", rep["missing_metrics"])):
            if items:
                print(f"{title}: {len(items)}")
                for x in items[:15]:
                    print(f"  ! {x['run_id']}: {x['why']}")
        absent = [f"B{b:02d}" for b in range(1, 19) if f"B{b:02d}" not in rep["boots"]]
        if absent:
            print(f"boots with no capture: {', '.join(absent)}")
        if rep["missing_captures"]:
            print(f"captures not found: {len(rep['missing_captures'])}, e.g. {', '.join(rep['missing_captures'][:6])}")
        if rep["missing_extras"]:
            print(f"LAT/OSLTT not found: {len(rep['missing_extras'])}, e.g. {', '.join(rep['missing_extras'][:6])}")
        for w, st in rep["valid_runs"].items():
            print(f"valid runs/blocks : {w}: " + ", ".join(f"{s} {v['runs']}/{v['blocks']}" for s, v in st.items()))
        for x in rep["notes"]:
            print(f"note: {x}")
        for x in rep["protocol_deviations"]:
            print(f"PROTOCOL DEVIATION: {x}")
        for p in rep["problems"]:
            print(f"PROBLEM: {p}")
        print(f"not checked here  : {KIT_RULES['not_checked']}")
        print(f"RUN_LOG rows      : {k['rows']}")
        print(f"written           : {out_path}")
        print(f"build report      : {os.path.join(bench, 'run_log_build.json')}")
    return 0 if rows else 4


def make_synthetic_kit(kit, boots=range(1, 19), shift_s=3 * 3600, seed=20261013, dst_boot=13,
                       x0="10000", anomalies=True, revert_fail_boot=None, redo_boot=11):
    """A kit folder as Bill will return it, for the selftest: CAPTURES with PresentMon
    1.x CSVs whose file times sit 3 h off (a zip unpacked in another time zone), LOGS
    with timer logs, UTF-16 sleep files that start with the build/VBS line, check_log,
    registry_log and requesters. A STOCK boot before B01 holds X0 and the two test
    windows of the run procedure section 2. From dst_boot on the local clock is one hour
    behind (daylight saving ends).
    x0: "10000" X0 shows cs2.exe at 10000; "none" X0 shows no request of cs2.exe;
        None no X0 file.
    anomalies (for the boots generated): B02 step 2 failed and redone (_FAILALL); B04's
        first boot fails its control and is repeated before any step; 156250 x3
        inside the NONE_1 CAP141 window of B05 (Alt+Tab); 5000 x10 inside the
        0.5146_1 CAP141 window of B07 (another requester; a wrong granted value, not
        redone); B09's NONE pass 1 CAP141 n 1 is a full 90 s PresentMon capture with its
        time column, and its UNCAP n 1 stopped after 20 s; B06's NONE pass 1 has two captures
        redone inside its window (CAP141 n 3 and UNCAP n 2, one _FAIL file each); B10's first boot
        fails its control (Avg 4.8 ms in SHAM) after step 1 was captured, the operator renames those
        captures _FAILALL and repeats
        the boot; a PresentMon -stats.csv beside a B01 capture.
    redo_boot: in that boot step 4 (0.5146 pass 2) failed and was redone: three TIMER_0.5146
        windows in a row, the middle one holding the eight _FAILALL captures.
    revert_fail_boot: in that boot the NONE_2 window reads 5000 throughout (the
        TIMER_0.500 window of step 5 never closed).
    LAT and OSLTT extras in B01 to B03, in the rotated order of protocol.json."""
    rng = random.Random(seed)
    z = {"local": 3 * 3600, "shift": shift_s}
    caps, logs = os.path.join(kit, "CAPTURES"), os.path.join(kit, "LOGS")
    for d in (caps, os.path.join(logs, "timer"), os.path.join(logs, "sleep"), os.path.join(logs, "requesters")):
        os.makedirs(d, exist_ok=True)
    reg_rows, chk_rows = [], []
    t = datetime.datetime(2026, 10, 14, 7, 0, tzinfo=datetime.timezone.utc).timestamp()
    regtext = {"STOCK": "GlobalTimerResolutionRequests=absent, SerializeTimerExpiration=absent",
               "KEY": "GlobalTimerResolutionRequests=1, SerializeTimerExpiration=absent",
               "SHAM": "GlobalTimerResolutionRequests=absent, SerializeTimerExpiration=1"}
    tags = {"NONE": "NONE", "0.500": "0p500", "0.5146": "0p5146"}

    def o(x):
        return datetime.datetime.fromtimestamp(x, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "0Z"

    def name_stamp(x):
        return datetime.datetime.fromtimestamp(x + z["local"], datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")

    def timer_log(tag, start, secs, value_at):
        p = os.path.join(logs, "timer", f"timer_{tag}_{name_stamp(start - 2)}.csv")
        with open(p, "w", encoding="utf-8-sig", newline="") as fh:
            fh.write("utc,current_hns\r\n")
            for i in range(int(secs) + 1):
                fh.write(f"{o(start + i)},{value_at(i)}\r\n")

    def presentmon(name, end, secs, base, extra, timed=None):
        """400 presents and no time column (capture length unknown, the protocol's is used),
        or, with timed = seconds, a full PresentMon 1.x capture of that length"""
        p = os.path.join(caps, name)
        with open(p, "w", encoding="utf-8", newline="") as fh:
            fh.write("Application,ProcessID,SwapChainAddress,Runtime," + ("TimeInSeconds," if timed else "")
                     + "MsBetweenPresents\r\n")
            at, i = 0.0, 0
            while (at < timed * 1000.0) if timed else (i < 400):
                v = base + rng.gauss(0, 0.05) + (rng.uniform(1.0, 4.0) if rng.random() < 0.012 else 0.0) + extra
                at += v
                i += 1
                fh.write(f"cs2.exe,4242,0x1,DXGI,{(f'{at / 1000.0:.6f},' if timed else '')}{v:.4f}\r\n")
            fh.write(f"dwm.exe,99,0x2,Other,{'1.0,' if timed else ''}16.6\r\n")
        os.utime(p, (end + z["shift"], end + z["shift"]))

    def check(at, boot_t, scen):
        chk_rows.append([o(at), scen, regtext[scen], o(boot_t), "0", str(COARSEST_HNS)])

    def control(at, avg, build="26300.9457", vbs="2"):
        timer_log("0p5146", at, 60, lambda i: 5146)
        txt = f"build {build}, VBS status {vbs} (2 = running), hypervisor True\r\n"
        txt += "".join(f"Resolution: 0.5146ms, Sleep(n=1) slept {1 + avg:.4f}ms (delta: {avg:.4f})\r\n" for _ in range(3))
        txt += f"\r\nResults from 199 samples\r\nMax: {avg + 0.01:.4f}\r\nAvg: {avg:.4f}\r\nMin: {avg - 0.01:.4f}\r\nSTDEV: 0.0040\r\n"
        with open(os.path.join(logs, "sleep", f"sleep_{name_stamp(at + 10)}.txt"), "wb") as fh:
            fh.write(txt.encode("utf-16"))          # Tee-Object of Windows PowerShell 5.1: UTF-16 LE, BOM

    def steps(w, b, reg, plan, fail=False):
        """Amendment 15/10: one TIMER window per pass, 4 CAP141 then 4 UNCAP captures of 90 s,
        5 s apart (n 1-4 in pass 1, 5-8 in pass 2)."""
        key = reg == "KEY"
        boot_off = rng.gauss(0, 0.04)
        for timer, r0 in plan:
            hns = KIT_TIMER[timer][1]
            r = r0 if r0 > 0 else (1 if r0 == 0 else -r0)   # 0 / -2: a failed try of pass 1 / 2

            def val(i, timer=timer, hns=hns, r=r):
                if timer == "NONE":
                    if revert_fail_boot == b and r == 2:
                        return 5000
                    if i < 3 or (anomalies and b == 5 and r == 1 and 100 <= i < 103):
                        return COARSEST_HNS
                    return 10000
                if anomalies and b == 7 and timer == "0.5146" and r == 1 and 120 <= i < 130:
                    return 5000
                return hns
            sfx = "_FAILALL" if (fail or r0 <= 0) else ""
            # B06 NONE pass 1: CAP141 n 3 and UNCAP n 2 interrupted, each renamed _FAIL and redone in the same window
            redo_one = anomalies and b == 6 and timer == "NONE" and r == 1 and not sfx
            redone = {("CAP141", 3), ("UNCAP", 2)} if redo_one else set()
            n_caps = 2 * KIT_PER_PASS + len(redone)
            win = 20 + n_caps * 95 + 20
            timer_log(tags[timer], w, win, val)
            eff = (-0.05 if key and timer != "NONE" else 0.0) + boot_off
            at = w + 10
            for kind, base, half in (("CAP141", 7.09, 1.0), ("UNCAP", 3.10, 0.5)):
                for n in range((r - 1) * KIT_PER_PASS + 1, r * KIT_PER_PASS + 1):
                    if (kind, n) in redone:
                        at += 95
                        presentmon(f"B{b:02d}_{reg}_{timer}_{kind}_{n}_FAIL.csv", at, 90, base, eff * half)
                    at += 95
                    timed = None
                    if anomalies and b == 9 and timer == "NONE" and r == 1 and n == 1:
                        timed = 90 if kind == "CAP141" else 20
                    presentmon(f"B{b:02d}_{reg}_{timer}_{kind}_{n}{sfx}.csv", at, 90, base, eff * half, timed)
            if anomalies and b == 1 and timer == "NONE" and r == 1:
                with open(os.path.join(caps, f"B01_{reg}_NONE_CAP141_1-stats.csv"), "w", encoding="utf-8") as fh:
                    fh.write("Application,AvgFPS,P99\ncs2.exe,141.0,7.4\n")
            w += win + 10
        return w

    # the STOCK boot before B01: CHECK, X0 with CS2 in the scene, the two test windows
    check(t + 180, t, "STOCK")
    if x0 is not None:
        st = name_stamp(t + 300)
        lines = [f"label cs2, utc {o(t + 330)}"]
        if x0 == "none":
            lines += [f"current timer resolution {COARSEST_HNS} hns", "no outstanding timer request in this window"]
        else:
            lines += [f"current timer resolution {x0} hns",
                      f"request {x0} hns ({int(x0) / 10000:g} ms), pid 4242, cs2.exe, \\Device\\HarddiskVolume3\\"
                      "SteamLibrary\\steamapps\\common\\Counter-Strike Global Offensive\\game\\bin\\win64\\cs2.exe"]
        with open(os.path.join(logs, "requesters", f"cs2_{st}.txt"), "w", encoding="utf-8-sig", newline="") as fh:
            fh.write("\r\n".join(lines) + "\r\n")
        with open(os.path.join(logs, "requesters", f"cs2_{st}.html"), "w", encoding="utf-8") as fh:
            fh.write("<html>powercfg /energy</html>\n")
    timer_log("NONE", t + 400, 30, lambda i: COARSEST_HNS)
    control(t + 460, 14.39)
    t += 900

    extras_order = {1: ("NONE", "0.500", "0.5146"), 2: ("0.500", "0.5146", "NONE"), 3: ("0.5146", "NONE", "0.500")}
    for b in boots:
        if dst_boot and b == dst_boot:                # the change falls in the night break after B12
            z["local"], z["shift"] = 2 * 3600, shift_s - 3600
            t += 8 * 3600 + 7
        reg = KIT_SCHEDULE[b - 1]
        avg = 0.031 if reg == "KEY" else 14.41
        reg_rows.append([o(t - 120), reg, regtext[reg], "b"])
        if anomalies and b == 4:                      # control wrong, boot repeated before any step
            check(t + 180, t, reg)
            control(t + 240, 0.031)
            reg_rows.append([o(t + 400), reg, regtext[reg], "b"])
            t += 600
        if anomalies and b == 10:                     # control failed, step 1 captured anyway, renamed _FAILALL
            check(t + 180, t, reg)
            control(t + 240, 4.8)
            w = steps(t + 600, b, reg, [("NONE", 1)], fail=True)
            reg_rows.append([o(w + 60), reg, regtext[reg], "b"])
            t = w + 180
        check(t + 180, t, reg)
        control(t + 240, avg)
        plan = list(KIT_STEPS)
        if anomalies and b == 2:                      # rep 0 = the failed first try of step 2
            plan = [("NONE", 1), ("0.500", 0), ("0.500", 1)] + list(KIT_STEPS[2:])
        if anomalies and b == redo_boot:              # -2 = the failed first try of step 4 (0.5146_2)
            plan = list(KIT_STEPS[:3]) + [("0.5146", -2)] + list(KIT_STEPS[3:])
        w = steps(t + 600, b, reg, plan)
        if b <= 3:
            for timer in extras_order[b]:
                timer_log(tags[timer], w, 900, lambda i, timer=timer: KIT_TIMER[timer][1] or 10000)
                files = [(f"LAT_{n}.etl", 10 + 65 * n) for n in range(1, EXTRA_N["LAT"] + 1)]
                files += [("OSLTT_CAP141_1.csv", 640), ("OSLTT_UNCAP_1.csv", 880)]
                for kind, end in files:
                    p = os.path.join(caps, f"B{b:02d}_{reg}_{timer}_{kind}")
                    with open(p, "w", encoding="utf-8") as fh:
                        fh.write("click,latency_ms\n1,23.4\n")
                    os.utime(p, (w + end + z["shift"], w + end + z["shift"]))
                w += 910
        t = w + 900
    reg_rows.append([o(t - 120), "STOCK", regtext["STOCK"], "b"])
    check(t + 180, t, "STOCK")
    with open(os.path.join(logs, "registry_log.csv"), "w", encoding="utf-8-sig", newline="") as fh:
        csv.writer(fh, lineterminator="\r\n").writerows([["utc", "scenario", "written", "before"]] + reg_rows)
    with open(os.path.join(logs, "check_log.csv"), "w", encoding="utf-8-sig", newline="") as fh:
        csv.writer(fh, lineterminator="\r\n").writerows(
            [["utc", "scenario", "registry", "last_boot_utc", "boot_type", "timer_current_hns"]] + chk_rows)
    with open(os.path.join(caps, "PUT_CAPTURES_HERE.txt"), "w", encoding="utf-8") as fh:
        fh.write("readme\n")
    with open(os.path.join(logs, "alchemy_scene.cfg"), "w", encoding="utf-8") as fh:
        fh.write("setpos 0 0 0;setang 0 0 0\n")


def selftest():
    ok = True

    def check(label, cond):
        nonlocal ok
        ok &= bool(cond)
        print(f"  [{'ok ' if cond else 'FAIL'}] {label}")

    check("p99 type 7 on 1..100 is 99.01", abs(pct(list(range(1, 101)), 99) - 99.01) < 1e-9)
    check("p50 of 4 values interpolates", pct([1, 2, 3, 4], 50) == 2.5)
    m, _ = frame_metrics([7.0] * 990 + [20.0] * 10)
    check("p99 with 1 percent at 20 ms lands between", 7.0 < m["frametime_p99"] <= 20.0)
    check("fps_1pct_low = 1000 / p99", abs(m["fps_1pct_low"] - 1000 / m["frametime_p99"]) < 1e-9)
    check("stutter counts frames over 2x median", m["stutter_count"] == 10)
    check("fewer than 100 frames refused", frame_metrics([7.0] * 50)[0] is None)

    with tempfile.TemporaryDirectory() as root:
        kat = os.path.join(root, "capture")
        bench = os.path.join(kat, "output", "06_benchmark")
        os.makedirs(os.path.join(bench, "game"))
        os.makedirs(os.path.join(bench, "sleep"))
        os.makedirs(os.path.join(kat, "forms"))
        with open(os.path.join(kat, "forms", "study_config.json"), "w", encoding="utf-8") as fh:
            json.dump({"game_workloads": [{"id": "cs2_capped", "process": "cs2"}]}, fh)
        with open(os.path.join(bench, "game", "g1.csv"), "w", encoding="utf-8", newline="") as fh:
            fh.write("Application,ProcessID,MsBetweenPresents\n")
            for i in range(1000):
                fh.write(f"cs2.exe,1,{7.09 if i % 100 else 15.0}\n")
            fh.write("explorer.exe,2,100.0\n")
        with open(os.path.join(bench, "game", "g2.csv"), "w", encoding="utf-8") as fh:
            fh.write("Application,MsBetweenPresents\ncs2.exe,7\n")
        with open(os.path.join(bench, "game", "g2.metrics.json"), "w", encoding="utf-8") as fh:
            json.dump({"frametime_p99": 8.5, "frametime_mean": 7.1, "dpc_max_us": 200}, fh)
        with open(os.path.join(bench, "sleep", "s1.txt"), "w", encoding="utf-8") as fh:
            fh.write("Resolution: 0.5000ms, Sleep(n=1) slept 1.4968ms (delta: 0.4968)\n\n"
                     "Results from 199 samples\nMax: 0.5100\nAvg: 0.4968\nMin: 0.4900\nSTDEV: 0.0040\n")
        head = ["run_id", "kind", "block_id", "state", "workload", "granted_hns", "positive_control_passed",
                "revert_verified", "raw_file", "raw_files", "measured_value", "samples_n", "rejected",
                "rejection_reason", "hypervisor_present", "run_index", "window_start_utc"]
        conds = [
            ["b01_S1.r5070_cs2_capped_1", "capture", "block01", "S1.r5070", "cs2_capped", "5070", "true", "true",
             "capture/output/06_benchmark/game/g1.csv", "capture/output/06_benchmark/game/g1.csv",
             "", "", "false", "", "True", "3", "2000-01-01T20:00:00Z"],
            ["b01_S1.r5000_cs2_capped_1", "capture", "block01", "S1.r5000", "cs2_capped", "5000", "true", "true",
             "capture/output/06_benchmark/game/g2.csv", "capture/output/06_benchmark/game/g2.csv",
             "", "", "false", "", "True", "2", "2000-01-01T20:01:00Z"],
            ["b01_S1.r5000_sleep_1", "measuresleep", "block01", "S1.r5000", "MeasureSleep", "5000", "true", "true",
             "capture/output/06_benchmark/sleep/s1.txt", "", "", "", "false", "", "True", "2",
             "2000-01-01T19:59:00Z"],
            ["b01_S1.none_cs2_capped_1", "capture", "block01", "S1.none", "cs2_capped", "10000", "false", "true",
             "", "", "", "", "true", "granted in window 10000/156250, expected 10000", "True", "1",
             "2000-01-01T19:58:00Z"],
            ["b01_S1.none_cs2_capped_1_r2", "capture", "block01", "S1.none", "cs2_capped", "10000", "true", "true",
             "", "", "", "", "false", "", "True", "1", "2000-01-01T19:58:30Z"],
            ["b01_S1.none_etw_1", "exploratory", "block01", "S1.none", "etw", "", "true", "true",
             "", "", "", "", "false", "", "True", "1", "2000-01-01T20:05:00Z"],
        ]
        with open(os.path.join(bench, "conditions.csv"), "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(head)
            w.writerows(conds)
        with open(os.path.join(bench, "rejections.csv"), "w", encoding="utf-8", newline="") as fh:
            fh.write("run_id,rejection_reason,logged_utc\nb01_S1.r5000_cs2_capped_1,operator stopped,x\n")
        rc = build(root, quiet=True)
        out = read_csv(os.path.join(kat, "forms", "RUN_LOG.csv"))
        with open(os.path.join(bench, "run_log_build.json"), encoding="utf-8") as fh:
            rep = json.load(fh)
        check("builder exit 0", rc == 0)
        g1 = [r for r in out if r["run_id"] == "b01_S1.r5070_cs2_capped_1"]
        check("capture run gives 4 metric rows", sorted(r["metric"] for r in g1) == sorted(GAME_METRICS))
        p99 = float(next(r["value"] for r in g1 if r["metric"] == "frametime_p99"))
        check("other processes are filtered out of the capture", p99 < 100)
        check("samples_n counts the game's frames only", g1[0]["samples_n"] == "1000")
        g2 = [r for r in out if r["run_id"] == "b01_S1.r5000_cs2_capped_1"]
        check("sidecar metrics win, including extra ones", {r["metric"] for r in g2} == {"frametime_p99", "frametime_mean", "dpc_max_us"})
        check("later rejection marks every row of the run", all(r["rejected"] == "true" and "operator stopped" in r["rejection_reason"] for r in g2))
        s = [r for r in out if r["metric"] == "sleep1_delta_ms"]
        check("MeasureSleep Avg read from the raw file", len(s) == 1 and float(s[0]["value"]) == 0.4968)
        check("MeasureSleep samples_n from 'Results from'", s[0]["samples_n"] == "199")
        check("exploratory runs never enter RUN_LOG", not any(r["run_id"].endswith("etw_1") for r in out))
        check("a valid run without a file is reported missing", any(m["run_id"] == "b01_S1.none_cs2_capped_1_r2" for m in rep["missing_metrics"]))
        check("a rejected run without a file is not reported missing", not any(m["run_id"] == "b01_S1.none_cs2_capped_1" for m in rep["missing_metrics"]))
        check("header is the 39 RUN_LOG columns", list(out[0].keys()) == RUN_LOG_COLUMNS)
        check("hypervisor_present normalised to lower case", g1[0]["hypervisor_present"] == "true")
        check("state described", g1[0]["state_description"].startswith("key"))

    # ---- kit mode (Desktop\timer_kit), protocol_addendum.md rules
    print("  kit mode, units:")
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "s.txt")
        with open(p, "wb") as fh:
            fh.write(("build 26300.9457, VBS status 2 (2 = running), hypervisor True\r\n"
                      "Results from 199 samples\r\nAvg: 0.0312\r\n").encode("utf-16"))
        text = read_text(p)
        check("UTF-16 SLEEP_CHECK file (Tee-Object, PowerShell 5.1): Avg and samples read",
              sleep_avg(text) == (0.0312, "199"))
        check("its first line gives build, VBS status and hypervisor",
              sleep_env(text) == {"build": "26300.9457", "vbs": "2", "hypervisor": "true"})
        check("an unknown VBS line is read as such",
              sleep_env("build 26300.9457, VBS status unknown (2 = running), hypervisor unknown")
              == {"build": "26300.9457", "vbs": "unknown", "hypervisor": ""})
        check("positive control lines are strict: KEY 0.99 pass, 1.0 fail; STOCK 10.01 pass, 10.0 fail",
              pc_pass("KEY", 0.99) and not pc_pass("KEY", 1.0) and pc_pass("STOCK", 10.01)
              and not pc_pass("SHAM", 10.0) and not pc_pass("STOCK", 4.8))
        check("timer tags: 0p5, 0p500 and 0p5146 map to the steps, 0p25 is custom, NONE is none",
              timer_label("0p5") == ("0.500", 5000) and timer_label("0p500") == ("0.500", 5000)
              and timer_label("0p5146") == ("0.5146", 5146) and timer_label("0p25") == ("custom_2500", 2500)
              and timer_label("NONE") == ("NONE", None))
        p = os.path.join(d, "v2.csv")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("Application,ProcessID,CPUStartTime,FrameTime\n" + "".join(f"cs2.exe,1,{i * 7.0},7.0\n" for i in range(200)))
        pm, err = presentmon_read(p, KIT_PROCESS, strict=True)
        check("PresentMon 2.x FrameTime only: refused by default, the reason names --v1_metrics and --accept-frametime",
              pm is None and (err or "").startswith(FRAMETIME_REFUSED) and "--v1_metrics" in err and "--accept-frametime" in err)
        pm, _ = presentmon_read(p, KIT_PROCESS, strict=True, allow_frametime=True)
        check("allowed explicitly, FrameTime is read; CPUStartTime in ms recognised from the frametimes",
              pm["column"] == "FrameTime" and pm["time_unit"] == "ms" and abs(pm["span_s"] - 1.393) < 1e-9)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("Application,ProcessID,CPUStartTime,FrameTime,MsBetweenPresents\n"
                     + "".join(f"cs2.exe,1,{i * 7.0},9.0,7.0\n" for i in range(200)))
        pm, _ = presentmon_read(p, KIT_PROCESS, strict=True)
        check("both columns present: MsBetweenPresents is used, never FrameTime",
              pm["column"] == "MsBetweenPresents" and set(pm["times"]) == {7.0})
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("Application,ProcessID,CPUStartTime,FrameTime\n" + "".join(f"cs2.exe,1,{i * 0.007},7.0\n" for i in range(200)))
        pm, _ = presentmon_read(p, KIT_PROCESS, strict=True, allow_frametime=True)
        check("the same capture with CPUStartTime in seconds gives the same span",
              pm["time_unit"] == "s" and abs(pm["span_s"] - 1.393) < 1e-9)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("Application,ProcessID,Foo\ncs2.exe,1,7\n")
        _, err = presentmon_read(p, KIT_PROCESS, strict=True)
        check("neither frame column: the problem names the columns found", "columns found: Application, ProcessID, Foo" in (err or ""))
        check("capture names: _FAIL, _FAIL2 and _FAILALL kept as failures, a -stats.csv is not a capture",
              CAPTURE_RX.match("B02_STOCK_0.500_CAP141_1_FAIL.csv").group(6) == "_FAIL"
              and CAPTURE_RX.match("B02_STOCK_0.500_CAP141_1_FAIL2.csv") is not None
              and CAPTURE_RX.match("B02_STOCK_0.500_CAP141_1_FAILALL.csv").group(6) == "_FAILALL"
              and CAPTURE_RX.match("B01_KEY_NONE_CAP141_1-stats.csv") is None
              and CAPTURE_RX.match("B01_KEY_0.5146_LAT_1.etl").group(4) == "LAT")
        check("passes (amendment 15/10): n 1-4 pass 1, 5-8 pass 2, 9 outside; LAT 1-5; OSLTT 1 only",
              [pass_of("CAP141", n) for n in (1, 4, 5, 8, 9, 0)] == [1, 1, 2, 2, 0, 0]
              and pass_of("LAT", 5) == 1 and pass_of("LAT", 6) == 0 and pass_of("OSLTT_UNCAP", 2) == 0)

    print("  kit mode, synthetic 18 boots -> RUN_LOG.csv -> analyze_runs.py with the frozen protocol:")
    here = os.path.dirname(os.path.abspath(__file__))
    frozen = os.path.join(here, "..", "capture", "forms", "protocol.json")
    ana = os.path.join(here, "analyze_runs.py")

    def kit_build(d, name, from_kit=None, perturb=None, **kw):
        kit, root = os.path.join(d, name), os.path.join(d, name + "_root")
        if from_kit:
            shutil.copytree(from_kit, kit)           # copy2: file times kept
        else:
            make_synthetic_kit(kit, **kw)
        if perturb:
            perturb(kit)
        os.makedirs(os.path.join(root, "capture", "forms"))
        if os.path.exists(frozen):
            shutil.copy2(frozen, os.path.join(root, "capture", "forms", "protocol.json"))
        rc = build_kit(kit, root, quiet=True)
        log = os.path.join(root, "capture", "forms", "RUN_LOG.csv")
        with open(os.path.join(root, "capture", "output", "06_benchmark", "run_log_build.json"), encoding="utf-8") as fh:
            rp = json.load(fh)
        by = defaultdict(list)
        for r in read_csv(log):
            by[r["run_id"]].append(r)
        return rc, log, rp, by

    def analyze(d, log, tag, workload, base, sham, ref=None):
        a = [sys.executable, "-I", "-B", ana, log, "--protocol", frozen, "--workload", workload, "--baseline", base,
             "--sham", sham, "--out", os.path.join(d, f"{tag}_{workload}.csv"),
             "--manifest", os.path.join(d, f"{tag}_{workload}_manifest.json"),
             "--errors", os.path.join(d, f"{tag}_{workload}_errors.json")]
        if ref:
            a += ["--sham-ref", ref]
        res = subprocess.run(a, capture_output=True, text=True, encoding="utf-8")
        out = os.path.join(d, f"{tag}_{workload}.csv")
        return res, (read_csv(out) if res.returncode == 0 and os.path.exists(out) else [])

    with tempfile.TemporaryDirectory() as d:
        rc, log, rep, by = kit_build(d, "kit")
        out = [r for rs in by.values() for r in rs]
        check("kit build exit 0", rc == 0)
        check("file times 3 h off are found and lined up (-3.00 h)", rep["capture_clock_shift_h"] == -3.0)
        check("daylight saving change from B13: those boots line up at -2.00 h, file stamps at local +2 h",
              sum("-2.00 h" in x for x in rep["notes"]) == 6 and rep["local_minus_utc_h"] == [2.0, 3.0])
        check("864 captures + 26 failed (three passes redone _FAILALL, two captures redone _FAIL), all covered, "
              "none void, every boot placed by its file times",
              rep["captures_covered_at_shift"] == "890 of 890" and not rep["void_runs"] and rep["counts"]["captures_fail"] == 26
              and all(v["mode"] == "file times" for v in rep["mapping"].values()))
        check("none accepts the X0 value: cs2.exe 10000 from LOGS/requesters, self requests yes",
              rep["game_own_request_hns"] == 10000 and rep["game_own_request_source"].startswith("X0 ")
              and by["B01_KEY_NONE_CAP141_1"][0]["workload_self_requests"] == "yes" and rep["x0"]["other_requests"] == [])
        r = by["B01_KEY_0.5146_CAP141_6"][0]
        check("names map to state, workload, block, run_index (boot, step 4, 2nd of its pass), granted, requested",
              (r["state"], r["workload"], r["block_id"], r["run_index"], r["granted_hns"], r["requested_hns"])
              == ("S1.r5146", "cs2_static_cap141", "block01", "142", "5146", "5146"))
        check("os_build, vbs_state and hypervisor_present come from the SLEEP_CHECK first line",
              (r["os_build"], r["vbs_state"], r["hypervisor_present"], r["machine_id"])
              == ("26300.9457", "enabled_running", "true", "i5-10400F_26300.9457_VBSon" if os.path.exists(frozen) else ""))
        check("B17 KEY UNCAP: S1.r5000 in block06", by["B17_KEY_0.500_UNCAP_8"][0]["state"] == "S1.r5000"
              and by["B17_KEY_0.500_UNCAP_8"][0]["block_id"] == "block06")
        f = by["B02_STOCK_0.500_CAP141_1_FAILALL"]
        check("_FAIL capture kept, rejected, with the reason", f and f[0]["rejected"] == "true" and "_FAIL" in f[0]["rejection_reason"])
        check("its redo is a valid run of the same step", by["B02_STOCK_0.500_CAP141_1"][0]["rejected"] == "false")
        f6 = by["B06_KEY_NONE_CAP141_3_FAIL"]
        u6 = by["B06_KEY_NONE_UNCAP_2_FAIL"]
        check("two captures redone inside one window: both _FAIL files rejected, the redos valid on the same log",
              f6 and f6[0]["rejected"] == "true" and by["B06_KEY_NONE_CAP141_3"][0]["rejected"] == "false"
              and u6 and u6[0]["rejected"] == "true" and by["B06_KEY_NONE_UNCAP_2"][0]["rejected"] == "false"
              and by["B06_KEY_NONE_CAP141_3"][0]["timestamp_utc"] == f6[0]["timestamp_utc"]
              == u6[0]["timestamp_utc"] == by["B06_KEY_NONE_CAP141_1"][0]["timestamp_utc"]
              and rep["mapping"]["B06"]["mode"] == "file times")
        n5 = by["B05_SHAM_NONE_CAP141_1"][0]
        check("156250 from Alt+Tab in a NONE window (3 at the start, 3 more in B05): granted stays 10000, noted",
              n5["granted_hns"] == "10000" and n5["rejected"] == "false" and "156250 x6" in n5["operator_notes"])
        b7 = by["B07_SHAM_0.5146_CAP141_1"][0]
        check("wrong granted value (5000 x10 in a 0.5146 window): rejected, reason names it",
              b7["rejected"] == "true" and "5000 x10" in b7["rejection_reason"])
        check("the whole step fails (addendum: every sample of the step's log), its UNCAP too",
              by["B07_SHAM_0.5146_UNCAP_1"][0]["rejected"] == "true")
        check("B11 0.5146 pass redone by file times: the _FAILALL files rejected, the redo valid on the later window",
              by["B11_STOCK_0.5146_CAP141_5_FAILALL"][0]["rejected"] == "true"
              and by["B11_STOCK_0.5146_CAP141_5"][0]["rejected"] == "false"
              and by["B11_STOCK_0.5146_CAP141_5"][0]["timestamp_utc"] > by["B11_STOCK_0.5146_CAP141_5_FAILALL"][0]["timestamp_utc"]
              > by["B11_STOCK_0.5146_CAP141_1"][0]["timestamp_utc"])
        f9 = by["B09_STOCK_NONE_CAP141_1"][0]
        check("a full capture with TimeInSeconds: span read in seconds, valid, every frame counted",
              f9["rejected"] == "false" and rep["time_columns"] == {"TimeInSeconds in s": 2}
              and int(f9["samples_n"]) > 12000)
        u9 = by["B09_STOCK_NONE_UNCAP_1"][0]
        check("a capture stopped after 20 s of 90: rejected with its span",
              u9["rejected"] == "true" and "capture spans 20.0 s, the protocol's is 90 s" in u9["rejection_reason"])
        f10 = by["B10_SHAM_NONE_CAP141_1_FAILALL"][0]
        check("B10 first boot: control Avg 4.8 ms in SHAM fails, its captures rejected with that reason",
              f10["rejected"] == "true" and "positive control failed: Avg 4.8 ms in SHAM" in f10["rejection_reason"]
              and f10["positive_control_passed"] == "false")
        check("B10 repeated boot: its runs are valid, the failed control is a rejected SLEEPCHECK row",
              by["B10_SHAM_NONE_CAP141_1"][0]["rejected"] == "false"
              and by["B10_SHAM_0.5146_SLEEPCHECK_attempt1"][0]["rejected"] == "true"
              and by["B10_SHAM_0.5146_SLEEPCHECK_attempt2"][0]["rejected"] == "false"
              and rep["boots"]["B10"]["valid"] and len(rep["boots"]["B10"]["attempts"]) == 2)
        check("positive control per boot: 18 valid, KEY 0.031 ms, STOCK 14.41 ms",
              rep["counts"]["boots_valid"] == 18 and rep["boots"]["B01"]["attempts"][0]["pc_avg_ms"] == [0.031]
              and rep["boots"]["B02"]["attempts"][0]["pc_avg_ms"] == [14.41])
        check("B04's first boot (no capture), the STOCK boot before B01 and the one after B18 are listed apart",
              len(rep["boot_instances_without_captures"]) == 3 and len(rep["unattributed_sleep_files"]) == 2
              and len(rep["unattributed_timer_logs"]) == 3)
        hold = by["B03_SHAM_0.500_CAP141_5"][0]
        check("revert derived: a held window is released when a later reading is coarser",
              all(x["revert_verified"] == "true" for rs in by.values() for x in rs if x["rejected"] == "false")
              and "revert: timer_NONE_" in hold["operator_notes"] and "coarser than 5000" in hold["operator_notes"])
        s = by["B06_KEY_0.5146_SLEEPCHECK"]
        check("SLEEP_CHECK written as sleep1_delta_ms, MeasureSleep, S1.r5146",
              s and s[0]["metric"] == "sleep1_delta_ms" and s[0]["workload"] == "MeasureSleep" and s[0]["state"] == "S1.r5146")
        check("LAT (5 per window) and OSLTT checked, none missing, never in RUN_LOG", len(rep["extras"]) == 63
              and rep["missing_extras"] == [] and not any("LAT" in k or "OSLTT" in k for k in by))
        check("unrecognised files listed: the readme and the -stats.csv",
              {"CAPTURES/PUT_CAPTURES_HERE.txt", "CAPTURES/B01_KEY_NONE_CAP141_1-stats.csv"} <= set(rep["unrecognised_files"]))
        check("other processes are not frames of the game", all(float(x["value"]) < 100 for x in out if x["metric"] == "frametime_p99"))
        check("no capture missing", rep["missing_captures"] == [])
        check("final CHECK after B18 reported", rep.get("final_check", "").endswith(")") and "STOCK" in rep["final_check"])
        vr, vu = rep["valid_runs"]["cs2_static_cap141"], rep["valid_runs"]["cs2_static_uncap"]
        check("valid runs per state: 48 in 6 blocks; 44 for S0p.r5146 (B07's pass, both workloads), "
              "47 for S0.none UNCAP (B09)",
              vr["S0p.r5146"] == {"runs": 44, "blocks": 6} and vu["S0p.r5146"] == {"runs": 44, "blocks": 6}
              and vu["S0.none"] == {"runs": 47, "blocks": 6}
              and all(v == {"runs": 48, "blocks": 6} for st, v in vr.items() if st != "S0p.r5146") and len(vr) == 9
              and all(v == {"runs": 48, "blocks": 6} for st, v in vu.items() if st not in ("S0.none", "S0p.r5146"))
              and len(vu) == 9)
        check("every rejected row carries a reason", all(x["rejection_reason"] for x in out if x["rejected"] == "true"))
        check("header is the 39 RUN_LOG columns", list(read_csv(log)[0].keys()) == RUN_LOG_COLUMNS)
        print(f"        rejected runs, kept with their reason: {len(rep['rejected'])}")
        for x in rep["rejected"]:
            print(f"          {x['run_id']}: {x['why'][:110]}")
        if os.path.exists(ana) and os.path.exists(frozen):
            w = "cs2_static_cap141"
            res, rows = analyze(d, log, "A", w, "S0.none", "S0p.none")
            prim = [x for x in rows if x["primary_contrast"] == "yes"]
            m = re.search(r"\((\d+) rows, (\d+) excluded\)", res.stdout)
            check("2.5 call A: exit 0, exactly one PRIMARY row, S1.r5146 vs S0.none on frametime_p99",
                  res.returncode == 0 and "PRIMARY CONTRAST" in res.stdout and len(prim) == 1
                  and (prim[0]["state"], prim[0]["baseline"], prim[0]["metric"]) == ("S1.r5146", "S0.none", "frametime_p99"))
            check("the rejected rows are excluded before the gates", bool(m) and int(m.group(2)) > 0)
            if prim:
                x = prim[0]
                print(f"        PRIMARY row: {x['state']} vs {x['baseline']}, {x['metric']}, {x['blocks']} blocks, "
                      f"paired delta [{x['delta_lo']}, {x['delta_hi']}], estimation {x['verdict_estimation']}, "
                      f"equivalence {x['verdict_equivalence']} (synthetic data)")
            if res.returncode:
                print(res.stdout[-3000:])
            res, rows = analyze(d, log, "B", w, "S0.r5146", "S0p.r5146")
            check("2.5 call B: exit 0, no primary row", res.returncode == 0 and rows and
                  not any(x["primary_contrast"] == "yes" for x in rows))
            res, rows = analyze(d, log, "C", w, "S1.r5146", "S0p.r5146", "S0.r5146")
            check("2.5 call C (--sham-ref): exit 0, no primary row", res.returncode == 0 and rows and
                  not any(x["primary_contrast"] == "yes" for x in rows))
            res, rows = analyze(d, log, "A", "cs2_static_uncap", "S0.none", "S0p.none")
            check("2.5 call A on cs2_static_uncap: exit 0, primary not in this invocation",
                  res.returncode == 0 and "NOT IN THIS INVOCATION" in res.stdout)
            bad = os.path.join(d, "RUN_LOG_boot_as_block.csv")
            rows = read_csv(log)
            for x in rows:
                x["block_id"] = "boot" + x["run_id"][1:3]
            with open(bad, "w", encoding="utf-8", newline="") as fh:
                wr = csv.DictWriter(fh, fieldnames=RUN_LOG_COLUMNS)
                wr.writeheader()
                wr.writerows(rows)
            res, _ = analyze(d, bad, "X", w, "S0.none", "S0p.none")
            errs = os.path.join(d, f"X_{w}_errors.json")
            gates = set()
            if os.path.exists(errs):
                with open(errs, encoding="utf-8") as fh:
                    gates = {g["gate"] for g in json.load(fh)["findings"]}
            check("boot used as block_id: no pairing, exit 2 with the pairing gate, no report",
                  res.returncode == 2 and "pairing" in gates and not os.path.exists(os.path.join(d, f"X_{w}.csv")))
        else:
            print("  [skip] analyze_runs.py or the frozen protocol not found next to this script")

        # file times that cannot be trusted: B08's capture times 3 h off from the rest (a zip of
        # local times unpacked on a UTC machine), B11's (the 0.5146 redo) all lost (one time for all)
        def damage(k):
            for f in os.listdir(os.path.join(k, "CAPTURES")):
                p = os.path.join(k, "CAPTURES", f)
                if f.startswith("B08_"):
                    os.utime(p, (os.path.getmtime(p) + 3 * 3600, os.path.getmtime(p) + 3 * 3600))
                elif f.startswith("B11_") or f.startswith("B06_"):
                    os.utime(p, (1760400000, 1760400000))
        rc2, log2, rep2, by2 = kit_build(d, "kit_damaged", from_kit=os.path.join(d, "kit"), perturb=damage)
        m2 = rep2["mapping"]
        check("B08 (+3 h), B11 and B06 (times lost) fail the file-time check and are mapped by sequence, and say why",
              all(m2[b]["mode"] == "sequence" and m2[b]["why"] for b in ("B06", "B08", "B11")))
        print(f"        mapped by sequence: {', '.join(k for k, v in m2.items() if v['mode'] == 'sequence')}")
        check("the RUN_LOG is identical, row for row and column for column, to the clean build",
              rc2 == 0 and read_csv(log2) == read_csv(log))

        def misplaced(k):
            for f in os.listdir(os.path.join(k, "CAPTURES")):
                p = os.path.join(k, "CAPTURES", f)
                if f.startswith("B08_"):
                    os.remove(p)                      # B08 (KEY) returned no capture
                elif f.startswith("B06_"):           # B06 (KEY) lands exactly on B08's windows
                    os.utime(p, (os.path.getmtime(p) + 2 * 3300, os.path.getmtime(p) + 2 * 3300))
        rc4, log4, rep4, by4 = kit_build(d, "kit_misplaced", from_kit=os.path.join(d, "kit"), perturb=misplaced)
        clean06 = [r for r in read_csv(log) if r["run_id"].startswith("B06_")]
        check("times that land on another boot of the same scenario with no captures (B06 on B08) are caught by "
              "the boot order: sequence mapping, B06 rows as in the clean build",
              rep4["mapping"]["B06"]["mode"] == "sequence"
              and [r for r in read_csv(log4) if r["run_id"].startswith("B06_")] == clean06)

        def ambiguous(k):
            damage(k)
            for f in os.listdir(os.path.join(k, "CAPTURES")):
                if f.startswith("B11_") and "_FAIL" in f:
                    os.remove(os.path.join(k, "CAPTURES", f))
        rc3, log3, rep3, by3 = kit_build(d, "kit_ambiguous", from_kit=os.path.join(d, "kit"), perturb=ambiguous)
        flagged = {x["run_id"] for x in rep3["void_runs"] if x["why"].startswith("manual review")}
        check("a redo whose _FAILALL files are gone (3 TIMER_0.5146 logs for 2 steps) is left for manual review, "
              "never assigned; the other B11 steps still map",
              flagged == {f"B11_STOCK_0.5146_{k}_{n}" for k in ("CAP141", "UNCAP") for n in range(1, 9)}
              and not any(k.startswith("B11_STOCK_0.5146_CAP") or k.startswith("B11_STOCK_0.5146_UNC") for k in by3)
              and by3["B11_STOCK_0.500_CAP141_5"][0]["rejected"] == "false" and rep3["manual_review"])

    print("  kit mode, variants on 3 boots:")
    with tempfile.TemporaryDirectory() as d:
        rc, _, rep, by = kit_build(d, "nox0", boots=range(1, 4), dst_boot=None, x0=None, anomalies=False)
        check("no X0 file: none falls back to the most frequent NONE value (10000) and says so",
              rc == 0 and rep["game_own_request_hns"] == 10000 and "no X0" in rep["game_own_request_source"]
              and any("no X0 file" in p for p in rep["problems"]) and by["B01_KEY_NONE_CAP141_1"][0]["rejected"] == "false")
        rc, _, rep, by = kit_build(d, "x0none", boots=range(1, 4), dst_boot=None, x0="none", anomalies=False)
        n = by["B01_KEY_NONE_CAP141_1"][0]
        check("X0 without a cs2.exe request: none accepts only 156250, a NONE capture at 10000 is rejected",
              rep["game_own_request_hns"] is None and n["rejected"] == "true" and "allows 156250" in n["rejection_reason"]
              and n["workload_self_requests"] == "no")
        rc, _, rep, by = kit_build(d, "revert", boots=range(1, 5), dst_boot=None, anomalies=False, revert_fail_boot=4)
        r5 = by["B04_STOCK_0.500_CAP141_5"][0]
        r1 = by["B04_STOCK_0.500_CAP141_1"][0]
        check("a window never seen released: revert_verified false, the run rejected with the evidence",
              r5["revert_verified"] == "false" and r5["rejected"] == "true" and "revert not verified" in r5["rejection_reason"]
              and r1["revert_verified"] == "true" and by["B04_STOCK_NONE_CAP141_5"][0]["rejected"] == "true")

    print("  kit mode, FrameTime instead of MsBetweenPresents (protocol.json one_pct_low_definition):")
    with tempfile.TemporaryDirectory() as d:
        kit, root = os.path.join(d, "ft"), os.path.join(d, "ft_root")
        make_synthetic_kit(kit, boots=range(1, 4), dst_boot=None, anomalies=False)
        changed = []
        cdir = os.path.join(kit, "CAPTURES")
        for name in sorted(os.listdir(cdir)):
            m = CAPTURE_RX.match(name)
            if m and int(m.group(1)) == 2 and m.group(4).upper() in KIT_KINDS:
                p = os.path.join(cdir, name)
                st = os.stat(p)
                with open(p, encoding="utf-8", newline="") as fh:
                    t = fh.read()
                with open(p, "w", encoding="utf-8", newline="") as fh:
                    fh.write(t.replace("MsBetweenPresents", "FrameTime", 1))
                os.utime(p, (st.st_atime, st.st_mtime))
                changed.append(os.path.splitext(name)[0])
        os.makedirs(os.path.join(root, "capture", "forms"))
        if os.path.exists(frozen):
            shutil.copy2(frozen, os.path.join(root, "capture", "forms", "protocol.json"))
        log = os.path.join(root, "capture", "forms", "RUN_LOG.csv")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = build_kit(kit, root, quiet=True)
        check("FrameTime-only captures (B02) refuse the build by default: exit 5, no RUN_LOG, the message names "
              "--v1_metrics and --accept-frametime",
              len(changed) == 48 and rc == 5 and not os.path.exists(log)
              and "--v1_metrics" in buf.getvalue() and "--accept-frametime" in buf.getvalue())
        rc = build_kit(kit, root, quiet=True, accept_frametime=True)
        rows = read_csv(log) if os.path.exists(log) else []
        with open(os.path.join(root, "capture", "output", "06_benchmark", "run_log_build.json"), encoding="utf-8") as fh:
            rp = json.load(fh)
        ft = [r for r in rows if r["run_id"] in changed]
        ms = [r for r in rows if r["workload"] != "MeasureSleep" and r["run_id"] not in changed]
        check("with --accept-frametime: every row from a FrameTime capture carries the deviation, no other row does, "
              "and run_log_build.json lists it under protocol_deviations",
              rc == 0 and len({r["run_id"] for r in ft}) == 48 and all(FRAMETIME_DEVIATION in r["operator_notes"] for r in ft)
              and ms and not any("PROTOCOL DEVIATION" in r["operator_notes"] for r in ms)
              and len(rp["protocol_deviations"]) == 1 and "48 captures" in rp["protocol_deviations"][0]
              and "frames" in rp["rules"] and "capture_length" in rp["rules"])
    print()
    print("SELFTEST:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", help="the project root folder")
    ap.add_argument("--kit", help="the timer_kit folder with CAPTURES and LOGS")
    ap.add_argument("--process", default=KIT_PROCESS, help="kit mode: the game's process in the captures")
    ap.add_argument("--out", help="default forms/RUN_LOG.csv")
    ap.add_argument("--accept-frametime", action="store_true",
                    help="kit mode: accept PresentMon 2.x FrameTime captures as a declared protocol deviation "
                         "(protocol.json names MsBetweenPresents). Without it they are refused")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    if not a.root:
        ap.error("--root is required")
    if a.accept_frametime and not a.kit:
        ap.error("--accept-frametime applies to --kit only")
    if a.kit:
        sys.exit(build_kit(a.kit, a.root, a.out, a.process, accept_frametime=a.accept_frametime))
    sys.exit(build(a.root, a.out))


if __name__ == "__main__":
    main()
