"""Join engine events with paired workload replays and measure repeatability."""
import argparse
import csv
from statistics import mean, median
from pathlib import Path

from plot_workload import summarize, plt


def write(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_run(path):
    rows, metrics = summarize(path)
    requests, saves, restores, evictions = [], [], [], []
    with path.with_suffix(".events").open() as stream:
        for kind, *fields in csv.reader(stream):
            values = list(map(int, fields))
            if kind == "request":
                idx, slot, resident, source, queue, wait, update = values
                row = rows[idx]
                requests.append(dict(id=idx, slot=slot, resident=resident, source=source,
                                     queue_ms=queue/1000, deferred_ms=wait/1000,
                                     update_ms=update/1000, reused=int(row["reused"]),
                                     computed=int(row["computed"]), ttft_ms=float(row["ttft_ms"])))
            elif kind == "save":
                saves.append(values)
            elif kind == "restore":
                restores.append(values)
            elif kind == "evict":
                evictions.append(values)
            else:
                raise ValueError(kind)
    if sorted(r["id"] for r in requests) != list(range(64)) or len(restores) != metrics["restores"]:
        raise ValueError(f"Incomplete events in {path}")
    if any(r["queue_ms"] < r["deferred_ms"] or r["queue_ms"] > r["ttft_ms"] for r in requests):
        raise ValueError(f"Invalid queue timing in {path}")

    # A saved long excerpt can be consumed by a short query on the same manual.
    # Check later demand in admission order, even if a different copy survives.
    transitions = []
    for pos, req in enumerate(requests):
        if req["source"] < 0 or req["source"] == req["resident"]:
            continue
        old, current = rows[req["source"]], rows[req["id"]]
        if int(old["bytes"]) < 4000 or int(current["bytes"]) > 2000 or old["document"] != current["document"]:
            continue
        event = dict(source=req["source"], short_id=req["id"], next_long_id=None,
                     recomputed=None, reused=None)
        transitions.append(event)
        for later in requests[pos+1:]:
            future = rows[later["id"]]
            if future["document"] == old["document"] and int(future["bytes"]) > 4000:
                event.update(next_long_id=later["id"], recomputed=later["computed"], reused=later["reused"])
                break
    metrics.update(
        saves=len(saves), evictions=len(evictions),
        save_ms=median(v[2] for v in saves)/1000,
        restore_ms=median(v[2] for v in restores)/1000,
        residence_ms=median(v[3] for v in restores)/1000,
        transfer_ms_per_request=sum(v[2] for v in saves+restores)/64000,
        queue_ms=mean(r["queue_ms"] for r in requests),
        deferred_ms=mean(r["deferred_ms"] for r in requests),
        mean_ttft_ms=mean(r["ttft_ms"] for r in requests),
        update_ms=mean(r["update_ms"] for r in requests),
        computed=sum(r["computed"] for r in requests),
        long_to_short=len(transitions),
        later_long=sum(t["next_long_id"] is not None for t in transitions),
        later_recompute=sum((t["recomputed"] or 0) > 100 for t in transitions),
        restore_mib_per_ms=sum(v[1] for v in restores)*1000/2**20/sum(v[2] for v in restores),
    )
    return rows, metrics, requests, transitions


def chart(results, folder):
    panels = [("p50_ms", "Median first token", "ms"),
              ("queue_ms", "Mean time to slot admission", "ms"),
              ("reuse_percent", "Input tokens reused", "%"),
              ("transfer_ms_per_request", "Mean save + restore time per request", "ms")]
    fig, axes = plt.subplots(2, 2, figsize=(10, 7))
    fig.subplots_adjust(left=.09, right=.96, top=.81, bottom=.09, hspace=.55, wspace=.28)
    fig.text(.05, .93, "Where the first-token delay comes from", family="serif", fontsize=18)
    fig.text(.05, .87, "Qwen3-1.7B on M5 Pro   ·   Four traces replayed twice   ·   64 requests per run")
    for ax, (key, title, unit) in zip(axes.flat, panels):
        for i in range(8):
            ax.plot([r[key] for r in results[2*i:2*i+2]], [i, i], color="#bcc5cb", zorder=1)
        for offset, label, color, marker in [(0, "Stock", "#435060", "o"), (1, "Cost-aware", "#007ea0", "D")]:
            ax.scatter([r[key] for r in results[offset::2]], range(8), color=color,
                       marker=marker, s=34, label=label, zorder=2)
        ax.set_yticks(range(8), [f"{i}{suffix}" for i in range(1, 5) for suffix in "AB"])
        ax.set_ylim(7.6, -.6)
        ax.margins(x=.10)
        ax.set_title(title, loc="left", fontsize=12, family="serif")
        ax.set_xlabel(unit)
        ax.grid(axis="x", alpha=.2)
        ax.spines[["top", "right", "left"]].set_visible(False)
    fig.legend(*axes[0, 0].get_legend_handles_labels(), loc="upper right", ncol=2, frameon=False)
    fig.savefig(folder / "diagnostics.png", dpi=180)


def plot_transfers(folder, followups):
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6))
    fig.subplots_adjust(left=.09, right=.97, top=.77, bottom=.16, wspace=.36)
    fig.text(.05, .91, "Saved states and follow-up requests", family="serif", fontsize=18)
    ax = axes[0]
    for kind, label, color in [("save", "Save", "#515c6b"), ("restore", "Restore", "#037ba4")]:
        samples = []
        for path in sorted(folder.glob("pass-*/*.events")):
            with path.open() as stream:
                samples.extend((int(r[2])/2**20, int(r[3])/1000) for r in csv.reader(stream) if r[0] == kind)
        x, y = zip(*samples)
        ax.scatter(x, y, color=color, alpha=.35, s=12, label=label)
    ax.set_yscale("log")
    ax.plot([20, 220], [2, 22], "--", color="#a44b09", label="10 MiB/ms estimate")
    ax.legend(frameon=False, fontsize=8)
    ax.set(xlabel="Serialized state (MiB)", ylabel="Time (ms, log scale)")
    ax.set_title("Measured transfer costs", loc="left", family="serif")
    ax = axes[1]
    # Several short restores can precede the same follow-up. Count that probe once.
    unique = {(r["seed"], r["repeat"], r["next_long_id"]): r for r in followups
              if r["policy"] == "cost" and r["next_long_id"] is not None}
    counts = [sum(r[key] > 100 for r in unique.values())
              for key in ("other_policy_computed", "recomputed")]
    bars = ax.bar(["Stock", "Cost-aware"], counts, width=.55, color=["#515c6b", "#037ba4"])
    ax.bar_label(bars, padding=4)
    ax.set_ylim(0, max(len(unique), 1))
    ax.set_ylabel("Requests recomputing over 100 tokens")
    ax.set_title(f"Next long request ({len(unique)} matched pairs)", loc="left", family="serif")
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=.18)
    fig.savefig(folder / "transfers.png", dpi=180)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory
    results, differences, events, followups = [], [], [], []
    for seed in range(41, 45):
        runs = {}
        for repeat in (1, 2):
            for policy in ("stock", "cost"):
                path = folder / f"pass-{repeat}" / f"{policy}-{seed}.csv"
                rows, metrics, requests, transitions = read_run(path)
                runs[policy, repeat] = rows
                tags = dict(seed=seed, repeat=repeat, policy=policy)
                results.append({**tags, **metrics})
                followups.extend({**tags, **event} for event in transitions)
                events.extend({**tags, **r} for r in requests)
        for a, b in [(("stock", i), ("cost", i)) for i in (1, 2)] + [((p, 1), (p, 2)) for p in ("stock", "cost")]:
            for x, y in zip(runs[a], runs[b]):
                if any(x[k] != y[k] for k in ("id", "user", "document", "arrival_ms", "bytes", "output")):
                    raise ValueError("Workload mismatch")
                differences.append(dict(seed=seed, id=x["id"], left=a[0]+str(a[1]),
                                        right=b[0]+str(b[1]), different=int(x["ids"] != y["ids"])))
    lookup = {(r["seed"], r["repeat"], r["policy"], r["id"]): r for r in events}
    for item in followups:
        other = "stock" if item["policy"] == "cost" else "cost"
        pair = lookup.get((item["seed"], item["repeat"], other, item["next_long_id"]))
        item["other_policy_computed"] = pair["computed"] if pair else None
    if followups:
        write(folder / "followups.csv", followups)
    write(folder / "summary.csv", results)
    write(folder / "requests.csv", events)
    write(folder / "outputs.csv", differences)
    chart(results, folder)
    plot_transfers(folder, followups)


if __name__ == "__main__":
    main()
