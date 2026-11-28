import argparse
from math import isfinite

from .checker import create_client
from .crawler import run_scan
from .urls import validate_start_url


parser = argparse.ArgumentParser(
    description="Check a website and report where broken links appear."
)
parser.add_argument("start_url", help="Website URL to start checking")
parser.add_argument("--allowed-host", action="append", dest="allowed_hosts",
                    help="Only request this hostname; repeat for additional hosts")
parser.add_argument("--max-urls", type=int, default=1000, help="Maximum scheduled URLs (default: 1000)")
parser.add_argument("--max-seconds", type=float, default=300, help="Scan time budget in seconds (default: 300)")
parser.add_argument("--output", default="link_results.csv", help="Result label or path; domain and New York date/time are added automatically")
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
        exit_code = run_scan(start_url, client, args.allowed_hosts, args.max_urls, args.output, args.max_seconds)
    except OSError as error:
        parser.exit(2, "Could not write report: " + str(error) + "\n")

raise SystemExit(exit_code)
