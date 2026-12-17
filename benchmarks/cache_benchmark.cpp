#include "stream_client.h"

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
