from math import isfinite
from time import monotonic, sleep

from .checker import check_url, skipped_result
from .parser import extract_anchors
from .robots import Robots
from .structures.directed_graph import DirectedGraph
from .structures.hash_map import HashMap
from .structures.hash_set import HashSet
from .structures.min_heap import MinHeap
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
    if isinstance(max_seconds, bool) or not isinstance(max_seconds, (int, float)) or not isfinite(max_seconds) or max_seconds <= 0:
        raise ValueError("max_seconds must be a positive finite number")
    deadline = monotonic() + max_seconds
    start_url = validate_start_url(start_url)
    site_url = start_url
    robots = Robots(client, allowed_hosts, deadline)
    queue = Queue()
    retries = MinHeap()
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

    while not queue.is_empty() or not retries.is_empty():
        if monotonic() >= deadline:
            while not queue.is_empty():
                url = queue.dequeue()
                results.put(url, skipped_result(url, "time_limit"))
            while not retries.is_empty():
                due_time, url = retries.pop()
                results.put(url, skipped_result(url, "time_limit"))
            break
        retrying = False
        if not retries.is_empty() and retries.peek()[0] <= monotonic():
            due_time, url = retries.pop()
            retrying = True
        elif not queue.is_empty():
            url = queue.dequeue()
        else:
            sleep(max(0, min(retries.peek()[0], deadline) - monotonic()))
            continue

        result, html = check_url(url, client, robots, allowed_hosts, deadline)
        results.put(url, result)
        if not retrying:
            delay = get_retry_delay(result)
            if delay is not None:
                retries.push((monotonic() + delay, url))
        final_url = result["final_url"]
        graph.add_vertex(final_url)
        if url == start_url and result["category"] == "ok":
            site_url = final_url
        if html is None:
            continue
        if url != start_url and (
            not same_origin(url, site_url) or not same_origin(final_url, site_url)
        ):
            continue

        if expanded.contains(final_url):
            continue
        expanded.add(final_url)
        for link in extract_anchors(html, final_url):
            graph.links.append(link)
            if not link["error"]:
                graph.add_edge(final_url, link["target_url"])
                schedule(link["target_url"])

    return graph, results
