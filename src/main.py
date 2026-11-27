import argparse
from math import isfinite

from .checker import create_client, link_outcome
from .crawler import crawl
from .reporting import write_report
from .urls import validate_start_url


def run_scan(start_url, client, allowed_hosts=None, max_urls=1000, output="links.csv", max_seconds=300):
    graph, results = crawl(start_url, client, allowed_hosts, max_urls, max_seconds)
    counts = write_report(graph, results, output)
    start_result = results.get(validate_start_url(start_url))
    start_status, start_error = link_outcome(start_result)
    if start_status != "working":
        print("Start page:", start_error)
    elif not graph.links:
        print("No anchor links found on the start page.")
    if counts["not_checked"] or any(result["category"] in
            ("restricted", "rate-limited", "server-error", "unverified", "skipped")
            for url, result in results.items()):
        return 2
    if counts["not_working"] or start_status == "not_working":
        return 1
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="Check a website and report where broken links appear."
    )
    parser.add_argument("start_url", help="Website URL to start checking")
    parser.add_argument("--allowed-host", action="append", dest="allowed_hosts",
                        help="Only request this hostname; repeat for additional hosts")
    parser.add_argument("--max-urls", type=int, default=1000, help="Maximum scheduled URLs (default: 1000)")
    parser.add_argument("--max-seconds", type=float, default=300, help="Scan time budget in seconds (default: 300)")
    parser.add_argument("--output", default="links.csv", help="CSV filename in output/ (default: links.csv), or an explicit path")
    args = parser.parse_args()
    if args.max_urls < 1:
        parser.error("--max-urls must be positive")
    if not isfinite(args.max_seconds) or args.max_seconds <= 0:
        parser.error("--max-seconds must be positive and finite")
    if args.allowed_hosts:
        args.allowed_hosts = {host.lower() for host in args.allowed_hosts}
    try:
        start_url = validate_start_url(args.start_url)
    except ValueError as error:
        parser.error(str(error))
    with create_client() as client:
        try:
            return run_scan(start_url, client, args.allowed_hosts, args.max_urls, args.output, args.max_seconds)
        except OSError as error:
            parser.exit(2, "Could not write report: " + str(error) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
