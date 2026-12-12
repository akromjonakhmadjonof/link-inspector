from urllib.parse import urlsplit, urlunsplit

from protego import Protego

from .network import fetch


class Robots:
    def __init__(self, client, allowed_hosts=None, deadline=None):
        self.client = client
        self.allowed_hosts = allowed_hosts
        self.deadline = deadline
        self.user_agent = client.headers.get("User-Agent", "CourseLinkChecker")

    def can_fetch(self, url):
        parts = urlsplit(url)
        robots_url = urlunsplit((parts.scheme, parts.netloc, "/robots.txt", "", ""))
        response, final_url, error = fetch(self.client, robots_url, self.allowed_hosts,
                                          self.deadline, pause=0.1)
        if error:
            return False, "time_limit" if error == "time_limit" else "robots_unavailable"
        # A missing robots file does not restrict crawling.
        if response.status_code in (404, 410):
            return True, ""
        if not 200 <= response.status_code < 300:
            return False, "robots_unavailable"
        parser = Protego.parse(response.text.lstrip("\ufeff"))
        if not parser.can_fetch(url, self.user_agent):
            return False, "robots_disallowed"
        return True, ""
