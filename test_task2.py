import unittest

from gtfs_tools import StopTime
from network_graphs import build_network, candidate_pairs, distance_m, transfer_count


class Timetable:
    stops = {
        "A": {"stop_lat": "59.90", "stop_lon": "30.30"},
        "B": {"stop_lat": "59.91", "stop_lon": "30.30"},
        "C": {"stop_lat": "59.911", "stop_lon": "30.30"},
        "D": {"stop_lat": "59.93", "stop_lon": "30.30"},
    }
    trips = {
        "fast": {"route_id": "1", "direction_id": "0"},
        "slow": {"route_id": "1", "direction_id": "0"},
        "other": {"route_id": "2", "direction_id": "1"},
        "bad": {"route_id": "3", "direction_id": "0"},
    }
    stop_times = {
        "fast": [StopTime("A", 1, 86_390, 86_390), StopTime("B", 2, 86_450, 86_480)],
        "slow": [StopTime("A", 1, 720, 780), StopTime("B", 2, 900, 920)],
        "other": [StopTime("C", 1, 940, 940), StopTime("D", 2, 980, 980)],
        "bad": [StopTime("A", 1, 940, 940), StopTime("C", 2, 920, 920)],
    }

    def active_trips(self, day):
        return list(self.trips)

    def route_name(self, route_id):
        return route_id


class NetworkTests(unittest.TestCase):
    def test_directed_stop_weights_and_scope(self):
        graph = build_network(Timetable(), None).stops
        self.assertEqual(graph["A"]["B"], {"seconds": 90, "samples": 2})
        self.assertFalse(graph.has_edge("B", "A"))
        self.assertFalse(graph.has_edge("A", "C"))  # отрицательное время
        scoped = build_network(Timetable(), None, scope={"A", "B", "D"}).stops
        self.assertEqual(set(scoped), {"A", "B", "D"})
        self.assertEqual(list(scoped.edges), [("A", "B")])

    def test_transfer_platforms_and_radius(self):
        a, b = ("1", "0"), ("2", "1")
        distance = distance_m((59.91, 30.30), (59.911, 30.30))
        graph = build_network(Timetable(), None, radius=distance).directions
        self.assertEqual(graph[a][b]["platforms"], [("B", "C", round(distance, 1))])
        self.assertEqual(transfer_count(graph, a, b), 1)
        self.assertIsNone(transfer_count(graph, b, a))
        self.assertFalse(build_network(Timetable(), None, radius=100).directions.has_edge(a, b))

    def test_candidate_uses_transfer_and_ordered_stops(self):
        network = build_network(Timetable(), None)
        pairs = dict(candidate_pairs(network, {"A": "district", "B": "district", "C": "district"}, Timetable()))
        self.assertEqual(pairs["за пределы районов"][:4], ("A", "B", "C", "D"))


if __name__ == "__main__":
    unittest.main()
