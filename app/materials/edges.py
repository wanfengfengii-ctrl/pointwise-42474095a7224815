from dataclasses import dataclass

from app.contracts import Problem, label, object_body


@dataclass(frozen=True)
class EdgeSpec:
    name: str
    length_mm: int


def require_positive_mm(value, field):
    if type(value) is not int or value <= 0:
        raise Problem(400, 'invalid_positive_mm', field=field)
    return value


def parse_edges(value):
    if not isinstance(value, list) or not value:
        raise Problem(400, 'invalid_edges')
    edges = []
    names = set()
    for item in value:
        item = object_body(item, 'edges[]')
        name = label(item.get('name'), 'edges[].name')
        if name in names:
            raise Problem(400, 'duplicate_edge', edge=name)
        names.add(name)
        length = require_positive_mm(item.get('length_mm'), 'edges[].length_mm')
        edges.append(EdgeSpec(name, length))
    return tuple(edges)


def find_edge(edges, name):
    for edge in edges:
        if edge.name == name:
            return edge
    raise Problem(400, 'unknown_width_edge', edge=name)
