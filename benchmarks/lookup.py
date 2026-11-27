import csv
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter

from src.structures.binary_search_tree import BinarySearchTree
from src.structures.hash_set import HashSet


def build_structure(name, keys):
    if name == "hash_set":
        structure = HashSet()
        insert = structure.add
    else:
        structure = BinarySearchTree()
        insert = structure.insert
    for key in keys:
        insert(key)
    return structure


def measure(name, keys, queries, expected):
    structure = build_structure(name, keys)
    for query, answer in zip(queries, expected):
        assert structure.contains(query) == answer

    build_times = []
    lookup_times = []
    for repeat in range(3):
        start = perf_counter()
        structure = build_structure(name, keys)
        build_times.append((perf_counter() - start) * 1000)

        start = perf_counter()
        for query in queries:
            structure.contains(query)
        lookup_times.append((perf_counter() - start) * 1000)

    return median(build_times), median(lookup_times)


def main():
    rows = []
    for size in (100, 250, 500):
        keys = []
        for number in range(size):
            keys.append(f"https://akhmadjonoff.uz/p/{number:06d}")
        queries = []
        expected = []
        for number in range(size // 2):
            queries.append(keys[number])
            expected.append(True)
            queries.append(f"https://akhmadjonoff.uz/p/{size + number:06d}")
            expected.append(False)

        for order in ("sorted", "shuffled"):
            insertion_order = keys.copy()
            if order == "shuffled":
                Random(462).shuffle(insertion_order)
            for name in ("hash_set", "binary_search_tree"):
                build_ms, lookup_ms = measure(name, insertion_order, queries, expected)
                rows.append([name, size, order, build_ms, lookup_ms])

    output = Path("output/lookup-results.csv")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["structure", "size", "insertion_order", "build_ms", "lookup_ms"])
        writer.writerows(rows)
    print("Saved", len(rows), "measured rows to", output)


if __name__ == "__main__":
    main()
