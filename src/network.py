import ssl
from time import monotonic, sleep

import httpx

from .urls import host_allowed, resolve_url


MAX_RESPONSE_BYTES = 2 * 1024 * 1024
REDIRECT_CODES = (301, 302, 303, 307, 308)
MAX_REDIRECTS = 5


class FetchError(httpx.RequestError):
    def __init__(self, error, response=None):
        super().__init__(error)
        self.response = response


def time_left(deadline):
    if deadline is None:
        return None
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise FetchError("time_limit")
    return remaining


def get_response(client, url, deadline=None):
    remaining = time_left(deadline)
    timeout = client.timeout.as_dict()
    if remaining is not None:
        for name, seconds in timeout.items():
            if seconds is None or seconds > remaining:
                timeout[name] = remaining
    with client.stream("GET", url, follow_redirects=False, timeout=httpx.Timeout(**timeout)) as response:
        body = bytearray()
        # Check the size after decompression, as chunks arrive.
        for chunk in response.iter_bytes():
            time_left(deadline)
            if len(body) + len(chunk) > MAX_RESPONSE_BYTES:
                raise FetchError("response_too_large", response)
            body.extend(chunk)
        time_left(deadline)
        headers = response.headers.copy()
        # The copied body is already decoded; do not decode it again.
        headers.pop("content-encoding", None)
        headers.pop("content-length", None)
        return httpx.Response(response.status_code, headers=headers,
                              content=bytes(body), request=response.request)


def request_error(error, deadline):
    if isinstance(error, httpx.TimeoutException):
        if deadline is not None and monotonic() >= deadline:
            return "time_limit"
        return "timeout"
    cause = error
    while cause is not None:
        if isinstance(cause, ssl.SSLError):
            return "tls_error"
        cause = cause.__cause__
    if isinstance(error, httpx.ConnectError):
        return "connection_error"
    return "request_error"


def fetch(client, url, allowed_hosts=None, deadline=None, can_fetch=None, pause=0):
    visited = {url}
    while True:
        try:
            time_left(deadline)
            # Apply host and robots rules to every redirect destination too.
            if not host_allowed(url, allowed_hosts):
                return None, url, "outside_scope"
            if can_fetch is not None:
                allowed, error = can_fetch(url)
                if not allowed:
                    return None, url, error
            remaining = time_left(deadline)
            if pause:
                sleep(pause if remaining is None else min(pause, remaining))
            response = get_response(client, url, deadline)
        except FetchError as error:
            return error.response, url, str(error)
        except (httpx.RequestError, httpx.InvalidURL) as error:
            return None, url, request_error(error, deadline)

        if response.status_code not in REDIRECT_CODES:
            return response, url, ""
        location = response.headers.get("location", "").strip()
        target = url if location.startswith("#") else resolve_url(location, url)
        if target is None:
            return response, url, "invalid_redirect"
        if target in visited:
            return response, url, "redirect_loop"
        if len(visited) > MAX_REDIRECTS:
            return response, url, "redirect_limit"
        visited.add(target)
        url = target
