#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if ./llama-server.sh status >/dev/null; then
    echo "Stop the existing server first." >&2
    exit 1
fi
make cache-benchmark
out=$(mktemp -d results/selection-XXXXXX)
echo "$out"
for trial in 1 2 3 4; do
    order=(stock cost)
    if (( trial % 2 == 0 )); then order=(cost stock); fi
    for policy in "${order[@]}"; do
        MINISERVE_CACHE_POLICY="$policy" LLAMA_ARG_CACHE_RAM=4096 ./llama-server.sh start metal Q4_K_M
        trap './llama-server.sh stop' EXIT
        ./build/cache_benchmark --selection "$trial" "$out/$policy-$trial.csv"
        ./llama-server.sh stop
        trap - EXIT
    done
done
