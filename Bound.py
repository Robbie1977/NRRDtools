#!/usr/bin/env python
"""Add boundary markers to an NRRD volume.

Raises the two opposite corner voxels of the volume, ``[0, 0, 0]`` and
``[max, max, max]``, to at least ``value``. Woolz clips an object to its
content and VFB cannot handle the resulting offset corner; with both corners
non-zero (and ``value`` >= 2, so they survive ``WlzThreshold -v2 -H``) the
.wlz always spans the full volume. Same behaviour as the long-standing
Robbie1977/Bound script used by Jenkins CreateBoundedImageForWLZ.

All spatial metadata (space directions, space origin, etc.) from the source
NRRD is preserved in the output.

Usage:
    python Bound.py <value> <input.nrrd> <output_bounded.nrrd>

Arguments:
    value   Marker value (0-255) the two corner voxels are raised to. Use 3.
    input   Path to the source volume.nrrd file.
    output  Path to write the bounded volume_bounded.nrrd file.

Example:
    python Bound.py 3 /IMAGE_PRIVATE/VFBu_xxx/VFB_yyy/volume.nrrd \
                      /IMAGE_PRIVATE/VFBu_xxx/VFB_yyy/volume_bounded.nrrd
"""

import os
import sys

import numpy as np
import nrrd


DEFAULT_VALUE = 3


def add_boundary(data, value=DEFAULT_VALUE):
    """Raise the first and last corner voxels to at least ``value``.

    Args:
        data: 3D numpy array (the volume).
        value: Marker value; must survive the downstream Woolz threshold (>= 2).

    Returns:
        A copy of the input array with the two corner markers set.
    """
    result = data.copy()
    marker = np.array(value).astype(result.dtype)
    first = (0,) * result.ndim
    last = tuple(n - 1 for n in result.shape)
    for corner in (first, last):
        if result[corner] < marker:
            result[corner] = marker
    return result


def bound_nrrd(input_path, output_path, value=DEFAULT_VALUE):
    """Read an NRRD, add boundary markers, and write the result.

    All spatial metadata (space, space directions, space origin, kinds, etc.)
    is preserved from the source file into the output.

    Args:
        input_path: Path to the source NRRD file.
        output_path: Path for the bounded output NRRD file.
        value: Marker value for the two corner voxels.

    Returns:
        True on success, False on failure.
    """
    print("Adding boundary markers to %s..." % input_path)

    try:
        data, header = nrrd.read(input_path)
    except Exception as e:
        print("Error reading %s: %s" % (input_path, e))
        return False

    if data.ndim != 3:
        print("Error: Expected 3D volume, got %dD" % data.ndim)
        return False

    bounded = add_boundary(data, value=value)

    # Debug: show what keys pynrrd found in the source header
    print("  Source header keys: %s" % sorted(header.keys()))
    for k in ["space", "space directions", "space origin", "kinds"]:
        if k in header:
            print("  %s: %s" % (k, header[k]))

    # Build output header preserving ALL spatial metadata from the source.
    # We copy the ENTIRE source header so nothing is lost, then let pynrrd
    # override type/dimension/sizes from the data array automatically.
    output_header = dict(header)

    # ImageJ requires "space directions" -- if missing, synthesize from
    # "spacings" or fall back to identity so ImageJ can still open the file.
    if "space directions" not in output_header:
        if "spacings" in header:
            sp = header["spacings"]
            output_header["space directions"] = np.diag(sp).tolist()
            print("Warning: synthesized space directions from spacings: %s" % sp)
        else:
            output_header["space directions"] = np.identity(3).tolist()
            print("Warning: no space directions in source, using identity matrix")
        if "space" not in output_header:
            output_header["space"] = "left-posterior-superior"

    # NRRD v5 requires "space" when "space directions" is present.
    # ImageJ will ignore space directions entirely without it.
    if "space directions" in output_header and "space" not in output_header:
        output_header["space"] = "left-posterior-superior"
        print("  Added missing 'space' field (required by ImageJ)")

    print("  Output header space directions: %s" % repr(output_header.get("space directions")))
    print("  Output header space: %s" % repr(output_header.get("space")))
    print("Saving result to %s..." % output_path)
    try:
        nrrd.write(output_path, bounded, header=output_header)
    except Exception as e:
        print("Error writing %s: %s" % (output_path, e))
        return False

    # Verify the written file actually has space directions
    try:
        _, verify_header = nrrd.read(output_path)
        if "space directions" in verify_header:
            print("  Verified: output has space directions")
        else:
            print("  WARNING: output is MISSING space directions! Keys: %s" % sorted(verify_header.keys()))
    except Exception as e:
        print("  WARNING: could not verify output: %s" % e)

    # Set permissions (best effort)
    try:
        os.chmod(output_path, 0o777)
    except Exception:
        pass

    print("Done.")
    return True


def main():
    if len(sys.argv) != 4:
        print("Usage: %s <value> <input.nrrd> <output.nrrd>" % sys.argv[0])
        sys.exit(1)

    try:
        value = int(sys.argv[1])
    except ValueError:
        print("Error: value must be an integer, got '%s'" % sys.argv[1])
        sys.exit(1)
    if not 0 < value <= 255:
        print("Error: value must be 1-255, got %d" % value)
        sys.exit(1)

    input_path = sys.argv[2]
    output_path = sys.argv[3]

    if not os.path.exists(input_path):
        print("Error: Input file not found: %s" % input_path)
        sys.exit(1)

    success = bound_nrrd(input_path, output_path, value=value)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
