# MiniServe: LLM Inference Serving on Apple Silicon

## Project brief

**MiniServe** is a small LLM inference-serving and
performance-engineering project. The goal is to start with a simple,
working inference setup, establish reproducible benchmarks, identify
bottlenecks, introduce serving-side improvements, and quantify the
results.

The central question is:

> How much can we improve LLM serving performance through better request
> handling, batching, scheduling, and hardware-aware configuration?

The project is intended to demonstrate practical understanding of
inference engineering, systems performance, and the interaction between
software and hardware.

This is not an attempt to rewrite an inference engine. The plan is to
use `llama.cpp` for model execution and build a lightweight serving
layer, benchmark harness, and analysis tooling around it.

------------------------------------------------------------------------

## 1. Hardware and initial technology choices

### Hardware

-   Machine: Apple M1
-   Unified memory: 16 GB
-   GPU backend: Metal

### Initial model configuration

  Setting                                Initial choice
  -------------------------------------- ----------------
  Model                                  Qwen3-1.7B
  Format                                 GGUF
  Quantization                           Q4_K_M
  Context size                           4096 tokens
  Maximum output for initial benchmark   128 tokens
  Initial parallel slots                 1

The model is deliberately small so the first milestone focuses on the
serving system and measurement methodology rather than memory pressure.

Model repository: - [Qwen3-1.7B GGUF on Hugging
Face](https://huggingface.co/ggml-org/Qwen3-1.7B-GGUF)

Check the model repository for the currently available quantization
filenames and use a compatible GGUF file. Do not assume a model tag or
filename will remain unchanged indefinitely.

### Software stack

  Component           Planned technology                   Purpose
  ------------------- ------------------------------------ --------------------------------
  Inference runtime   `llama.cpp`                          Model loading and inference
  GPU backend         Metal                                Apple Silicon GPU acceleration
  Serving layer       Python                               Custom request handling
  HTTP framework      FastAPI (planned)                    Expose MiniServe API
  Benchmark client    Python                               Generate controlled workloads
  HTTP client         `httpx` or Python standard library   Send requests
  Data analysis       pandas                               Analyze benchmark output
  Plotting            matplotlib                           Generate charts
  Results             CSV                                  Preserve raw measurements

PyTorch is not required for the initial project. `llama.cpp` runs
inference; Python is used for the serving layer and benchmarking.

------------------------------------------------------------------------

## 2. Intended architecture

The initial conceptual architecture is:

``` text
Benchmark Client
      |
      v
HTTP Server
      |
      v
Request Queue
      |
      v
Scheduler
      |
      v
llama.cpp
      |
      v
Apple M1 / Metal
      |
      v
Inference results
      |
      v
HTTP response + metrics
```

Responsibilities:

-   **Benchmark client:** Sends controlled requests and measures
    performance.
-   **HTTP server:** Accepts inference requests.
-   **Request queue:** Holds requests waiting for capacity.
-   **Scheduler:** Determines when requests are admitted and processed.
-   **llama.cpp:** Executes model inference and manages model execution.
-   **Metrics and logging:** Record latency, throughput, queue wait, and
    relevant runtime information.

Important boundary: `llama.cpp` already implements optimized inference,
batching, and server functionality. MiniServe's custom work is primarily
the serving/admission/scheduling layer and the benchmark infrastructure.
Do not claim to have implemented continuous batching or inference
kernels unless those features are actually implemented.

------------------------------------------------------------------------

## 3. Project phases and experiments

### Phase 0 --- Get a working inference baseline

First, get the official `llama.cpp` server running with the selected
GGUF model.

Build `llama.cpp` on macOS with Metal enabled. A typical source-build
workflow is:

``` bash
git clone https://github.com/ggml-org/llama.cpp.git
cd llama.cpp

cmake -B build -DGGML_METAL=ON
cmake --build build --config Release -t llama-server
```

Check the current official `llama.cpp` documentation if build options or
target names change.

Example server invocation:

``` bash
./build/bin/llama-server \
  -hf ggml-org/Qwen3-1.7B-GGUF:Q4_K_M \
  -c 4096 \
  -np 1 \
  --metrics \
  --host 127.0.0.1 \
  --port 8080
```

The exact Hugging Face model identifier/tag must be verified against the
current model repository. If `-hf` does not accept the tag, inspect the
available GGUF files and use the supported filename or download the file
manually.

Verify the server is ready:

``` bash
curl http://127.0.0.1:8080/health
```

Then send a small test completion:

``` bash
curl http://127.0.0.1:8080/completion \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Explain the difference between prefill and decode in LLM inference.",
    "n_predict": 128
  }'
```

The server API and response schema can evolve. Inspect a real response
from the installed version before writing a parser that depends on
particular fields.

### Phase 1 --- Establish a reproducible baseline

Run one request at a time before introducing concurrency.

Initial benchmark settings:

-   3 warm-up requests
-   25 measured requests
-   One fixed prompt
-   Fixed maximum output length (initially 128 tokens)
-   Fixed model, quantization, context, and runtime settings
-   One server slot (`-np 1`)
-   Record each request's raw measurements

Metrics to collect:

  -----------------------------------------------------------------------
  Metric                              Meaning
  ----------------------------------- -----------------------------------
  Time to first token (TTFT)          Time from request submission until
                                      first generated token

  Inter-token latency (ITL)           Time between successive generated
                                      tokens

  Prompt processing tokens/sec        Speed of processing the input
                                      prompt

  Decode tokens/sec                   Speed of generating output tokens

  End-to-end latency                  Total time for the request

  Queue wait                          Time spent waiting before
                                      execution, once MiniServe has a
                                      queue
  -----------------------------------------------------------------------

For the first non-streaming benchmark, the server's returned timing
fields can provide prompt-processing and generation measurements.
Non-streaming total request time is not a substitute for true TTFT or
per-token ITL; add streaming measurements later.

Suggested initial result file:

``` text
results/baseline.csv
```

Preserve individual request rows rather than only storing averages.

Repeat the benchmark several times. Report run-to-run variability and
avoid treating tiny differences as meaningful.

### Phase 2 --- Hardware and model experiments

Change one variable at a time.

#### Experiment A: CPU versus Metal

Run the same model and workload using CPU-only inference and Metal GPU
offloading.

Compare: - Prompt processing speed - Decode speed - End-to-end latency -
Memory use, where measurable

Prefill and decode can behave differently, so do not collapse them into
a single performance number.

#### Experiment B: Quantization

Compare two quantizations of the same model, for example Q4_K_M and
Q8_0, if compatible files are available.

Measure: - Model file size - Memory use - Prompt processing speed -
Decode speed - Output quality on a small, fixed evaluation set

Discuss the trade-off between memory footprint, performance, and
numerical/model quality. Do not assume lower-bit quantization always
makes every workload faster.

### Phase 3 --- Serving and concurrency experiments

This is the main systems-engineering component.

Compare serial request processing with concurrent requests handled by
the `llama.cpp` server. Start with concurrency levels such as 1, 2, and
4; test higher levels only if memory and performance permit.

Measure: - Aggregate generated tokens/sec - Per-request latency - p50
and p95 latency - TTFT under load - Queue wait - Failure/rejection
rate - Memory use

Important: concurrency may improve aggregate throughput while worsening
individual request latency. It may also fail to improve throughput on a
particular configuration. The benchmark should reveal what happens
rather than assume a speedup.

#### Serving improvements to implement

1.  **Streaming responses**
    -   Stream tokens to clients instead of waiting for the full
        completion.
    -   Measure TTFT and inter-token latency.
    -   Distinguish perceived responsiveness from total generation time.
2.  **Bounded concurrency**
    -   Add a semaphore or equivalent concurrency limit.
    -   Compare different limits.
    -   Avoid admitting more work than the runtime and machine can
        handle.
3.  **Bounded request queue**
    -   Place a limit on queued requests.
    -   Define what happens when the queue is full: wait, reject, or
        return an overload response.
    -   Measure queue wait and tail latency.
4.  **Request scheduling**
    -   Start with FIFO.
    -   Later compare a simple policy that accounts for estimated prompt
        length or maximum output length.
    -   Evaluate fairness as well as throughput; a policy that improves
        throughput but starves long requests may be undesirable.
5.  **Runtime configuration**
    -   Sweep supported parallelism and batching settings.
    -   Change one parameter at a time.
    -   Record the exact configuration for each run.

A key distinction: a Python admission controller or scheduler is not
itself continuous batching. `llama.cpp` manages its own execution and
batching behavior. Describe precisely which layer each experiment
changes.

### Phase 4 --- Analyze bottlenecks and explain results

For every optimization, answer:

-   What was the observed bottleneck?
-   What evidence supports that diagnosis?
-   What did the change modify?
-   Why should that change affect performance?
-   Did throughput improve?
-   Did p50 or p95 latency worsen?
-   Did memory use increase?
-   Were there regressions or workload-specific effects?
-   Can the result be reproduced?

A negative result is useful if the methodology is sound and the
explanation is careful.

------------------------------------------------------------------------

## 4. Benchmark design

The benchmark harness should eventually support two workload models.

### Closed-loop workload

A client sends a request when its previous request completes.

Useful for: - Measuring performance at a chosen concurrency level -
Understanding saturation as concurrency increases

### Open-loop workload

Requests arrive at a configured rate independently of previous
completion.

Useful for: - Studying queueing behavior - Finding overload points -
Understanding tail latency under realistic arrival patterns

Use a fixed workload with controlled prompt lengths and output lengths.
For more meaningful experiments, include short and long prompts rather
than relying forever on one prompt.

### Results and visualizations

Useful plots include:

1.  Aggregate output tokens/sec versus concurrency.
2.  p50 and p95 request latency versus concurrency.
3.  TTFT versus concurrency.
4.  Prompt processing speed versus prompt length.
5.  Decode speed versus output length.
6.  CPU versus Metal comparisons.
7.  Quantization versus memory/performance comparisons.

Calculate aggregate throughput as total generated tokens divided by the
benchmark wall-clock interval. Do not confuse this with the median of
individual request token rates.

Clearly label illustrative data as illustrative. Final charts must use
actual measured results.

### Measurement discipline

Record the following with each experiment:

-   Mac model/chip and unified memory
-   macOS version
-   `llama.cpp` Git commit
-   Model name and exact GGUF filename/quantization
-   Context size
-   Parallel slots and relevant runtime settings
-   Prompt and output workload
-   Warm-up count and measured request count
-   Benchmark mode and concurrency/arrival rate
-   Whether other applications were using substantial resources

Keep raw data. Repeat runs and report variability. Change one variable
at a time where possible.

------------------------------------------------------------------------

## 5. Initial benchmark harness

The first benchmark can be a small Python script that sends sequential
requests to the `llama.cpp` `/completion` endpoint and saves the
server's timing fields.

Example starting point:

``` python
import csv
import json
import statistics
import time
import urllib.request
from pathlib import Path

URL = "http://127.0.0.1:8080/completion"
PROMPT = (
    "Explain how memory bandwidth affects autoregressive "
    "LLM inference. Give a concise technical answer."
)
OUTPUT_TOKENS = 128
WARMUP = 3
RUNS = 25


def request_once():
    payload = json.dumps({
        "prompt": PROMPT,
        "n_predict": OUTPUT_TOKENS,
        "temperature": 0,
        "seed": 42,
        "cache_prompt": False,
    }).encode()

    req = urllib.request.Request(
        URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    start = time.perf_counter()
    with urllib.request.urlopen(req, timeout=300) as response:
        result = json.loads(response.read())
    elapsed_ms = (time.perf_counter() - start) * 1000

    timings = result.get("timings", {})
    return {
        "elapsed_ms": elapsed_ms,
        "prompt_tokens": timings.get("prompt_n"),
        "prompt_ms": timings.get("prompt_ms"),
        "prompt_tokens_per_sec": timings.get("prompt_per_second"),
        "output_tokens": timings.get("predicted_n"),
        "generation_ms": timings.get("predicted_ms"),
        "generation_tokens_per_sec": timings.get("predicted_per_second"),
    }


def main():
    print("Warming up...")
    for _ in range(WARMUP):
        request_once()

    results = []
    print(f"Running {RUNS} measured requests...")

    for i in range(RUNS):
        row = request_once()
        results.append(row)
        print(
            f"{i + 1:02}/{RUNS}: "
            f"decode={row['generation_tokens_per_sec']} tokens/s, "
            f"elapsed={row['elapsed_ms']:.0f} ms"
        )

    Path("results").mkdir(exist_ok=True)

    with open("results/baseline.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)

    latencies = [r["elapsed_ms"] for r in results]
    decode_rates = [
        r["generation_tokens_per_sec"]
        for r in results
        if r["generation_tokens_per_sec"] is not None
    ]

    print("\nBaseline summary")
    print(f"Median latency: {statistics.median(latencies):.1f} ms")
    print(f"Mean latency:   {statistics.mean(latencies):.1f} ms")

    if decode_rates:
        print(
            f"Median decode:  "
            f"{statistics.median(decode_rates):.2f} tokens/s"
        )

    print("Saved results/baseline.csv")


if __name__ == "__main__":
    main()
```

This is a starting harness, not a complete benchmarking framework.
Verify the timing field names against the actual server response for the
installed `llama.cpp` version. Add error handling, request IDs,
streaming measurements, p95 statistics, and concurrent/open-loop modes
as the project develops.

------------------------------------------------------------------------

## 6. Suggested repository structure

``` text
miniserve/
├── benchmarks/
│   ├── benchmark.py
│   ├── workloads/
│   └── plots.py
├── results/
│   ├── README.md
│   ├── baseline.csv
│   └── figures/
├── src/
│   └── miniserve/
│       ├── server.py
│       ├── queue.py
│       ├── scheduler.py
│       └── metrics.py
├── docs/
│   ├── architecture.md
│   ├── experiments.md
│   └── writeup.md
├── requirements.txt
├── .gitignore
└── README.md
```

The `src/` modules are a proposed future structure. Keep the initial
implementation simple; do not create abstractions before they are
needed.

Suggested Python dependencies for the initial benchmark:

``` text
httpx
pandas
matplotlib
```

FastAPI and Uvicorn can be added when implementing the custom serving
layer. The initial sequential benchmark can also use Python's standard
library, as in the example above.

Suggested `.gitignore` entries:

``` gitignore
.venv/
__pycache__/
*.pyc
.env
models/
```

Do not commit large model weights to Git. Keep downloaded models in the
runtime's cache or another location outside the repository.

------------------------------------------------------------------------

## 7. Final technical write-up

Proposed title:

# Building a Small LLM Inference Server on Apple Silicon

### A performance engineering case study

Suggested article outline:

1.  **Motivation:** What does it take to serve multiple LLM requests
    efficiently?
2.  **Hardware and workload:** M1 configuration, memory, model,
    quantization, software versions.
3.  **Baseline:** Single-request latency, prompt processing, and decode
    throughput.
4.  **Prefill versus decode:** Why the phases stress the system
    differently.
5.  **Hardware experiments:** CPU versus Metal and quantization
    trade-offs.
6.  **Serving experiments:** Concurrency, scheduling, queueing, and
    overload.
7.  **Results:** Charts, speedup calculations, variability, and
    regressions.
8.  **Bottleneck analysis:** What limited performance, and what evidence
    supports the explanation?
9.  **Lessons and limitations:** What might transfer to datacenter GPUs,
    and what is specific to Apple Silicon?
10. **Reproduction:** Source code, exact commands, versions, and
    instructions to rerun the experiments.

The final repository should contain: - Source code - Benchmark harness -
Raw CSV measurements - Plotting scripts and generated charts -
Architecture diagrams - Reproduction instructions - Technical article

The strongest portfolio signal will come from showing the reasoning
behind each optimization, not simply reporting a speedup.

------------------------------------------------------------------------

## 8. Immediate next steps

The last planned implementation milestone was to get the baseline
working. Resume in this order:

1.  **Verify the runtime:** Confirm that `llama.cpp` is built with Metal
    support and that Qwen3-1.7B Q4_K_M loads successfully.
2.  **Verify inference:** Call the health endpoint and make a test
    completion request.
3.  **Run the sequential benchmark:** Execute the initial benchmark
    harness and save `results/baseline.csv`.
4.  **Inspect real measurements:** Check the server timing fields,
    prompt processing speed, decode speed, and request latency.
5.  **Repeat the baseline:** Run multiple trials and record environment
    details.
6.  **Build MiniServe's HTTP layer:** Add a lightweight Python server
    and route requests to `llama.cpp`.
7.  **Add controlled concurrency:** Introduce a bounded queue and
    concurrency limits.
8.  **Run comparative experiments:** Compare serial and concurrent
    workloads, then scheduling/runtime configurations.
9.  **Analyze and publish:** Explain the bottlenecks and results in a
    reproducible technical write-up.

### Definition of the first milestone

The first milestone is complete when:

-   `llama.cpp` successfully runs the selected model using Metal.
-   A test completion works through its HTTP endpoint.
-   The benchmark script completes its warm-up and measured requests.
-   `results/baseline.csv` contains per-request measurements.
-   The exact machine, model, runtime, and benchmark configuration are
    documented.

Do not start optimizing before this milestone is reproducible.

------------------------------------------------------------------------

## 9. Guidance for an assisting coding agent

If another agent is helping implement MiniServe, use these working
principles:

-   First inspect the existing repository and its current state. Do not
    overwrite working code or assume the repository is empty.
-   Work incrementally, with small changes and runnable checkpoints.
-   Keep `llama.cpp` as the inference runtime initially; do not attempt
    to reimplement model execution.
-   Verify current `llama.cpp` flags, API behavior, model identifiers,
    and response schemas against the installed version and official
    documentation.
-   Separate runtime performance from serving-layer performance in both
    code and analysis.
-   Keep benchmark workloads and configurations fixed when comparing
    changes.
-   Preserve raw measurements and document every experiment.
-   Never fabricate benchmark results or claim an improvement that has
    not been measured.
-   Explain the purpose of each dependency and avoid unnecessary
    packages.
-   Add tests for request handling, queue limits, error handling, and
    scheduling behavior as those features are introduced.
-   Prefer clear, maintainable code over premature abstraction.
-   Before making a performance claim, identify the metric, baseline,
    workload, hardware, and repeated-run methodology supporting it.

The agent's first task should be to help establish and verify the
baseline, not to jump ahead to a complex scheduler.
