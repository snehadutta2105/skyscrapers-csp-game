"""
benchmark.py -- compare CSP search strategies on generated Skyscrapers puzzles.

    python benchmark.py                      # 10 hard puzzles each for 4x4, 5x5, 6x6
    python benchmark.py --puzzles 20 --difficulty medium

Every strategy solves the SAME puzzles (seeds 0..k-1).  A run is stopped after
NODE_LIMIT assignments or TIME_LIMIT seconds and counts as "not solved".
Results are printed as a table and saved to benchmark_results.csv.
"""
import argparse
import csv
import random
import statistics

import skyscrapers as sk

NODE_LIMIT = 100_000
TIME_LIMIT = 3.0

STRATEGIES = [
    ("Plain backtracking", dict(mrv=False, inference="none")),
    ("+ MRV", dict(mrv=True, inference="none")),
    ("+ MRV + forward checking", dict(mrv=True, inference="fc")),
    ("+ MRV + AC-3 (MAC)", dict(mrv=True, inference="mac")),
    ("+ MRV + AC-3 + LCV", dict(mrv=True, inference="mac", lcv=True)),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", type=int, default=10)
    ap.add_argument("--sizes", type=int, nargs="+", default=[4, 5, 6])
    ap.add_argument("--difficulty", default="hard", choices=["easy", "medium", "hard"])
    ap.add_argument("--out", default="benchmark_results.csv")
    args = ap.parse_args()

    rows = []
    for n in args.sizes:
        puzzles = [sk.generate(n, args.difficulty, random.Random(seed)) for seed in range(args.puzzles)]
        for name, kw in STRATEGIES:
            solved, nodes, backs, times = 0, [], [], []
            for p in puzzles:
                sols, st = sk.solve_puzzle(p, node_limit=NODE_LIMIT, time_limit=TIME_LIMIT, **kw)
                solved += bool(sols)
                nodes.append(st.nodes)
                backs.append(st.backtracks)
                times.append(st.time_ms)
            rows.append({
                "size": f"{n}x{n}", "difficulty": args.difficulty, "strategy": name,
                "puzzles": len(puzzles), "solved": solved,
                "mean_assignments": round(statistics.mean(nodes), 1),
                "mean_backtracks": round(statistics.mean(backs), 1),
                "mean_time_ms": round(statistics.mean(times), 1),
            })
            print(f"{n}x{n} {name:28s} solved {solved:>2}/{len(puzzles)}  "
                  f"assignments {rows[-1]['mean_assignments']:>9}  time {rows[-1]['mean_time_ms']:>8} ms", flush=True)

    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\nSaved {args.out}")


if __name__ == "__main__":
    main()
