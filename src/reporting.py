import csv
from pathlib import Path

from .checker import link_outcome


COLUMNS = ("source_url", "link_text", "href", "target_url", "final_url",
           "status", "status_code", "content_type", "error")


def build_rows(graph, results):
    rows = []
    for link in graph.links:
        result = results.get(link["target_url"]) if not link["error"] else None
        status = "not_working"
        error = link["error"]
        if error in ("unsupported_scheme", "fragment_not_checked"):
            status = "not_checked"
        elif not error:
            status, error = link_outcome(result)
        row = {key: link.get(key, "") for key in COLUMNS}
        row.update(status=status, error=error)
        if result is not None:
            row.update(final_url=result["final_url"], status_code=result["status_code"],
                       content_type=result.get("content_type", ""))
        rows.append(row)
    return rows


def write_report(graph, results, filename="links.csv"):
    rows = build_rows(graph, results)
    counts = dict.fromkeys(("working", "not_working", "not_checked"), 0)
    for row in rows:
        counts[row["status"]] += 1
    path = Path(filename)
    if path.parent == Path("."):
        path = Path("output") / path
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print("Links", len(rows))
    for status, count in counts.items():
        print(status, count)
    print("CSV saved to", path)
    return counts
