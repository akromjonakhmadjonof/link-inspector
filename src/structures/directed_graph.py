from .hash_map import HashMap
from .hash_set import HashSet


class DirectedGraph:
    def __init__(self):
        self.outgoing = HashMap()
        self.edge_count = 0
        # Keep every anchor occurrence, including repeated links.
        self.links = []

    def add_vertex(self, vertex):
        if not self.outgoing.contains(vertex):
            self.outgoing.put(vertex, HashSet())

    def add_edge(self, source, destination):
        self.add_vertex(source)
        self.add_vertex(destination)

        destinations = self.outgoing.get(source)

        if not destinations.contains(destination):
            destinations.add(destination)
            self.edge_count += 1

    def has_edge(self, source, destination):
        if not self.outgoing.contains(source):
            return False
        return self.outgoing.get(source).contains(destination)

    def neighbors(self, vertex):
        if not self.outgoing.contains(vertex):
            raise KeyError(vertex)
        return self.outgoing.get(vertex).values()

    def sources(self, vertex):
        if not self.outgoing.contains(vertex):
            raise KeyError(vertex)
        sources = []
        for source in self.vertices():
            if self.has_edge(source, vertex):
                sources.append(source)
        return sources

    def vertices(self):
        return self.outgoing.keys()

    def edges(self):
        edges = []
        for source in self.vertices():
            for destination in self.neighbors(source):
                edges.append((source, destination))
        return edges

    def vertex_count(self):
        return self.outgoing.size()
