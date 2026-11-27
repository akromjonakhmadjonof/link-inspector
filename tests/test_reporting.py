import csv

import httpx
import pytest

from src.crawler import crawl
from src.reporting import COLUMNS, write_report


SITE = "https://akhmadjonoff.uz"


def test_anchor_dataset(tmp_path):
    paths = []
    page = '''<a href="/good">Good <span>page</span></a>
    <a href="/good">Same destination</a>
    <a href="/bad">Bad</a><a href="/pdf">PDF</a>
    <a href="">Empty</a><a href="#">Placeholder</a><a>No href</a>
    <a href="/empty">No body</a><a href="mailto:team@akhmadjonoff.uz">Email</a>
    <a href="#section">Section</a><a href="https://">Invalid</a>
    <button>Not a link</button><img src="/image.png">
    <a href="https://www.akhmadjonoff.uz/">Outside</a>
    <a href="/redirect">Redirect</a>'''
    def handler(request):
        path = request.url.path
        paths.append(path)
        assert request.url.host == "akhmadjonoff.uz"
        if path == "/robots.txt":
            return httpx.Response(404)
        if path == "/":
            return httpx.Response(200, headers={"Content-Type": "text/html"}, text=page)
        if path == "/bad":
            return httpx.Response(404, headers={"Content-Type": "text/html"}, text="missing")
        if path == "/pdf":
            return httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=b"%PDF")
        if path == "/empty":
            return httpx.Response(204)
        if path == "/redirect":
            return httpx.Response(302, headers={"Location": "/good"})
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text="<p>OK</p>")
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph, results = crawl(SITE, client, allowed_hosts={"akhmadjonoff.uz"})
    output = tmp_path / "links.csv"
    counts = write_report(graph, results, output)
    with output.open(newline="") as file:
        reader = csv.DictReader(file)
        assert reader.fieldnames == list(COLUMNS)
        rows = list(reader)
    assert len(rows) == 13
    assert counts == {"working": 3, "not_working": 7, "not_checked": 3}
    by_text = {row["link_text"]: row for row in rows}
    assert by_text["Good page"]["status"] == "working"
    assert by_text["Same destination"]["status"] == "working"
    assert by_text["Bad"]["status_code"] == "404"
    assert by_text["Bad"]["error"] == "http_error"
    assert by_text["PDF"]["content_type"] == "application/pdf"
    assert by_text["PDF"]["error"] == "non_html_response"
    for label in ("Empty", "Placeholder"):
        assert by_text[label]["error"] == "empty_link"
        assert by_text[label]["status_code"] == ""
    assert by_text["No href"]["error"] == "missing_href"
    assert by_text["No body"]["error"] == "empty_response"
    assert by_text["Outside"]["error"] == "outside_scope"
    assert by_text["Email"]["error"] == "unsupported_scheme"
    assert by_text["Section"]["error"] == "fragment_not_checked"
    assert by_text["Invalid"]["error"] == "invalid_url"
    assert by_text["Redirect"]["final_url"] == SITE + "/good"
    assert paths.count("/good") == 2
    assert "/image.png" not in paths


def test_csv_keeps_each_anchor_and_quotes_text(tmp_path):
    page = '<a href="/good">One, &quot;two&quot;</a><a href="/good">One, &quot;two&quot;</a>'
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, headers={"Content-Type": "text/html"},
                              text=page if request.url.path == "/" else "<p>OK</p>")
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph, results = crawl(SITE, client)
    output = tmp_path / "links.csv"
    write_report(graph, results, output)
    with output.open(newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 2
    assert all(row["link_text"] == 'One, "two"' for row in rows)


def test_no_anchors_writes_header_only(tmp_path):
    def handler(request):
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text="<button>Click</button>")
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph, results = crawl(SITE, client)
    output = tmp_path / "links.csv"
    write_report(graph, results, output)
    with output.open(newline="") as file:
        assert list(csv.DictReader(file)) == []


@pytest.mark.parametrize("response,error,status_code", [
    (httpx.Response(500, text="error"), "http_error", "500"),
    (httpx.Response(200, content=b"unknown"), "non_html_response", "200"),
    (httpx.Response(200, headers={"Content-Type": "text/html"}), "empty_response", "200"),
    (httpx.ReadTimeout("slow"), "timeout", ""),
    (httpx.ConnectError("unavailable"), "connection_error", ""),
])
def test_response_failure_details(tmp_path, response, error, status_code, monkeypatch):
    monkeypatch.setattr("src.crawler.get_retry_delay", lambda result: None)
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path == "/":
            return httpx.Response(200, headers={"Content-Type": "text/html"}, text='<a href="/target">Target</a>')
        if isinstance(response, Exception):
            raise response
        return response
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        graph, results = crawl(SITE, client)
    output = tmp_path / "links.csv"
    write_report(graph, results, output)
    with output.open(newline="") as file:
        row, = list(csv.DictReader(file))
    assert row["status"] == "not_working"
    assert row["error"] == error
    assert row["status_code"] == status_code


@pytest.mark.parametrize("filename,expected", [
    (None, "output/links.csv"),
    ("books_links.csv", "output/books_links.csv"),
    ("reports/nested/links.csv", "reports/nested/links.csv"),
])
def test_report_output_locations(tmp_path, monkeypatch, filename, expected):
    from src.structures.directed_graph import DirectedGraph
    from src.structures.hash_map import HashMap
    monkeypatch.chdir(tmp_path)
    if filename is None:
        write_report(DirectedGraph(), HashMap())
    else:
        write_report(DirectedGraph(), HashMap(), filename)
    assert (tmp_path / expected).is_file()
    assert not (tmp_path / "links.csv").exists()
