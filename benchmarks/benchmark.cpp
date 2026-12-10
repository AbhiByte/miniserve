#include <curl/curl.h>
#include <nlohmann/json.hpp>

#include <algorithm>
#include <chrono>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <numeric>
#include <stdexcept>
#include <string>
#include <vector>

using json = nlohmann::json;
using Clock = std::chrono::steady_clock;

constexpr int warmups = 3;
constexpr int measured = 25;
constexpr char url[] = "http://127.0.0.1:8080/completion";

struct Measurement {
    double elapsed_ms;
    int prompt_tokens;
    double prompt_ms, prompt_rate;
    int output_tokens;
    double generation_ms, generation_rate;
};

size_t append_body(char* data, size_t size, size_t count, void* destination) noexcept {
    try {
        static_cast<std::string*>(destination)->append(data, size * count);
        return size * count;
    } catch (...) {
        return 0;
    }
}

void check(CURLcode code) {
    if (code != CURLE_OK) throw std::runtime_error(curl_easy_strerror(code));
}

Measurement request_once(const std::string& payload, curl_slist* headers) {
    // A fresh handle per request preserves the original client's connection behavior.
    std::unique_ptr<CURL, decltype(&curl_easy_cleanup)> client(curl_easy_init(), curl_easy_cleanup);
    if (!client) throw std::runtime_error("Cannot initialize HTTP client");
    std::string body;
    check(curl_easy_setopt(client.get(), CURLOPT_URL, url));
    check(curl_easy_setopt(client.get(), CURLOPT_HTTPHEADER, headers));
    check(curl_easy_setopt(client.get(), CURLOPT_POSTFIELDS, payload.c_str()));
    check(curl_easy_setopt(client.get(), CURLOPT_TIMEOUT, 300L));
    check(curl_easy_setopt(client.get(), CURLOPT_FAILONERROR, 1L));
    check(curl_easy_setopt(client.get(), CURLOPT_WRITEFUNCTION, append_body));
    check(curl_easy_setopt(client.get(), CURLOPT_WRITEDATA, &body));

    const auto start = Clock::now();
    check(curl_easy_perform(client.get()));
    const auto response = json::parse(body);
    const double elapsed = std::chrono::duration<double, std::milli>(Clock::now() - start).count();
    const auto& t = response.at("timings");
    return {elapsed, t.at("prompt_n"), t.at("prompt_ms"), t.at("prompt_per_second"),
            t.at("predicted_n"), t.at("predicted_ms"), t.at("predicted_per_second")};
}

void run(const std::string& output) {
    const auto payload = json{
        {"prompt", "Explain how memory bandwidth affects autoregressive LLM inference. Give a concise technical answer."},
        {"n_predict", 128}, {"temperature", 0}, {"seed", 42}, {"cache_prompt", false}
    }.dump();
    std::unique_ptr<curl_slist, decltype(&curl_slist_free_all)> headers(
        curl_slist_append(nullptr, "Content-Type: application/json"), curl_slist_free_all);
    if (!headers) throw std::runtime_error("Cannot allocate HTTP headers");

    std::cout << "Warming up...\n";
    for (int i = 0; i < warmups; ++i) request_once(payload, headers.get());

    std::vector<Measurement> rows;
    std::vector<double> latencies, rates;
    for (int i = 0; i < measured; ++i) {
        const auto row = request_once(payload, headers.get());
        rows.push_back(row);
        latencies.push_back(row.elapsed_ms);
        rates.push_back(row.generation_rate);
        std::cout << i + 1 << '/' << measured << ": decode=" << row.generation_rate
                  << " tokens/s, elapsed=" << row.elapsed_ms << " ms\n";
    }

    std::ofstream csv;
    csv.exceptions(std::ios::failbit | std::ios::badbit);
    csv.open(output);
    csv << "elapsed_ms,prompt_tokens,prompt_ms,prompt_tokens_per_sec,output_tokens,"
           "generation_ms,generation_tokens_per_sec\n" << std::setprecision(17);
    for (const auto& r : rows) {
        csv << r.elapsed_ms << ',' << r.prompt_tokens << ',' << r.prompt_ms << ',' << r.prompt_rate
            << ',' << r.output_tokens << ',' << r.generation_ms << ',' << r.generation_rate << '\n';
    }
    csv.close();
    std::sort(latencies.begin(), latencies.end());
    std::sort(rates.begin(), rates.end());
    std::cout << std::fixed << std::setprecision(1)
              << "\nMedian latency: " << latencies[measured / 2] << " ms\nMean latency: "
              << std::accumulate(latencies.begin(), latencies.end(), 0.0) / measured
              << " ms\nMedian decode: " << std::setprecision(2) << rates[measured / 2]
              << " tokens/s\nSaved " << output << '\n';
}

int main(int argc, char** argv) {
    std::string output = "results/baseline.csv";
    if (argc == 3 && std::string(argv[1]) == "--output") {
        output = argv[2];
    } else if (argc != 1) {
        std::cerr << "Usage: benchmark [--output PATH]\n";
        return argc == 2 && std::string(argv[1]) == "--help" ? 0 : 2;
    }
    try {
        check(curl_global_init(CURL_GLOBAL_DEFAULT));
        run(output);
    } catch (const std::exception& error) {
        std::cerr << "Benchmark failed: " << error.what() << '\n';
        return 1;
    }
    curl_global_cleanup();
}
