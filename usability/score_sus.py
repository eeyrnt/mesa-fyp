"""Score System Usability Scale responses (Brooke, 1996).

Usage:  python usability/score_sus.py sus_responses.csv
CSV columns: code,q1..q10 with answers 1-5. Odd items count (answer - 1), even items (5 - answer); the sum x 2.5 gives 0-100.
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


def main(path):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    scores = {}
    for r in rows:
        scores[r["code"]] = sus([r[f"q{i}"] for i in range(1, 11)])
        print(f"{r['code']}: {scores[r['code']]:.1f} ({adjective(scores[r['code']])})")
    s = summarise(list(scores.values()))
    print(f"\nSUS mean {s['mean']:.1f} (SD {s['sd']:.1f}, 95% CI {s['ci95'][0]:.1f} to {s['ci95'][1]:.1f}), n={s['n']}: "
          f"{s['adjective']}. Above 68 = above the published average (Sauro, 2011).")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
