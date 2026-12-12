import csv

import httpx

from src.crawler import run_scan


def test_whole_scan(tmp_path):
    site = "https://akhmadjonoff.uz"
    requests = []
    # These responses replace the network for the entire scan.
    pages = {
        "/robots.txt": httpx.Response(200, text="User-agent: *\nDisallow: /private"),
        "/": httpx.Response(200, headers={"Content-Type": "text/html"}, text='''
            <base href="/docs/">
            <a href="/about">About</a>
            <a href="/missing">Missing</a>
            <a href="/resume.pdf">Resume</a>
            <a href="#">Empty</a>
            <a href="https://www.akhmadjonoff.uz/">Outside</a>
            <a href="/old-about">Redirect</a>
            <a href="/retry">Retry</a>
            <a href="/private">Private</a>
            <a href="#section">Section</a>
            <a href="mailto:student@akhmadjonoff.uz">Email</a>
            <a>No href</a>
            <a href="https://[bad">Invalid</a>
            <a href="/malformed">Broken HTML</a>
            <a href="guide">Relative guide</a>
            <button>Ignore this button</button>
        '''),
        "/about": httpx.Response(200, headers={"Content-Type": "text/html"}, text='''
            <a href="/missing">Missing again</a>
            <a href="/">Home</a>
        '''),
        "/missing": httpx.Response(404),
        "/resume.pdf": httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=b"%PDF"),
        "/old-about": httpx.Response(302, headers={"Location": "/about"}),
        "/malformed": httpx.Response(200, headers={"Content-Type": "text/html"}, text='<![blah]><a href="/">Home</a>'),
        "/docs/guide": httpx.Response(200, headers={"Content-Type": "text/html"}, text="<p>Guide</p>"),
    }

    def respond(request):
        assert request.url.host == "akhmadjonoff.uz"
        requests.append(request.url.path)
        if request.url.path == "/retry":
            if requests.count("/retry") == 1:
                return httpx.Response(503, headers={"Retry-After": "0"})
            return httpx.Response(200, headers={"Content-Type": "text/html"}, text="<p>Available</p>")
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
        ("Redirect", "working", "200", ""),
        ("Retry", "working", "200", ""),
        ("Private", "not_checked", "", "robots_disallowed"),
        ("Section", "not_checked", "", "fragment_not_checked"),
        ("Email", "not_checked", "", "unsupported_scheme"),
        ("No href", "not_working", "", "missing_href"),
        ("Invalid", "not_working", "", "invalid_url"),
        ("Broken HTML", "not_checked", "200", "html_parse_error"),
        ("Relative guide", "working", "200", ""),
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
    assert rows[5]["target_url"] == site + "/old-about"
    assert rows[5]["final_url"] == site + "/about"
    assert rows[13]["href"] == "guide"
    assert rows[13]["target_url"] == site + "/docs/guide"
    assert rows[13]["source_url"] == site + "/"
    assert rows[14]["source_url"] == site + "/about"
    assert rows[1]["target_url"] == rows[14]["target_url"] == site + "/missing"
    assert requests.count("/missing") == 1
    assert requests.count("/") == 1
    assert requests.count("/retry") == 2
    assert "/private" not in requests
    assert exit_code == 2
