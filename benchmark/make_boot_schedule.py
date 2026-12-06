#!/usr/bin/env python3
"""
make_boot_schedule.py - turn "reboot between states and interleave them" into
an executable, frozen schedule.

WHY THIS EXISTS

    An instruction to interleave S0, S1, S2, S0, S1, S2 is not a schedule. If
    every persistent state requires a reboot, then the state is confounded with
    the boot instance, the time of day, the warming trajectory, background
    update activity, and the order in which the states were visited. A fixed
    repeating order confounds it with order specifically: S1 is always measured
    on a warmer machine than S0.

    The fix is standard and cheap: counterbalanced blocks, randomised within a
    block, with the order rotated across blocks so every state occupies every
    position an equal number of times.

WHAT IT PRODUCES

    A CSV, one row per boot, in the order you will physically execute it, with
    boot_id, block_id, day_id, position and the state. Also a JSON manifest
    containing the seed and the counterbalance check, so the schedule is
    reproducible and auditable.

    The schedule is FROZEN once generated. If you deviate, you log the
    deviation; you do not regenerate with a new seed.

USAGE
    python make_boot_schedule.py --states S0 S0p S1 --blocks 6 --seed 20260810
    python make_boot_schedule.py --states S0 S0p S1 --blocks 6 --runs-per-boot 5 \
        --boots-per-day 6 --out boot_schedule.csv
"""

import argparse
import csv
import hashlib
import json
import random
import sys
from collections import Counter, defaultdict


def latin_rotations(states, blocks, rng):
    """Counterbalanced orders: rotate a shuffled base order across blocks so
    each state visits each position equally often when blocks is a multiple of
    len(states). Within-block order is the rotation, not a fresh shuffle, so
    the counterbalance is exact rather than approximate."""
    base = list(states)
    rng.shuffle(base)
    k = len(base)
    orders = []
    for b in range(blocks):
        rot = b % k
        order = base[rot:] + base[:rot]
        if (b // k) % 2 == 1:          # reverse alternate sweeps: kills linear drift
            order = order[::-1]
        orders.append(order)
    return base, orders


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--states", nargs="+", required=True,
                    help="persistent states, one boot each, e.g. S0 S0p S1")
    ap.add_argument("--blocks", type=int, default=6,
                    help="independent blocks; use a multiple of the number of states")
    ap.add_argument("--runs-per-boot", type=int, default=5)
    ap.add_argument("--boots-per-day", type=int, default=6)
    ap.add_argument("--seed", type=int, default=20260810)
    ap.add_argument("--out", default="boot_schedule.csv")
    ap.add_argument("--manifest", default="boot_schedule_manifest.json")
    args = ap.parse_args()

    k = len(args.states)
    if k < 2:
        sys.exit("at least two states are required")
    if args.blocks % k:
        print(f"WARNING: {args.blocks} blocks is not a multiple of {k} states. "
              f"The counterbalance will be approximate. Consider {k*(args.blocks//k+1)}.")

    rng = random.Random(args.seed)
    base, orders = latin_rotations(args.states, args.blocks, rng)

    rows, boot = [], 0
    for b, order in enumerate(orders, start=1):
        for pos, st in enumerate(order, start=1):
            boot += 1
            rows.append({
                "boot_id": f"boot{boot:03d}",
                "block_id": f"block{b:02d}",
                "day_id": f"day{((boot - 1)//max(1, args.boots_per_day)) + 1:02d}",
                "position_in_block": pos,
                "state": st,
                "runs_planned": args.runs_per_boot,
                "apply_verified": "",
                "warmup_complete": "",
                "revert_verified": "",
                "positive_control": "",
                "granted_hns_observed": "",
                "build": "",
                "vbs": "",
                "deviation_note": "",
            })

    pos_counts = defaultdict(Counter)
    for r in rows:
        pos_counts[r["state"]][r["position_in_block"]] += 1
    balanced = len({tuple(sorted(c.items())) for c in pos_counts.values()}) == 1

    with open(args.out, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    h = hashlib.sha256(open(args.out, "rb").read()).hexdigest()
    meta = {
        "seed": args.seed, "states": args.states, "blocks": args.blocks,
        "base_order": base, "orders": orders,
        "boots": len(rows), "runs_per_boot": args.runs_per_boot,
        "planned_runs_per_state": args.blocks * args.runs_per_boot,
        "counterbalanced": balanced,
        "position_counts": {s: dict(c) for s, c in pos_counts.items()},
        "schedule_sha256": h,
        "frozen": True,
        "note": ("This schedule is frozen. Deviations are logged in "
                 "deviation_note, never fixed by regenerating with a new seed."),
    }
    with open(args.manifest, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2, ensure_ascii=False)

    print(f"states                : {', '.join(args.states)}")
    print(f"blocks                : {args.blocks}")
    print(f"boots                 : {len(rows)}  ({args.runs_per_boot} runs each)")
    print(f"runs per state        : {args.blocks * args.runs_per_boot}")
    print(f"counterbalanced       : {'YES, each state occupies each position equally' if balanced else 'NO, see the warning above'}")
    print(f"position counts       : {json.dumps({s: dict(c) for s, c in pos_counts.items()})}")
    print(f"schedule              : {args.out}   sha256 {h[:16]}...")
    print(f"manifest              : {args.manifest}")
    print()
    print("Execute the rows in order. Fill apply_verified, warmup_complete,")
    print("revert_verified, positive_control, granted_hns_observed, build and vbs")
    print("as you go. Any departure from the printed order goes in deviation_note.")


if __name__ == "__main__":
    main()
