# Prompt cache selection under concurrent load

![Time to first token, aggregate output rate and reuse across four paired workload traces](workload-Y1YEtw/workload.png)

## Workload

Eight simulated users each submit eight questions. They share six llama.cpp manuals covering builds, Docker, multi-GPU use, Android, speculative decoding and supported operations. A user stays with one manual for four questions, then switches. Each request starts with a short or long excerpt (roughly 950 or 5,000 bytes) and ends with a question. These are standalone questions about shared material, with no generated assistant history.

Each trace has eight waves spaced 2.4 seconds apart. Within each wave the client shuffles users and spaces arrivals by either 270 ms or 35 ms, plus up to 29 ms of jitter per request. It launches each request on schedule even if earlier ones are still waiting. Greedy generation produces exactly 16, 32 or 48 tokens per request with early stopping disabled. This controls output work but limits what the experiment says about natural response lengths or answer quality.

## Measurement

Each seed (41–44) drives one pair of runs. The original rule runs first on odd seeds, the cost-aware rule first on even seeds. Each run starts a fresh server, warms it once and measures 64 requests. Both paths use the [Phase 3B patch](../benchmarks/llama-cache-cost.patch) on llama.cpp 8e821c7292c94a291e9b8e8ae4b4bf0debcb0e5b. Only the cost path enables the alternative scoring rule. The scheduler assigns slots automatically.

The laptop was an Apple M5 Pro with 48 GiB unified memory on macOS 26.6.2. Metal ran Qwen3-1.7B Q4_K_M with four 4,096-token slots and a 4,096 MiB RAM prompt cache. Background applications and thermals were uncontrolled.

Time to first token includes queueing and ends at the first streamed token ID. The 95th percentile is the 61st sorted value out of 64. Throughput divides total output tokens by wall time from first dispatch to last completion, including gaps. Reuse divides total cached prompt tokens by total input tokens. Restore counts come from server logs. The client aborts on a failed transfer or unexpected output length. One run per policy per trace leaves scheduling noise in the comparison.

[Raw traces](workload-Y1YEtw) · [Per-run summary](workload-Y1YEtw/summary.csv) · [Reproduction instructions](../README.md#replay-concurrent-document-questions)

## Results

The original rule reused more prompt tokens on all four traces and had lower median first-token latency on three. The cost-aware rule had lower p95 on two traces. With four paired traces this gives little evidence of a consistent tail improvement. Scheduled arrival gaps limit the throughput measurement, so these rates describe the offered workload rather than maximum capacity.

| Median across four run summaries | Original | Cost-aware |
|---|---:|---:|
| Median first token | 57.1 ms | 66.1 ms |
| p95 first token | 1120 ms | 1088 ms |
| Aggregate output tokens/s | 117.8 | 116.5 |
| Reused input tokens | 81.7% | 77.2% |

All 512 requests in the retained runs completed. During an edit to the runner, an extra invocation after shutdown failed to connect and overwrote the final stock CSV. The seed 44 stock run was repeated with a fresh server. Its replacement is included here.

Generated IDs matched exactly on 252 of 256 pairs. Differences occurred at seed/request 41/43, 42/54, 43/33 and 43/43. These observations alone cannot isolate the effect of batching, numerical variation or cache handling. Keep the original policy as the default pending repeatability checks.
