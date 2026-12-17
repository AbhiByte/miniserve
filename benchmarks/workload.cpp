#include "stream_client.h"
#include <future>
#include <thread>
#include <sstream>

struct Job {
    int user, arrival, output;
    std::string document, prompt;
};

std::vector<Job> trace(int seed) {
    const std::vector<std::string> names = {"build", "docker", "multi-gpu", "android", "speculative", "ops"};
    std::vector<std::string> docs;
    for (const auto& name : names) {
        std::ifstream file("../llama.cpp/docs/" + name + ".md");
        std::ostringstream text;
        text << file.rdbuf();
        if (text.str().size() < 6000) throw std::runtime_error("Missing or short document: " + name);
        docs.push_back(text.str());
    }
    const std::vector<std::string> questions = {
        "Summarize this passage.", "What prerequisites are mentioned?",
        "Give one practical example.", "Which limitations should I know about?",
        "What settings are recommended?", "Explain the main trade-off.",
        "What should I check first?", "List the important commands."
    };
    std::mt19937 rng(seed);
    std::vector<Job> jobs;
    for (int round = 0; round < 8; ++round) {
        // Two shared manuals and four less frequent ones. Rotate topics mid-session.
        std::vector<int> users = {0,1,2,3,4,5,6,7};
        std::shuffle(users.begin(), users.end(), rng);
        for (int i = 0; i < 8; ++i) {
            int user = users[i];
            int doc = (user % 6 + round / 4) % 6;
            size_t length = (round + user) % 3 == 0 ? 950 : 5000;
            auto passage = docs[doc].substr(0, docs[doc].rfind(' ', length));
            auto prompt = "Reference: " + names[doc] + "\n" + passage +
                          "\nQuestion: " + questions[(user + round) % questions.size()] + "\nAnswer:";
            int arrival = round * 2400 + (round % 2 ? i * 35 : i * 270) + int(rng() % 30);
            jobs.push_back({user, arrival, 16 + 16 * int(rng() % 3), names[doc], prompt});
        }
    }
    return jobs;
}

void replay(int seed, const char* path) {
    auto jobs = trace(seed);
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(path);
    out << "id,user,document,bytes,arrival_ms,start_ms,finish_ms,ttft_ms,elapsed_ms,reused,computed,output,ids\n";
    request("Warm up the inference engine.", false, 16, -1);
    std::vector<std::future<Stream>> tasks;
    const auto zero = Clock::now();
    for (const auto& job : jobs) {
        std::this_thread::sleep_until(zero + std::chrono::milliseconds(job.arrival));
        tasks.push_back(std::async(std::launch::async, [job, id = int(tasks.size())] {
            return request(job.prompt, true, job.output, -1, id);
        }));
    }
    out.precision(12);
    for (size_t i = 0; i < jobs.size(); ++i) {
        const auto& j = jobs[i];
        const auto s = tasks[i].get();
        const double start = std::chrono::duration<double, std::milli>(s.start - zero).count();
        out << i << ',' << j.user << ',' << j.document << ',' << j.prompt.size() << ','
            << j.arrival << ',' << start << ',' << start + s.elapsed_ms << ',' << s.first_ms << ','
            << s.elapsed_ms << ',' << s.timings.at("cache_n") << ',' << s.timings.at("prompt_n")
            << ',' << s.tokens.size() << ",\"" << json(s.tokens).dump() << "\"\n";
    }
    out.close();
}

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    try {
        check(curl_global_init(CURL_GLOBAL_DEFAULT));
        replay(std::stoi(argv[1]), argv[2]);
        curl_global_cleanup();
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
