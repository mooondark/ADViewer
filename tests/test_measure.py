# -*- coding: utf-8 -*-
"""Outils de mesure : calculs purs (distance, angle, projection, noeud le plus proche)."""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from measure import angle_at, delta, distance3, nearest_node, project_all


def test_distance_and_delta():
    assert distance3((0, 0, 0), (3, 4, 12)) == 13.0
    assert delta((1, 2, 3), (4, 6, 15)) == (3, 4, 12)


def test_angle_at_right_and_straight():
    assert angle_at((1, 0, 0), (0, 0, 0), (0, 1, 0)) == math.pi / 2
    assert angle_at((1, 0, 0), (0, 0, 0), (-1, 0, 0)) == math.pi
    assert angle_at((1, 0, 0), (0, 0, 0), (2, 0, 0)) == 0.0


def test_angle_at_zero_side_is_none():
    assert angle_at((0, 0, 0), (0, 0, 0), (1, 0, 0)) is None


def test_project_all_behind_camera_is_nan():
    matrix = np.eye(4)
    points = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    matrix[3] = [0, 0, -1, 0.5]  # w = 0.5 - z : 0.5 devant, -0.5 derriere
    out = project_all(points, matrix, 200, 100)
    assert np.isnan(out[1]).all()
    assert np.allclose(project_all(points[:1], np.eye(4), 200, 100)[0, :2], (100, 50))


def test_nearest_node_radius_and_nan():
    screen = np.array([[10.0, 10.0, 0.0], [np.nan, np.nan, np.nan]])
    assert nearest_node(screen, 50, 50, 5) == -1
    assert nearest_node(screen, 12, 10, 5) == 0
    assert nearest_node(screen[1:], 0, 0, 1e9) == -1


def test_nearest_node_prefers_closer_to_camera_within_1px():
    screen = np.array([[10.0, 0.0, 0.9], [10.5, 0.0, 0.1]])
    assert nearest_node(screen, 10, 0, 5) == 1
    screen = np.array([[10.0, 0.0, 0.9], [12.0, 0.0, 0.1]])
    assert nearest_node(screen, 10, 0, 5) == 0
