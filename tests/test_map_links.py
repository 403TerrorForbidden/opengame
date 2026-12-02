"""Headless-проверки ручных связей на карте (чистый модуль ui/map_links)."""

from __future__ import annotations

import unittest

from ui.map_links import (
    add_link,
    dist_to_segment,
    hit_link,
    hit_node,
    node_id,
    remove_link,
    sanitize_links,
)


class NodeIdTest(unittest.TestCase):
    def test_prefers_loc_key(self):
        self.assertEqual(node_id({"loc_key": "bakery", "label": "x"}), "loc:bakery")

    def test_label_fallback(self):
        self.assertEqual(node_id({"label": "Изба №1"}), "obj:Изба №1")

    def test_point_fallback_stable(self):
        a = node_id({"x": 10.4, "y": 20.6})
        b = node_id({"x": 10.4, "y": 20.6})
        self.assertEqual(a, b)


class LinkOpsTest(unittest.TestCase):
    def setUp(self):
        self.links: list[list[str]] = []

    def test_add_and_dedupe(self):
        self.assertTrue(add_link(self.links, "a", "b"))
        self.assertFalse(add_link(self.links, "a", "b"))
        self.assertEqual(self.links, [["a", "b"]])

    def test_no_self_loop(self):
        self.assertFalse(add_link(self.links, "a", "a"))
        self.assertEqual(self.links, [])

    def test_reverse_pair_allowed(self):
        add_link(self.links, "a", "b")
        self.assertTrue(add_link(self.links, "b", "a"))
        self.assertEqual(len(self.links), 2)

    def test_remove_link(self):
        add_link(self.links, "a", "b")
        self.assertTrue(remove_link(self.links, 0))
        self.assertFalse(remove_link(self.links, 0))
        self.assertEqual(self.links, [])


class HitTestTest(unittest.TestCase):
    POINTS = {
        "a": (100.0, 100.0),
        "b": (300.0, 100.0),
    }

    def test_dist_to_segment_mid(self):
        self.assertAlmostEqual(dist_to_segment(200, 110, 100, 100, 300, 100), 10.0)

    def test_dist_to_segment_beyond_end(self):
        self.assertAlmostEqual(dist_to_segment(320, 100, 100, 100, 300, 100), 20.0)

    def test_hit_node_nearest(self):
        self.assertEqual(hit_node(self.POINTS, 105, 100), "a")
        self.assertEqual(hit_node(self.POINTS, 295, 100), "b")
        self.assertIsNone(hit_node(self.POINTS, 200, 100))

    def test_hit_link_on_segment(self):
        links = [["a", "b"]]
        self.assertEqual(hit_link(links, self.POINTS, 200, 105), 0)
        self.assertEqual(hit_link(links, self.POINTS, 200, 150), -1)

    def test_hit_link_skips_unknown_nodes(self):
        links = [["a", "ghost"]]
        self.assertEqual(hit_link(links, self.POINTS, 200, 100), -1)

    def test_hit_link_latest_wins(self):
        links = [["a", "b"], ["a", "b"]]
        self.assertEqual(hit_link(links, self.POINTS, 200, 100), 1)


class SanitizeTest(unittest.TestCase):
    def test_drops_unknown_and_broken(self):
        points = {"a": (0, 0), "b": (1, 1)}
        raw = [["a", "b"], ["a", "ghost"], "junk", ["a"], ["a", "a"], ["b", "a"]]
        self.assertEqual(sanitize_links(raw, points), [["a", "b"], ["b", "a"]])


if __name__ == "__main__":
    unittest.main()
