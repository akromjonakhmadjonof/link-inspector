import httpx

from .network import fetch
from .urls import validate_start_url


HTML_TYPES = ("text/html", "application/xhtml+xml")
SKIP_ERRORS = ("outside_scope", "robots_disallowed", "robots_unavailable", "crawl_limit", "time_limit")


def create_client():
    return httpx.Client(timeout=5.0, headers={"User-Agent": "CourseLinkChecker"}, trust_env=False)


def status_outcome(status_code):
    if 200 <= status_code < 300:
        return "ok", ""
    if status_code in (404, 410):
        return "broken", "http_error"
    if status_code in (401, 403):
        return "restricted", "http_error"
    if status_code == 429:
        return "rate-limited", "http_error"
    if 500 <= status_code < 600:
        return "server-error", "http_error"
    return "unverified", "http_error"


def skipped_result(url, error):
    return {"requested_url": url, "final_url": url, "status_code": None,
            "category": "skipped", "reason": error, "content_type": "",
            "response_bytes": None, "retryable": False, "retry_after": None}


def check_url(url, client, robots=None, allowed_hosts=None, deadline=None):
    requested_url = validate_start_url(url)
    response, final_url, error = fetch(client, requested_url, allowed_hosts, deadline,
        robots.can_fetch if robots is not None else None, 0.1 if robots is not None else 0)
    result = skipped_result(requested_url, error)
    result["final_url"] = final_url
    result["category"] = "skipped" if error in SKIP_ERRORS else "unverified"
    result["retryable"] = error in ("timeout", "connection_error")
    html = None
    if response is not None:
        result["status_code"] = response.status_code
        result["content_type"] = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if not error:
            result["response_bytes"] = len(response.content)
            result["category"], result["reason"] = status_outcome(response.status_code)
            result["retryable"] = response.status_code in (429, 503)
            result["retry_after"] = response.headers.get("Retry-After") if result["retryable"] else None
            if result["category"] == "ok" and result["content_type"] in HTML_TYPES:
                html = response.text
    return result, html


def link_outcome(result):
    if result is None:
        return "not_checked", "not_checked"
    if result["category"] == "skipped":
        return "not_checked", result["reason"]
    if result["category"] != "ok":
        return "not_working", result["reason"]
    if result["response_bytes"] == 0:
        return "not_working", "empty_response"
    if result["content_type"] not in HTML_TYPES:
        return "not_working", "non_html_response"
    return "working", ""
