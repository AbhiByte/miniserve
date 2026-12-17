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
repeats=1
prefix=workload
if [[ ${1:-} == --diagnose ]]; then
    repeats=2
    prefix=diagnostics
    export MINISERVE_TRACE=1
fi
out=$(mktemp -d "results/$prefix-XXXXXX")
echo "$out"
for ((pass=1; pass<=repeats; pass++)); do
    dir=$out
    if [[ $repeats == 2 ]]; then
        dir="$out/pass-$pass"
        mkdir "$dir"
    fi
    for seed in 41 42 43 44; do
        order=(stock cost)
        if (( (seed + pass) % 2 == 1 )); then order=(cost stock); fi
        for policy in "${order[@]}"; do
            MINISERVE_SLOTS=4 MINISERVE_CACHE_POLICY="$policy" LLAMA_ARG_CACHE_RAM=4096 ./llama-server.sh start metal Q4_K_M
            trap './llama-server.sh stop' EXIT
            grep 'n_slots = 4, n_ctx_slot = 4096' .run/llama-server.log
            ./build/workload "$seed" "$dir/$policy-$seed.csv"
            grep -c 'prompt cache restore took' .run/llama-server.log > "$dir/$policy-$seed.restores" || test "$?" = 1
            if [[ $repeats == 2 ]]; then
                sed -n 's/.*MS_EVENT //p' .run/llama-server.log > "$dir/$policy-$seed.events"
                [[ $(grep -c '^request,' "$dir/$policy-$seed.events") == 64 ]] || {
                    echo "Missing request events. Check the diagnostics patch." >&2
                    exit 1
                }
            fi
            ./llama-server.sh stop
            trap - EXIT
        done
    done
done
