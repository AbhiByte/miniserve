# Diagnosing cache selection under load

![Paired timing and reuse measurements](diagnostics-Xqi7se/diagnostics.png)

## Findings

The cost-aware rule evaluated 165,484 input tokens versus 110,278 for stock (+50.1%). It reused a smaller fraction of input in all eight pairs. No capacity evictions occurred. The original rule remains the default.

| Median across eight runs per policy | Stock | Cost-aware |
|---|---:|---:|
| Median first token | 134.7 ms | 282.1 ms |
| p95 first token | 1,413 ms | 1,604 ms |
| Mean queue to admission | 289 ms | 368 ms |
| Mean time from first deferral, including zero for immediate admission | 215 ms | 292 ms |
| Prompt reuse | 80.5% | 70.7% |
| Output tokens/s | 115.7 | 114.1 |
| Median save | 3.50 ms | 3.34 ms |
| Median restore | 3.94 ms | 3.62 ms |
| Median time in archive before restore | 2.80 s | 1.79 s |
| Total restored MiB divided by restore ms per run | 17.3 | 20.3 |

Cost-aware restored long excerpts for short questions 57 times versus zero for stock. Of these, 52 had later demand for the long excerpt. Deduplicating by follow-up request gives 48 matched probes. On those probes the cost-aware median was 1,057.5 tokens recomputed versus 7 for stock. A total of 32 crossed the 100-token threshold under cost-aware versus zero under stock. The active slot can lose a long suffix even when the RAM archive has ample space.

Median first-token latency was higher under cost-aware in seven pairs. Mean admission delay rose in six, while p95 and throughput each split four ways. Individual transfers sometimes took hundreds of milliseconds. This variability and the small number of traces limit timing conclusions. The next discriminating test is to preserve the long archive entry on short restores and replay the same traces.

Different generated token sequences occurred in 8/256 stock repeats, 6/256 cost-aware repeats and 18/512 cross-policy pairs. Greedy decoding varied within both policies. These comparisons cannot isolate the source of output differences.

## Experiment design

The [Phase 3C document workload](workload.md) uses eight simulated users, six manuals, four slots, and alternating steady and burst arrivals. Each of four traces ran twice per policy. Runs used fresh servers, with policy order reversed on the second pass. Chart labels 1–4 correspond to seeds 41–44 and A/B denote passes. Every run used the same instrumented llama.cpp binary, Metal, Qwen3-1.7B Q4_K_M, 4096 tokens per slot and a 4096 MiB prompt archive on an Apple M5 Pro with 48 GiB unified memory. Background activity was uncontrolled.

The only policy difference is the Phase 3B selector. The client attaches a request ID and captures the first streamed token. A server clock measures queue insertion through slot assignment, including scheduling and retries. The narrower deferred interval starts when the scheduler first finds no slot available. Neither includes the subsequent cache update. Cache transfers for one request can delay other requests. Avoid adding these costs across concurrent requests to estimate server wall time.

![State transfer costs and matched follow-ups](diagnostics-Xqi7se/transfers.png)

A long-to-short transition means that a saved state from a long excerpt was restored for a short excerpt of the same manual. The engine moves the saved state out of the archive on restore. The shorter prompt can then overwrite its suffix. We find the next long request for that manual in admission order and compare the same request ID across policies. We count a substantial recomputation when over 100 input tokens were evaluated, well above the question length. A second copy can survive elsewhere. The follow-up analysis selects cases based on the cost-aware run, so it describes a possible mechanism rather than an unbiased estimate of overall impact.

## Recorded data

- [Run summaries](diagnostics-Xqi7se/summary.csv), [joined request events](diagnostics-Xqi7se/requests.csv), [matched follow-ups](diagnostics-Xqi7se/followups.csv) and [output comparisons](diagnostics-Xqi7se/outputs.csv).
- [First pass](diagnostics-Xqi7se/pass-1) and [second pass](diagnostics-Xqi7se/pass-2) include client CSVs, restore counts and server event logs. IDs restart at zero in each run. The warm-up carries no trace ID.
- Event files record request ID, slot, resident owner, selected owner, queue time, deferred time and update time for each request. A negative owner means untracked or empty. Save events record owner, bytes and save time. Restore events add residence time and common prefix length. Eviction events record owner and residence time when a size or token limit forces removal. Times in raw events are microseconds. Save time includes allocation and serialization. Restore time measures state loading before archive entry removal. Residence time covers completed saves through restoration start for restored entries only.

## Reproduce

Start with llama.cpp revision `8e821c7292c94a291e9b8e8ae4b4bf0debcb0e5b` beside MiniServe. Apply each patch once in order. Skip the first patch if the Phase 3B policy is already installed. Run from MiniServe with the server stopped.

```sh
git -C ../llama.cpp apply ../miniserve/benchmarks/llama-cache-cost.patch
git -C ../llama.cpp apply ../miniserve/benchmarks/llama-cache-trace.patch
cmake -S ../llama.cpp -B ../llama.cpp/build -DCMAKE_BUILD_TYPE=Release -DGGML_METAL=ON
cmake --build ../llama.cpp/build --target llama-server -j 8
./benchmarks/compare-workload.sh --diagnose
uv run --with matplotlib python benchmarks/diagnose.py results/diagnostics-Xqi7se
```

Replace the final path with the directory printed by the runner to analyze a fresh replay. The runner enables MINISERVE_TRACE for diagnostic runs. Instrumentation and logging add overhead, so compare policies within this experiment.
