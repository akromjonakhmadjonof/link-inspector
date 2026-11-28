import csv
import ssl
import subprocess
import sys

import httpx
import pytest

from src.checker import check_url
from src.crawler import crawl, run_scan
from src.parser import extract_anchors
from src.reporting import build_rows
from src.structures.binary_search_tree import BinarySearchTree
from src.urls import normalize_url, resolve_url


SITE = "https://akhmadjonoff.uz"


@pytest.fixture
def clock(monkeypatch):
    class Clock:
        now = 0.0
        def monotonic(self):
            return self.now
        def sleep(self, seconds):
            self.now += seconds
    timer = Clock()
    for module in ("src.network", "src.crawler"):
        monkeypatch.setattr(module + ".monotonic", timer.monotonic)
        monkeypatch.setattr(module + ".sleep", timer.sleep)
    return timer


def test_anchor_text_and_original_attributes():
    links = extract_anchors('''<a href="  /about  "> About\n <span> us </span>\t today </a>
        <a href="/image"><img src="/logo" alt="Do not invent text"></a>
        <a href="   ">Empty</a><a>Missing</a><button href="/button">Button</button>''', SITE)
    assert len(links) == 4
    assert links[0]["link_text"] == "About us today"
    assert links[0]["href"] == "  /about  "
    assert links[1]["link_text"] == ""
    assert links[2]["error"] == "empty_link"
    assert links[3]["error"] == "missing_href"


def test_control_characters_rejected():
    cases = ["\x00", "\x01", "\x1f", "\x7f", "\n"]
    for character in cases:
        assert normalize_url(SITE + "/a" + character + "b") is None
        assert resolve_url("/a" + character + "b", SITE) is None


def test_cycles_aliases_and_duplicate_anchors(clock):
    paths = []
    def handler(request):
        path = request.url.path
        paths.append(path)
        if path == "/robots.txt":
            return httpx.Response(404)
        if path == "/":
            html = '<a href="/alias">Alias</a><a href="/page">Page</a><a href="/page">Again</a>'
        elif path == "/alias":
            return httpx.Response(302, headers={"Location": "/page"})
        else:
            html = '<a href="/">Home</a><a href="/page#top">Self</a>'
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text=html)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph, results = crawl(SITE, client)
    rows = build_rows(graph, results)
    assert [row["link_text"] for row in rows] == ["Alias", "Page", "Again", "Home", "Self"]
    assert paths == ["/robots.txt", "/", "/robots.txt", "/alias",
                     "/robots.txt", "/page", "/robots.txt", "/page"]
    assert all(row["status"] == "working" for row in rows)


def test_external_links_do_not_consume_url_limit(clock):
    paths = []
    def handler(request):
        assert request.url.host == "akhmadjonoff.uz"
        paths.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        html = ('<a href="https://www.akhmadjonoff.uz/">Outside</a>'
                '<a href="/good">Good</a>') if request.url.path == "/" else "<p>OK</p>"
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text=html)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph, results = crawl(SITE, client, allowed_hosts={"akhmadjonoff.uz"}, max_urls=2)
    rows = build_rows(graph, results)
    assert [row["status"] for row in rows] == ["not_checked", "working"]
    assert paths == ["/robots.txt", "/", "/robots.txt", "/good"]


def test_deadline_records_pending_links(clock):
    paths = []
    def handler(request):
        path = request.url.path
        paths.append(path)
        assert max(request.extensions["timeout"].values()) <= 1
        if path == "/robots.txt":
            return httpx.Response(404)
        if path == "/slow":
            clock.now += 2
        html = '<a href="/slow">Slow</a><a href="/pending">Pending</a>' if path == "/" else "<p>OK</p>"
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text=html)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph, results = crawl(SITE, client, max_seconds=1)
    assert paths == ["/robots.txt", "/", "/robots.txt", "/slow"]
    assert [row["error"] for row in build_rows(graph, results)] == ["time_limit", "time_limit"]


def test_retry_wait_respects_remaining_time(clock):
    paths = []
    def handler(request):
        paths.append(request.url.path)
        return httpx.Response(404 if request.url.path == "/robots.txt" else 503,
                              headers={"Retry-After": "5"})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph, results = crawl(SITE, client, max_seconds=1)
    assert paths == ["/robots.txt", "/"]
    assert clock.now == pytest.approx(1)
    assert results.get(SITE + "/")["error"] == "time_limit"


def test_deadline_during_stream_closes_response(clock):
    class SlowStream(httpx.SyncByteStream):
        closed = False
        def __iter__(self):
            clock.now += 2
            yield b"a"
        def close(self):
            self.closed = True
    stream = SlowStream()
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, stream=stream))) as client:
        result, html = check_url(SITE, client, deadline=1)
    assert result["error"] == "time_limit"
    assert stream.closed


def test_bad_responses_do_not_crash():
    cases = [(httpx.RemoteProtocolError("interrupted"), "request_error"),
                                             (httpx.DecodingError("invalid gzip"), "request_error")]
    for error, code in cases:
        def handler(request):
            raise error
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result, html = check_url(SITE, client)
        assert result["error"] == code
        assert html is None


def test_tls_failure_is_distinct_and_not_retried():
    def handler(request):
        raise httpx.ConnectError("certificate") from ssl.SSLCertVerificationError("certificate")
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result, html = check_url(SITE, client)
    assert result["error"] == "tls_error"
    assert not result["retryable"]


def test_start_diagnostics(tmp_path, capsys, clock):
    cases = [
        (200, "<p>No links</p>", "text/html", 0, "No anchor links found"),
        (404, "missing", "text/html", 1, "Start page: http_error"),
        (200, "%PDF", "application/pdf", 1, "Start page: non_html_response"),
        (204, "", "", 1, "Start page: empty_response"),
    ]
    for status, body, content_type, code, message in cases:
        def handler(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            return httpx.Response(status, text=body, headers={"Content-Type": content_type})
        output = tmp_path / f"links_{status}_{code}.csv"
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            assert run_scan(SITE, client, output=output) == code
        assert message in capsys.readouterr().out
        output, = tmp_path.glob("akhmadjonoff.uz_*_" + output.name)
        with output.open(newline="") as file:
            assert list(csv.DictReader(file)) == []


def test_invalid_time_budget():
    cases = [0, -1, float("nan"), float("inf"), True, "bad"]
    for value in cases:
        with pytest.raises(ValueError):
            crawl(SITE, None, max_seconds=value)


def test_cli_rejects_invalid_time_budget():
    cases = ["0", "-1", "nan", "inf"]
    for value in cases:
        result = subprocess.run([sys.executable, "-m", "src.main", SITE, "--max-seconds", value],
                                capture_output=True, text=True)
        assert result.returncode == 2
        assert "positive and finite" in result.stderr
        assert "Traceback" not in result.stderr


def test_deep_sorted_tree_has_no_recursion_limit():
    tree = BinarySearchTree()
    for value in range(1500):
        tree.insert(value)
    assert tree.to_list() == list(range(1500))
    tree.remove(1499)
    tree.remove(0)
    assert tree.to_list() == list(range(1, 1499))
