from math import isfinite
from time import monotonic, sleep
from urllib.parse import urlsplit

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
        results.put(url, result)
        final_url = result["final_url"]
        graph.add_vertex(final_url)
        if url == start_url and result["status"] == "working":
            site_url = final_url
        if html is None or expanded.contains(final_url):
            continue
        if url != start_url and (
            not same_origin(url, site_url) or not same_origin(final_url, site_url)
        ):
            continue

        expanded.add(final_url)
        for link in extract_anchors(html, final_url):
            graph.links.append(link)
            if not link["error"]:
                graph.add_edge(final_url, link["target_url"])
                schedule(link["target_url"])

    return graph, results


def run_scan(start_url, client, allowed_hosts=None, max_urls=1000, output="link_results.csv", max_seconds=300):
    graph, results = crawl(start_url, client, allowed_hosts, max_urls, max_seconds)
    start_url = validate_start_url(start_url)
    path = report_path(urlsplit(start_url).hostname, output)
    counts = write_report(graph, results, path)
    start_result = results.get(start_url)
    start_status = start_result["status"]
    start_error = start_result["error"]
    if start_status != "working":
        print("Start page:", start_error)
    elif not graph.links:
        print("No anchor links found on the start page.")
    if counts["not_checked"] or start_status == "not_checked":
        return 2
    if counts["not_working"] or start_status == "not_working":
        return 1
    return 0
