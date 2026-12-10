LLAMA_CPP ?= ../llama.cpp
.PHONY: benchmark
benchmark: build/benchmark

build/benchmark: benchmarks/benchmark.cpp $(LLAMA_CPP)/vendor/nlohmann/json.hpp
	@mkdir -p build
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -std=c++17 -O2 -Wall -Wextra -I"$(LLAMA_CPP)/vendor" $< $(LDFLAGS) -lcurl -o $@
