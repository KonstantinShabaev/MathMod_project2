"""Воспроизведение таблиц и рисунка задания 2."""
import argparse
import csv
from collections import Counter
from pathlib import Path
from statistics import median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx

from clean import CleanFeed
from network_graphs import (
    build_network, candidate_pairs, direction_label, district_stops, largest_component,
)


def write_csv(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def characterize(network):
    routes = network.directions
    lengths = Counter(
        length for source, targets in nx.all_pairs_shortest_path_length(routes)
        for target, length in targets.items() if source != target
    )
    reachable = sum(lengths.values())
    top = sorted(routes, key=lambda node: (-routes.out_degree(node), node))[:8]
    hub_id = top[0][0]
    reduced = routes.subgraph([node for node in routes if node[0] != hub_id])
    before = sum(
        sum(target in reduced and target != source for target in nx.descendants(routes, source))
        for source in reduced
    )
    after = sum(len(nx.descendants(reduced, source)) for source in reduced)
    possible = len(routes) * (len(routes) - 1)
    rows = [
        ("Остановки", len(network.stops)),
        ("Ориентированные перегоны", network.stops.number_of_edges()),
        ("Наибольшая сильная компонента остановок", largest_component(network.stops)),
        ("Направления", len(routes)),
        ("Ориентированные связи пересадки", routes.number_of_edges()),
        ("Наибольшая сильная компонента направлений", largest_component(routes)),
        ("Достижимые упорядоченные пары, %", round(100 * reachable / possible, 2) if possible else 0),
        ("Медиана минимума пересадок", median(sorted(lengths.elements())) if reachable else ""),
        ("Максимум минимума пересадок", max(lengths, default="")),
        ("Удалённый маршрут", f"{routes.nodes[top[0]]['name']} [{hub_id}]"),
        ("Наибольшая сильная компонента после удаления", largest_component(reduced)),
        ("Оставшиеся пары, потерявшие связность", before - after),
    ]
    rows.extend((f"Исходящая степень {direction_label(routes, node)}", routes.out_degree(node)) for node in top)
    return rows, top


def draw_routes(graph, top, path):
    # Симметричная проекция нужна только для читаемости рисунка.
    projection = nx.Graph()
    projection.add_nodes_from(sorted(graph))
    projection.add_edges_from(sorted(graph.edges))
    positions = nx.spring_layout(projection, seed=7, iterations=110)
    fig, (ax, matrix_ax) = plt.subplots(1, 2, figsize=(13, 6), gridspec_kw={"width_ratios": [1.25, 1]})
    nx.draw_networkx_edges(projection, positions, edge_color="#667d93", alpha=0.15, width=0.55, ax=ax)
    nx.draw_networkx_nodes(projection, positions, node_size=10, node_color="#226384", ax=ax)
    nx.draw_networkx_nodes(projection, positions, nodelist=top, node_size=32, node_color="#be5430", ax=ax)
    handles = [direction_label(graph, key) for key in top]
    ax.set_title("Направления и связи (без стрелок)")
    ax.set_axis_off()
    components = sorted((sorted(c) for c in nx.strongly_connected_components(graph)),
                        key=lambda c: (-len(c), c))
    order = [node for component in components for node in component]
    matrix = nx.to_numpy_array(graph, nodelist=order, dtype=bool)
    matrix_ax.imshow(matrix, cmap="Blues", interpolation="nearest", vmin=0, vmax=1)
    matrix_ax.set_title("Матрица ориентированных пересадок")
    matrix_ax.set_xlabel("Направление посадки")
    matrix_ax.set_ylabel("Направление высадки")
    matrix_ax.set_xticks([])
    matrix_ax.set_yticks([])
    boundary = len(components[0]) - .5
    matrix_ax.axhline(boundary, color="#be5430", lw=1)
    matrix_ax.axvline(boundary, color="#be5430", lw=1)
    fig.text(.10, .03, "Лидеры по исходящей степени: " + "   •   ".join(handles[:4])
             + "\n" + "                                                  " + "   •   ".join(handles[4:]),
             fontsize=9)
    fig.suptitle("Граф направлений: Адмиралтейский, Центральный и Колпинский районы")
    fig.tight_layout(rect=(0, .08, 1, .94))
    fig.savefig(path, dpi=160, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feed", type=Path)
    parser.add_argument("--date", default="2026-12-08")
    parser.add_argument("--radius", type=float, default=250)
    parser.add_argument("--boundaries", type=Path, default=Path("data/team1_districts.geojson"))
    parser.add_argument("--out", type=Path, default=Path("out/task2"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    feed = CleanFeed(args.feed)
    day = feed.parse_date(args.date)
    districts = district_stops(feed, args.boundaries)
    district = build_network(feed, day, args.radius, scope=districts.keys())
    if not district.directions:
        parser.error("нет действующих направлений в выбранных районах на указанную дату")

    rows, top = characterize(district)
    write_csv(args.out / "metrics.csv", ["характеристика", "значение"], rows)
    draw_routes(district.directions, top, args.out / "routes.png")
    write_csv(args.out / "stops.csv", ["stop_id", "name", "district", "lat", "lon"], (
        (s, feed.stops[s]["stop_name"], districts[s], feed.stops[s]["stop_lat"], feed.stops[s]["stop_lon"])
        for s in sorted(district.stops)
    ))
    write_csv(args.out / "stop_edges.csv", ["from_stop", "to_stop", "median_seconds", "samples"], (
        (a, b, edge["seconds"], edge["samples"]) for a, b, edge in sorted(district.stops.edges(data=True))
    ))
    write_csv(args.out / "directions.csv", ["route_id", "direction_id", "route_name"], (
        (*key, district.directions.nodes[key]["name"]) for key in sorted(district.directions)
    ))
    transfer_rows = (
        (*incoming, *outgoing, a, b, meters)
        for incoming, outgoing, edge in sorted(district.directions.edges(data=True))
        for a, b, meters in sorted(edge["platforms"])
    )
    write_csv(args.out / "transfers.csv",
              ["from_route", "from_dir", "to_route", "to_dir", "alight_stop", "board_stop", "meters"],
              transfer_rows)

    city = build_network(feed, day, args.radius)

    def stop_columns(stop_id):
        return stop_id, feed.stops[stop_id]["stop_name"]

    write_csv(args.out / "candidate_pairs.csv",
              ["группа", "origin_id", "origin", "destination_id", "destination",
               "alight_id", "alight", "board_id", "board", "incoming", "outgoing", "walk_m"], (
        (category, *stop_columns(origin), *stop_columns(destination), *stop_columns(a), *stop_columns(b),
         direction_label(city.directions, incoming), direction_label(city.directions, outgoing), meters)
        for category, (origin, a, b, destination, incoming, outgoing, meters) in candidate_pairs(city, districts, feed)
    ))


if __name__ == "__main__":
    main()
