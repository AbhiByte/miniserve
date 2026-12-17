#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if ./llama-server.sh status >/dev/null; then
    echo "Stop the server before running the workload." >&2
    exit 1
fi
if ! grep -aq MINISERVE_CACHE_POLICY ../llama.cpp/build/bin/libllama-server-impl.dylib ../llama.cpp/build/bin/llama-server 2>/dev/null; then
    echo "Build llama.cpp with the Phase 3B cache policy patch first." >&2
    exit 1
fi
make build/workload
out=$(mktemp -d results/workload-XXXXXX)
echo "$out"
for seed in 41 42 43 44; do
    order=(stock cost)
    if (( seed % 2 == 0 )); then order=(cost stock); fi
    for policy in "${order[@]}"; do
        MINISERVE_SLOTS=4 MINISERVE_CACHE_POLICY="$policy" LLAMA_ARG_CACHE_RAM=4096 ./llama-server.sh start metal Q4_K_M
        trap './llama-server.sh stop' EXIT
        grep 'n_slots = 4, n_ctx_slot = 4096' .run/llama-server.log
        ./build/workload "$seed" "$out/$policy-$seed.csv"
        grep -c 'prompt cache restore took' .run/llama-server.log > "$out/$policy-$seed.restores" || test "$?" = 1
        ./llama-server.sh stop
        trap - EXIT
    done
done
