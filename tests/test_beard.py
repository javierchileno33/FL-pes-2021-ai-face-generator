import sys
import unittest
from unittest import mock
from types import SimpleNamespace

import numpy as np
from scipy.spatial import cKDTree

from faceapp.beard import facial_hair, grain, stubble
for name in ("FmdlFile","pes_file_tools","pes_file_tools.fpk","pes_file_tools.ftex","pes_file_tools.zlib"):
    try:
        __import__(name)
    except ImportError:  # the native-model parsers are downloaded by Setup; not needed here
        sys.modules[name] = mock.MagicMock()
from faceapp.registration import Registration


class Stubble(unittest.TestCase):
    def test_no_density_or_strength_leaves_pixels_alone(self):
        rgb = np.full((8, 8, 3), 150, np.uint8)
        dots = grain(8, 8)
        np.testing.assert_array_equal(stubble(rgb, np.zeros((8, 8)), [40, 30, 20], 1, dots), rgb)
        np.testing.assert_array_equal(stubble(rgb, np.ones((8, 8)), [40, 30, 20], 0, dots), rgb)

    def test_dense_growth_darkens_toward_hair_colour_only_where_dense(self):
        rgb = np.full((64, 64, 3), 160, np.uint8)
        density = np.zeros((64, 64), np.float32)
        density[:, 32:] = 1
        out = stubble(rgb, density, [40, 30, 20], 1, grain(64, 64))
        np.testing.assert_array_equal(out[:, :32], rgb[:, :32])
        self.assertLess(out[:, 32:].mean(), 90)
        self.assertGreater(out[:, 32:].std(), 3)  # grain, not a flat fill

    def test_grain_is_deterministic_and_bounded(self):
        a, b = grain(96, 64), grain(96, 64)
        np.testing.assert_array_equal(a, b)
        self.assertTrue(a.min() >= 0 and a.max() <= 1 and a.std() > .05)

    def test_clean_shaven_photo_has_no_density(self):
        # No landmark geometry needed when the reference area has no skin pixels: returns zeros.
        rgb = np.full((60, 60, 3), 128, np.uint8)
        pts = np.zeros((468, 3))
        d, colour = facial_hair(rgb, np.zeros((60, 60), np.uint8), pts)
        self.assertFalse(d.any())


class Part(SimpleNamespace):
    pass


class LocalDamping(unittest.TestCase):
    def test_folding_corner_is_damped_locally_not_globally(self):
        # A flat sheet of triangles; the shift pushes one vertex across its neighbours.
        n = 12
        grid = np.array([[x, y, 0.] for y in range(n) for x in range(n)]) * .004
        tri = []
        for y in range(n - 1):
            for x in range(n - 1):
                i = y * n + x
                tri += [[i, i + 1, i + n], [i + 1, i + n + 1, i + n]]
        part = Part(pos=grid, tri=np.array(tri))
        reg = object.__new__(Registration)
        reg.xyz = grid
        reg.surface = cKDTree(grid)
        reg.pivots = cKDTree(grid + 10)
        reg.chin, reg.origin, reg.scale = -1., grid.mean(0), 1.
        reg.strength, reg.trouble, reg.trouble_level, reg.damped = 1., None, 1., 0
        centre = n * 5 + 5
        def rbf(p):
            out = np.zeros_like(p)
            near = np.linalg.norm(p - (grid[centre] - reg.origin) / reg.scale, axis=1) < 1e-9
            out[near] = [.016, .016, 0]  # drags one vertex over its neighbours
            return out
        reg.rbf = rbf
        before = reg.folded([part])
        self.assertIsNotNone(before)
        self.assertEqual(reg.constrain([part]), 1.)
        self.assertGreater(reg.damped, 0)
        self.assertIsNone(reg.folded([part]))
