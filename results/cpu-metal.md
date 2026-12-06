# CPU versus Metal on Apple M5 Pro

![CPU and Metal trial medians and post-trial resident memory](cpu-metal.png)

This comparison used the [sequential baseline workload](metal-q4.md) on the same Mac and llama.cpp revision. Each backend received a fresh server for each trial. CPU used `--device none --gpu-layers 0`, and Metal used `--device MTL0 --gpu-layers all`. The startup logs reported 0/29 and 29/29 layers offloaded, respectively. Other runtime flags and sampling parameters were identical. The pair order was CPU/Metal, Metal/CPU, CPU/Metal. Background activity, power and thermals were uncontrolled.

Each row gives the median of 25 measured requests after three warm-ups. RSS is the server process's resident memory sampled after the trial. The sample excludes a separate accounting of GPU allocations and gives no peak-memory measurement.

| Pair | Backend and raw data | Prefill (tokens/s) | Decode (tokens/s) | End-to-end (ms) | RSS (MiB) |
|---:|---|---:|---:|---:|---:|
| 1 | [cpu](cpu-metal-AWviba/cpu-1.csv) | 153.4 | 50.10 | 2660 | 2656 |
| 1 | [metal](cpu-metal-AWviba/metal-1.csv) | 243.4 | 72.81 | 1823 | 1818 |
| 2 | [cpu](cpu-metal-AWviba/cpu-2.csv) | 145.5 | 48.77 | 2728 | 2510 |
| 2 | [metal](cpu-metal-AWviba/metal-2.csv) | 283.6 | 80.45 | 1648 | 1861 |
| 3 | [cpu](cpu-metal-AWviba/cpu-3.csv) | 152.9 | 52.81 | 2529 | 2657 |
| 3 | [metal](cpu-metal-AWviba/metal-3.csv) | 245.1 | 77.46 | 1717 | 1778 |

Across pairs, median Metal/CPU speedups were 1.60× for prefill and 1.47× for decode. Median paired end-to-end latency fell by 32.1%. These results describe a single client with a short prompt and 128 generated tokens.

Regenerate the Matplotlib figure from the repository root:

```sh
uv run --with matplotlib python benchmarks/plot_backends.py results/cpu-metal-AWviba results/cpu-metal.png
```
