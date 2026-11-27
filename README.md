# Link Inspector

CMPSC 462 Data Structures Honors Option

## Abstract

Link Inspector checks website links and writes a CSV showing which pages need
attention. It uses student-written data structures to avoid duplicate jobs,
record link sources, store results and schedule one retry for temporary failures.

## Problem

A missing URL can appear on several pages. Checking the destination once should
still identify every page that links to it. Cycles, repeated links, redirects,
restricted pages and temporary failures also need different handling.

Each anchor occurrence gets its own CSV row, including repeated destinations
and working links. Network jobs are deduplicated separately.

## Solution

The command validates a starting HTTP or HTTPS URL, checks robots rules and
processes a linked queue in breadth-first order. The successful starting URL's
final origin sets the site boundary. External destinations are checked once,
and their HTML links are not expanded.

Each parsed link is recorded before checking whether its destination already
has a job. Results retain the originally scheduled URL even after a redirect.
The checker distinguishes ok, broken, restricted, rate-limited, server-error,
unverified and skipped outcomes.

Timeouts, connection failures, HTTP 429 and HTTP 503 can receive one retry.
Other queued URLs proceed while a retry waits. Short numeric Retry-After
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
  scheme such as `mailto:`, or a fragment-only destination such as `#section`.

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

## Data Structures

- Linked list holds queue nodes with head and tail references.
- Queue chooses the next ordinary job in first-in, first-out order.
- Hash set marks normalized URLs before they enter the queue.
- Hash map stores final results under the originally requested URL.
- Directed graph stores distinct incoming and outgoing links.
- Min-heap selects the retry with the earliest due time.
- Binary search tree is compared with the hash set in the lookup benchmark.

Average hash lookup is O(1), queue operations are O(1), and heap changes are
O(log R) for R pending retries. Graph storage is O(V + E) for V URLs and E
links, plus O(K) anchor records. Producing K CSV rows is O(K). Network waiting and
HTML parsing add their own costs.

## Evaluation

The test suite covers URL rules, redirects, HTML links, queue order, duplicate
jobs, cycles, source attribution, robots rules, retries and CSV output. Tests
use simple functions, assertions and loops. Every test URL uses
`akhmadjonoff.uz` or `www.akhmadjonoff.uz`.

The fixture tests read local HTML files through HTTPX MockTransport using
your domain URLs. It makes no network requests. This replaces the guide's
localhost server to follow the requested test-domain restriction.

The benchmark uses sizes 100, 250 and 500, sorted and shuffled insertion,
seed 462 and three repetitions. It checks correctness before timing and
records median build and lookup times in milliseconds. Queries are half
present and half absent. Both structures receive identical inputs.

Live output is saved to `output/links.csv`; benchmark output is separate.
The written report and presentation notes are kept in the sibling `steps`
folder as `REPORT.md` and `DEMO.md`, outside this repository.

## Limitations

Only links in HTML anchors are discovered. JavaScript rendering, images,
forms, authentication and fragment-target validation are outside this version.
A timeout is unverified and does not establish that a page is missing.

Robots rules and redirects can limit coverage. Successful robots responses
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

Live testing is restricted to your domain and its canonical www address.
The November 27, 2026 live check reached the homepage and resume PDF after
following the robots redirect. The homepage has three `href="#"` social
placeholders, which are reported as three separate `empty_link` rows.
The resume PDF is reported as `non_html_response` with HTTP 200.
Placeholder links have no destination to request; JavaScript click behavior
is not evaluated. They are not classified as HTTP 404 errors.
The fixture tests use local files and does not claim those pages exist
on the public website.

## How to Run

Use Python 3.10 or newer. Final verification records the exact tested version
in the external report.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
python -m benchmarks.lookup
```

The benchmark writes `output/lookup-results.csv` with 12 measured rows.

For a live scan, run the command with the website you want to check.
The application's normal scan also checks discovered external destinations.
Use repeated `--allowed-host` options to enforce a hostname restriction on
pages, redirects, and robots requests. Without these options, external
destinations are still checked. The client ignores environment proxy settings.

```bash
python -m src.main https://akhmadjonoff.uz/ --allowed-host akhmadjonoff.uz --allowed-host www.akhmadjonoff.uz --max-urls 50 --max-seconds 60
```

The command creates `output/` in the current working directory and writes
`output/links.csv`. Use `--output books_links.csv` to save
`output/books_links.csv`. An explicit directory or absolute path is honored,
and missing parent directories are created. Generated reports are ignored by Git. Exit codes are 0 for a clean
scan, 1 for links that fail the HTML requirement, and 2 for incomplete scans, invalid arguments, or
report-writing failures. Use `python -m src.main --help` for all options.

The automated suite blocks real HTTP transports and uses mocked responses.
Passing it does not establish production readiness for a hosted service:
private-network destination protection and JavaScript-rendered link discovery
are not implemented. The checker does not guess whether an HTTP 200 page is
a soft 404 or validate fragment targets.
