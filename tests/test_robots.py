import httpx

from src.robots import Robots


SITE = "https://akhmadjonoff.uz"


def test_robots_rule_matching():
    cases = [
        ("Disallow: //", "/", True),
        ("Disallow: //", "//blocked", False),
        ("Disallow: /*//", "/normal", True),
        ("Disallow: /*//", "/nested//blocked", False),
        ("Disallow: /private", "/private/page", False),
        ("Disallow: /same\nAllow: /same", "/same", True),
        ("Disallow: /area\nAllow: /area/public", "/area/public", True),
        ("Disallow: /area\nAllow: /are", "/area", False),
        ("Disallow: /file$", "/file", False),
        ("Disallow: /file$", "/files", True),
        ("Disallow: /first\n\nUser-agent: *\nDisallow: /second", "/second", False),
        ("Disallow: /first\n\nUser-agent: *\nDisallow: /second", "/first", False),
        ("Disallow: /\n\nUser-agent: CourseLinkChecker\nAllow: /", "/", True),
    ]
    for rules, path, allowed in cases:
        requests = []
        def handler(request):
            requests.append(request.url.path)
            return httpx.Response(200, text="User-agent: *\n" + rules)
        with httpx.Client(transport=httpx.MockTransport(handler),
                          headers={"User-Agent": "CourseLinkChecker"}) as client:
            robots = Robots(client)
            for repeat in range(2):
                permitted, error = robots.can_fetch(SITE + path)
                assert permitted is allowed
                assert error == ("" if allowed else "robots_disallowed")
        assert requests == ["/robots.txt", "/robots.txt"]


def test_rules_are_downloaded_again_and_changes_take_effect():
    calls = []
    def handler(request):
        calls.append(request.url.path)
        rules = "User-agent: *\n" + ("Allow: /" if len(calls) == 1 else "Disallow: /")
        return httpx.Response(200, text=rules)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        robots = Robots(client)
        assert robots.can_fetch(SITE + "/")[0] is True
        assert robots.can_fetch(SITE + "/")[0] is False
    assert calls == ["/robots.txt", "/robots.txt"]
