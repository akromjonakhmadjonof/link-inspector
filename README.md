# Link Inspector

CMPSC 462 Data Structures Honors Option

## Abstract

Link Inspector checks website links and writes a CSV showing which pages need
attention. It uses student-written data structures to avoid duplicate jobs,
record link sources, store results and retry temporary failures once.

## Problem

A missing URL can appear on several pages. Checking the destination once should
still identify every page that links to it. Cycles, repeated links, redirects,
restricted pages and temporary failures also need different handling.

Each anchor occurrence gets its own CSV row, including repeated destinations
and working links. Network jobs are deduplicated separately.
The terminal uses a Rich dashboard with the starting URL, scan outcome,
total anchors, elapsed time, colored status bars, and the saved CSV path.
The layout adapts to narrow terminals.

## Solution

The command validates a starting HTTP or HTTPS URL, checks robots rules and
processes a linked queue in breadth-first order. The successful starting URL's
final origin sets the site boundary. External destinations are checked once,
and their HTML links are not expanded.

Each parsed link is recorded before checking whether its destination already
has a job. Results retain the originally scheduled URL even after a redirect.
The checker and CSV both use `working`, `not_working`, and `not_checked`,
with short error codes and the actual HTTP status.

Timeouts, connection failures, HTTP 429 and HTTP 503 can receive one retry.
The crawler waits and retries that URL before moving to the next URL. Short numeric Retry-After
values up to five seconds are respected. Longer waits and invalid values need
manual follow-up. Requests have a fixed 0.1-second pause and five-second timeout,
and a check follows at most five redirects. Robots redirects are also bounded
to five hops. Each response is limited to 2 MiB of decoded content.

The CSV columns are:
`source_url,link_text,href,target_url,final_url,status,status_code,content_type,error`.
Rows follow page discovery and anchor order. Only `<a>` elements are recorded;
buttons, images and other controls are excluded. The starting URL is used to
find anchors and is not added as a synthetic link row.

- `working`: successful HTTP response with a nonempty HTML body.
- `not_working`: HTTP/network error, empty or invalid link, empty response,
  or a non-HTML response. Error codes explain the result.
- `not_checked`: excluded by host scope, robots or crawl limits, an unsupported
  scheme such as `mailto:`, a fragment-only destination such as `#section`,
  or HTML that could not be parsed.

`href` keeps the original attribute; `link_text` contains the text inside the
anchor. Missing hrefs use `missing_href`; empty hrefs and `#` use `empty_link`.
HTTP errors use `http_error` with the actual status code. Successful PDFs and
other non-HTML resources use `non_html_response`, keeping their HTTP status
and content type. This is an HTML-link dataset: a downloadable PDF can be
reachable yet fail its HTML requirement. Response bodies are not stored.
Blank HTTP fields mean no response was received for that anchor.
Working rows have an empty error field. A page without anchors adds no rows;
the terminal explicitly reports this. A failed starting page is also reported
in the terminal and produces a nonzero exit code without inventing an anchor.
Text whitespace is normalized, and image-only anchors keep an empty text field.
TLS errors use `tls_error`; connection failures use `connection_error`;
other interrupted or invalid responses use `request_error`.
If the HTML parser rejects a page, it uses `html_parse_error` and the scan
continues. Its outgoing links remain unchecked, so the scan exits with code 2.

## Data Structures

- Linked list holds queue nodes with head and tail references.
- Queue chooses the next ordinary job in first-in, first-out order.
- Hash set marks normalized URLs before they enter the queue.
- Hash map stores final results under the originally requested URL.
- Directed graph stores outgoing links and finds incoming links when requested.
- Binary search tree is compared with the hash set in the lookup benchmark.

Hash maps use a fixed number of buckets and handle collisions with lists.
They do not resize, so lookups become slower as the dataset grows. Queue
operations are O(1). Finding incoming links scans the graph instead of keeping
a second index. Each anchor occurrence is retained for CSV output.

The scan follows one sequence: dequeue a URL, check it, wait and retry once if
needed, store the result, and extract anchors from successful internal HTML.
Visited-URL tracking prevents loops. Robots rules are downloaded each time.

## Evaluation

There is one whole-process test: `tests/test_scan.py`. It runs a scan against
mocked HTTP responses and reads the generated CSV. It checks working links,
a 404, a PDF, an empty link, an excluded host, repeated destinations, a cycle
back to the homepage, anchor text and source attribution. It also checks
redirects, a successful retry, robots exclusions, base-relative URLs,
unsupported schemes, missing and invalid hrefs, fragments, and recovery from
malformed HTML. Buttons are ignored.
The test makes no real network requests. It is a basic end-to-end check,
not exhaustive edge-case coverage.

The benchmark uses sizes 100, 250 and 500, sorted and shuffled insertion,
seed 462 and three repetitions. It checks correctness before timing and
records median build and lookup times in milliseconds. Queries are half
present and half absent. Both structures receive identical inputs.

The December 12, 2026 readiness review passed on Python 3.13.2 in the existing
environment and a fresh installation, including without system timezone data.
The whole-process test, dependency checks, CLI validation, and 12-row benchmark
passed. Additional temporary checks covered the custom data structures,
URL/time limits, redirect loops, host restrictions, and malformed starting pages.
This review used mocked HTTP responses; it made no live website requests.
The project is ready for local use and demonstrations within the limits below.

Live reports use `output/domain_YYYY-MM-DD_HH-MM-SS_link_results.csv`.
The written report and presentation notes are kept in the sibling `steps`
folder as `REPORT.md` and `DEMO.md`, outside this repository.

## Limitations

Only links in HTML anchors are discovered. JavaScript rendering, images,
forms, authentication and fragment-target validation are outside this version.
A timeout is `not_working` with error `timeout`; it does not prove that a page is missing.
URL normalization removes fragments and default ports, but does not merge
every equivalent spelling. Unicode and percent-encoded paths, or different
URLs redirecting to the same page, can cause repeated requests.

Robots rules are downloaded again before every page request, redirect hop,
and retry; they are not cached. Robots rules and redirects can limit coverage. Protego parses the rules,
including wildcards, repeated user-agent groups, and Allow/Disallow precedence. Successful robots responses
are parsed for valid rules regardless of content type; unrecognized lines are
ignored. A fallback page with no rules does not block crawling. Network
failures and server errors fetching robots rules still skip that origin.
The program processes requests sequentially and schedules at most 1,000 URLs
by default. Out-of-scope URLs do not consume this allowance. Use `--max-urls`
to adjust it. There is also a 300-second scan budget, configurable with
`--max-seconds`. Requests, redirects, streamed reads and retry waits share
that deadline. Pending links become `not_checked` with `time_limit`; URL-limit
exclusions use `crawl_limit`. These scans are incomplete. The deadline is
cooperative: an operating-system call or HTML parsing can finish after it;
this is not a separate process forcibly terminated at an exact instant.

Earlier live checks used `akhmadjonoff.uz`, its canonical www address, and
`crawler-test.com`. Saved reports describe those scans; website content and
robots rules can change.
Placeholder links have no destination to request; JavaScript click behavior
is not evaluated. They are not classified as HTTP 404 errors.
The automated test uses inline mocked responses and does not claim those
pages exist on the public website.

## How to Run

Use Python 3.10 or newer. The latest review used Python 3.13.2.
The `tzdata` dependency supplies timezone data when the operating system does
not provide it, including on Windows.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
python -m benchmarks.lookup
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1` instead.

The benchmark writes `output/benchmark_YYYY-MM-DD_HH-MM-SS_lookup_results.csv` with 12 measured rows.

For a live scan, run the command with the website you want to check.
The application's normal scan also checks discovered external destinations.
Use repeated `--allowed-host` options to enforce a hostname restriction on
pages, redirects, and robots requests. Without these options, external
destinations are still checked. The client ignores environment proxy settings.

```bash
python -m src.main https://akhmadjonoff.uz/ --allowed-host akhmadjonoff.uz --allowed-host www.akhmadjonoff.uz --max-urls 50 --max-seconds 60
```

The command creates `output/` in the current working directory and names
reports using the starting hostname, date/time in `America/New_York`, and result label:
`output/crawler-test.com_2026-11-27_12-45-30_link_results.csv`.
Use `--output audit.csv` to change the final label to `audit`.
A bare filename or `./audit.csv` goes into `output/`. A path such as
`reports/audit.csv` or an absolute path uses that directory, with the same naming rule.
A numeric suffix is added to the time when a filename already exists, so
repeated runs do not overwrite previous reports. Generated reports are ignored
by Git. Exit codes are 0 for a clean
scan, 1 for checked links that are not working (including HTTP/network errors),
and 2 when links were not checked, arguments are invalid, or there are
report-writing failures. Use `python -m src.main --help` for all options.

The automated test uses HTTPX MockTransport instead of real requests.
Passing it does not establish production readiness for a hosted service:
private-network destination protection and JavaScript-rendered link discovery
are not implemented. The checker does not guess whether an HTTP 200 page is
a soft 404 or validate fragment targets.
