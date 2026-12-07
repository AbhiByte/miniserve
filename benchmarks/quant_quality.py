"""Run fixed short-answer checks against the currently loaded model."""
import argparse
import json
import urllib.request

CASES = [
    ("What is 17 times 24?", "408"),
    ("Convert 0.035 metres to millimetres.", "35"),
    ("A 3:1 reduction gearbox has an input of 900 rpm. What is the output rpm?", "300"),
    ("How many milliseconds separate successive samples at 250 Hz?", "4"),
    ("What is the median of 8, 1, 4, 9, 2?", "4"),
    ("A tank starts with 30 L and loses 2 L/min for 7 min. How many litres remain?", "16"),
    ("Return the third item in the list [red, blue, green, gold].", "green"),
    ("All gears in box A are steel. Part X is steel. Must X be in box A? Answer yes or no.", "no"),
    ("An encoder has 512 counts per turn. How many counts occur in 1.25 turns?", "640"),
    ("What is the unsigned decimal value of binary 101101?", "45"),
    ("How many positive integers below 30 are divisible by 3 or 5?", "13"),
    ("A motor turns through 90 degrees in 0.25 seconds. What is its average speed in rpm?", "60"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    args = parser.parse_args()
    results = []
    for question, expected in CASES:
        payload = {
            "messages": [{"role": "user", "content": question + " Reply only with the answer, without units."}],
            "chat_template_kwargs": {"enable_thinking": False},
            "temperature": 0, "seed": 42, "max_tokens": 128,
        }
        req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions",
                                     data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as response:
            answer = json.load(response)["choices"][0]["message"]["content"]
        results.append(dict(question=question, expected=expected, answer=answer,
                            correct=answer.strip().rstrip(".").casefold() == expected))
    with open(args.output, "w") as stream:
        json.dump(results, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
