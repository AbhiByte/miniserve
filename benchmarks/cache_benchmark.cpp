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

size_t receive(char* data, size_t size, size_t count, void* context) noexcept {
    try {
        auto& stream = *static_cast<Stream*>(context);
        stream.pending.append(data, size * count);
        stream.consume();
        return size * count;
    } catch (...) {
        return 0;
    }
}

void check(CURLcode code) {
    if (code != CURLE_OK) throw std::runtime_error(curl_easy_strerror(code));
}

Stream request(const std::vector<int>& prompt, bool cache, int output) {
    const auto body = json{{"prompt", prompt}, {"cache_prompt", cache}, {"id_slot", 0},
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
    const auto& t = stream.timings;
    if (stream.tokens.size() != static_cast<size_t>(output) ||
        t.at("prompt_n").get<int>() + t.at("cache_n").get<int>() != static_cast<int>(prompt.size()) ||
        (!cache && t.at("cache_n") != 0)) {
        throw std::runtime_error("Unexpected token counts. Check server settings.");
    }
    return stream;
}

void run(const char* path) {
    std::ofstream csv;
    csv.exceptions(std::ios::failbit | std::ios::badbit);
    csv.open(path);
    csv << "trial,length,prefix_pct,cache,ttft_ms,prompt_ms,recomputed,reused,output_ids\n";
    std::mt19937 rng(42);
    struct Case { int length, percent; };
    std::vector<Case> cases;
    for (int length : {128, 512, 1024, 3072}) {
        for (int percent : {0, 25, 50, 75, 100}) cases.push_back({length, percent});
        request(std::vector<int>(length, 1000), false, 8);
    }
    for (int trial = 1; trial <= 3; ++trial) {
        std::shuffle(cases.begin(), cases.end(), rng);
        for (auto [length, percent] : cases) {
            // Disjoint token ranges guarantee an exact common prefix.
            std::vector<int> target(length);
            for (int& token : target) token = 1000 + rng() % 8000;
            auto prime = target;
            for (int i = length * percent / 100; i < length; ++i) prime[i] += 10000;
            for (bool cache : {trial == 2, trial != 2}) {
                if (cache) request(prime, false, 1);
                const auto result = request(target, cache, 8);
                const auto& t = result.timings;
                const int expected = cache ? std::min(length - 1, length * percent / 100) : 0;
                if (t.at("cache_n") != expected) {
                    throw std::runtime_error("Unexpected prefix reuse. Start with LLAMA_ARG_CACHE_RAM=0.");
                }
                csv << trial << ',' << length << ',' << percent << ',' << cache << ','
                    << result.first_ms << ',' << t.at("prompt_ms") << ',' << t.at("prompt_n")
                    << ',' << t.at("cache_n") << ",\"" << json(result.tokens).dump() << "\"" << std::endl;
            }
        }
        std::cout << "Finished trial " << trial << std::endl;
    }
}

// Each case installs an archived and a resident candidate before the timed probe.
void compare_selection(const char* path, int trial) {
    struct Case {
        const char* name;
        int archive_length, archive_match, resident_length, resident_match;
    };
    std::vector<Case> cases = {
        {"retention_floor", 3072, 704, 1024, 128},
        {"retention_tradeoff", 2048, 896, 640, 512},
        {"small_gain", 1024, 400, 1536, 392},
        {"clear_winner", 1024, 768, 768, 128},
        {"resident_wins", 1024, 256, 1024, 768},
    };
    std::ofstream csv;
    csv.exceptions(std::ios::failbit | std::ios::badbit);
    csv.open(path);
    csv << "case,trial,archive_length,archive_match,resident_length,resident_match,reused,ttft_ms,prompt_ms,output_ids\n";
    std::mt19937 rng(42 + trial);
    std::shuffle(cases.begin(), cases.end(), rng);
    request(std::vector<int>(1024, 1000), false, 8);
    int key = 0;
    for (const auto& c : cases) {
        std::vector<int> target(1024);
        for (int& token : target) token = 1000 + rng() % 8000;
        target.front() = 100 + ++key;
        auto prime = [&](int length, int match, int suffix) {
            std::vector<int> prompt(length, suffix);
            std::copy_n(target.begin(), match, prompt.begin());
            request(prompt, false, 1);
        };
        prime(c.archive_length, c.archive_match, 11000);
        prime(c.resident_length, c.resident_match, 12000);
        const auto result = request(target, true, 8);
        const auto& t = result.timings;
        csv << c.name << ',' << trial << ',' << c.archive_length << ',' << c.archive_match
            << ',' << c.resident_length << ',' << c.resident_match << ',' << t.at("cache_n")
            << ',' << result.first_ms << ',' << t.at("prompt_ms") << ",\"" << json(result.tokens).dump() << "\"" << std::endl;
    }
}

int main(int argc, char** argv) {
    const bool selection = argc == 4 && std::string(argv[1]) == "--selection";
    if (!selection && argc != 2) {
        std::cerr << "Usage: cache_benchmark [--selection TRIAL] OUTPUT.csv\n";
        return 2;
    }
    try {
        check(curl_global_init(CURL_GLOBAL_DEFAULT));
        if (selection) compare_selection(argv[3], std::stoi(argv[2]));
        else run(argv[1]);
        curl_global_cleanup();
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
