"""Plot the three paired trials for each prefix and prompt length."""
import argparse
import csv
from statistics import median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("csv")
parser.add_argument("output")
args = parser.parse_args()
with open(args.csv) as source:
    rows = list(csv.DictReader(source))

fig, axes = plt.subplots(2, 2, figsize=(9, 6.5))
fig.subplots_adjust(left=.10, right=.97, top=.79, bottom=.13, hspace=.47, wspace=.23)
fig.text(.055, .93, "Time to first token by shared prefix", family="serif", fontsize=20)
fig.text(.055, .875, "Qwen3-1.7B Q4_K_M on M5 Pro   ·   Medians of three trials   ·   Shading shows range", fontsize=10)
prefixes = [0, 25, 50, 75, 100]
for ax, length in zip(axes.flat, [128, 512, 1024, 3072]):
    for cache, label, color, marker in [
        ("0", "Reuse off", "#555962", "o"), ("1", "Reuse on", "#096da6", "D")
    ]:
        samples = []
        for pct in prefixes:
            group = [r for r in rows if int(r["length"]) == length
                     and int(r["prefix_pct"]) == pct and r["cache"] == cache]
            if sorted(r["trial"] for r in group) != ["1", "2", "3"]:
                raise ValueError(f"Incomplete trials for {length}, {pct}, {cache}")
            samples.append([float(r["ttft_ms"]) for r in group])
        ax.fill_between(prefixes, [min(s) for s in samples], [max(s) for s in samples],
                        color=color, alpha=.13, linewidth=0)
        ax.plot(prefixes, [median(s) for s in samples], color=color,
                marker=marker, markersize=5, label=label)
    ax.set_title(f"{length:,} input tokens", loc="left", family="serif", fontsize=13)
    ax.set_xticks(prefixes, [f"{x}%" for x in prefixes])
    ax.set_ylim(bottom=0)
    ax.set_ylabel("Milliseconds")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=.25)
    ax.set_axisbelow(True)
fig.legend(*axes[0, 0].get_legend_handles_labels(), loc="upper right",
           bbox_to_anchor=(.98, .985), ncol=2, frameon=False)
fig.text(.53, .035, "Share of input tokens matching the previous prompt", ha="center")
fig.savefig(args.output, dpi=200)
