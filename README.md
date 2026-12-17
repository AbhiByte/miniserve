# miniserve
Lightweight inference server

From the MiniServe repository folder, manage the local `llama.cpp` server with:

```sh
./llama-server.sh start
./llama-server.sh status
./llama-server.sh stop
```

The launcher expects the `llama.cpp` checkout alongside the MiniServe folder. It writes its log to `.run/llama-server.log`.

## Reproduce the sequential baseline

The C++17 timing client builds with the macOS command-line tools, system libcurl, and the JSON header from the sibling llama.cpp checkout. Python handles plotting and the short-answer checks.

The launcher uses Qwen3-1.7B Q4_K_M with one slot and a 4096-token context.
From this directory, choose a fresh output directory for each experiment.
Each trial sends 3 warm-ups followed by 25 timed requests to the same running server.

```sh
make benchmark
./llama-server.sh start
run_dir=$(mktemp -d results/baseline-XXXXXX)
for trial in 1 2 3; do
  ./build/benchmark --output "$run_dir/trial-$trial.csv" || break
done
./llama-server.sh stop
```

The original Q8_0 run is in `results/baseline.csv`. Running the benchmark
without `--output` replaces that file. See [the Q4_K_M baseline](results/metal-q4.md)
for the measured configuration and trial medians.

## Compare CPU and Metal on Apple Silicon

With port 8080 free, run `./benchmarks/compare-backends.sh` from the repository root.
It starts a fresh server for each trial, running CPU then Metal, Metal then CPU,
and CPU then Metal. Each trial uses the same workload as the sequential baseline.
The script prints a fresh results directory containing one CSV per trial and the
server's resident memory in KiB sampled after the last request.

For a single backend, use `./llama-server.sh start cpu` or
`./llama-server.sh start metal`. The default is Metal. Use `restart cpu` or
`restart metal` to switch a running server. The server log reports how many
model layers were offloaded to the GPU.

[Measured CPU and Metal results](results/cpu-metal.md)

## Compare weight quantizations

Run `./benchmarks/compare-quantizations.sh` with the server stopped. It compares
Q4_K_M and Q8_0 on Metal with the same single-slot workload, and runs the
fixed short-answer checks after the final measured trial for each version.
To start one version manually, use `./llama-server.sh start metal Q8_0`.

[Quantization measurements and answer checks](results/quantization.md)

## Measure KV cache reuse

Start with the server stopped. Disable the separate RAM prompt archive so only
the previous prompt in slot 0 can supply cached tokens. Use a fresh CSV path.

```sh
make cache-benchmark
LLAMA_ARG_CACHE_RAM=0 ./llama-server.sh start metal Q4_K_M
./build/cache_benchmark .run/cache.csv
./llama-server.sh stop
uv run --with matplotlib python benchmarks/plot_cache.py .run/cache.csv .run/cache.png
```

[Measured first-token latency and reuse counts](results/kv-cache.md)

## Compare prompt selection policies

[Phase 3B results and build instructions](results/cache-selection.md)

## Replay concurrent document questions

Build the [Phase 3B engine patch](results/cache-selection.md#reproduce) first.
With the server stopped, run `./benchmarks/compare-workload.sh` on macOS.
The runner builds the C++ replay client and prints a new results directory.
Pass that directory to `uv run --with matplotlib python benchmarks/plot_workload.py DIRECTORY`
to verify the pairs, write the run summaries and plot the comparison.

[Phase 3C workload, measurements and limitations](results/workload.md)

## Diagnose cache behavior under load

[Phase 3D instrumentation, measurements and reproduction steps](results/diagnostics.md)
