"""Графы расписания; не заменяют поиск допустимых по времени пересадок."""
from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from itertools import product
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from statistics import median

import networkx as nx
from shapely.geometry import Point, shape
from shapely.prepared import prep

EARTH_M = 6_371_008.8


def district_stops(feed, boundaries):
    """Название района по точке (долгота, широта), включая его границу."""
    features = json.loads(Path(boundaries).read_text(encoding="utf-8"))["features"]
    districts = [(f["properties"]["name"], prep(shape(f["geometry"]))) for f in features]
    result = {}
    for stop_id, row in feed.stops.items():
        if not row.get("stop_lat") or not row.get("stop_lon"):
            continue
        point = Point(float(row["stop_lon"]), float(row["stop_lat"]))
        for name, polygon in districts:
            if polygon.covers(point):
                result[stop_id] = name
                break
    return result


def distance_m(a, b):
    lat1, lon1 = map(radians, a)
    lat2, lon2 = map(radians, b)
    h = sin((lat2 - lat1) / 2)**2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2)**2
    return 2 * EARTH_M * asin(min(1, sqrt(h)))


@dataclass
class Network:
    stops: nx.DiGraph
    directions: nx.DiGraph
    patterns: dict


def build_network(feed, day, radius=250, scope=None):
    """scope — допустимые stop_id; None сохраняет всю сеть.

    Рёбра направлений содержат пары платформ (высадка, посадка, метры).
    patterns — полные последовательности остановок активных рейсов.
    """
    if radius < 0:
        raise ValueError("Пешеходное расстояние не может быть отрицательным")
    stops = nx.DiGraph()
    directions = nx.DiGraph()
    samples = defaultdict(list)
    patterns = defaultdict(set)
    arrivals, departures = defaultdict(set), defaultdict(set)
    eligible = feed.stops.keys() if scope is None else feed.stops.keys() & scope
    for trip_id in feed.active_trips(day):
        trip = feed.trips[trip_id]
        route_id = trip["route_id"]
        key = route_id, trip.get("direction_id", "") or ""
        rows = feed.stop_times[trip_id]
        pattern = tuple(row.stop_id for row in rows)
        if eligible.isdisjoint(pattern):
            continue
        patterns[key].add(pattern)
        directions.add_node(key, name=feed.route_name(route_id))
        for index, row in enumerate(rows):
            if row.stop_id not in eligible:
                continue
            stops.add_node(row.stop_id)
            if index > 0 and row.arr is not None:
                arrivals[row.stop_id].add(key)
            if index < len(rows) - 1 and row.dep is not None:
                departures[row.stop_id].add(key)
        for a, b in zip(rows, rows[1:]):
            if a.stop_id == b.stop_id or a.stop_id not in eligible or b.stop_id not in eligible:
                continue
            if a.dep is not None and b.arr is not None and b.arr >= a.dep:
                samples[a.stop_id, b.stop_id].append(b.arr - a.dep)

    for (a, b), times in samples.items():
        stops.add_edge(a, b, seconds=median(times), samples=len(times))

    def connect(a, b, distance):
        for incoming, outgoing in product(arrivals.get(a, ()), departures.get(b, ())):
            if incoming != outgoing:
                if not directions.has_edge(incoming, outgoing):
                    directions.add_edge(incoming, outgoing, platforms=[])
                directions[incoming][outgoing]["platforms"].append((a, b, round(distance, 1)))

    coordinates = {}
    for stop_id in sorted(stops):
        connect(stop_id, stop_id, 0)
        row = feed.stops[stop_id]
        if row.get("stop_lat") and row.get("stop_lon"):
            coordinates[stop_id] = float(row["stop_lat"]), float(row["stop_lon"])

    # Полоса широты — необходимое условие попадания в радиус.
    ordered = sorted(coordinates, key=lambda s: (coordinates[s][0], s))
    max_delta = radius / EARTH_M
    for i, a in enumerate(ordered):
        a_pos = coordinates[a]
        for j in range(i + 1, len(ordered)):
            b = ordered[j]
            b_pos = coordinates[b]
            if radians(b_pos[0] - a_pos[0]) > max_delta + 1e-12:
                break
            distance = distance_m(a_pos, b_pos)
            if distance <= radius:
                connect(a, b, distance)
                connect(b, a, distance)

    return Network(stops, directions, patterns)


def transfer_count(graph, incoming, outgoing):
    """Структурный минимум переходов между направлениями или None."""
    try:
        return nx.shortest_path_length(graph, incoming, outgoing)
    except nx.NetworkXNoPath:
        return None


def largest_component(graph):
    return max(map(len, nx.strongly_connected_components(graph)), default=0)


def direction_label(graph, key):
    return f"{graph.nodes[key]['name']} [{key[0]}/{key[1] or '—'}]"


def candidate_pairs(network, districts, feed):
    """По одному примеру внутри каждого района, межрайонный и внешний.

    Для каждой пары есть реальные варианты трасс с правильным порядком
    остановок. Прямые трассы исключаются, времена пересадок не проверяются.
    """
    graph = network.directions
    by_origin = defaultdict(set)
    before, after = defaultdict(set), defaultdict(set)
    for key, patterns in network.patterns.items():
        for pattern in patterns:
            for index, stop in enumerate(pattern):
                before[key, stop].update(pattern[:index])
                after[key, stop].update(pattern[index + 1:])
                if stop in districts:
                    by_origin[stop].update(pattern[index + 1:])

    def position(stop):
        row = feed.stops.get(stop, {})
        if row.get("stop_lat") and row.get("stop_lon"):
            return float(row["stop_lat"]), float(row["stop_lon"])
        return None

    names = set(districts.values())
    categories = names | {"между районами", "за пределы районов"}
    found = {}
    edges = sorted(graph.edges, key=lambda pair: (-graph.degree(pair[0]), pair))
    for incoming, outgoing in edges:
        if incoming[0] == outgoing[0]:
            continue
        platforms = sorted(graph[incoming][outgoing]["platforms"], key=lambda p: (p[2], p[:2]))
        for a, b, meters in platforms:
            if a not in districts or b not in districts:
                continue
            origins = before[incoming, a] & districts.keys()
            for origin in sorted(origins):
                origin_pos, alight_pos = position(origin), position(a)
                if origin_pos is None or alight_pos is None or distance_m(origin_pos, alight_pos) < 300:
                    continue
                for destination in sorted(after[outgoing, b] - by_origin[origin]):
                    destination_pos, board_pos = position(destination), position(b)
                    if destination_pos is None or board_pos is None:
                        continue
                    if distance_m(origin_pos, destination_pos) < 750 or distance_m(board_pos, destination_pos) < 300:
                        continue
                    target = districts.get(destination)
                    if target is None:
                        category = "за пределы районов"
                    elif target != districts[origin]:
                        category = "между районами"
                    else:
                        category = target
                    if category not in found:
                        found[category] = origin, a, b, destination, incoming, outgoing, meters
                    if found.keys() == categories:
                        return sorted(found.items())
    return sorted(found.items())
