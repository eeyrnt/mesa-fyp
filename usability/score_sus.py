"""Score System Usability Scale responses (Brooke, 1996).

Usage:  python usability/score_sus.py sus_responses.csv [more.csv ...]   (e.g. the online and the in-person file together)
CSV columns: code,q1..q10 with answers 1-5, optional e1..e4 (counsellor questions). Codes starting S are students, C counsellors;
each group is summarised separately. Odd items count (answer - 1), even items (5 - answer); the sum x 2.5 gives 0-100.
"""
import csv
import sys

import numpy as np

# Bangor, Kortum and Miller (2009) adjective scale, lower bounds of each band's mean score
ADJECTIVES = [(85.5, "Excellent"), (72.6, "Good"), (52.0, "OK"), (39.2, "Poor"), (0.0, "Awful")]


def sus(answers) -> float:
    a = [int(x) for x in answers]
    if len(a) != 10 or any(v not in (1, 2, 3, 4, 5) for v in a):
        raise ValueError(f"need 10 answers from 1 to 5, got {answers}")
    return 2.5 * sum(v - 1 if i % 2 == 0 else 5 - v for i, v in enumerate(a))


def adjective(score: float) -> str:
    return next(name for low, name in ADJECTIVES if score >= low)


def summarise(scores, B=2000, seed=42):
    s = np.asarray(scores, float)
    boot = np.random.default_rng(seed).choice(s, size=(B, len(s))).mean(1)
    return {"n": len(s), "mean": float(s.mean()), "sd": float(s.std(ddof=1)) if len(s) > 1 else 0.0,
            "ci95": [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))], "adjective": adjective(s.mean())}


GROUPS = {"S": "Students", "C": "Counsellors"}


def main(*paths):
    rows = []
    for path in paths:
        with open(path, newline="") as f:
            rows += list(csv.DictReader(f))
    by_group = {}
    for r in rows:
        r["sus"] = sus([r[f"q{i}"] for i in range(1, 11)])
        by_group.setdefault(GROUPS.get(r["code"][:1].upper(), "Other"), []).append(r)
        print(f"{r['code']}: {r['sus']:.1f} ({adjective(r['sus'])})")
    for group, rs in by_group.items():
        s = summarise([r["sus"] for r in rs])
        print(f"\n{group}: SUS mean {s['mean']:.1f} (SD {s['sd']:.1f}, 95% CI {s['ci95'][0]:.1f} to {s['ci95'][1]:.1f}), n={s['n']}: "
              f"{s['adjective']}. Above 68 = above the published average (Sauro, 2011).")
        for e in ("e1", "e2", "e3", "e4"):
            vals = [int(r[e]) for r in rs if (r.get(e) or "").strip()]
            if vals:
                print(f"  {e.upper()} mean {np.mean(vals):.1f} (n={len(vals)})")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(*sys.argv[1:])
