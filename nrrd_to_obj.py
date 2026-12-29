#!/usr/bin/env python3
"""Export the exposed faces of a binary NRRD volume as a Wavefront OBJ mesh."""

import argparse
from pathlib import Path

import nrrd
import numpy as np


def _boundary_faces(occupied):
    """Yield outward-facing quads in integer grid-corner coordinates."""
    for axis in range(3):
        # Cyclic axis order makes the cross product point along +axis.
        u, v = (axis + 1) % 3, (axis + 2) % 3
        planes = np.moveaxis(occupied, axis, 0)
        for i in range(len(planes) + 1):
            before = planes[i - 1] if i else False
            after = planes[i] if i < len(planes) else False
            for row, col in zip(*np.nonzero(before != after)):
                corner = [row, col]
                corner.insert(axis, i)
                face = [tuple(corner)]
                for direction, step in ((u, 1), (v, 1), (u, -1)):
                    corner[direction] += step
                    face.append(tuple(corner))
                if i < len(planes) and after[row, col]:
                    face.reverse()
                yield face


def nrrd_to_obj(input_file, output_file=None):
    """Convert nonzero voxels to a surface mesh and return its output path.

    NRRD space directions and origin map voxel centers to world coordinates.
    Without directions, use axis spacings or unit steps.
    """
    source = Path(input_file)
    target = Path(output_file) if output_file else source.with_suffix(".obj")
    if target.exists() and source.samefile(target):
        raise ValueError("Input and output must be different files")

    data, header = nrrd.read(str(source))
    if data.ndim != 3 or not np.isfinite(data).all():
        raise ValueError("Expected a 3D volume with finite voxel values")
    occupied = data != 0
    del data
    if not occupied.any():
        raise ValueError("No occupied voxels in the input volume")

    origin = np.asarray(header.get("space origin", [0, 0, 0]), dtype=float)
    if "space directions" in header:
        directions = np.asarray(header["space directions"], dtype=float)
    else:
        directions = np.diag(header.get("spacings", [1, 1, 1]))
    if (
        origin.shape != (3,)
        or directions.shape != (3, 3)
        or not np.isfinite(origin).all()
        or not np.isfinite(directions).all()
    ):
        raise ValueError("Expected a finite 3D origin and three spatial directions")
    handedness = np.linalg.slogdet(directions)[0]
    if not handedness:
        raise ValueError("Space directions must be linearly independent")

    vertices = {}
    with target.open("w", encoding="ascii") as obj:
        for face in _boundary_faces(occupied):
            if handedness < 0:
                face.reverse()
            for corner in face:
                if corner not in vertices:
                    vertices[corner] = len(vertices) + 1
                    point = (np.asarray(corner) - 0.5) @ directions + origin
                    obj.write("v " + " ".join(map(str, point)) + "\n")
            obj.write("f " + " ".join(str(vertices[c]) for c in face) + "\n")
    return target


def main():
    """Run the converter with the positional arguments documented in README."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_file", help="Binary 3D NRRD volume")
    parser.add_argument("output_file", nargs="?", help="OBJ path (default: input stem + .obj)")
    args = parser.parse_args()
    try:
        nrrd_to_obj(args.input_file, args.output_file)
    except (OSError, ValueError, nrrd.NRRDError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
