# Choosing between a saved prompt and the active slot

![First-token latency for five cases](selection-XEFg1f/selection.png)

The default selector requires at least 25% retention of a saved prompt and strict improvements in both retained fraction and matching token count. The experimental selector scores compatible states in milliseconds. Each reusable token saves an estimated 0.20 ms based on Phase 3A. It charges 1 ms per 10 MiB of serialized state restored, an approximate transfer rate. The active slot has zero restore cost. Ties favor the active slot. The model omits outgoing save time and future eviction costs. The archive's existing eviction policy stays in place.

Each trial started a fresh single-slot server with 4096 context tokens and a 4096 MiB RAM cache. Both policies used the same build on Apple M5 Pro with Qwen3-1.7B Q4_K_M and Metal. The C++ client warmed up once and shuffled five synthetic cases with a shared seed per pair. Each case primed two competing prompts, then timed a 1024-token probe through its first streamed token. Priming time is excluded. Each response generated eight greedy tokens. Four pairs alternated policy order. These cases deliberately exercise decision boundaries. They give no estimate of their frequency in production.

## Reproduce

Start with a clean sibling llama.cpp checkout at 8e821c7292c94a291e9b8e8ae4b4bf0debcb0e5b and a stopped server. Apply the patch once from MiniServe. The default policy uses the original rule. The comparison runner enables the experimental rule with `MINISERVE_CACHE_POLICY=cost` for half the runs.

```sh
git -C ../llama.cpp apply ../miniserve/benchmarks/llama-cache-cost.patch
cmake -S ../llama.cpp -B ../llama.cpp/build -DCMAKE_BUILD_TYPE=Release -DGGML_METAL=ON
cmake --build ../llama.cpp/build --target llama-server -j 8
./benchmarks/compare-selection.sh
```

Run `uv run --with matplotlib python benchmarks/plot_selection.py results/selection-XEFg1f` with the [recorded data](selection-XEFg1f) or replace the directory with the one printed by the runner.

## Observations

| Case | Stock reused | Cost reused | Stock median ms | Cost median ms |
|---|---:|---:|---:|---:|
| Below retention floor | 128 | 704 | 188.8 | 99.3 |
| Lower retention, longer match | 512 | 896 | 107.7 | 47.6 |
| Eight extra tokens | 400 | 392 | 159.1 | 142.5 |
| Clear archive win | 768 | 768 | 73.8 | 67.8 |
| Clear resident win | 768 | 768 | 57.2 | 57.0 |

All 20 paired probes matched on all eight generated token IDs. In the small-gain case, staying in the active slot avoided a transfer while recomputing eight additional tokens. Both controls selected the same prefix under either policy, so their timing differences illustrate run-to-run variation.
