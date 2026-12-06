#!/usr/bin/env python3
"""
analyze_runs.py - turn a run log into defensible numbers, or refuse.

THIS TOOL IS FAIL-CLOSED.
    Any gate failure means: non-zero exit, NO report written, a machine-readable
    error log naming the exact offending rows. A tool that emits a
    valid-looking report from invalid data is worse than no tool, because the
    report is what ends up on screen.

WHAT IT ENFORCES
    1. The resampling unit is the RUN, and when a block structure is declared
       the unit is the BLOCK. Frames inside a run are autocorrelated;
       bootstrapping over frames manufactures significance.
    2. Frametime distributions are not normal. The estimand is the MEDIAN by
       default and the confidence interval is computed for the SAME estimand
       that is printed. Reporting a median next to a CI of the mean is a
       semantic mismatch and is refused.
    3. Effect size with an interval, never a p-value alone.
    4. The x axis is the GRANTED resolution. Many requested values map to one
       granted value; plotting by request invents structure.
    5. A confidence interval that contains zero means INCONCLUSIVE, never
       "no effect". "No practically significant effect" requires a declared
       SESOI and a CI lying entirely inside it. Those are different claims and
       the tool prints different words for them.
    6. One primary endpoint per question, declared before the data is seen.
       Everything else is labelled secondary or exploratory and no winner is
       selected across them.

TWO VERDICTS, DELIBERATELY SEPARATE

    The word PRIMARY is reserved for the one primary contrast. The two
    verdicts every row carries are called estimation and equivalence.

    ESTIMATION, bounded, needs no threshold:
        beneficial          interval excludes zero on the good side and
                            exceeds the sham repeatability band
        harmful             interval excludes zero on the bad side likewise
        within sham band    interval excludes zero but does not exceed the
                            sham band; unresolved instrument noise
        inconclusive        interval contains zero. Compatible with no
                            difference AND with effects up to the far endpoint.
                            This is NOT "no effect"

    EQUIVALENCE, exists only when a SESOI is declared:
        practically equivalent      whole interval inside +/-SESOI
        practically relevant        whole interval beyond +/-SESOI
        equivalence undetermined    interval straddles the boundary
        not assessed                no SESOI declared

    An effect can be simultaneously "beneficial" and "practically equivalent":
    real, directional, and smaller than anything worth acting on. Collapsing
    the two into one word destroys exactly the finding that matters. The SESOI
    is a judgement of the person who declares it, not a standard of the field,
    and the report labels it that way.

INPUT
    A long-format CSV, one row per (run, metric).
    REQUIRED columns:
        run_id, state, metric, value, granted_hns
    REQUIRED gate columns unless waived in the protocol:
        block_id, positive_control, revert_ok, build, vbs
    OPTIONAL exclusion columns, honoured when present:
        rejected, analysis_excluded, rejection_reason
    OPTIONAL workload column. When the log holds more than one workload, pick
    one with --workload: different workloads are different questions and
    legitimately carry different granted values.

STATES AND CONTRASTS
    A state is any label. The benchmark encodes <persistent>.<runtime>, for
    example S0.none, S0p.r5146, S1.r5000. Every state is compared with
    --baseline, paired by block. The sham band is the paired interval of
    --sham against --sham-ref, which defaults to the baseline. Use --sham-ref
    when the baseline is not the sham's natural partner, for example when two
    runtime conditions are compared inside the S1 boots:
        --baseline S1.r5146 --sham S0p.r5146 --sham-ref S0.r5146
    Exactly ONE contrast is primary: "primary_comparison" in the protocol,
    written "TREATMENT vs BASELINE", on the primary endpoint and the primary
    workload. An invocation that does not contain it prints no primary row and
    says so.

THE PROTOCOL WINS
    estimand, alpha, iters, seed, min_runs, the primary endpoint, the primary
    comparison and the SESOI are read from the frozen protocol. A command-line
    value is used only where the protocol is silent. A command-line value that
    CONTRADICTS the protocol is a gate failure, because that is exactly how a
    decision gets changed after the data has been seen.

USAGE
    python analyze_runs.py RUN_LOG.csv --protocol protocol.json --workload W \
        --baseline S0.none --sham S0p.none --out A.csv --manifest A.json
    python analyze_runs.py --selftest

EXIT CODES
    0  analysis produced
    2  gate failure, no report written
    3  usage error
"""

import argparse
import csv
import hashlib
import json
import math
import os
import random
import re
import statistics
import sys
from collections import defaultdict

REQUIRED = ("run_id", "state", "metric", "value", "granted_hns")
GATE_COLUMNS = ("block_id", "positive_control", "revert_ok", "build", "vbs")

# DEFECT FIXED 2026-09-15: the shipped RUN_LOG.csv used longer, more descriptive
# column names than the gate names above, so the analyzer refused every real run
# log with "gate column absent". The form is the thing a human fills in; the gate
# names are the contract. Accept both rather than make the human rename columns
# at two in the morning.
ALIASES = {
    "positive_control": ("positive_control_passed", "positive_control_ok", "pc_pass"),
    "revert_ok":        ("revert_verified", "revert_passed", "reverted"),
    "build":            ("os_build", "build_ubr", "buildubr"),
    "vbs":              ("vbs_state", "vbs_enabled"),
    "block_id":         ("boot_id", "block", "boot"),
}


def resolve_columns(header):
    """Map each gate column to the actual header name present, if any."""
    present = {h.strip(): h for h in header}
    resolved = {}
    for canon in GATE_COLUMNS:
        if canon in present:
            resolved[canon] = canon
        else:
            for alt in ALIASES.get(canon, ()):
                if alt in present:
                    resolved[canon] = alt
                    break
    return resolved


TRUTHY = {"1", "true", "yes", "y", "pass", "ok", "passed"}
FALSY = {"0", "false", "no", "n", "fail", "failed"}

# DEFECTS FIXED 2026-09-25, found while restoring the runtime conditions
# (none, 0.500 and 0.507 inside every boot) to the capture runbook:
#   - a misspelled --baseline produced a report with no comparison in it
#   - every row of the primary metric was labelled PRIMARY, so with nine states
#     there were eight "primary" results to choose from
#   - the command line silently overrode the frozen protocol, including the
#     primary endpoint and the SESOI
#   - min_blocks in the protocol was never enforced
#   - a log holding two workloads failed the granted gate with no way through
#   - a usage error exited 2, the code reserved for a gate failure
PROTOCOL_PARAMS = {"estimand": "median", "alpha": 0.05, "iters": 20000,
                   "seed": 20260810, "min_runs": 5}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"usage error: {message}", file=sys.stderr)
        sys.exit(3)


def parse_contrast(text):
    """'S1.r5146 vs S0.none' -> ('S1.r5146', 'S0.none'). Anything else -> None."""
    if not isinstance(text, str):
        return None
    m = re.fullmatch(r"\s*(\S+)\s+vs\.?\s+(\S+)\s*", text, flags=re.IGNORECASE)
    if not m or m.group(1) == m.group(2):
        return None
    return m.group(1), m.group(2)


def unfilled_fields(protocol):
    """Top-level protocol fields that still carry the FILL IN placeholder."""
    return sorted(k for k, v in protocol.items()
                  if isinstance(v, str) and v.strip().upper().startswith("FILL IN"))


def override(key, cli, frozen, findings, same=None):
    """Protocol first. The command line only fills a gap; contradicting the
    frozen value is a gate failure."""
    if cli is not None and frozen is not None:
        agree = same(cli, frozen) if same else str(cli).strip() == str(frozen).strip()
        if not agree:
            findings.append({"gate": "protocol_override", "row": 0, "column": key,
                             "value": f"protocol={frozen} cli={cli}",
                             "why": "the command line contradicts the frozen protocol"})
    return frozen if frozen is not None else cli


def resolve_params(cli, protocol, findings):
    out = {}
    for key, builtin in PROTOCOL_PARAMS.items():
        frozen = protocol.get(key)
        if frozen is not None:
            try:
                frozen = type(builtin)(frozen)
            except (TypeError, ValueError):
                findings.append({"gate": "schema", "row": 0, "column": f"protocol.{key}",
                                 "value": str(frozen), "why": "unreadable protocol value"})
                frozen = None
        chosen = override(key, cli.get(key), frozen, findings,
                          same=lambda a, b: a == b)
        out[key] = builtin if chosen is None else chosen
    return out


def select_workload(rows, workload, findings):
    present = sorted({r.get("workload", "") for r in rows} - {""})
    if workload is None:
        if len(present) > 1:
            findings.append({"gate": "workload", "row": 0, "column": "workload",
                             "value": ",".join(present),
                             "why": "more than one workload in the log. Different workloads "
                                    "are different questions: analyse one at a time with "
                                    "--workload"})
        return rows, (present[0] if len(present) == 1 else None)
    kept = [r for r in rows if r.get("workload", "") == workload]
    if not kept:
        findings.append({"gate": "workload", "row": 0, "column": "workload", "value": workload,
                         "why": f"no rows for this workload. Present: {', '.join(present) or 'none'}"})
    return kept, workload


class GateFailure(Exception):
    def __init__(self, findings):
        self.findings = findings
        super().__init__(f"{len(findings)} gate failure(s)")


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def as_bool(raw, row_no, col, findings):
    v = (raw or "").strip().lower()
    if v in TRUTHY:
        return True
    if v in FALSY:
        return False
    findings.append({"gate": "schema", "row": row_no, "column": col,
                     "value": raw, "why": "not a recognised boolean"})
    return None


def load(path, protocol, findings):
    """Hard schema validation. A malformed row is a failure, never a skip."""
    with open(path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        header = reader.fieldnames or []
        missing = [c for c in REQUIRED if c not in header]
        if missing:
            findings.append({"gate": "schema", "row": 1, "column": ",".join(missing),
                             "value": "", "why": "required column absent"})
            raise GateFailure(findings)
        waived = set(protocol.get("waived_gates", []))
        colmap = resolve_columns(header)
        for c in GATE_COLUMNS:
            if c not in colmap and c not in waived:
                findings.append({"gate": "schema", "row": 1, "column": c, "value": "",
                                 "why": "gate column absent and not waived in the protocol. "
                                        f"Accepted names: {c} or {', '.join(ALIASES.get(c, ())) or 'none'}"})
        rows, seen = [], {}
        for i, r in enumerate(reader, start=2):
            rec = {"_row": i}
            for c in REQUIRED:
                raw = (r.get(c) or "").strip()
                if raw == "":
                    findings.append({"gate": "schema", "row": i, "column": c,
                                     "value": "", "why": "required field empty"})
                    continue
                rec[c] = raw
            if "value" in rec:
                try:
                    rec["value"] = float(rec["value"])
                except ValueError:
                    findings.append({"gate": "schema", "row": i, "column": "value",
                                     "value": rec["value"], "why": "not a number"})
                    rec.pop("value")
            if "granted_hns" in rec:
                try:
                    rec["granted_hns"] = int(float(rec["granted_hns"]))
                except ValueError:
                    findings.append({"gate": "schema", "row": i, "column": "granted_hns",
                                     "value": rec["granted_hns"], "why": "not a number"})
                    rec.pop("granted_hns")
            for c in GATE_COLUMNS:
                src = colmap.get(c)
                if src and src in (r or {}):
                    rec[c] = (r.get(src) or "").strip()
            for c in ("rejected", "analysis_excluded", "rejection_reason"):
                if c in (r or {}):
                    rec[c] = (r.get(c) or "").strip()
            if "workload" in header:
                wl = (r.get("workload") or "").strip()
                if wl == "":
                    findings.append({"gate": "schema", "row": i, "column": "workload",
                                     "value": "", "why": "workload empty. Every row must say "
                                                         "which workload produced it"})
                else:
                    rec["workload"] = wl
            # Duplicate detection must NOT depend on the other fields being
            # valid: a duplicated key whose value happens to be malformed is
            # still a duplicated key, and hiding it behind a schema failure is
            # how a fail-open path gets reintroduced.
            if all(c in rec for c in ("state", "metric", "run_id")):
                key = (rec["state"], rec["metric"], rec["run_id"])
                if key in seen:
                    findings.append({"gate": "duplicate_key", "row": i,
                                     "column": "state+metric+run_id",
                                     "value": "|".join(key),
                                     "why": f"already present at row {seen[key]}"})
                else:
                    seen[key] = i
            rows.append(rec)
    if not rows:
        findings.append({"gate": "schema", "row": 0, "column": "", "value": "",
                         "why": "file contains no data rows"})
    return rows


def apply_exclusions(rows, findings):
    """Honour the declared exclusion columns. An excluded row with no reason is
    itself a failure: an unexplained exclusion is indistinguishable from
    dropping data that did not suit the conclusion."""
    kept, dropped = [], []
    for r in rows:
        rej = (r.get("rejected", "") or "").strip().lower() in TRUTHY
        exc = (r.get("analysis_excluded", "") or "").strip().lower() in TRUTHY
        if rej or exc:
            if not (r.get("rejection_reason") or "").strip():
                findings.append({"gate": "exclusion", "row": r["_row"],
                                 "column": "rejection_reason", "value": "",
                                 "why": "row is excluded but carries no reason"})
            dropped.append(r)
        else:
            kept.append(r)
    return kept, dropped


def check_gates(rows, protocol, min_runs, sham, findings, baseline=None, sham_ref=None,
                min_blocks=2, contrast=None):
    waived = set(protocol.get("waived_gates", []))

    granted = defaultdict(set)
    for r in rows:
        granted[r["state"]].add(r["granted_hns"])
    for st, gs in sorted(granted.items()):
        if len(gs) > 1:
            declared = protocol.get("multi_granted_states", [])
            if st not in declared:
                findings.append({"gate": "granted", "row": 0, "column": "granted_hns",
                                 "value": f"{st}={sorted(gs)}",
                                 "why": "state has more than one granted value and no "
                                        "predeclared reason in the protocol"})

    if "positive_control" not in waived:
        bad = [r["_row"] for r in rows
               if str(r.get("positive_control", "")).strip().lower() in FALSY]
        if bad:
            findings.append({"gate": "positive_control", "row": bad[0], "column": "positive_control",
                             "value": f"{len(bad)} rows", "why": f"failed positive control: rows {bad[:20]}"})
    if "revert_ok" not in waived:
        bad = [r["_row"] for r in rows
               if str(r.get("revert_ok", "")).strip().lower() in FALSY]
        if bad:
            findings.append({"gate": "revert", "row": bad[0], "column": "revert_ok",
                             "value": f"{len(bad)} rows", "why": f"revert not verified: rows {bad[:20]}"})
    for col in ("build", "vbs"):
        if col in waived:
            continue
        vals = {(r.get(col) or "").strip() for r in rows if (r.get(col) or "").strip()}
        if len(vals) > 1:
            findings.append({"gate": "environment", "row": 0, "column": col,
                             "value": ",".join(sorted(vals)),
                             "why": "environment is not constant across runs"})

    states = {r["state"] for r in rows}
    if "sham" not in waived and sham not in states:
        findings.append({"gate": "sham", "row": 0, "column": "state", "value": sham,
                         "why": "no sham condition present, so there is no repeatability bound"})
    if "sham" not in waived and sham_ref is not None and sham_ref not in states:
        findings.append({"gate": "sham", "row": 0, "column": "state", "value": sham_ref,
                         "why": "sham reference state absent, so the band cannot be built"})
    if baseline is not None and baseline not in states:
        findings.append({"gate": "baseline", "row": 0, "column": "state", "value": baseline,
                         "why": "baseline state absent, so nothing can be compared. States "
                                f"present: {', '.join(sorted(states)) or 'none'}"})

    # Per metric: a metric measured without its baseline or without its sham
    # would otherwise print rows with no comparison, or verdicts with no band.
    per_metric = defaultdict(set)
    for r in rows:
        per_metric[r["metric"]].add(r["state"])
    needed = [s for s in (baseline, None if "sham" in waived else sham,
                          None if "sham" in waived else sham_ref)
              if s is not None and s in states]
    for m, sts in sorted(per_metric.items()):
        for s in needed:
            if s not in sts:
                findings.append({"gate": "baseline" if s == baseline else "sham", "row": 0,
                                 "column": "metric", "value": f"{m}/{s}",
                                 "why": "this metric was never measured in a state its "
                                        "comparison depends on"})

    if contrast is not None:
        missing = [s for s in contrast if s not in states]
        if missing:
            findings.append({"gate": "primary_comparison", "row": 0, "column": "state",
                             "value": " vs ".join(contrast),
                             "why": "the declared primary comparison names state(s) that are "
                                    f"not in the data: {', '.join(missing)}"})

    counts = defaultdict(set)
    for r in rows:
        counts[(r["metric"], r["state"])].add(r["run_id"])
    for (m, st), runs in sorted(counts.items()):
        if len(runs) < min_runs:
            findings.append({"gate": "min_runs", "row": 0, "column": "run_id",
                             "value": f"{m}/{st}={len(runs)}",
                             "why": f"fewer than {min_runs} valid runs after exclusions"})

    if "block_id" not in waived:
        need = max(2, int(min_blocks or 2))
        per_cell = defaultdict(set)
        for r in rows:
            b = (r.get("block_id") or "").strip()
            if b:
                per_cell[(r["metric"], r["state"])].add(b)
        blocks = set().union(*per_cell.values()) if per_cell else set()
        if len(blocks) < 2:
            findings.append({"gate": "blocks", "row": 0, "column": "block_id",
                             "value": str(len(blocks)),
                             "why": "fewer than two independent blocks: a single boot cannot "
                                    "separate the treatment from the boot"})
        else:
            short = sorted(f"{m}/{st}={len(b)}" for (m, st), b in per_cell.items()
                           if len(b) < need)
            if short:
                findings.append({"gate": "blocks", "row": 0, "column": "block_id",
                                 "value": "; ".join(short[:12]),
                                 "why": f"fewer than min_blocks={need} completed blocks. "
                                        "Stopping early is a protocol deviation"})

    # DEFECT FIXED 2026-10-13: the blocks gate counts blocks per state and cannot see
    # two states that share none. With the boot written as block_id every state had
    # its own six "blocks", and every comparison across registry scenarios, the
    # primary included, printed "inconclusive: fewer than two paired blocks" with
    # exit 0. Every contrast this invocation prints must pair min_blocks blocks.
    if "block_id" not in waived and "pairing" not in waived:
        need = max(2, int(min_blocks or 2))
        cells = defaultdict(set)
        for r in rows:
            b = (r.get("block_id") or "").strip()
            if b:
                cells[(r["metric"], r["state"])].add(b)
        pairs = []
        if contrast is not None:
            pairs.append(("primary", contrast, {protocol.get("primary_endpoint")}))
        if baseline is not None:
            pairs += [("baseline", (st, baseline), None) for st in sorted(states) if st != baseline]
        ref = sham_ref or baseline
        if "sham" not in waived and ref is not None and sham != ref:
            pairs.append(("sham band", (sham, ref), None))
        unpaired = []
        for m in sorted({mm for mm, _ in cells}):
            for role, (a, b), only in pairs:
                if only is not None and m not in only:
                    continue
                if (m, a) in cells and (m, b) in cells:
                    common = cells[(m, a)] & cells[(m, b)]
                    if len(common) < need:
                        unpaired.append(f"{role} {a} vs {b} on {m}: {len(common)}")
        if unpaired:
            findings.append({"gate": "pairing", "row": 0, "column": "block_id",
                             "value": "; ".join(unpaired[:12]) + (" ..." if len(unpaired) > 12 else ""),
                             "why": f"fewer than min_blocks={need} blocks common to both states of a "
                                    "comparison. block_id must be the block of the schedule (three boots, "
                                    "one per registry scenario), never the boot"})


def median(v):
    return statistics.median(v)


def mean(v):
    return sum(v) / len(v)


ESTIMANDS = {"median": median, "mean": mean}


def block_paired_diffs(a_by_block, b_by_block, est):
    """One paired difference per block. Blocks present in both conditions only."""
    common = sorted(set(a_by_block) & set(b_by_block))
    return [est(a_by_block[k]) - est(b_by_block[k]) for k in common], common


def boot_ci_paired(diffs, iters, est, alpha, seed):
    """Percentile bootstrap over BLOCKS, preserving the pairing."""
    if len(diffs) < 2:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    n = len(diffs)
    out = []
    for _ in range(iters):
        out.append(est([rng.choice(diffs) for _ in range(n)]))
    out.sort()
    return (out[int((alpha / 2) * iters)], out[min(iters - 1, int((1 - alpha / 2) * iters))])


def boot_ci_one(values, iters, est, alpha, seed):
    if len(values) < 2:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    n = len(values)
    out = []
    for _ in range(iters):
        out.append(est([rng.choice(values) for _ in range(n)]))
    out.sort()
    return (out[int((alpha / 2) * iters)], out[min(iters - 1, int((1 - alpha / 2) * iters))])


def verdict_for(dlo, dhi, sesoi, band, lower_is_better):
    """Two verdicts, deliberately separate.

    ESTIMATION is bounded and needs no threshold: does the interval exclude
    zero, and on which side. EQUIVALENCE is the statement against the SESOI and
    exists only when a SESOI has been declared. They answer different
    questions and one must never be allowed to overwrite the other: an effect
    can be real, directional and smaller than anything worth acting on, and
    collapsing that into a single word loses exactly the finding that matters.
    """
    if dlo != dlo or dhi != dhi:
        return ("inconclusive", "interval could not be computed",
                "not assessed", "no interval")
    if dlo <= 0 <= dhi:
        estimate = "inconclusive"
        why = ("interval contains zero: compatible with no difference AND with "
               f"effects up to {max(abs(dlo), abs(dhi)):.4f}")
    else:
        beneficial = (dhi < 0) if lower_is_better else (dlo > 0)
        estimate = "beneficial" if beneficial else "harmful"
        why = "interval excludes zero"
        if band is not None:
            if max(abs(dlo), abs(dhi)) <= band:
                estimate = "within sham band"
                why = (f"interval excludes zero but does not exceed the sham "
                       f"repeatability bound {band:.4f}; treat as unresolved instrument noise")
            else:
                why += f" and exceeds the sham bound {band:.4f}"
    if sesoi is None:
        return estimate, why, "not assessed", "no SESOI declared for this metric"
    if -sesoi <= dlo and dhi <= sesoi:
        return (estimate, why, "practically equivalent",
                f"whole interval inside +/-{sesoi:g}, so nothing worth acting on")
    if dlo > sesoi or dhi < -sesoi:
        return (estimate, why, "practically relevant",
                f"whole interval beyond +/-{sesoi:g}")
    return (estimate, why, "equivalence undetermined",
            f"interval straddles the +/-{sesoi:g} boundary; more blocks needed")


def write_error_log(path, findings, meta):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"result": "GATE_FAILURE", "meta": meta, "findings": findings},
                  fh, indent=2, ensure_ascii=False)


def selftest():
    """The adversarial fixture must FAIL and must not produce a report."""
    import tempfile
    bad = ("run_id,block_id,state,metric,value,granted_hns,build,vbs,"
           "positive_control,revert_ok\n"
           "r1,b1,S0,m,8.1,5000,26100.1000,off,pass,yes\n"
           "r2,b1,S0,m,8.2,5000,26100.1000,off,pass,yes\n"
           "r3,b1,S1,m,7.9,,26100.1000,off,pass,yes\n"
           "r3,b1,S1,m,7.8,,26100.1000,off,pass,yes\n"
           "r4,b1,S1,m,notanumber,abcd,26100.1000,off,fail,no\n")
    d = tempfile.mkdtemp()
    p = os.path.join(d, "bad.csv")
    open(p, "w", encoding="utf-8").write(bad)
    findings = []
    ok = True
    try:
        rows = load(p, {}, findings)
        rows, _ = apply_exclusions(rows, findings)
        good = [r for r in rows if all(c in r for c in REQUIRED)]
        check_gates(good, {}, 5, "S0'", findings)
    except GateFailure:
        pass
    gates = sorted({f["gate"] for f in findings})
    print(f"  findings raised : {len(findings)}")
    print(f"  gates triggered : {', '.join(gates)}")
    for want in ("schema", "duplicate_key", "min_runs", "sham"):
        hit = want in gates
        ok &= hit
        print(f"  [{'ok ' if hit else 'FAIL'}] gate '{want}' fired")
    hit = any(f["column"] == "granted_hns" for f in findings)
    ok &= hit
    print(f"  [{'ok ' if hit else 'FAIL'}] malformed granted_hns caught, not silently skipped")
    hit = any(f["column"] == "value" for f in findings)
    ok &= hit
    print(f"  [{'ok ' if hit else 'FAIL'}] malformed value caught, not silently skipped")
    # verdict semantics
    v, _, e, _ = verdict_for(-0.4, 0.2, None, None, True)
    ok &= v == "inconclusive" and e == "not assessed"
    print(f"  [{'ok ' if v == 'inconclusive' else 'FAIL'}] CI spanning zero -> inconclusive, "
          f"got {v!r}")
    v, _, e, _ = verdict_for(-0.1, 0.1, 0.5, None, True)
    ok &= e == "practically equivalent" and v == "inconclusive"
    print(f"  [{'ok ' if e == 'practically equivalent' else 'FAIL'}] CI inside SESOI -> "
          f"equivalence 'practically equivalent', got {e!r}")
    v, _, e, _ = verdict_for(-0.35, -0.23, 0.5, None, True)
    good = v == "beneficial" and e == "practically equivalent"
    ok &= good
    print(f"  [{'ok ' if good else 'FAIL'}] real but sub-SESOI effect keeps BOTH verdicts: "
          f"estimation={v!r} equivalence={e!r}")

    # 2026-09-25: the gates added with the runtime conditions
    def mk(state, block, run, wl="w"):
        return {"_row": 0, "run_id": run, "state": state, "metric": "m", "value": 1.0,
                "granted_hns": 5000, "block_id": block, "workload": wl}
    clean = [mk(s, f"b{b}", f"{s}_{b}")
             for s in ("S0.none", "S0p.none", "S1.r5146") for b in range(1, 7)]

    def check(label, cond):
        print(f"  [{'ok ' if cond else 'FAIL'}] {label}")
        return cond

    f = []
    check_gates(clean, {}, 5, "S0p.none", f, baseline="S0.none", min_blocks=6,
                contrast=("S1.r5146", "S0.none"))
    ok &= check("clean nine-state style log passes every gate", not f)
    f = []
    by_boot = [dict(r, block_id=f"{r['state']}_boot{r['block_id']}") for r in clean]
    check_gates(by_boot, {}, 5, "S0p.none", f, baseline="S0.none", min_blocks=6,
                contrast=("S1.r5146", "S0.none"))
    ok &= check("boot written as block_id (no block shared across states) refused by the pairing gate",
                any(x["gate"] == "pairing" for x in f))
    f = []
    check_gates(clean, {}, 5, "S0p.none", f, baseline="S0.nnone", min_blocks=6)
    ok &= check("misspelled baseline refused, not an empty report",
                any(x["gate"] == "baseline" for x in f))
    f = []
    check_gates(clean, {}, 5, "S0p.none", f, baseline="S0.none", sham_ref="S0.r5146")
    ok &= check("absent sham reference refused", any(x["gate"] == "sham" for x in f))
    f = []
    check_gates(clean, {}, 5, "S0p.none", f, baseline="S0.none",
                contrast=("S1.r5000", "S0.none"))
    ok &= check("primary comparison naming an unmeasured state refused",
                any(x["gate"] == "primary_comparison" for x in f))
    f = []
    early = [r for r in clean if not (r["state"] == "S1.r5146" and r["block_id"] == "b6")]
    check_gates(early, {}, 5, "S0p.none", f, baseline="S0.none", min_blocks=6)
    ok &= check("stopping before min_blocks refused", any(x["gate"] == "blocks" for x in f))
    f = []
    select_workload(clean + [mk("S0.none", "b1", "x", wl="w2")], None, f)
    ok &= check("two workloads without --workload refused",
                any(x["gate"] == "workload" for x in f))
    f = []
    resolve_params({"estimand": None, "alpha": 0.1, "iters": None, "seed": None,
                    "min_runs": None}, {"alpha": 0.05}, f)
    ok &= check("command line contradicting the frozen protocol refused",
                any(x["gate"] == "protocol_override" for x in f))
    ok &= check("contrast parser: 'S1.r5146 vs S0.none' parsed, malformed rejected",
                parse_contrast("S1.r5146 vs S0.none") == ("S1.r5146", "S0.none")
                and parse_contrast("S1 vs") is None and parse_contrast("S1 vs S1") is None)
    ok &= check("unfilled protocol field detected",
                unfilled_fields({"a": "FILL IN later", "b": "x"}) == ["a"])
    print()
    print("SELFTEST:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    ap = _Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", nargs="?")
    ap.add_argument("--protocol", help="the frozen JSON: endpoint, comparison, SESOI, "
                                       "parameters, waived gates")
    ap.add_argument("--workload", help="analyse only the rows whose workload column equals this")
    ap.add_argument("--primary", help="primary endpoint, only where the protocol is silent")
    ap.add_argument("--primary-comparison",
                    help='"TREATMENT vs BASELINE", only where the protocol is silent')
    ap.add_argument("--sesoi", action="append", default=[],
                    help="metric=value, only where the protocol is silent")
    ap.add_argument("--lower-is-better", action="append", default=[],
                    help="metric name whose decrease is an improvement (default: all)")
    ap.add_argument("--estimand", choices=sorted(ESTIMANDS), default=None)
    ap.add_argument("--baseline", default="S0")
    ap.add_argument("--sham", default="S0'")
    ap.add_argument("--sham-ref", default=None,
                    help="state the sham is paired with to build the band (default: the baseline)")
    ap.add_argument("--iters", type=int, default=None)
    ap.add_argument("--alpha", type=float, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--min-runs", type=int, default=None)
    ap.add_argument("--out", default="summary.csv")
    ap.add_argument("--errors", default="analysis_errors.json")
    ap.add_argument("--manifest", default="analysis_manifest.json")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        sys.exit(selftest())
    if not args.path:
        ap.error("a run log is required unless --selftest is given")

    protocol = {}
    if args.protocol:
        with open(args.protocol, encoding="utf-8") as fh:
            protocol = json.load(fh)

    findings = []
    params = resolve_params({"estimand": args.estimand, "alpha": args.alpha,
                             "iters": args.iters, "seed": args.seed,
                             "min_runs": args.min_runs}, protocol, findings)
    if params["estimand"] not in ESTIMANDS:
        findings.append({"gate": "schema", "row": 0, "column": "protocol.estimand",
                         "value": params["estimand"],
                         "why": f"estimand must be one of {', '.join(sorted(ESTIMANDS))}"})
        params["estimand"] = "median"
    primary = override("primary_endpoint", args.primary, protocol.get("primary_endpoint"),
                       findings)
    pc_text = override("primary_comparison", args.primary_comparison,
                       protocol.get("primary_comparison"), findings,
                       same=lambda a, b: parse_contrast(a) == parse_contrast(b))
    contrast = parse_contrast(pc_text)
    if pc_text is not None and contrast is None:
        findings.append({"gate": "primary_comparison", "row": 0, "column": "",
                         "value": str(pc_text),
                         "why": 'must read "TREATMENT vs BASELINE", e.g. "S1.r5146 vs S0.none"'})
    sesoi = {k: float(v) for k, v in dict(protocol.get("sesoi", {})).items()}
    for s in args.sesoi:
        k, _, v = s.partition("=")
        k, v = k.strip(), float(v)
        if k in sesoi and sesoi[k] != v:
            findings.append({"gate": "protocol_override", "row": 0, "column": f"sesoi.{k}",
                             "value": f"protocol={sesoi[k]} cli={v}",
                             "why": "the command line contradicts the frozen protocol"})
        sesoi.setdefault(k, v)
    unfilled = unfilled_fields(protocol)
    if unfilled:
        findings.append({"gate": "protocol_unfrozen", "row": 0, "column": ",".join(unfilled),
                         "value": "FILL IN",
                         "why": "the protocol still has unfilled fields. Every one is a "
                                "decision that had to be made before the first run"})
    lower_better = set(protocol.get("lower_is_better", [])) | set(args.lower_is_better)
    est = ESTIMANDS[params["estimand"]]
    sham_ref = args.sham_ref or args.baseline
    primary_workload = protocol.get("primary_workload")

    meta = {
        "input": os.path.abspath(args.path),
        "input_sha256": sha256_of(args.path),
        "script_sha256": sha256_of(os.path.abspath(__file__)),
        "protocol": os.path.abspath(args.protocol) if args.protocol else None,
        "protocol_sha256": sha256_of(args.protocol) if args.protocol else None,
        "estimand": params["estimand"], "alpha": params["alpha"], "iters": params["iters"],
        "seed": params["seed"], "min_runs": params["min_runs"],
        "min_blocks": protocol.get("min_blocks", 2),
        "workload": args.workload, "baseline": args.baseline, "sham": args.sham,
        "sham_ref": sham_ref, "primary_endpoint": primary, "primary_comparison": pc_text,
        "primary_workload": primary_workload, "sesoi": sesoi,
    }

    try:
        rows = load(args.path, protocol, findings)
    except GateFailure:
        write_error_log(args.errors, findings, meta)
        print(f"GATE FAILURE: {len(findings)} finding(s). No report written.")
        print(f"see {args.errors}")
        sys.exit(2)

    rows, workload = select_workload(rows, args.workload, findings)
    meta["workload"] = workload
    on_primary_workload = primary_workload is None or workload == primary_workload
    rows, dropped = apply_exclusions(rows, findings)
    good = [r for r in rows if all(c in r for c in REQUIRED)]
    check_gates(good, protocol, params["min_runs"], args.sham, findings,
                baseline=args.baseline, sham_ref=args.sham_ref,
                min_blocks=protocol.get("min_blocks", 2),
                contrast=contrast if on_primary_workload else None)

    if primary is None:
        findings.append({"gate": "primary_endpoint", "row": 0, "column": "", "value": "",
                         "why": "no primary endpoint declared. Without one, the number of "
                                "comparisons is unbounded and a winner can always be found"})
    if pc_text is None:
        findings.append({"gate": "primary_comparison", "row": 0, "column": "", "value": "",
                         "why": "no primary comparison declared. With more than two states "
                                "the same endpoint can be read off any row, so ONE contrast "
                                "must be named before the data is seen"})

    if findings:
        write_error_log(args.errors, findings, meta)
        print(f"GATE FAILURE: {len(findings)} finding(s). NO REPORT WRITTEN.")
        for f in findings[:25]:
            print(f"  ! [{f['gate']}] row {f['row']} {f['column']}={f['value']!r}: {f['why']}")
        if len(findings) > 25:
            print(f"  ... {len(findings)-25} more")
        print(f"machine-readable log: {args.errors}")
        sys.exit(2)

    # ---- analysis, only reachable when every gate passed --------------------
    by = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    granted = defaultdict(set)
    for r in good:
        by[r["metric"]][r["state"]][(r.get("block_id") or "-")].append(r["value"])
        granted[r["state"]].add(r["granted_hns"])

    has_primary = (contrast is not None and on_primary_workload
                   and contrast[1] == args.baseline and primary in by)
    iters, alpha, seed = params["iters"], params["alpha"], params["seed"]
    print(f"input          : {meta['input_sha256'][:16]}...  ({len(good)} rows, "
          f"{len(dropped)} excluded)")
    print(f"workload       : {workload or '(one, unnamed)'}")
    print(f"estimand       : {params['estimand']}   alpha={alpha}   iters={iters}   seed={seed}")
    print(f"baseline       : {args.baseline}   sham band: {args.sham} against {sham_ref}")
    if has_primary:
        print(f"primary        : {primary}, contrast {contrast[0]} vs {contrast[1]}")
    else:
        where = f" on workload {primary_workload}" if primary_workload else ""
        print(f"primary        : NOT IN THIS INVOCATION (declared: {primary}, {pc_text}{where}).")
        print(f"                 Every row below is secondary or exploratory.")
    print(f"metrics        : {', '.join(sorted(by))}")
    print(f"states         : {', '.join(sorted(granted))}")
    comparisons = sum(len(s) - 1 for s in by.values())
    print(f"comparisons    : {comparisons}  ({1 if has_primary else 0} primary; the rest are "
          f"secondary or exploratory and no winner is selected across them)")
    print()

    width = max([10] + [len(s) for s in granted])
    out = []
    for metric in sorted(by):
        states = by[metric]
        role = "PRIMARY ENDPOINT" if metric == primary else "secondary/exploratory"
        print(f"=== {metric}  [{role}] ===")
        lower_is_better = (metric in lower_better) or not lower_better
        s = sesoi.get(metric)

        band = None
        if args.sham in states and sham_ref in states and args.sham != sham_ref:
            d, blocks = block_paired_diffs(states[args.sham], states[sham_ref], est)
            if len(d) >= 2:
                lo, hi = boot_ci_paired(d, iters, est, alpha, seed)
                band = max(abs(lo), abs(hi))
                print(f"  sham repeatability band, {args.sham} against {sham_ref}, "
                      f"{len(blocks)} paired blocks: |effect| up to {band:.4f}")
                print(f"    this is a DESCRIPTIVE bound on repeatability, not a "
                      f"validated decision threshold")

        base = states.get(args.baseline, {})
        for st in sorted(states):
            vals = [v for lst in states[st].values() for v in lst]
            g = sorted(granted.get(st, [])) or ["?"]
            point = est(vals)
            lo, hi = boot_ci_one(vals, iters, est, alpha, seed)
            line = (f"  {st:<{width}} granted={g[0]:>7}  blocks={len(states[st]):>2}  "
                    f"n={len(vals):>3}  {params['estimand']}={point:.4f}  "
                    f"95% CI [{lo:.4f}, {hi:.4f}]")
            dlo = dhi = float("nan")
            vd = expl = eq = eqwhy = ""
            is_pc = has_primary and metric == primary and st == contrast[0]
            if base and st != args.baseline:
                d, blocks = block_paired_diffs(states[st], base, est)
                if len(d) >= 2:
                    dlo, dhi = boot_ci_paired(d, iters, est, alpha, seed)
                    line += f"  paired delta [{dlo:+.4f}, {dhi:+.4f}] over {len(blocks)} blocks"
                    vd, expl, eq, eqwhy = verdict_for(dlo, dhi, s, band, lower_is_better)
                else:
                    vd, expl = "inconclusive", "fewer than two paired blocks"
                    eq, eqwhy = "not assessed", "fewer than two paired blocks"
            print(line)
            if is_pc:
                print(f"           >>> PRIMARY CONTRAST: this row alone decides <<<")
            if vd:
                print(f"           -> estimation  {vd.upper()}: {expl}")
                print(f"              equivalence {eq}: {eqwhy}")
            out.append({
                "workload": workload or "", "metric": metric, "role": role, "state": st,
                "baseline": args.baseline, "primary_contrast": "yes" if is_pc else "no",
                "granted_hns": g[0], "blocks": len(states[st]), "n": len(vals),
                "estimand": params["estimand"],
                "point": round(point, 6), "ci_lo": round(lo, 6), "ci_hi": round(hi, 6),
                "delta_lo": round(dlo, 6) if dlo == dlo else "",
                "delta_hi": round(dhi, 6) if dhi == dhi else "",
                "sesoi": s if s is not None else "",
                "noise_band": round(band, 6) if band else "",
                "sham": args.sham, "sham_ref": sham_ref,
                "verdict_estimation": vd, "verdict_estimation_reason": expl,
                "verdict_equivalence": eq, "verdict_equivalence_reason": eqwhy,
            })
        print()

    with open(args.out, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    meta["output"] = os.path.abspath(args.out)
    meta["output_sha256"] = sha256_of(args.out)
    meta["contains_primary_contrast"] = has_primary
    meta["result"] = "OK"
    with open(args.manifest, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2, ensure_ascii=False)
    print(f"written: {args.out}")
    print(f"manifest: {args.manifest}  (input, script and output hashes)")
    print()
    print("BEFORE ANY OF THIS GOES ON SCREEN")
    print("  - plot against granted_hns, never against the requested value")
    print("  - 'inconclusive' is a result; publish it in those words")
    print("  - never say 'no effect' because an interval contained zero")
    print("  - publish the raw CSV, the protocol and this manifest alongside the figures")
    print("  - a detectable 0.2 ms is still practically irrelevant against a 6.9 ms frame")


if __name__ == "__main__":
    main()
