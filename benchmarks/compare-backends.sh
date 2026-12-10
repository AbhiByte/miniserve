#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if ./llama-server.sh status >/dev/null; then
  echo "Stop the running server before starting the comparison." >&2
  exit 1
fi

make benchmark
out=$(mktemp -d results/cpu-metal-XXXXXX)
echo "Results directory: $out"
for pair in 1 2 3; do
  order=(cpu metal)
  if [[ $pair == 2 ]]; then order=(metal cpu); fi
  for backend in "${order[@]}"; do
    ./llama-server.sh start "$backend"
    trap './llama-server.sh stop' EXIT
    ./build/benchmark --output "$out/$backend-$pair.csv"
    ps -p "$(cat .run/llama-server.pid)" -o rss= > "$out/$backend-$pair.rss-kib"
    ./llama-server.sh stop
    trap - EXIT
  done
done
