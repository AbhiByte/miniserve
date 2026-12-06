import argparse
import csv
import json
import statistics
import time
import urllib.request

# Define the URL for chat completion
URL = "http://127.0.0.1:8080/completion"

# Standard prompt
PROMPT = (
    "Explain how memory bandwidth affects autoregressive LLM inference. Give a concise technical answer."
)

OUTPUT_TOKENS = 128
WARMUP = 3 # Let startup effects settle before measuring performance.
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
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="results/baseline.csv", help="Destination CSV path")
    args = parser.parse_args()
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

    with open(args.output, "w", newline="") as f:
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
    print(f"Median decode:  {statistics.median(decode_rates):.2f} tokens/s")
    print(f"Saved {args.output}")


if __name__ == "__main__":
    main()
