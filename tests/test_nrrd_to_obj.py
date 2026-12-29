"""Check the documented NRRD to OBJ command with synthetic volumes."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import nrrd
import numpy as np

from nrrd_to_obj import nrrd_to_obj


def read_mesh(path):
    vertices, faces = [], []
    for line in path.read_text(encoding="ascii").splitlines():
        kind, *values = line.split()
        if kind == "v":
            vertices.append([float(value) for value in values])
        elif kind == "f":
            faces.append([int(value) - 1 for value in values])
    return np.array(vertices), np.array(faces)


class TestNrrdToObj(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name) / "input mask.nrrd"

    def test_command_default_path_and_shared_faces(self):
        nrrd.write(str(self.source), np.ones((2, 1, 1), dtype=np.uint8))
        script = Path(__file__).resolve().parents[1] / "nrrd_to_obj.py"
        subprocess.run([sys.executable, str(script), str(self.source)], check=True)
        vertices, faces = read_mesh(self.source.with_suffix(".obj"))
        self.assertEqual(vertices.shape, (12, 3))
        self.assertEqual(faces.shape, (10, 4))
        self.assertEqual(set(faces.flat), set(range(12)))
        np.testing.assert_allclose(vertices.min(axis=0), [-0.5, -0.5, -0.5])
        np.testing.assert_allclose(vertices.max(axis=0), [1.5, 0.5, 0.5])
        self.assertFalse(any(np.all(vertices[f, 0] == 0.5) for f in faces))

    def test_reflected_space_and_outward_normals(self):
        mask = np.zeros((2, 3, 4), dtype=np.uint8)
        mask[1, 2, 3] = 255
        header = {
            "space dimension": 3,
            "space origin": [10, 20, 30],
            "space directions": [[0, 2, 0], [3, 0, 0], [0, 0, 4]],
        }
        nrrd.write(str(self.source), mask, header)
        target = self.source.with_name("surface.obj")
        nrrd_to_obj(self.source, target)
        vertices, faces = read_mesh(target)
        center = [16, 22, 42]
        np.testing.assert_allclose(vertices.mean(axis=0), center)
        np.testing.assert_allclose(np.ptp(vertices, axis=0), [3, 2, 4])
        self.assertEqual(len(faces), 6)
        for quad in vertices[faces]:
            normal = np.cross(quad[1] - quad[0], quad[2] - quad[0])
            self.assertGreater(np.dot(normal, quad[0] - center), 0)

    def test_spacings_without_directions(self):
        mask = np.ones((1, 1, 1), dtype=np.uint8)
        nrrd.write(str(self.source), mask, {"spacings": [1, 2, 3]})
        vertices, _ = read_mesh(nrrd_to_obj(self.source))
        np.testing.assert_allclose(np.ptp(vertices, axis=0), [1, 2, 3])

    def test_cavity_faces_point_toward_empty_space(self):
        mask = np.ones((3, 3, 3), dtype=np.uint8)
        mask[1, 1, 1] = 0
        nrrd.write(str(self.source), mask)
        vertices, faces = read_mesh(nrrd_to_obj(self.source))
        self.assertEqual(len(faces), 54 + 6)
        for quad in vertices[faces]:
            normal = np.cross(quad[1] - quad[0], quad[2] - quad[0])
            offset = quad.mean(axis=0) - [1, 1, 1]
            is_outer = np.max(np.abs(offset)) == 1.5
            self.assertEqual(np.dot(normal, offset) > 0, is_outer)

    def test_singular_directions(self):
        header = {"space dimension": 3, "space directions": [[1, 0, 0]] * 3}
        nrrd.write(str(self.source), np.ones((1, 1, 1), dtype=np.uint8), header)
        with self.assertRaisesRegex(ValueError, "linearly independent"):
            nrrd_to_obj(self.source)

    def test_invalid_volumes_do_not_create_output(self):
        for shape in ((2, 2), (2, 2, 2)):
            with self.subTest(shape=shape):
                nrrd.write(str(self.source), np.zeros(shape, dtype=np.uint8))
                with self.assertRaises(ValueError):
                    nrrd_to_obj(self.source)
                self.assertFalse(self.source.with_suffix(".obj").exists())

    def test_input_cannot_be_overwritten(self):
        nrrd.write(str(self.source), np.ones((1, 1, 1), dtype=np.uint8))
        before = self.source.read_bytes()
        with self.assertRaises(ValueError):
            nrrd_to_obj(self.source, self.source)
        self.assertEqual(self.source.read_bytes(), before)
