import csv

import httpx

from src.crawler import run_scan


def test_whole_scan(tmp_path):
    site = "https://akhmadjonoff.uz"
    requests = []
    pages = {
        "/robots.txt": httpx.Response(200, text="User-agent: *\nAllow: /"),
        "/": httpx.Response(200, headers={"Content-Type": "text/html"}, text='''
            <a href="/about">About</a>
            <a href="/missing">Missing</a>
            <a href="/resume.pdf">Resume</a>
            <a href="#">Empty</a>
            <a href="https://www.akhmadjonoff.uz/">Outside</a>
            <button>Ignore this button</button>
        '''),
        "/about": httpx.Response(200, headers={"Content-Type": "text/html"}, text='''
            <a href="/missing">Missing again</a>
            <a href="/">Home</a>
        '''),
        "/missing": httpx.Response(404),
        "/resume.pdf": httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=b"%PDF"),
    }

    def respond(request):
        assert request.url.host == "akhmadjonoff.uz"
        requests.append(request.url.path)
        return pages[request.url.path]

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        exit_code = run_scan(site, client, allowed_hosts={"akhmadjonoff.uz"},
                             output=tmp_path / "output" / "link_results.csv")

    reports = list((tmp_path / "output").glob("akhmadjonoff.uz_*_link_results.csv"))
    assert len(reports) == 1
    with reports[0].open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    expected = [
        ("About", "working", "200", ""),
        ("Missing", "not_working", "404", "http_error"),
        ("Resume", "not_working", "200", "non_html_response"),
        ("Empty", "not_working", "", "empty_link"),
        ("Outside", "not_checked", "", "outside_scope"),
        ("Missing again", "not_working", "404", "http_error"),
        ("Home", "working", "200", ""),
    ]
    assert len(rows) == len(expected)
    for row, (text, status, code, error) in zip(rows, expected):
        assert row["link_text"] == text
        assert row["status"] == status
        assert row["status_code"] == code
        assert row["error"] == error
    assert rows[2]["content_type"] == "application/pdf"
    assert rows[5]["source_url"] == site + "/about"
    assert rows[1]["target_url"] == rows[5]["target_url"] == site + "/missing"
    assert requests.count("/missing") == 1
    assert requests.count("/") == 1
    assert exit_code == 2
