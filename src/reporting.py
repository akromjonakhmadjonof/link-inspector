import csv
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from rich import box
from rich.console import Console, Group
from rich.panel import Panel
from rich.progress_bar import ProgressBar
from rich.table import Table
from rich.text import Text


COLUMNS = ("source_url", "link_text", "href", "target_url", "final_url",
           "status", "status_code", "content_type", "error")


def report_path(domain, filename):
    path = Path(filename)
    directory = Path("output") if path.parent == Path(".") else path.parent
    directory.mkdir(parents=True, exist_ok=True)
    domain = re.sub(r"[^a-zA-Z0-9._-]", "_", domain)
    result_type = re.sub(r"[^a-zA-Z0-9._-]", "_", path.stem) or "link_results"
    timestamp = datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d_%H-%M-%S")
    prefix = domain + "_" + timestamp
    output = directory / (prefix + "_" + result_type + ".csv")
    number = 2
    # Preserve earlier reports when scans finish in the same second.
    while output.exists():
        output = directory / (prefix + "-" + str(number) + "_" + result_type + ".csv")
        number += 1
    return output


def build_rows(graph, results):
    rows = []
    for link in graph.links:
        result = results.get(link["target_url"]) if not link["error"] else None
        status = "not_working"
        error = link["error"]
        if error in ("unsupported_scheme", "fragment_not_checked"):
            status = "not_checked"
        elif not error:
            if result is None:
                status, error = "not_checked", "not_checked"
            else:
                status, error = result["status"], result["error"]
        row = {key: link.get(key, "") for key in COLUMNS}
        row.update(status=status, error=error)
        if result is not None:
            row.update(final_url=result["final_url"], status_code=result["status_code"],
                       content_type=result.get("content_type", ""))
        rows.append(row)
    return rows


def show_dashboard(counts, path, start_url=None, start_result=None, elapsed=None):
    console = Console()
    total = sum(counts.values())
    start_status = start_result["status"] if start_result else "working"
    if counts["not_checked"] or start_status == "not_checked":
        outcome, color = "Incomplete scan", "yellow"
    elif counts["not_working"] or start_status == "not_working":
        outcome, color = "Issues found", "red"
    elif total:
        outcome, color = "All recorded links working", "green"
    else:
        outcome, color = "No anchor links found", "cyan"

    # Text keeps brackets in URLs and paths from becoming Rich markup.
    heading = Text(start_url or "Scan results", style="bold cyan", overflow="fold")
    heading.append("\n" + outcome, style="bold " + color)
    if start_result and start_status != "working":
        heading.append("\nStart page: " + start_result["error"], style=color)

    cards = [Panel(Text(f"{total:,}", style="bold cyan", justify="center"),
                   title="Total anchors", border_style="cyan")]
    if elapsed is not None:
        cards.append(Panel(Text(f"{elapsed:.1f}s", style="bold", justify="center"),
                           title="Scan time", border_style="blue"))

    metrics = Table.grid(expand=True, padding=(0, 1))
    if console.width < 60:
        metrics.add_column()
        for card in cards:
            metrics.add_row(card)
    else:
        for card in cards:
            metrics.add_column(ratio=1)
        metrics.add_row(*cards)

    table = Table(box=box.SIMPLE, expand=True, header_style="bold", padding=(0, 1))
    table.add_column("Status")
    table.add_column("Links", justify="right")
    table.add_column("Share", justify="right")
    # Leave more room for labels in small terminals.
    show_bars = console.width >= 70
    if show_bars:
        table.add_column("Distribution", ratio=1, min_width=8)
    colors = {"working": "green", "not_working": "red", "not_checked": "yellow"}
    for status, count in counts.items():
        label = status.replace("_", " ").capitalize()
        share = f"{count / total:.1%}" if total else "-"
        cells = [label, f"{count:,}", share]
        if show_bars:
            cells.append(ProgressBar(total=max(total, 1), completed=count, width=None,
                                     complete_style=colors[status], finished_style=colors[status]))
        table.add_row(*cells, style=colors[status])

    dashboard = Group(heading, Text(), metrics, Text(),
                      table, Text("Counts include repeated anchor links.", style="dim"), Text(),
                      Panel(Text(str(path), overflow="fold"), title="CSV report",
                            border_style="dim", padding=(0, 1)))
    console.print(Panel(dashboard, title="[bold cyan]LINK INSPECTOR[/bold cyan]",
                        border_style="cyan", padding=(1, 2)))


def write_report(graph, results, filename="links.csv", start_url=None, elapsed=None):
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
    start_result = results.get(start_url) if start_url else None
    show_dashboard(counts, path, start_url, start_result, elapsed)
    return counts
