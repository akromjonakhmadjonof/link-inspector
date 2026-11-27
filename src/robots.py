from urllib.parse import urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

from .network import fetch
from .urls import get_origin


class Robots:
    def __init__(self, client, allowed_hosts=None, deadline=None):
        self.client = client
        self.allowed_hosts = allowed_hosts
        self.deadline = deadline
        self.rules = {}
        self.user_agent = client.headers.get("User-Agent", "CourseLinkChecker")

    def can_fetch(self, url):
        origin = get_origin(url)
        if origin not in self.rules:
            parts = urlsplit(url)
            robots_url = urlunsplit((parts.scheme, parts.netloc, "/robots.txt", "", ""))
            response, final_url, error = fetch(self.client, robots_url, self.allowed_hosts,
                                              self.deadline, pause=0.1)
            parser = None
            if not error and (200 <= response.status_code < 300 or response.status_code in (404, 410)):
                parser = RobotFileParser(robots_url)
                lines = response.text.lstrip("\ufeff").splitlines() if response.status_code < 300 else []
                parser.parse(lines)
            self.rules[origin] = parser, "time_limit" if error == "time_limit" else "robots_unavailable"

        parser, error = self.rules[origin]
        if parser is None:
            return False, error
        if not parser.can_fetch(self.user_agent, url):
            return False, "robots_disallowed"
        return True, ""
