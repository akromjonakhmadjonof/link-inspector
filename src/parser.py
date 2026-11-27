from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from .urls import resolve_url


def extract_links(html, page_url):
    return [link["target_url"] for link in extract_anchors(html, page_url) if not link["error"]]


def extract_anchors(html, page_url):
    soup = BeautifulSoup(html, "html.parser")
    base_url = page_url
    for base in soup.find_all("base", href=True):
        resolved = resolve_url(base["href"], page_url)
        if resolved is not None:
            base_url = resolved
            break
    links = []
    for anchor in soup.find_all("a"):
        href = anchor.get("href")
        value = href.strip() if href is not None else ""
        target = resolve_url(value, base_url)
        error = ""
        if href is None:
            error = "missing_href"
        elif value in ("", "#"):
            error = "empty_link"
        elif value.startswith("#"):
            error = "fragment_not_checked"
        elif target is None:
            try:
                scheme = urlsplit(value).scheme.lower()
            except ValueError:
                scheme = ""
            error = "unsupported_scheme" if scheme and scheme not in ("http", "https") else "invalid_url"
        links.append({"source_url": page_url, "link_text": " ".join(anchor.get_text(" ", strip=True).split()),
                      "href": href, "target_url": target or "", "error": error})
    return links
