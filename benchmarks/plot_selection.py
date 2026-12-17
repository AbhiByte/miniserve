"""Check paired trials and plot client time to first token."""
import argparse
import csv
from pathlib import Path
from statistics import median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("directory", type=Path)
args = parser.parse_args()
cases = {
    "retention_floor": "Below 25% retention",
    "retention_tradeoff": "Longer match, lower retention",
    "small_gain": "Eight extra tokens",
    "clear_winner": "Clear archive win",
    "resident_wins": "Clear resident win",
}
data = {}
for trial in range(1, 5):
    for policy in ("stock", "cost"):
        with (args.directory / f"{policy}-{trial}.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        if len(rows) != len(cases) or {r["case"] for r in rows} != set(cases):
            raise ValueError("Incomplete trial")
        for row in rows:
            if int(row["trial"]) != trial or row["reused"] not in (row["archive_match"], row["resident_match"]):
                raise ValueError(row)
            data[policy, trial, row["case"]] = row

fig, ax = plt.subplots(figsize=(9, 4.4))
fig.subplots_adjust(left=.31, top=.79, bottom=.16, right=.97)
fig.text(.04, .91, "Cache selection on Apple M5 Pro", family="serif", fontsize=19)
fig.text(.04, .84, "Qwen3-1.7B Q4_K_M on Metal   ·   1,024-token probes   ·   Bars show medians, dots show individual trials", fontsize=10)
for i, case in enumerate(cases):
    matches = sum(data["stock", t, case]["output_ids"] == data["cost", t, case]["output_ids"] for t in range(1, 5))
    print(case, "identical outputs", matches)
    for policy, delta, color in [("stock", -.19, "#525c68"), ("cost", .19, "#136e9e")]:
        rows = [data[policy, t, case] for t in range(1, 5)]
        times = [float(r["ttft_ms"]) for r in rows]
        print(policy, median(times), {r["reused"] for r in rows})
        ax.barh(i + delta, median(times), height=.29, color=color, alpha=.6,
                label=policy.capitalize() if i == 0 else None)
        ax.scatter(times, [i + delta] * len(times), s=19, color=color, zorder=3)
ax.set_yticks(range(len(cases)), cases.values())
ax.invert_yaxis()
ax.set_xlabel("Time to first token (ms)")
ax.spines[["right", "top", "left"]].set_visible(False)
ax.legend(loc="upper right", bbox_to_anchor=(1, 1.32), ncol=2, frameon=False)
fig.savefig(args.directory / "selection.png", dpi=180)
