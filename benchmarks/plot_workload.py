"""Validate paired workload replays, summarize each run and plot the results."""
import argparse
import csv
import json
from math import ceil
from statistics import median
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def summarize(path):
    with path.open() as source:
        rows = list(csv.DictReader(source))
    if [int(r["id"]) for r in rows] != list(range(64)):
        raise ValueError(f"Incomplete workload in {path}")
    for row in rows:
        if len(json.loads(row["ids"])) != int(row["output"]) or not 0 < float(row["ttft_ms"]) <= float(row["elapsed_ms"]):
            raise ValueError(f"Invalid response in {path}")
    ttft = sorted(float(r["ttft_ms"]) for r in rows)
    duration = max(float(r["finish_ms"]) for r in rows) - min(float(r["start_ms"]) for r in rows)
    reused = sum(int(r["reused"]) for r in rows)
    computed = sum(int(r["computed"]) for r in rows)
    return rows, {
        "p50_ms": median(ttft),
        "p95_ms": ttft[ceil(.95 * len(rows)) - 1],
        "tokens_per_second": 1000 * sum(int(r["output"]) for r in rows) / duration,
        "reuse_percent": 100 * reused / (reused + computed),
        "restores": int(path.with_suffix(".restores").read_text()),
        "median_elapsed_ms": median(float(r["elapsed_ms"]) for r in rows),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory
    results = []
    identical = 0
    for seed in range(41, 45):
        paired = []
        for policy in ("stock", "cost"):
            rows, metrics = summarize(folder / f"{policy}-{seed}.csv")
            results.append(dict(seed=seed, policy=policy, **metrics))
            paired.append(rows)
        for a, b in zip(*paired):
            if any(a[k] != b[k] for k in ("user", "document", "bytes", "arrival_ms", "output")):
                raise ValueError("Mismatched workload")
            identical += a["ids"] == b["ids"]
    print(f"{identical}/256 matching output sequences")
    with (folder / "summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=results[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)

    panels = [
        ("p50_ms", "Median time to first token", "Milliseconds"),
        ("p95_ms", "95th percentile time to first token", "Milliseconds"),
        ("tokens_per_second", "Aggregate generation rate", "Output tokens per second"),
        ("reuse_percent", "Prompt tokens reused", "Percent"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(10, 6.4))
    fig.subplots_adjust(left=.09, right=.96, bottom=.10, top=.80, hspace=.78, wspace=.29)
    fig.text(.06, .93, "Prompt cache selection under load", family="serif", fontsize=17)
    fig.text(.06, .875, "M5 Pro   ·   Qwen3-1.7B Q4_K_M   ·   8 simulated users   ·   4 slots   ·   64 requests per run")
    for ax, (field, title, unit) in zip(axes.flat, panels):
        for i in range(4):
            ax.plot([r[field] for r in results[2*i:2*i+2]], [i, i], color="#aab4bc", zorder=1)
        for offset, label, color, marker in [(0, "Stock", "#414854", "o"), (1, "Cost-aware", "#0079af", "D")]:
            values = [r[field] for r in results[offset::2]]
            ax.scatter(values, range(4), color=color, marker=marker, label=label, s=46, zorder=2)
            print(field, label, round(median(values), 2))
        ax.set_yticks(range(4), [f"Trace {n}" for n in range(1, 5)])
        ax.set_ylim(3.6, -.6)
        ax.margins(x=.12)
        ax.set_title(title, loc="left", family="serif", fontsize=13)
        ax.set_xlabel(unit)
        ax.grid(axis="x", alpha=.2)
        ax.spines[["left", "right", "top"]].set_visible(False)
    fig.legend(*axes[0, 0].get_legend_handles_labels(), loc="upper right", bbox_to_anchor=(.99,.95), ncol=2, frameon=False)
    fig.savefig(folder / "workload.png", dpi=180)


if __name__ == "__main__":
    main()
