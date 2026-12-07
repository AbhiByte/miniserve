"""Plot paired backend or quantization trials."""

import argparse
import csv
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator


def read_trial(directory, backend, pair):
    path = directory / f"{backend}-{pair}.csv"
    with path.open() as stream:
        rows = list(csv.DictReader(stream))

    def midpoint(column):
        return median(float(row[column]) for row in rows)

    return (
        midpoint("prompt_tokens_per_sec"),
        midpoint("generation_tokens_per_sec"),
        midpoint("elapsed_ms") / 1000,
        int(path.with_suffix(".rss-kib").read_text()) / 1024**2,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Paired trial results directory")
    parser.add_argument("output", type=Path, help="Output figure, e.g. results/cpu-metal.png")
    parser.add_argument("--quantization", action="store_true")
    args = parser.parse_args()

    styles = {"cpu": ("o", "#454c54"), "metal": ("D", "#176ca4")}
    title = "CPU and Metal inference on Apple M5 Pro"
    model = "Qwen3-1.7B Q4_K_M"
    if args.quantization:
        styles = {"Q8_0": ("o", "#454c54"), "Q4_K_M": ("D", "#176ca4")}
        title = "Weight quantization on Apple M5 Pro"
        model = "Qwen3-1.7B on Metal"
    trials = {
        backend: [read_trial(args.directory, backend, pair) for pair in (1, 2, 3)]
        for backend in styles
    }
    panels = [
        ("Prompt processing", "Input tokens per second"),
        ("Token generation", "Output tokens per second"),
        ("Request latency", "Seconds"),
        ("Resident memory after trial", "GiB"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(9, 5.9))
    fig.subplots_adjust(left=.085, right=.965, bottom=.11, top=.80, hspace=.85, wspace=.32)
    fig.text(.085, .94, title, fontsize=19, family="serif")
    fig.text(.085, .885, f"{model}   ·   19 input tokens   ·   128 output tokens", fontsize=10)
    handles = [
        Line2D([], [], marker=marker, color=color, linestyle="none", label={"cpu": "CPU", "metal": "Metal"}.get(backend, backend))
        for backend, (marker, color) in styles.items()
    ]
    fig.legend(handles=handles, loc="center right", bbox_to_anchor=(.97, .897),
               frameon=False, ncol=2, handletextpad=.25, columnspacing=1)
    for metric, (ax, (title, unit)) in enumerate(zip(axes.flat, panels)):
        for pair in range(3):
            endpoints = [trials[b][pair][metric] for b in styles]
            ax.plot(endpoints, [pair, pair], color="#b8c0c6", linewidth=1.4)
        for backend, (marker, color) in styles.items():
            ax.scatter([row[metric] for row in trials[backend]], range(3),
                       s=45, marker=marker, color=color, zorder=3)
        ax.set_title(title, loc="left", fontsize=13, family="serif", pad=8)
        ax.set_xlabel(unit, fontsize=9)
        ax.set_yticks(range(3), ["Pair 1", "Pair 2", "Pair 3"])
        ax.set_ylim(2.55, -.55)
        ax.margins(x=.15)
        ax.xaxis.set_major_locator(MaxNLocator(5))
        ax.grid(axis="x", color="#e1e4e7", linewidth=.7)
        ax.set_axisbelow(True)
        ax.spines[["top", "left", "right"]].set_visible(False)
        ax.spines["bottom"].set_color("#adb3b9")
        ax.tick_params(length=0, labelsize=9, pad=4)
    fig.savefig(args.output, dpi=200, facecolor="white")


if __name__ == "__main__":
    main()
