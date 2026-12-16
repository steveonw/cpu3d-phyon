"""Summarize four paired runs without loading either renderer."""
import argparse
import json
from pathlib import Path
from statistics import median


def summarize(data):
    out = {}
    expected = {"chess", "inside", "unused", "crossing", "rejected", "close",
                *(f"batch-{n}" for n in (0, 1, 41, 410, 2048, 4096))}
    if set(data["cases"]) != expected or len(data["trials"]) != 16:
        raise ValueError("Incomplete measurements")
    for key, case in data["cases"].items():
        if key == "close":
            if len(case["checks"]) != 10:
                raise ValueError("Incomplete close cameras")
        elif case["checks"] != data["cases"]["chess"]["checks"]:
            raise ValueError(f"Visible output changed in {key}")
    for workers in (1, 8):
        results = {}
        for name in ("step04", "step04b"):
            runs = [x for x in data["trials"] if x["workers"] == workers and x["build"] == name]
            if [x["trial"] for x in runs] != [1, 2, 3, 4]:
                raise ValueError("Missing or unordered trials")
            for key in data["cases"]:
                rows = [x["rows"][key] for x in runs]
                trials = [x["samples_ns"] for x in rows]
                if any(len(t) != 50 or min(t) <= 0 for t in trials):
                    raise ValueError("Expected 50 positive samples")
                results.setdefault(key, {})[name] = dict(
                    median_ms=round(median(map(median, trials))/1e6, 4),
                    worst_p95_ms=round(max(sorted(t)[47] for t in trials)/1e6, 4),
                    max_traced_bytes=max(x["peak_bytes"] for x in rows),
                    retained_array_bytes=max(x["retained_array_bytes"] for x in rows))
        for key, row in results.items():
            row["speedup"] = round(row["step04"]["median_ms"]/row["step04b"]["median_ms"], 2)
        out[workers] = results
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--check", type=Path, help="Compare with an existing summary")
    args = parser.parse_args()
    report = json.dumps(summarize(json.loads(args.input.read_text())), indent=2)+"\n"
    if args.check:
        if args.check.read_text() != report:
            parser.error("Summary differs from measurements")
    else:
        print(report, end="")
