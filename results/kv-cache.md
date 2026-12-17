# Single-slot KV cache reuse

![Time to first streamed token by prompt length and prefix match](kv-cache.png)

[Raw paired trials](kv-cache.csv) · [Run instructions](../README.md#measure-kv-cache-reuse)

Apple M5 Pro, 48 GiB, Qwen3-1.7B Q4_K_M, llama.cpp 8e821c7, Metal with 29/29 layers offloaded, one 4096-token slot. The separate RAM prompt archive was disabled to isolate reuse within the active slot.

After one warm-up per length, the C++ client shuffled 20 length and prefix combinations in each of three rounds. Within a pair, both requests received identical synthetic token IDs. Before the reuse-on request, an untimed request populated the slot with a prompt of the same length and exactly the specified common prefix. The suffix used a disjoint token range. The reuse-off request ran first in rounds one and three. Each measured request generated eight tokens greedily.

Time to first token runs from starting the HTTP transfer to parsing the first streamed token ID. It excludes priming. The client checks the server's cached and recomputed counts on every request. For an exact repeat, llama.cpp reevaluated the final token. The panels use different vertical scales. Three trials describe this workload and give limited evidence about tail latency or real document traffic.
