#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if ./llama-server.sh status >/dev/null; then
  echo "Stop the running server before starting the comparison." >&2
  exit 1
fi
make benchmark
out=$(mktemp -d results/quantization-XXXXXX)
echo "$out"
for pair in 1 2 3; do
  order=(Q4_K_M Q8_0)
  if [[ $pair == 2 ]]; then order=(Q8_0 Q4_K_M); fi
  for quant in "${order[@]}"; do
    ./llama-server.sh start metal "$quant"
    trap './llama-server.sh stop' EXIT
    stem="$out/$quant-$pair"
    curl -fsS http://127.0.0.1:8080/props | python3 -c '
import json, sys
from pathlib import Path
props = json.load(sys.stdin)
path = Path(props["model_path"])
assert path.name == f"Qwen3-1.7B-{sys.argv[1]}.gguf" and props["total_slots"] == 1
print(json.dumps(dict(file=path.name, revision=path.parent.name, bytes=path.stat().st_size)))
' "$quant" > "$stem.model.json"
    grep 'offloaded 29/29 layers to GPU' .run/llama-server.log > "$stem.offload"
    ./build/benchmark --output "$stem.csv"
    ps -p "$(cat .run/llama-server.pid)" -o rss= > "$stem.rss-kib"
    if [[ $pair == 3 ]]; then python3 benchmarks/quant_quality.py "$out/$quant-quality.json"; fi
    ./llama-server.sh stop
    trap - EXIT
  done
done
