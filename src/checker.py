import httpx

from .network import fetch
from .urls import validate_start_url


HTML_TYPES = ("text/html", "application/xhtml+xml")
SKIP_ERRORS = ("outside_scope", "robots_disallowed", "robots_unavailable", "crawl_limit", "time_limit")


def create_client():
    return httpx.Client(timeout=5.0, headers={"User-Agent": "CourseLinkChecker"}, trust_env=False)


def skipped_result(url, error):
    return {"requested_url": url, "final_url": url, "status_code": None,
            "status": "not_checked", "error": error, "content_type": "",
            "response_bytes": None, "retryable": False, "retry_after": None}


def check_url(url, client, robots=None, allowed_hosts=None, deadline=None):
    requested_url = validate_start_url(url)
    response, final_url, error = fetch(client, requested_url, allowed_hosts, deadline,
        robots.can_fetch if robots is not None else None, 0.1 if robots is not None else 0)
    result = skipped_result(requested_url, error)
    result["final_url"] = final_url
    result["status"] = "not_checked" if error in SKIP_ERRORS else "not_working"
    result["retryable"] = error in ("timeout", "connection_error")
    if response is not None:
        result["status_code"] = response.status_code
        result["content_type"] = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if error:
        return result, None

    result["response_bytes"] = len(response.content)
    result["retryable"] = response.status_code in (429, 503)
    result["retry_after"] = response.headers.get("Retry-After") if result["retryable"] else None
    if not 200 <= response.status_code < 300:
        result["error"] = "http_error"
    elif not response.content:
        result["error"] = "empty_response"
    elif result["content_type"] not in HTML_TYPES:
        # This project checks HTML pages, so downloads do not count as working.
        result["error"] = "non_html_response"
    else:
        result["status"] = "working"
        return result, response.text
    return result, None
