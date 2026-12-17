#pragma once
#include <curl/curl.h>
#include <nlohmann/json.hpp>
#include <algorithm>
#include <chrono>
#include <fstream>
#include <iostream>
#include <memory>
#include <random>
#include <stdexcept>
#include <vector>

using json = nlohmann::json;
using Clock = std::chrono::steady_clock;

struct Stream {
    Clock::time_point start;
    double elapsed_ms = 0;
    double first_ms = -1;
    std::string pending;
    json timings;
    std::vector<int> tokens;

    void consume() {
        size_t end;
        while ((end = pending.find('\n')) != std::string::npos) {
            auto line = pending.substr(0, end);
            pending.erase(0, end + 1);
            if (line.compare(0, 5, "data:") != 0) continue;
            auto event = json::parse(line.substr(5));
            if (event.at("stop").get<bool>()) {
                timings = event.at("timings");
            } else {
                for (int token : event.at("tokens")) {
                    if (tokens.empty()) {
                        first_ms = std::chrono::duration<double, std::milli>(Clock::now() - start).count();
                    }
                    tokens.push_back(token);
                }
            }
        }
    }
};

inline size_t receive(char* data, size_t size, size_t count, void* context) noexcept {
    try {
        auto& stream = *static_cast<Stream*>(context);
        stream.pending.append(data, size * count);
        stream.consume();
        return size * count;
    } catch (...) {
        return 0;
    }
}

inline void check(CURLcode code) {
    if (code != CURLE_OK) throw std::runtime_error(curl_easy_strerror(code));
}

inline Stream request(const json& prompt, bool cache, int output, int slot = 0, int trace_id = -1) {
    const auto body = json{{"prompt", prompt}, {"cache_prompt", cache}, {"id_slot", slot}, {"trace_id", trace_id},
                           {"temperature", 0}, {"seed", 42}, {"n_predict", output},
                           {"ignore_eos", true}, {"stream", true}, {"return_tokens", true}}.dump();
    Stream stream;
    std::unique_ptr<curl_slist, decltype(&curl_slist_free_all)> headers(
        curl_slist_append(nullptr, "Content-Type: application/json"), curl_slist_free_all);
    std::unique_ptr<CURL, decltype(&curl_easy_cleanup)> client(curl_easy_init(), curl_easy_cleanup);
    if (!client || !headers) throw std::runtime_error("Cannot initialize curl");
    check(curl_easy_setopt(client.get(), CURLOPT_URL, "http://127.0.0.1:8080/completion"));
    check(curl_easy_setopt(client.get(), CURLOPT_HTTPHEADER, headers.get()));
    check(curl_easy_setopt(client.get(), CURLOPT_POSTFIELDS, body.c_str()));
    check(curl_easy_setopt(client.get(), CURLOPT_FAILONERROR, 1L));
    check(curl_easy_setopt(client.get(), CURLOPT_TIMEOUT, 300L));
    check(curl_easy_setopt(client.get(), CURLOPT_WRITEFUNCTION, receive));
    check(curl_easy_setopt(client.get(), CURLOPT_WRITEDATA, &stream));
    stream.start = Clock::now();
    check(curl_easy_perform(client.get()));
    stream.elapsed_ms = std::chrono::duration<double, std::milli>(Clock::now() - stream.start).count();
    const auto& t = stream.timings;
    if (stream.tokens.size() != static_cast<size_t>(output) ||
        (prompt.is_array() && t.at("prompt_n").get<int>() + t.at("cache_n").get<int>() != static_cast<int>(prompt.size())) ||
        (!cache && t.at("cache_n") != 0)) {
        throw std::runtime_error("Unexpected token counts. Check server settings.");
    }
    return stream;
}
