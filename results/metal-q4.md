# Sequential Metal baseline

Measured on an Apple M5 Pro (Mac17,9), 48 GiB unified memory, macOS 26.6.2.
llama.cpp revision `8e821c7292c94a291e9b8e8ae4b4bf0debcb0e5b` was built in Release mode with Metal enabled. Its Metal device was MTL0.
The server loaded `ggml-org/Qwen3-1.7B-GGUF/Qwen3-1.7B-Q4_K_M.gguf` at model revision `daeb8e2d528a760970442092f6bf1e55c3b659eb`, with one slot and a 4096-token context.

Three consecutive trials used the same running server. Each sent three warm-ups and 25 measured non-streaming requests, one at a time. The fixed prompt in `benchmarks/benchmark.py` processed 19 tokens. Each request generated 128 tokens with temperature 0, seed 42 and prompt caching disabled. Background applications were uncontrolled. Runtime diagnostics were queried during trial 2, which included a 6.06-second request. Its cause is unverified.

| Trial and raw CSV | Median prefill (tokens/s) | Median decode (tokens/s) | Median request (ms) |
|---|---:|---:|---:|
| [1](metal-q4-trial-1.csv) | 284.09 | 88.69 | 1519.7 |
| [2](metal-q4-trial-2.csv) | 287.28 | 81.16 | 1638.7 |
| [3](metal-q4-trial-3.csv) | 303.93 | 88.98 | 1491.8 |
