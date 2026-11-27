import httpx
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from src.crawler import crawl, get_retry_delay
from src.reporting import write_report

def serve_page(request):
    root = Path(__file__).parent / "fixtures" / "site"
    path = request.url.path
    if path == "/manual":
        return httpx.Response(301, headers={"Location": "/manual/"})
    file = root / (path.lstrip("/") + ("index.html" if path.endswith("/") else ""))
    if not file.is_file():
        return httpx.Response(404)
    content_type = "text/plain" if path == "/robots.txt" else "text/html"
    return httpx.Response(200, headers={"Content-Type": content_type}, content=file.read_bytes())



SITE = "https://akhmadjonoff.uz"
WWW_SITE = "https://www.akhmadjonoff.uz"


def run_crawl(pages, start_url=SITE + "/"):
    requests = []

    def handler(request):
        url = str(request.url)
        requests.append(url)
        if request.url.path == "/robots.txt" and url not in pages:
            return httpx.Response(404)
        page = pages[url]
        if isinstance(page, str):
            return httpx.Response(200, headers={"Content-Type": "text/html"}, text=page)
        return page

    with httpx.Client(
        transport=httpx.MockTransport(handler),
        headers={"User-Agent": "CourseLinkChecker"},
    ) as client:
        graph, results = crawl(start_url, client)
    return graph, results, requests


def test_breadth_first_order():
    pages = {
        SITE + "/": '<a href="/about">About</a><a href="/help">Help</a>',
        SITE + "/about": '<a href="/team">Team</a>',
        SITE + "/help": "",
        SITE + "/team": "",
    }

    graph, results, requests = run_crawl(pages)

    assert requests == [
        SITE + "/robots.txt", SITE + "/", SITE + "/about",
        SITE + "/help", SITE + "/team",
    ]


def test_relative_links_after_redirect():
    pages = {
        SITE + "/old": httpx.Response(302, headers={"Location": "/docs/"}),
        SITE + "/docs/": '<a href="notes">Notes</a>',
        SITE + "/docs/notes": "",
    }

    graph, results, requests = run_crawl(pages, SITE + "/old")

    assert requests == [
        SITE + "/robots.txt", SITE + "/old", SITE + "/docs/", SITE + "/docs/notes",
    ]
    assert graph.edges() == [(SITE + "/docs/", SITE + "/docs/notes")]
    assert SITE + "/old" in graph.vertices()


def test_duplicate_links_and_cycles():
    pages = {
        SITE + "/a": '<a href="/b">B</a><a href="/b">Again</a><a href="/b#top">Top</a>',
        SITE + "/b": '<a href="/a">Back</a>',
    }

    for scan in range(2):
        graph, results, requests = run_crawl(pages, "https://AKHMADJONOFF.UZ:443/a#top")
        assert requests == [SITE + "/robots.txt", SITE + "/a", SITE + "/b"]


def test_different_queries():
    pages = {
        SITE + "/": '<a href="/search?q=one">One</a><a href="/search?q=two">Two</a>',
        SITE + "/search?q=one": '<a href="/search?q=two#top">Two again</a>',
        SITE + "/search?q=two": "",
    }

    graph, results, requests = run_crawl(pages)

    assert requests == [
        SITE + "/robots.txt", SITE + "/", SITE + "/search?q=one", SITE + "/search?q=two",
    ]


def test_two_sources_for_one_missing_page():
    pages = {
        SITE + "/": '<a href="/guide.html">Guide</a><a href="/faq.html">FAQ</a>',
        SITE + "/guide.html": '<a href="/missing">Link</a><a href="/missing#top">Again</a>',
        SITE + "/faq.html": '<a href="/missing">Link</a>',
        SITE + "/missing": httpx.Response(404),
    }

    graph, results, requests = run_crawl(pages)

    assert sorted(graph.sources(SITE + "/missing")) == [
        SITE + "/faq.html", SITE + "/guide.html",
    ]
    assert graph.edge_count == 4
    assert requests == [
        SITE + "/robots.txt", SITE + "/", SITE + "/guide.html",
        SITE + "/faq.html", SITE + "/missing",
    ]


def test_saved_results():
    pages = {
        SITE + "/old": httpx.Response(302, headers={"Location": "/manual/"}),
        SITE + "/manual/": '<a href="/missing">Missing</a>',
        SITE + "/missing": httpx.Response(404),
    }

    graph, results, requests = run_crawl(pages, "https://AKHMADJONOFF.UZ:443/old#top")
    old = results.get(SITE + "/old")
    missing = results.get(SITE + "/missing")

    assert old["requested_url"] == SITE + "/old"
    assert old["final_url"] == SITE + "/manual/"
    assert old["status_code"] == 200
    assert old["category"] == "ok"
    assert old["reason"] == ""
    assert old["retryable"] is False
    assert old["retry_after"] is None
    assert not results.contains(SITE + "/manual/")
    assert missing["status_code"] == 404
    assert missing["category"] == "broken"
    assert graph.has_edge(SITE + "/manual/", SITE + "/missing")
    assert results.size() == 2
    assert len(results.items()) == 2
    assert requests == [
        SITE + "/robots.txt", SITE + "/old", SITE + "/manual/", SITE + "/missing",
    ]


def test_separate_scans():
    first_graph, first_results, first_requests = run_crawl(
        {SITE + "/first": ""}, SITE + "/first"
    )
    second_graph, second_results, second_requests = run_crawl(
        {SITE + "/second": ""}, SITE + "/second"
    )

    assert first_results is not second_results
    assert first_results.keys() == [SITE + "/first"]
    assert second_results.keys() == [SITE + "/second"]
    assert first_graph.vertices() == [SITE + "/first"]
    assert second_graph.vertices() == [SITE + "/second"]
    assert first_requests == [SITE + "/robots.txt", SITE + "/first"]
    assert second_requests == [SITE + "/robots.txt", SITE + "/second"]


def test_saved_timeout():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        raise httpx.ReadTimeout("Timed out", request=request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph, results = crawl(SITE + "/slow", client)

    result = results.get(SITE + "/slow")
    assert result["status_code"] is None
    assert result["category"] == "unverified"
    assert result["reason"] == "timeout"
    assert results.size() == 1
    assert graph.edges() == []


def test_start_redirect_sets_the_site_origin():
    start = "http://akhmadjonoff.uz/"
    pages = {
        start: httpx.Response(301, headers={"Location": SITE + "/"}),
        SITE + "/": '<a href="/about">About</a>',
        SITE + "/about": "",
    }

    graph, results, requests = run_crawl(pages, start)

    assert requests == [
        "http://akhmadjonoff.uz/robots.txt", start,
        SITE + "/robots.txt", SITE + "/", SITE + "/about",
    ]
    assert results.get(start)["final_url"] == SITE + "/"
    assert graph.has_edge(SITE + "/", SITE + "/about")


def test_checks_the_other_origin_once():
    pages = {
        SITE + "/": '<a href="https://www.akhmadjonoff.uz/page">Page</a>'
        '<a href="https://www.akhmadjonoff.uz/page#top">Again</a>',
        WWW_SITE + "/page": '<a href="/nested">Nested</a>',
    }

    graph, results, requests = run_crawl(pages)

    assert requests == [
        SITE + "/robots.txt", SITE + "/", WWW_SITE + "/robots.txt", WWW_SITE + "/page",
    ]
    assert results.get(WWW_SITE + "/page")["category"] == "ok"
    assert graph.edges() == [(SITE + "/", WWW_SITE + "/page")]


def test_redirects_between_origins_do_not_expand_links():
    cases = [
        (SITE + "/go", WWW_SITE + "/landing"),
        (WWW_SITE + "/go", SITE + "/landing"),
    ]
    for requested_url, final_url in cases:
        pages = {
            SITE + "/": '<a href="' + requested_url + '">Go</a>',
            requested_url: httpx.Response(302, headers={"Location": final_url}),
            final_url: '<a href="/nested">Nested</a>',
        }

        graph, results, requests = run_crawl(pages)

        assert results.get(requested_url)["final_url"] == final_url
        assert graph.edges() == [(SITE + "/", requested_url)]
        assert len(requests) == 5


def test_pdf_has_no_outgoing_links():
    pages = {
        SITE + "/": '<a href="/resume.pdf">Resume</a>',
        SITE + "/resume.pdf": httpx.Response(
            200, headers={"Content-Type": "application/pdf"}, text='<a href="/nested">Link</a>'
        ),
    }

    graph, results, requests = run_crawl(pages)

    assert requests == [SITE + "/robots.txt", SITE + "/", SITE + "/resume.pdf"]
    assert results.get(SITE + "/resume.pdf")["category"] == "ok"
    assert graph.edges() == [(SITE + "/", SITE + "/resume.pdf")]


def test_robots_blocks_pages_and_redirects():
    pages = {
        SITE + "/robots.txt": httpx.Response(
            200, text="User-agent: CourseLinkChecker\nDisallow: /private"
        ),
        SITE + "/": '<a href="/private">Private</a><a href="/redirect">Redirect</a>',
        SITE + "/redirect": httpx.Response(302, headers={"Location": "/private/redirected"}),
    }

    graph, results, requests = run_crawl(pages)

    assert requests == [SITE + "/robots.txt", SITE + "/", SITE + "/redirect"]
    for path in ("/private", "/redirect"):
        result = results.get(SITE + path)
        assert result["category"] == "skipped"
        assert result["status_code"] is None
        assert result["reason"] == "robots_disallowed"
        assert graph.has_edge(SITE + "/", SITE + path)
    assert results.size() == 3


def test_missing_or_unavailable_robots_rules():
    cases = [(404, "ok"), (410, "ok"), (403, "skipped"), (503, "skipped")]
    for status, category in cases:
        pages = {
            SITE + "/robots.txt": httpx.Response(status),
            SITE + "/": "",
        }

        graph, results, requests = run_crawl(pages)

        result = results.get(SITE + "/")
        assert result["category"] == category
        assert requests.count(SITE + "/robots.txt") == 1
        if category == "skipped":
            assert requests == [SITE + "/robots.txt"]
            assert result["status_code"] is None
            assert result["reason"]
        else:
            assert requests == [SITE + "/robots.txt", SITE + "/"]


def test_robots_timeout():
    requests = []

    def handler(request):
        requests.append(request.url.path)
        raise httpx.ReadTimeout("Rules unavailable", request=request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph, results = crawl(SITE + "/", client)

    assert requests == ["/robots.txt"]
    assert results.get(SITE + "/")["category"] == "skipped"
    assert results.get(SITE + "/")["status_code"] is None


def test_html_robots_response_has_no_rules():
    pages = {
        SITE + "/robots.txt": "<!DOCTYPE html><html><body>Home page</body></html>",
        SITE + "/": '<a href="/missing">Missing</a>',
        SITE + "/missing": httpx.Response(404),
    }

    graph, results, requests = run_crawl(pages)

    assert results.get(SITE + "/")["category"] == "ok"
    assert results.get(SITE + "/missing")["category"] == "broken"
    assert requests == [SITE + "/robots.txt", SITE + "/", SITE + "/missing"]


def test_retry_keeps_healthy_work_moving():
    requests = []

    def handler(request):
        path = request.url.path
        if path == "/robots.txt":
            return httpx.Response(404)
        requests.append(path)
        if path == "/":
            page = '<a href="/temporary">Temporary</a><a href="/healthy">Healthy</a>'
            return httpx.Response(200, headers={"Content-Type": "text/html"}, text=page)
        if path == "/temporary" and requests.count(path) == 1:
            return httpx.Response(503, headers={"Retry-After": "1"})
        if path == "/temporary":
            return httpx.Response(
                200, headers={"Content-Type": "text/html"}, text='<a href="/notes">Notes</a>'
            )
        return httpx.Response(200)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph, results = crawl(SITE + "/", client)

    assert requests == ["/", "/temporary", "/healthy", "/temporary", "/notes"]
    assert results.get(SITE + "/temporary")["category"] == "ok"
    assert results.size() == 4


def test_retry_limit_and_permanent_errors():
    cases = [(429, 2), (503, 2), (404, 1), (410, 1), (403, 1), (500, 1)]
    for status, attempts in cases:
        pages = {SITE + "/": httpx.Response(status, headers={"Retry-After": "0"})}

        graph, results, requests = run_crawl(pages)

        assert requests.count(SITE + "/") == attempts
        assert results.size() == 1
        assert results.get(SITE + "/")["status_code"] == status


def test_retry_after_limits():
    cases = [
        (None, 1.0), ("0", 0.0), ("5", 5.0), ("6", None),
        ("Mon, 23 Nov 2026 20:00:00 GMT", None),
        ("bad", None), ("-1", None), ("nan", None), ("inf", None),
    ]
    for header, expected in cases:
        assert get_retry_delay({"retryable": True, "retry_after": header}) == expected
    assert get_retry_delay({"retryable": False, "retry_after": None}) is None


def test_local_demo_and_csv():
    requests = []

    def handler(request):
        requests.append(request.url.path)
        return serve_page(request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph, results = crawl(SITE + "/index.html", client)
    with TemporaryDirectory() as directory:
        output = Path(directory) / "broken_links.csv"
        counts = write_report(graph, results, output)
        with output.open(newline="", encoding="utf-8") as file:
            rows = list(csv.DictReader(file))

    assert results.size() == 4
    assert counts["working"] == 3
    assert counts["not_working"] == 3
    assert requests.count("/missing") == 1
    assert len(rows) == 6
    broken = [row for row in rows if row["status"] == "not_working"]
    assert len(broken) == 3
    assert {row["source_url"] for row in broken} == {SITE + "/faq.html", SITE + "/guide.html"}
    for row in broken:
        assert row["target_url"] == SITE + "/missing"
        assert row["status_code"] == "404"


def test_local_manual_redirect():
    with httpx.Client(transport=httpx.MockTransport(serve_page)) as client:
        graph, results = crawl(SITE + "/manual", client)

    assert results.size() == 2
    assert results.get(SITE + "/manual")["final_url"] == SITE + "/manual/"
    assert results.get(SITE + "/manual/notes.html")["category"] == "ok"
