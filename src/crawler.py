from math import isfinite
from time import monotonic, sleep
from urllib.parse import urlsplit

from bs4.exceptions import ParserRejectedMarkup

from .checker import check_url, skipped_result
from .parser import extract_anchors
from .robots import Robots
from .reporting import report_path, write_report
from .structures.directed_graph import DirectedGraph
from .structures.hash_map import HashMap
from .structures.hash_set import HashSet
from .structures.queue import Queue
from .urls import host_allowed, same_origin, validate_start_url


def get_retry_delay(result):
    if not result["retryable"]:
        return None
    if result["retry_after"] is None:
        return 1.0
    try:
        delay = float(result["retry_after"])
    except ValueError:
        return None
    # Only accept short waits so one URL cannot hold up the scan.
    if 0 <= delay <= 5:
        return delay
    return None


def crawl(start_url, client, allowed_hosts=None, max_urls=1000, max_seconds=300):
    if not isinstance(max_urls, int) or isinstance(max_urls, bool) or max_urls < 1:
        raise ValueError("max_urls must be a positive integer")
    if (isinstance(max_seconds, bool) or not isinstance(max_seconds, (int, float))
            or not isfinite(max_seconds) or max_seconds <= 0):
        raise ValueError("max_seconds must be a positive finite number")
    deadline = monotonic() + max_seconds
    start_url = validate_start_url(start_url)
    site_url = start_url
    robots = Robots(client, allowed_hosts, deadline)
    queue = Queue()
    scheduled = HashSet()
    results = HashMap()
    graph = DirectedGraph()
    graph.add_vertex(start_url)
    expanded = HashSet()

    def schedule(url):
        if scheduled.contains(url) or results.contains(url):
            return
        error = ""
        if not host_allowed(url, allowed_hosts):
            error = "outside_scope"
        elif monotonic() >= deadline:
            error = "time_limit"
        elif scheduled.size() >= max_urls:
            error = "crawl_limit"
        if error:
            results.put(url, skipped_result(url, error))
        else:
            # Mark URLs before queuing them to prevent duplicate jobs.
            scheduled.add(url)
            queue.enqueue(url)

    schedule(start_url)

    while not queue.is_empty():
        url = queue.dequeue()
        result, html = check_url(url, client, robots, allowed_hosts, deadline)
        delay = get_retry_delay(result)
        if delay is not None:
            remaining = max(0, deadline - monotonic())
            sleep(min(delay, remaining))
            result, html = check_url(url, client, robots, allowed_hosts, deadline)
        # Keep the original URL as the key, even after a redirect.
        results.put(url, result)
        final_url = result["final_url"]
        graph.add_vertex(final_url)
        if url == start_url and result["status"] == "working":
            # The starting page's final address defines the site to crawl.
            site_url = final_url
        if html is None or expanded.contains(final_url):
            continue
        if url != start_url and (
            not same_origin(url, site_url) or not same_origin(final_url, site_url)
        ):
            continue

        try:
            links = extract_anchors(html, final_url)
        except ParserRejectedMarkup:
            result.update(status="not_checked", error="html_parse_error")
            continue

        expanded.add(final_url)
        for link in links:
            # Keep repeated anchors for the report, but check each URL once.
            graph.links.append(link)
            if not link["error"]:
                graph.add_edge(final_url, link["target_url"])
                schedule(link["target_url"])

    return graph, results


def run_scan(start_url, client, allowed_hosts=None, max_urls=1000, output="link_results.csv", max_seconds=300):
    started = monotonic()
    graph, results = crawl(start_url, client, allowed_hosts, max_urls, max_seconds)
    elapsed = monotonic() - started
    start_url = validate_start_url(start_url)
    path = report_path(urlsplit(start_url).hostname, output)
    counts = write_report(graph, results, path, start_url, elapsed)
    start_result = results.get(start_url)
    start_status = start_result["status"]
    if counts["not_checked"] or start_status == "not_checked":
        return 2
    if counts["not_working"] or start_status == "not_working":
        return 1
    return 0
