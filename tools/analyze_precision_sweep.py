#!/usr/bin/env python3
"""
analyze_precision_sweep.py - what a Sleep(1) sweep and a frame limiter run say,
on the GRANTED axis, with the tail instead of the mean, and with a declared rule.

INPUT
    One or more *_raw.csv files from Sweep-SleepPrecision.ps1. Each has a
    sibling *_meta.json that names the load and the priority. One file per load
    (idle, prime95, game) is the intended use.
    --limiter  *_raw.csv files from Test-FrameLimiter.ps1
    --community results.txt from micro-adjust-benchmark.ps1, re-plotted on the
               granted axis using the requested -> granted map of the sweep

WHY NOT THE COMMUNITY METHOD AS IT IS
    It plots the REQUESTED value, while many requests map to one granted value.
    It keeps the MEAN, while a value on the edge alternates between two and
    three ticks and its mean still looks excellent (standard deviation about
    100 times higher, valleyofdoom's own plot). It runs each value once, in
    ascending order. And it treats one load as all loads, while the load moves
    the edge: the extra tick appears when the time from the tick to the call
    exceeds 2 x granted - 1 ms, and that time depends on C-states, contention
    and priority.

THE DECLARED RULE, printed with every result
    tick count      k = round(duration / granted), aligned samples only
    fewest ticks    k_min = floor(1 ms / granted) + 1, strict: a wait never ends
                    before its due time, and a tick exactly at 1 ms is too early
    extra tick      k > k_min
    background      extra-tick rate where the fewest-tick branch has at least
                    40 us of margin; there an extra tick is contention, not the edge
    clean           extra-tick rate <= background + tau (default tau 0.5 percent),
                    with at least --min-n samples
    edge E(load)    smallest granted value in the two-tick zone from which every
                    larger measured value is clean
    E               the largest E(load) over the deciding loads (default: all)
    recommended g*  smallest measured granted value >= E + margin/2
                    (default margin 5 us of Sleep(1), i.e. 25 hns of granted)
    R*              largest measured request that produced g*: a small shift of the
                    lattice between boots then moves the grant up, never down
    contingency     is the request 5070 (0.507) clean in every deciding load?
                    Before a freeze, "REPLACE" means the benchmark takes R* instead of
                    5070 (2.12; done 11/10/2026, r5146). After it, it is a finding
    finest_0.500    the floor, keyed on the GRANTED value: every request at or below
                    5000 is granted 5000 (clamp.txt), so 4990, 4994, 4998 measure it

    What the rule does NOT say: that g* is better for games. A Sleep(1) edge
    matters only to code that calls Sleep(1) right after waking. That is what
    Test-FrameLimiter.ps1 and the game benchmark are for.

OUTPUT (in --out-dir)
    precision_summary.csv          per load, phase and granted value
    precision_recommendation.json  the rule, its parameters and every number it used
    precision_report.html          self-contained charts and tables
    limiter_summary.csv            when --limiter is given

USAGE
    python analyze_precision_sweep.py ..\\output\\07_precision\\precision_*_raw.csv ^
        --limiter ..\\output\\07_precision\\limiter_*_raw.csv ^
        --community results.txt --out-dir ..\\output\\07_precision
    python analyze_precision_sweep.py --selftest

EXIT CODES
    0  analysis produced
    2  inputs unusable, or no edge could be established (the message says why)
    3  usage error
"""

import argparse
import csv
import glob
import html
import json
import math
import os
import random
import statistics
import sys
from collections import defaultdict

TAU = 0.005
MARGIN_US = 5.0
MIN_N = 100
BACKGROUND_MARGIN_US = 40.0
POPULAR = 5070          # 0.507
FINEST = 5000           # 0.500


# ----------------------------------------------------------------------------- io
def read_meta(raw_path):
    meta_path = raw_path[:-len("_raw.csv")] + "_meta.json" if raw_path.endswith("_raw.csv") else None
    if meta_path and os.path.exists(meta_path):
        with open(meta_path, encoding="utf-8-sig") as fh:
            return json.load(fh)
    # precision_<load>_<priority>_<stamp>_raw.csv as Sweep-SleepPrecision.ps1 names it
    base = os.path.basename(raw_path).split("_")
    if len(base) >= 3:
        return {"load": base[1], "priority_request": base[2] if len(base) >= 5 else "unknown"}
    return {"load": "unknown", "priority_request": "unknown"}


def expand(patterns):
    out = []
    for p in patterns:
        hits = sorted(glob.glob(p))
        out.extend(hits if hits else [p])
    return out


def load_sweeps(paths, problems):
    """Rows keyed by condition = load/priority."""
    data = []
    for p in expand(paths):
        if not os.path.exists(p):
            problems.append(f"missing file: {p}")
            continue
        meta = read_meta(p)
        cond = f"{meta.get('load', 'unknown')}/{str(meta.get('priority_request', 'normal')).lower()}"
        with open(p, encoding="utf-8-sig", newline="") as fh:
            for i, r in enumerate(csv.DictReader(fh), start=2):
                try:
                    data.append({
                        "cond": cond, "file": os.path.basename(p),
                        "pass": int(r["pass"]), "req": int(r["requested_hns"]),
                        "g_pre": int(r["granted_pre_hns"]), "g_post": int(r["granted_post_hns"]),
                        "phase": r["phase"].strip(), "d": float(r["duration_us"]),
                    })
                except (KeyError, ValueError) as e:
                    problems.append(f"{os.path.basename(p)} row {i}: {e}")
    return data


def load_limiter(paths, problems):
    rows = []
    for p in expand(paths):
        if not os.path.exists(p):
            problems.append(f"missing file: {p}")
            continue
        meta = read_meta(p)
        cond = f"{meta.get('load', 'unknown')}/{str(meta.get('priority_request', 'normal')).lower()}"
        with open(p, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                try:
                    rows.append({"cond": cond, "strategy": r["strategy"], "fps": int(r["fps"]),
                                 "req": int(r["requested_hns"]), "g": int(r["granted_hns"]),
                                 "frame": int(r["frame"]), "interval": float(r["interval_us"]),
                                 "spin": float(r["spin_us"])})
                except (KeyError, ValueError) as e:
                    problems.append(f"{os.path.basename(p)}: {e}")
    return rows


def load_community(path, problems):
    pts = []
    if not path:
        return pts
    if not os.path.exists(path):
        problems.append(f"missing community file: {path}")
        return pts
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            try:
                pts.append({"req_ms": float(r["RequestedResolutionMs"]),
                            "delta_ms": float(r["DeltaMs"]), "sd_ms": float(r["STDEV"])})
            except (KeyError, ValueError):
                continue
    if not pts:
        problems.append("community file has no RequestedResolutionMs,DeltaMs,STDEV rows")
    return pts


# -------------------------------------------------------------------------- stats
def pct(sorted_vals, q):
    if not sorted_vals:
        return float("nan")
    i = q * (len(sorted_vals) - 1)
    lo, hi = math.floor(i), math.ceil(i)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (i - lo)


def k_min_for(g_hns):
    g_us = g_hns / 10.0
    return int(math.floor(1000.0 / g_us)) + 1


def summarise(data):
    """Per (cond, phase, granted): samples pooled over passes and requests.
    A (request, pass) whose grant moved during the measurement is excluded."""
    groups = defaultdict(list)
    reqs = defaultdict(set)
    moved = []
    for r in data:
        if r["g_pre"] != r["g_post"]:
            moved.append((r["cond"], r["req"], r["pass"]))
            continue
        key = (r["cond"], r["phase"], r["g_pre"])
        groups[key].append(r["d"])
        reqs[key].add(r["req"])
    out = {}
    for (cond, phase, g), ds in groups.items():
        s = sorted(ds)
        rec = {"cond": cond, "phase": phase, "granted_hns": g, "granted_us": g / 10.0,
               "requests": sorted(reqs[(cond, phase, g)]), "n": len(s),
               "mean": statistics.fmean(s), "sd": statistics.stdev(s) if len(s) > 1 else 0.0,
               "p50": pct(s, 0.5), "p99": pct(s, 0.99), "max": s[-1]}
        if phase == "aligned" and g > 0:
            km = k_min_for(g)
            extra = sum(1 for d in s if round(d / (g / 10.0)) > km)
            rec.update({"k_min": km, "extra": extra, "rate": extra / len(s),
                        "margin_us": km * g / 10.0 - 1000.0})
        out[(cond, phase, g)] = rec
    return out, sorted(set(moved))


def decide(summary, deciding, tau=TAU, margin_us=MARGIN_US, min_n=MIN_N, data=None):
    conds = sorted({c for (c, ph, g) in summary if ph == "aligned"})
    if deciding:
        chosen = [c for c in conds if c.split("/")[0] in deciding or c in deciding]
    else:
        chosen = conds
    res = {"rule": {"tau": tau, "margin_us": margin_us, "min_n": min_n,
                    "background_margin_us": BACKGROUND_MARGIN_US,
                    "deciding_conditions": chosen},
           "conditions": {}, "problems": []}
    if not chosen:
        res["problems"].append("no aligned data for the deciding conditions")
        return res
    for c in conds:
        al = {g: r for (cc, ph, g), r in summary.items() if cc == c and ph == "aligned" and g > 0}
        bg_n = sum(r["n"] for r in al.values() if r["margin_us"] >= BACKGROUND_MARGIN_US)
        bg_x = sum(r["extra"] for r in al.values() if r["margin_us"] >= BACKGROUND_MARGIN_US)
        bg = (bg_x / bg_n) if bg_n else 0.0
        clean = {}
        for g, r in al.items():
            clean[g] = (r["n"] >= min_n) and (r["rate"] <= bg + tau)
        two = sorted(g for g, r in al.items() if r["k_min"] == 2)
        edge = None
        for i, g in enumerate(two):
            if all(clean[h] for h in two[i:]):
                edge = g
                break
        res["conditions"][c] = {
            "background_rate": round(bg, 5), "background_n": bg_n,
            "edge_hns": edge,
            "bistable_hns": [g for g in two if not clean[g] and al[g]["n"] >= min_n and 0 < al[g]["rate"] < 0.95],
            "always_extra_hns": [g for g in two if not clean[g] and al[g]["n"] >= min_n and al[g]["rate"] >= 0.95],
            "clean": {str(g): clean[g] for g in sorted(clean)},
        }
    edges = [res["conditions"][c]["edge_hns"] for c in chosen]
    if any(e is None for e in edges):
        res["problems"].append("no clean edge in: " + ", ".join(
            c for c in chosen if res["conditions"][c]["edge_hns"] is None) +
            ". Widen the grid upward (-End) or add samples.")
        return res
    E = max(edges)
    need = E + margin_us * 5.0                   # 2 ticks: Sleep margin = 2 x granted step
    common = None
    for c in chosen:
        gs = {g for (cc, ph, g) in summary if cc == c and ph == "aligned" and g > 0}
        common = gs if common is None else (common & gs)
    cands = sorted(g for g in (common or []) if g >= need and k_min_for(g) == 2)
    res["edge_worst_hns"] = E
    if not cands:
        res["problems"].append(f"no measured value at or above E + margin ({need:.0f} hns) in every deciding load. "
                               "Add larger -Anchors or widen the grid")
        return res
    gstar = cands[0]
    below = sorted(g for g in (common or []) if g < gstar)
    if below and gstar - below[-1] > 10:
        res["resolution_note"] = (f"g* follows a gap of {gstar - below[-1]} hns in the grid: run again "
                                  f"with -End {gstar + 20} for a finer answer")
    rstar = None
    if data is not None:
        rs = sorted({r["req"] for r in data if r["g_pre"] == gstar and r["g_post"] == gstar and r["req"] > 0})
        rstar = rs[-1] if rs else None           # top of the plateau: a lattice shift moves it up, never down
    res["recommended_granted_hns"] = gstar
    res["recommended_request_hns"] = rstar
    res["recommended_request_ms"] = (rstar / 10000.0) if rstar else None

    # the popular value (a REQUEST, 5070) and the finest value (the floor, a GRANT: every
    # request at or below 5000 is granted 5000, so the 11/10 grid 4990, 4994, 4998 measured it
    # although no request was exactly 5000), per deciding condition
    for name, req in (("popular_0.507", POPULAR), ("finest_0.500", FINEST)):
        per = {}
        for c in chosen:
            if name == "finest_0.500":
                rs = [r for r in (data or []) if r["cond"] == c and 0 < r["req"] <= req]
            else:
                rs = [r for r in (data or []) if r["cond"] == c and r["req"] == req]
            gs = sorted({r["g_pre"] for r in rs})
            if not gs:
                per[c] = {"measured": False}
                continue
            g = gs[0]
            rec = summary.get((c, "aligned", g))
            per[c] = {"measured": True, "granted_hns": g, "requests": sorted({r["req"] for r in rs}),
                      "clean": bool(res["conditions"][c]["clean"].get(str(g), False)),
                      "p50_us": round(rec["p50"], 2) if rec else None,
                      "p99_us": round(rec["p99"], 2) if rec else None,
                      "extra_tick_rate": round(rec["rate"], 5) if rec and "rate" in rec else None}
        res[name] = per
    pop = res["popular_0.507"]
    measured = [c for c in chosen if pop[c].get("measured")]
    if len(measured) < len(chosen):
        res["contingency"] = "0.507 was not measured in every deciding load: add 5070 to the grid"
    elif all(pop[c]["clean"] for c in chosen):
        gpop = max(pop[c]["granted_hns"] for c in chosen)
        if gpop < E + margin_us * 5.0:
            res["contingency"] = ("KEEP r5070, MARGINAL: 0.507 is clean but inside the safety margin of the edge. "
                                  "Watch the MeasureSleep rows of S1.r5070 for a second mode")
        else:
            res["contingency"] = "KEEP r5070: 0.507 is clean in every deciding load"
    else:
        bad = [c for c in chosen if not pop[c]["clean"]]
        res["contingency"] = (f"REPLACE r5070 with r{rstar}: 0.507 is NOT clean in {', '.join(bad)}. "
                              "Before a freeze the benchmark takes the replacement (2.12); after it this is a finding")
    return res


def community_pick(summary, data):
    """What the community rule (lowest mean delta per REQUEST) would choose."""
    out = {}
    by = defaultdict(list)
    for r in data or []:
        if r["phase"] == "aligned" and r["req"] > 0 and r["g_pre"] == r["g_post"]:
            by[(r["cond"], r["req"])].append(r["d"])
    conds = sorted({c for c, _ in by})
    for c in conds:
        best = None
        for (cc, req), ds in by.items():
            if cc != c or req >= 10000:
                continue
            m = statistics.fmean(ds) - 1000.0
            if best is None or m < best[1]:
                best = (req, m, statistics.stdev(ds) if len(ds) > 1 else 0.0)
        if best:
            g = next(r["g_pre"] for r in data if r["cond"] == c and r["req"] == best[0])
            out[c] = {"request_hns": best[0], "granted_hns": g,
                      "mean_delta_us": round(best[1], 2), "sd_us": round(best[2], 2)}
    return out


def limiter_summary(rows):
    groups = defaultdict(list)
    spins = defaultdict(list)
    for r in rows:
        k = (r["cond"], r["strategy"], r["fps"], r["req"], r["g"])
        groups[k].append(r["interval"])
        spins[k].append(r["spin"])
    out = []
    for k in sorted(groups):
        cond, strat, fps, req, g = k
        target = 1e6 / fps
        iv = groups[k][1:]                        # the first interval includes setup
        err = sorted(abs(x - target) for x in iv)
        late5 = sum(1 for x in iv if x - target > 500.0) / len(iv)
        late10 = sum(1 for x in iv if x - target > 1000.0) / len(iv)
        out.append({"cond": cond, "strategy": strat, "fps": fps, "requested_hns": req,
                    "granted_hns": g, "frames": len(iv),
                    "mean_interval_us": round(statistics.fmean(iv), 2),
                    "p50_abs_err_us": round(pct(err, 0.5), 2), "p99_abs_err_us": round(pct(err, 0.99), 2),
                    "late_over_0.5ms": round(late5, 4), "late_over_1ms": round(late10, 4),
                    "mean_spin_us": round(statistics.fmean(spins[k][1:]), 2),
                    "spin_share": round(statistics.fmean(spins[k][1:]) / target, 4)})
    return out


# -------------------------------------------------------------------------- chart
PALETTE = ["#2563eb", "#dc2626", "#16a34a", "#9333ea", "#ea580c", "#0891b2"]


def svg_scatter(title, series, xlab, ylab, xr, yr, lines=(), vlines=(), w=960, h=380):
    L, R, T, B = 70, 20, 30, 50
    def X(x): return L + (x - xr[0]) / (xr[1] - xr[0]) * (w - L - R)
    def Y(y): return h - B - (y - yr[0]) / (yr[1] - yr[0]) * (h - T - B)
    o = [f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{html.escape(title)}">',
         f'<rect x="0" y="0" width="{w}" height="{h}" fill="var(--panel)"/>']
    for i in range(6):
        yv = yr[0] + (yr[1] - yr[0]) * i / 5
        o.append(f'<line x1="{L}" y1="{Y(yv):.1f}" x2="{w-R}" y2="{Y(yv):.1f}" stroke="var(--grid)"/>')
        o.append(f'<text x="{L-6}" y="{Y(yv)+4:.1f}" text-anchor="end" class="ax">{yv:.0f}</text>')
    for i in range(9):
        xv = xr[0] + (xr[1] - xr[0]) * i / 8
        o.append(f'<text x="{X(xv):.1f}" y="{h-B+18}" text-anchor="middle" class="ax">{xv:.1f}</text>')
    o.append(f'<text x="{(L+w-R)/2:.0f}" y="{h-8}" text-anchor="middle" class="lab">{html.escape(xlab)}</text>')
    o.append(f'<text x="14" y="{(T+h-B)/2:.0f}" text-anchor="middle" class="lab" transform="rotate(-90 14 {(T+h-B)/2:.0f})">{html.escape(ylab)}</text>')
    for (pts, style, label) in lines:
        path = " ".join(f"{'M' if j == 0 else 'L'}{X(x):.1f},{Y(y):.1f}" for j, (x, y) in enumerate(pts)
                        if xr[0] <= x <= xr[1] and yr[0] <= y <= yr[1])
        if path:
            o.append(f'<path d="{path}" fill="none" {style}/>')
    for vi, (xv, color, label) in enumerate(vlines):
        if xr[0] <= xv <= xr[1]:
            o.append(f'<line x1="{X(xv):.1f}" y1="{T}" x2="{X(xv):.1f}" y2="{h-B}" stroke="{color}" stroke-dasharray="4 3"/>')
            o.append(f'<text x="{X(xv)+4:.1f}" y="{T+12+14*vi}" class="vl" fill="{color}">{html.escape(label)}</text>')
    ns = max(1, len(series))
    dx_units = (xr[1] - xr[0]) * 0.004                  # small per-series offset so loads do not hide each other
    for si, (name, pts) in enumerate(series):
        col = PALETTE[si % len(PALETTE)]
        for p in pts:
            x, y = p[0] + (si - (ns - 1) / 2.0) * dx_units, p[1]
            if not (xr[0] <= x <= xr[1]):
                continue
            yy = min(max(y, yr[0]), yr[1])
            hi = p[2] if len(p) > 2 else None
            flag = p[3] if len(p) > 3 else False
            if len(p) > 4 and p[4] is not None and xr[0] <= p[4] <= xr[1]:
                o.append(f'<line x1="{X(p[4]):.1f}" y1="{Y(yy):.1f}" x2="{X(x):.1f}" y2="{Y(yy):.1f}" stroke="var(--muted)" stroke-width="1"/>')
            if hi is not None:
                o.append(f'<line x1="{X(x):.1f}" y1="{Y(yy):.1f}" x2="{X(x):.1f}" y2="{Y(min(hi, yr[1])):.1f}" stroke="{col}" stroke-opacity="0.45"/>')
            o.append(f'<circle cx="{X(x):.1f}" cy="{Y(yy):.1f}" r="3" fill="{col}"><title>{html.escape(name)}: {x:.2f} us -> {y:.1f} us</title></circle>')
            if flag:
                o.append(f'<circle cx="{X(x):.1f}" cy="{Y(yy):.1f}" r="7" fill="none" stroke="var(--bad)" stroke-width="1.6"/>')
    leg_x = w - R - 200
    leg_y = T + (h - T - B) * 0.38
    for si, (name, _) in enumerate(series):
        col = PALETTE[si % len(PALETTE)]
        o.append(f'<circle cx="{leg_x}" cy="{leg_y+16*si:.1f}" r="4" fill="{col}"/>')
        o.append(f'<text x="{leg_x+10}" y="{leg_y+4+16*si:.1f}" class="ax">{html.escape(name)}</text>')
    o.append("</svg>")
    return f"<h3>{html.escape(title)}</h3>" + "\n".join(o)


def table(rows, cols):
    head = "".join(f"<th>{html.escape(c)}</th>" for c in cols)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(r.get(c, '')))}</td>" for c in cols) + "</tr>" for r in rows)
    return f'<div class="tw"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def report_html(summary, rec, picks, lim, community, gmap):
    conds = sorted({c for (c, ph, g) in summary})
    top = max(5120, rec.get("recommended_granted_hns") or 0)
    al = [r for r in summary.values() if r["phase"] == "aligned" and 0 < r["granted_hns"] <= top]
    xs = [r["granted_us"] for r in al] or [499, 512]
    xr = (math.floor(min(xs)) - 0.5, math.ceil(max(xs)) + 0.5)
    series = []
    for c in conds:
        pts = []
        for r in sorted(al, key=lambda r: r["granted_hns"]):
            if r["cond"] != c:
                continue
            bg = rec.get("conditions", {}).get(c, {}).get("background_rate", 0.0)
            flag = r["rate"] > bg + rec["rule"]["tau"]
            pts.append((r["granted_us"], r["p50"], r["p99"], flag))
        series.append((c, pts))
    gline = [(x / 10.0, 2 * x / 10.0) for x in range(int(xr[0] * 10), int(xr[1] * 10) + 1)]
    tline = [(x / 10.0, 3 * x / 10.0) for x in range(int(xr[0] * 10), int(xr[1] * 10) + 1)]
    vls = []
    if rec.get("edge_worst_hns"):
        vls.append((rec["edge_worst_hns"] / 10.0, "var(--bad)", "edge"))
    if rec.get("recommended_granted_hns"):
        vls.append((rec["recommended_granted_hns"] / 10.0, "var(--good)", "g*"))
    pop = [v for v in (rec.get("popular_0.507") or {}).values() if v.get("measured")]
    if pop:
        vls.append((pop[0]["granted_hns"] / 10.0, "var(--muted)", "0.507"))
    a = svg_scatter("Aligned Sleep(1): p50 (dot) to p99 (line), red ring = extra ticks above background",
                    series, "granted resolution (us)", "Sleep(1) duration (us)", xr, (950, 1600),
                    lines=[(gline, 'stroke="var(--muted)" stroke-dasharray="2 4"', "2 ticks"),
                           (tline, 'stroke="var(--muted)" stroke-dasharray="2 4"', "3 ticks")],
                    vlines=vls)
    rd = [r for r in summary.values() if r["phase"] == "random" and 0 < r["granted_hns"] <= top]
    rseries = [(c, [(r["granted_us"], r["p50"]) for r in sorted(rd, key=lambda r: r["granted_hns"]) if r["cond"] == c]) for c in conds]
    mline = [(x / 10.0, 1000 + x / 20.0) for x in range(int(xr[0] * 10), int(xr[1] * 10) + 1)]
    b = svg_scatter("Random-phase Sleep(1) p50: a call made after some work does not see the edge",
                    rseries, "granted resolution (us)", "Sleep(1) duration (us)", xr, (950, 1600),
                    lines=[(mline, 'stroke="var(--muted)" stroke-dasharray="2 4"', "1 ms + half a tick")])
    anchors = sorted((r for r in summary.values() if r["granted_hns"] > top or r["granted_hns"] == 0),
                     key=lambda r: (r["cond"], r["phase"], r["granted_hns"]))
    at = table([{"load": r["cond"], "phase": r["phase"], "granted_hns": r["granted_hns"],
                 "requests": " ".join(map(str, r["requests"])), "n": r["n"],
                 "p50_us": f"{r['p50']:.1f}", "p99_us": f"{r['p99']:.1f}"} for r in anchors],
               ["load", "phase", "granted_hns", "requests", "n", "p50_us", "p99_us"])
    cond_rows = [{"load": c, "background": v["background_rate"], "edge_hns": v["edge_hns"],
                  "bistable_hns": " ".join(map(str, v["bistable_hns"])) or "-",
                  "always_extra_hns": " ".join(map(str, v["always_extra_hns"])) or "-"}
                 for c, v in rec.get("conditions", {}).items()]
    ct = table(cond_rows, ["load", "background", "edge_hns", "bistable_hns", "always_extra_hns"])
    pk = table([{"load": c, **v} for c, v in picks.items()],
               ["load", "request_hns", "granted_hns", "mean_delta_us", "sd_us"])
    parts = []
    if community:
        comm_req = [(p["req_ms"] * 1000.0, p["delta_ms"] * 1000.0 + 1000.0) for p in community]
        mapped = [((gmap.get(round(p["req_ms"] * 10000)) or 0) / 10.0, p["delta_ms"] * 1000.0 + 1000.0,
                   None, False, p["req_ms"] * 1000.0) for p in community]
        mapped = [m for m in mapped if m[0] > 0]
        cx = [pt[0] for pt in comm_req] + [pt[0] for pt in mapped]
        cxr = (math.floor(min(cx)) - 1, math.ceil(max(cx)) + 1) if cx else xr
        parts.append(svg_scatter("Community results.txt: as they plot it (requested) and moved to the granted value, where the sweep measured the same request",
                                 [("requested axis", comm_req), ("granted axis", mapped)],
                                 "resolution (us)", "1 ms + DeltaMs (us)", cxr, (950, 1650)))
    if lim:
        parts.append("<h3>Frame limiter: does the value move frametimes?</h3>")
        parts.append(table(lim, ["cond", "strategy", "fps", "requested_hns", "granted_hns", "frames",
                                 "p50_abs_err_us", "p99_abs_err_us", "late_over_0.5ms", "late_over_1ms",
                                 "spin_share"]))
    rq = rec.get("recommended_request_hns")
    box = (f"<p class='big'>Recommended request <b>{rq/10000:.4f} ms</b> ({rq} hns), granted "
           f"<b>{rec['recommended_granted_hns']}</b> hns</p>") if rq else \
          "<p class='big'>No recommendation: " + html.escape("; ".join(rec.get("problems", []))) + "</p>"
    rule = rec["rule"]
    css = """
:root{--bg:#f7f7f5;--panel:#ffffff;--fg:#1c1c1c;--muted:#6b7280;--grid:#e5e7eb;--good:#15803d;--bad:#b91c1c}
@media (prefers-color-scheme: dark){:root{--bg:#111315;--panel:#181b1e;--fg:#e8e8e6;--muted:#9ca3af;--grid:#2a2f35;--good:#4ade80;--bad:#f87171}}
body{margin:0;padding:24px 16px;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,Segoe UI,sans-serif}
main{max-width:1000px;margin:0 auto} h1{font-size:22px} h3{font-size:16px;margin-top:28px}
svg{width:100%;height:auto;border:1px solid var(--grid);border-radius:6px}
.ax{font-size:11px;fill:var(--muted)} .lab{font-size:12px;fill:var(--fg)} .vl{font-size:11px}
.tw{overflow-x:auto} table{border-collapse:collapse;font-size:13px;margin:8px 0}
td,th{border:1px solid var(--grid);padding:4px 8px;text-align:right} th{background:var(--panel)}
.big{font-size:18px} .box{background:var(--panel);border:1px solid var(--grid);border-radius:8px;padding:12px 16px}
code{font-size:13px}
"""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Precision sweep</title>
<style>{css}</style></head><body><main>
<h1>Timer resolution precision sweep</h1>
<div class="box">{box}<p>{html.escape(rec.get('contingency', ''))}</p>
<p>Rule: clean = extra-tick rate at most background + {rule['tau']*100:.1f} percent with n of at least {rule['min_n']};
edge = smallest two-tick value from which every larger value is clean; recommended = smallest measured value at or above
the worst edge + {rule['margin_us']:.0f} us of Sleep(1) margin. Deciding loads: {html.escape(', '.join(rule['deciding_conditions']))}.
A Sleep(1) edge matters only to code that calls Sleep(1) right after waking.</p></div>
{a}
<h3>Edge per load</h3>{ct}
<h3>What the community rule (lowest mean delta per request) would pick</h3>{pk}
{b}
<h3>Anchors and the no-request reference</h3>{at}
{''.join(parts)}
</main></body></html>"""


# ------------------------------------------------------------------------ selftest
def synth(cond, lattice_hz, offsets, seed, grid, n=300, nr=100):
    """Rows from the strict model: an aligned call made `o` us after a tick needs
    the first tick strictly after 1000 + o us."""
    rng = random.Random(seed)
    T = 1e7 / lattice_hz
    rows = []
    for p in (1, 2, 3):
        for req in grid:
            g = 156250 if req == 0 else int(math.floor(math.floor(req / T) * T))
            gu = g / 10.0
            for i in range(n):
                o = offsets(rng)
                k = math.floor((1000.0 + o) / gu) + 1
                rows.append({"cond": cond, "file": "synthetic", "pass": p, "req": req, "g_pre": g, "g_post": g,
                             "phase": "aligned", "d": k * gu - 1.0 + rng.random() * 0.5})
            for i in range(nr):
                ph = rng.random() * gu
                o = offsets(rng)
                k = math.floor((ph + 1000.0 + o) / gu) + 1
                rows.append({"cond": cond, "file": "synthetic", "pass": p, "req": req, "g_pre": g, "g_post": g,
                             "phase": "random", "d": k * gu - ph})
    return rows


def selftest():
    ok = True

    def check(label, cond):
        nonlocal ok
        ok &= bool(cond)
        print(f"  [{'ok ' if cond else 'FAIL'}] {label}")

    grid = list(range(4990, 5101, 2)) + [5150, 5200, 5300, 5500, 6000, 10000, 0]
    # 10 MHz-like fine lattice: the edge is set by the offset distribution alone
    prime = lambda r: 1.0 + r.random() * 1.0                                   # C0, tight
    idle = lambda r: (2.0 + r.expovariate(1 / 2.0)) if r.random() > 0.01 else 9.0   # C-state tail
    game = lambda r: (3.0 + r.expovariate(1 / 3.0)) if r.random() > 0.03 else 14.0  # contention tail
    data = (synth("prime95/normal", 10_000_000, prime, 1, grid) +
            synth("idle/normal", 10_000_000, idle, 2, grid) +
            synth("game/normal", 10_000_000, game, 3, grid))
    summ, moved = summarise(data)
    rec = decide(summ, None, data=data)
    e = {c: v["edge_hns"] for c, v in rec["conditions"].items()}
    print(f"  edges: {e}")
    check("edge ordering follows the latency tail: prime95 < idle < game",
          e["prime95/normal"] < e["idle/normal"] < e["game/normal"])
    check("worst edge is the game edge", rec["edge_worst_hns"] == e["game/normal"])
    check("recommended >= worst edge + 25 hns",
          rec["recommended_granted_hns"] >= rec["edge_worst_hns"] + 25)
    picks = community_pick(summ, data)
    pp = picks["prime95/normal"]["granted_hns"]
    check("community rule under Prime95 lands below the game edge (bistable in game)",
          pp < e["game/normal"])
    rnd = [r for (c, ph, g), r in summ.items() if ph == "random" and c == "idle/normal" and 5000 <= g <= 5100]
    check("random phase stays near 1 ms + half a tick for every value",
          all(abs(r["mean"] - (1000 + r["granted_us"] / 2)) < 40 for r in rnd))
    # a 187.5 kHz lattice: 0.507 grants 5066 with 13.2 us of margin; a heavy tail breaks it
    heavy = lambda r: (2.0 + r.expovariate(1 / 2.0)) if r.random() > 0.05 else 20.0
    d2 = synth("game/normal", 187_495, heavy, 4, grid) + synth("idle/normal", 187_495, prime, 5, grid)
    s2, _ = summarise(d2)
    r2 = decide(s2, None, data=d2)
    check("contingency fires when 0.507 is not clean under a load",
          r2.get("contingency", "").startswith("REPLACE"))
    check("replacement request grants a larger value than 0.507",
          (r2.get("recommended_granted_hns") or 0) > 5066)
    d3 = synth("idle/normal", 187_495, prime, 6, grid)
    s3, _ = summarise(d3)
    r3 = decide(s3, None, data=d3)
    check("contingency keeps 0.507 when it is clean", r3.get("contingency", "").startswith("KEEP r5070:"))
    slow = lambda r: 10.0 + r.random() * 2.0
    d4 = synth("idle/normal", 187_495, slow, 7, grid)
    s4, _ = summarise(d4)
    r4 = decide(s4, None, data=d4)
    check("clean but inside the margin is reported as MARGINAL",
          "MARGINAL" in r4.get("contingency", ""))
    plateau = sorted({r["req"] for r in d3 if r["g_pre"] == r3.get("recommended_granted_hns") and r["req"] > 0})
    check("R* is the top of its plateau, not the bottom (a shift moves the grant up)",
          len(plateau) > 1 and r3.get("recommended_request_hns") == plateau[-1] > plateau[0])
    check("k_min is strict: exactly 5000 hns needs 3 ticks", k_min_for(5000) == 3 and k_min_for(5066) == 2)
    # 2026-10-13: the floor keyed on the grant; the second-phase grids (protocol_addendum X2, X3, X5)
    g11 = list(range(4990, 5239, 4)) + [5300, 5500, 6000, 7500, 10000, 0]          # the 11/10 grid
    d5 = synth("prime95/normal", 10_000_000, prime, 8, g11, n=120, nr=20)
    for r in d5:                                   # the floor clamps the request (clamp.txt, AF011)
        if 0 < r["req"] < FINEST:
            r["g_pre"] = r["g_post"] = FINEST
    s5, _ = summarise(d5)
    r5 = decide(s5, None, data=d5)
    f5 = r5.get("finest_0.500", {}).get("prime95/normal", {})
    check("finest_0.500 measured on the 11/10 grid (no request 5000): granted 5000 via 4990, 4994, 4998",
          f5.get("measured") and f5.get("granted_hns") == 5000 and f5.get("requests") == [4990, 4994, 4998])
    gx2 = list(range(5000, 10001, 20)) + [12500, 15625, 20000, 50000, 156250]       # X2
    d6 = (synth("idle_full/normal", 10_000_000, idle, 9, gx2, n=100, nr=20) +
          synth("prime95_full/normal", 10_000_000, prime, 10, gx2, n=100, nr=20))
    s6, _ = summarise(d6)
    r6 = decide(s6, None, data=d6)
    check("X2 grid, loads idle_full and prime95_full, anchors to 156250: an edge per load and a recommendation",
          set(r6["conditions"]) == {"idle_full/normal", "prime95_full/normal"}
          and all(v["edge_hns"] for v in r6["conditions"].values()) and r6.get("recommended_granted_hns"))
    a156 = s6.get(("idle_full/normal", "aligned", 156250))
    check("the 156250 anchor is one tick (k_min 1) and is summarised", a156 and a156["k_min"] == 1 and a156["n"] == 300)
    check("X2 has no 5070 request: the contingency says so instead of guessing",
          "not measured" in r6.get("contingency", ""))
    lrows = [{"cond": c, "strategy": st, "fps": fps, "req": rq, "g": rq or 156250, "frame": f,
              "interval": 1e6 / fps + (50.0 if st == "naive" else 5.0), "spin": 0.0}
             for c in ("idle/normal", "prime95/normal") for st in ("naive", "hybrid", "hires") for fps in (144, 240)
             for rq in (0, 10000, 7500, 6000, 5500, 5146, 5070, 5000) for f in range(10)]
    lim = limiter_summary(lrows)
    check("X5 limiter: 8 resolutions x 3 strategies x 2 fps x 2 loads summarised",
          len(lim) == 96 and sorted({x["requested_hns"] for x in lim}) == [0, 5000, 5070, 5146, 5500, 6000, 7500, 10000])
    page = report_html(s6, r6, community_pick(s6, d6), lim, [], {})
    check("the report renders with the X2 anchors and the X5 table", "156250" in page and "late_over_1ms" in page)
    print()
    print("SELFTEST:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


# ---------------------------------------------------------------------------- main
class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"usage error: {message}", file=sys.stderr)
        sys.exit(3)


def main():
    ap = _Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sweeps", nargs="*", help="precision_*_raw.csv files (globs allowed)")
    ap.add_argument("--limiter", nargs="*", default=[], help="limiter_*_raw.csv files")
    ap.add_argument("--community", help="results.txt from micro-adjust-benchmark.ps1")
    ap.add_argument("--decide", nargs="*", default=None,
                    help="loads that decide (default: every load in the input)")
    ap.add_argument("--tau", type=float, default=TAU)
    ap.add_argument("--margin-us", type=float, default=MARGIN_US)
    ap.add_argument("--min-n", type=int, default=MIN_N)
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        sys.exit(selftest())
    if not args.sweeps:
        ap.error("give at least one precision_*_raw.csv, or --selftest")

    problems = []
    data = load_sweeps(args.sweeps, problems)
    lim_rows = load_limiter(args.limiter, problems) if args.limiter else []
    community = load_community(args.community, problems)
    if not data:
        print("NO USABLE SWEEP DATA")
        for p in problems:
            print("  !", p)
        sys.exit(2)
    summ, moved = summarise(data)
    rec = decide(summ, args.decide, tau=args.tau, margin_us=args.margin_us, min_n=args.min_n, data=data)
    picks = community_pick(summ, data)
    lim = limiter_summary(lim_rows) if lim_rows else []
    gmap = {}
    for r in data:
        if r["req"] > 0 and r["g_pre"] == r["g_post"]:
            gmap.setdefault(r["req"], r["g_pre"])
    rec["community_rule_picks"] = picks
    rec["grant_moved_during_measurement"] = [list(m) for m in moved]
    rec["input_problems"] = problems

    os.makedirs(args.out_dir, exist_ok=True)
    cols = ["cond", "phase", "granted_hns", "granted_us", "requests", "n", "mean", "sd", "p50", "p99",
            "max", "k_min", "extra", "rate", "margin_us"]
    with open(os.path.join(args.out_dir, "precision_summary.csv"), "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for k in sorted(summ):
            r = dict(summ[k])
            r["requests"] = " ".join(map(str, r["requests"]))
            for c in ("mean", "sd", "p50", "p99", "max", "margin_us", "rate"):
                if c in r and isinstance(r[c], float):
                    r[c] = round(r[c], 4)
            w.writerow(r)
    if lim:
        with open(os.path.join(args.out_dir, "limiter_summary.csv"), "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(lim[0].keys()))
            w.writeheader()
            w.writerows(lim)
    with open(os.path.join(args.out_dir, "precision_recommendation.json"), "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2, ensure_ascii=False)
    with open(os.path.join(args.out_dir, "precision_report.html"), "w", encoding="utf-8") as fh:
        fh.write(report_html(summ, rec, picks, lim, community, gmap))

    print("loads            :", ", ".join(sorted(rec["conditions"])))
    for c, v in sorted(rec["conditions"].items()):
        print(f"  {c:<18} background {v['background_rate']:.4f}  edge {v['edge_hns']}  "
              f"bistable {v['bistable_hns'] or '-'}  always extra {v['always_extra_hns'] or '-'}")
    for c, v in sorted(picks.items()):
        print(f"  community rule on {c:<18} -> request {v['request_hns']} (granted {v['granted_hns']}), "
              f"mean delta {v['mean_delta_us']} us")
    if moved:
        print(f"  excluded {len(moved)} (load, request, pass) whose grant moved during measurement")
    for p in problems[:10]:
        print("  ! input:", p)
    if rec.get("problems"):
        print()
        print("NO RECOMMENDATION:", "; ".join(rec["problems"]))
        print(f"written: {args.out_dir}")
        sys.exit(2)
    print()
    print(f"worst edge       : {rec['edge_worst_hns']} hns")
    print(f"recommended      : request {rec['recommended_request_hns']} hns "
          f"({rec['recommended_request_ms']:.4f} ms), granted {rec['recommended_granted_hns']} hns")
    print(f"contingency      : {rec['contingency']}")
    if rec.get("resolution_note"):
        print(f"note             : {rec['resolution_note']}")
    print(f"written          : {args.out_dir}")
    print()
    print("This is the Sleep(1) edge on this machine, under these loads. It says nothing about")
    print("frametimes by itself: read the limiter table, and the game benchmark.")


if __name__ == "__main__":
    main()
