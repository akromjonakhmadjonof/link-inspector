import gzip

import httpx
import pytest

from src.checker import check_url
from src.crawler import crawl
from src.main import run_scan
from src.network import MAX_RESPONSE_BYTES


SITE = "https://akhmadjonoff.uz"
HOSTS = {"akhmadjonoff.uz"}


def test_scope_blocks_links_and_redirects_before_robots():
    requests = []
    def handler(request):
        requests.append(str(request.url))
        assert request.url.host in HOSTS
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path == "/":
            return httpx.Response(200, headers={"Content-Type": "text/html"}, text=
                '<a href="https://www.akhmadjonoff.uz/">Outside</a><a href="/go">Go</a>')
        return httpx.Response(302, headers={"Location": "https://www.akhmadjonoff.uz/"})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph, results = crawl(SITE, client, allowed_hosts=HOSTS)
    assert requests == [SITE + "/robots.txt", SITE + "/", SITE + "/go"]
    assert results.get(SITE + "/go")["category"] == "skipped"
    assert results.get("https://www.akhmadjonoff.uz/")["category"] == "skipped"


def test_crawl_limit_is_reported():
    requests = []
    def handler(request):
        requests.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, headers={"Content-Type": "text/html"},
                              text='<a href="/one">One</a><a href="/two">Two</a>')
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph, results = crawl(SITE, client, max_urls=2)
    assert requests == ["/robots.txt", "/", "/one"]
    assert results.get(SITE + "/two")["reason"] == "crawl_limit"


@pytest.mark.parametrize("limit", [0, -1, True, 1.5])
def test_invalid_crawl_limit(limit):
    with pytest.raises(ValueError):
        crawl(SITE, None, max_urls=limit)


@pytest.mark.parametrize("compressed", [False, True])
def test_oversize_response(compressed):
    content = b"x" * (MAX_RESPONSE_BYTES + 1)
    headers = {"Content-Type": "text/html"}
    if compressed:
        content = gzip.compress(content)
        headers["Content-Encoding"] = "gzip"
    def handler(request):
        return httpx.Response(200, headers=headers, content=content)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result, html = check_url(SITE, client)
    assert result["category"] == "unverified"
    assert result["reason"] == "response_too_large"
    assert html is None


@pytest.mark.parametrize("location,expected", [("/rules", "ok"),
    ("/robots.txt", "skipped"), ("https://www.akhmadjonoff.uz/rules", "skipped"),
    ("mailto:team@akhmadjonoff.uz", "skipped")])
def test_robots_redirects(location, expected):
    requests = []
    def handler(request):
        requests.append(request.url.path)
        assert request.url.host in HOSTS
        if request.url.path == "/robots.txt":
            return httpx.Response(302, headers={"Location": location})
        return httpx.Response(200, text="User-agent: *\nDisallow:")
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph, results = crawl(SITE, client, allowed_hosts=HOSTS)
    assert results.get(SITE + "/")["category"] == expected
    if expected == "skipped":
        assert requests == ["/robots.txt"]


@pytest.mark.parametrize("status,code", [(200, 1), (404, 1), (403, 2), (500, 2)])
def test_scan_exit_status(tmp_path, status, code):
    def handler(request):
        return httpx.Response(404 if request.url.path == "/robots.txt" else status)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert run_scan(SITE, client, output=tmp_path / "report.csv") == code


def test_stream_limit_closes_response():
    class LargeStream(httpx.SyncByteStream):
        closed = False
        chunks_read = 0
        def __iter__(self):
            for index in range(100):
                self.chunks_read += 1
                yield b"x" * 65536
        def close(self):
            self.closed = True
    stream = LargeStream()
    def handler(request):
        return httpx.Response(200, stream=stream)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result, html = check_url(SITE, client)
    assert stream.closed
    assert stream.chunks_read == 33
    assert result["category"] == "unverified"


@pytest.mark.parametrize("body,category", [
    ("<p>Fallback</p>", "ok"),
    ("unrecognized text", "ok"),
    ("\ufeffUser-agent: *\nDisallow: /", "skipped"),
    ("<html>\nUser-agent: *\nDisallow: /\n</html>", "skipped"),
])
def test_robots_parses_rules_despite_mislabeled_content(body, category):
    paths = []
    def handler(request):
        paths.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, headers={"Content-Type": "text/html"}, text=body)
        return httpx.Response(200)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph, results = crawl(SITE, client)
    assert results.get(SITE + "/")["category"] == category
    assert paths == (["/robots.txt", "/"] if category == "ok" else ["/robots.txt"])


def test_placeholder_links_are_reported_without_requests(tmp_path):
    paths = []
    def handler(request):
        paths.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="<html>Fallback</html>")
        return httpx.Response(200, headers={"Content-Type": "text/html"},
            text='<a href="#">Social</a><a href=" # ">Portfolio</a><a href="#section">Section</a>')
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        output = tmp_path / "report.csv"
        assert run_scan(SITE, client, output=output) == 2
    assert paths == ["/robots.txt", "/"]
    report = output.read_text()
    assert "Social" in report
    assert "Portfolio" in report
    assert "Section" in report
    assert report.count("empty_link") == 2
    assert "fragment_not_checked" in report
