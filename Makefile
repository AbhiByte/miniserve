LLAMA_CPP ?= ../llama.cpp
.PHONY: benchmark
benchmark: build/benchmark

build/benchmark: benchmarks/benchmark.cpp $(LLAMA_CPP)/vendor/nlohmann/json.hpp
	@mkdir -p build
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -std=c++17 -O2 -Wall -Wextra -I"$(LLAMA_CPP)/vendor" $< $(LDFLAGS) -lcurl -o $@

.PHONY: cache-benchmark
cache-benchmark: build/cache_benchmark

build/cache_benchmark build/workload: build/%: benchmarks/%.cpp benchmarks/stream_client.h $(LLAMA_CPP)/vendor/nlohmann/json.hpp
	@mkdir -p build
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -std=c++17 -O2 -Wall -Wextra -I"$(LLAMA_CPP)/vendor" $< $(LDFLAGS) -lcurl -o $@
