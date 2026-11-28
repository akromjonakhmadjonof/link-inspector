import random
from collections import deque

import pytest

from src.structures.hash_map import HashMap
from src.structures.hash_set import HashSet
from src.structures.queue import Queue
from src.structures.binary_search_tree import BinarySearchTree
from src.structures.directed_graph import DirectedGraph


def test_hash_map_and_set_against_python():
    rng = random.Random(462)
    mapping, members = HashMap(1), HashSet()
    expected = {}
    for step in range(5000):
        key = rng.randrange(300)
        if rng.randrange(3):
            expected[key] = step
            mapping.put(key, step)
            members.add(key)
        else:
            if key in expected:
                assert mapping.remove(key) == expected.pop(key)
            else:
                with pytest.raises(KeyError):
                    mapping.remove(key)
            members.discard(key)
        assert mapping.size() == members.size() == len(expected)
        assert mapping.get(key) == expected.get(key)
        assert members.contains(key) == (key in expected)
    assert dict(mapping.items()) == expected
    assert set(members.values()) == set(expected)


def test_queue_against_python():
    rng = random.Random(462)
    queue = Queue()
    expected = deque()
    for step in range(5000):
        if not expected or rng.randrange(3):
            value = rng.randrange(1000)
            queue.enqueue(value)
            expected.append(value)
        else:
            assert queue.dequeue() == expected.popleft()
        assert queue.size() == len(expected)
    while expected:
        assert queue.dequeue() == expected.popleft()
    assert queue.is_empty()
    with pytest.raises(IndexError):
        queue.dequeue()


def test_hash_map_keeps_fixed_buckets():
    mapping = HashMap(2)
    for value in range(100):
        mapping.put(value, value * 2)
    assert len(mapping.buckets) == 2
    assert mapping.size() == 100
    for value in range(100):
        assert mapping.get(value) == value * 2


def test_tree_insert_remove_and_order():
    rng = random.Random(462)
    tree, expected = BinarySearchTree(), set()
    for step in range(1000):
        value = rng.randrange(200)
        if rng.randrange(3):
            tree.insert(value)
            expected.add(value)
        elif value in expected:
            tree.remove(value)
            expected.remove(value)
        else:
            with pytest.raises(KeyError):
                tree.remove(value)
        assert tree.size() == len(expected)
        assert tree.to_list() == sorted(expected)


def test_graph_duplicate_edges_and_self_loops():
    graph = DirectedGraph()
    for source in range(30):
        for target in range(30):
            graph.add_edge(source, target)
            graph.add_edge(source, target)
    assert graph.vertex_count() == 30
    assert graph.edge_count == 900
    assert len(graph.edges()) == 900
    for vertex in range(30):
        assert set(graph.sources(vertex)) == set(range(30))
        assert set(graph.neighbors(vertex)) == set(range(30))
