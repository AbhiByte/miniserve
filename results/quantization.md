# Weight quantization on Apple M5 Pro

![Paired quantization trials](quantization.png)

48 GiB unified memory, macOS 26.6.2, llama.cpp revision `8e821c7292c94a291e9b8e8ae4b4bf0debcb0e5b`. Both GGUFs came from ggml-org/Qwen3-1.7B-GGUF revision `daeb8e2d528a760970442092f6bf1e55c3b659eb`. All six servers offloaded 29/29 layers using Metal with a 4096-token context and one slot. Q4_K_M occupied 1,282,439,264 bytes on disk and Q8_0 occupied 2,165,039,200 bytes.

Each fresh server received three warm-ups and 25 sequential measured requests. Pair order was Q4/Q8, Q8/Q4, Q4/Q8. The benchmark used a fixed 19-token prompt, 128 generated tokens, temperature zero, seed 42 and prompt caching disabled. Throughput and latency are per-trial medians. RSS is a single post-trial process sample. Background activity and thermals were uncontrolled.

| Pair | Quantization | Prompt tokens/s | Generated tokens/s | Request ms | RSS GiB |
|---:|---|---:|---:|---:|---:|
| 1 | [Q4_K_M](quantization-acMEYU/Q4_K_M-1.csv) | 709.06 | 168.06 | 782.81 | 1.69 |
| 1 | [Q8_0](quantization-acMEYU/Q8_0-1.csv) | 715.12 | 118.17 | 1101.62 | 2.60 |
| 2 | [Q4_K_M](quantization-acMEYU/Q4_K_M-2.csv) | 735.07 | 179.33 | 734.68 | 1.80 |
| 2 | [Q8_0](quantization-acMEYU/Q8_0-2.csv) | 718.39 | 117.83 | 1104.37 | 2.57 |
| 3 | [Q4_K_M](quantization-acMEYU/Q4_K_M-3.csv) | 734.04 | 178.06 | 740.35 | 1.82 |
| 3 | [Q8_0](quantization-acMEYU/Q8_0-3.csv) | 726.38 | 121.02 | 1076.87 | 2.61 |

Median paired Q4/Q8 ratios were 1.01× for prompt processing and 1.47× for generation. Median paired request latency fell by 31.2%.

## Fixed short-answer checks

Each model answered the same 12 questions once with thinking disabled, greedy decoding, and a 128-token limit. Exact-match scoring ignores case, surrounding whitespace and trailing periods.

[Q4_K_M answers](quantization-acMEYU/Q4_K_M-quality.json) scored 3/12.

[Q8_0 answers](quantization-acMEYU/Q8_0-quality.json) scored 3/12.

Regenerate the figure with `uv run --with matplotlib python benchmarks/plot_backends.py results/quantization-acMEYU results/quantization.png --quantization`.
