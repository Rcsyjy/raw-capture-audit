#!/usr/bin/env python3
"""Offline, read-only DNG metadata audit. No pixel decoding or network access."""
from __future__ import annotations

import argparse
import json
import os
import stat
import struct
import sys
from collections import deque
from pathlib import Path
from typing import BinaryIO

VERSION = "0.1.0"
TYPE = {1: "B", 3: "H", 4: "I", 5: "II", 7: "B", 9: "i", 10: "ii", 13: "I"}
TAGS = {254, 256, 257, 258, 259, 262, 277, 330, 33421, 33422,
        50706, 50710, 50711, 50713, 50714, 50717, 50829}
MAX_IFDS = 64
MAX_ENTRIES = 2048
MAX_VALUES = 256


class FormatError(Exception):
    """The input could not be audited within the supported format and bounds."""


class ClassicTIFF:
    def __init__(self, file: BinaryIO):
        self.file = file
        st = os.fstat(file.fileno())
        if not stat.S_ISREG(st.st_mode):
            raise FormatError("Input must be a regular file.")
        self.size = st.st_size
        head = self.read(0, 8)
        self.endian = {b"II": "<", b"MM": ">"}.get(head[:2], "")
        if not self.endian:
            raise FormatError("Not a TIFF/DNG header.")
        magic, self.first = self.unpack("HI", head[2:])
        if magic == 43:
            raise FormatError("BigTIFF is not supported in this version.")
        if magic != 42 or self.first < 8:
            raise FormatError("Invalid Classic TIFF header.")

    def read(self, offset: int, size: int) -> bytes:
        if offset < 0 or size < 0 or offset + size > self.size:
            raise FormatError("A metadata pointer or structure is outside the file.")
        self.file.seek(offset)
        data = self.file.read(size)
        if len(data) != size:
            raise FormatError("File changed or was truncated during the audit.")
        return data

    def unpack(self, fmt: str, data: bytes):
        return struct.unpack(self.endian + fmt, data)

    def values(self, typ: int, count: int, field: bytes):
        if typ not in TYPE or not 1 <= count <= MAX_VALUES:
            return None
        fmt = TYPE[typ]
        width = struct.calcsize(self.endian + fmt)
        size = width * count
        buf = field[:size] if size <= 4 else self.read(self.unpack("I", field)[0], size)
        if typ in (5, 10):
            # Preserve exact ratios. Never divide by malformed denominators.
            vals = list(struct.iter_unpack(self.endian + fmt, buf))
            if any(den == 0 for _, den in vals):
                raise FormatError("Zero denominator in an image metadata rational.")
            return [f"{num}/{den}" for num, den in vals]
        return [v[0] for v in struct.iter_unpack(self.endian + fmt, buf)]

    def image_directories(self):
        queue = deque([(self.first, "IFD0")])
        visited = set()
        result = []
        while queue:
            offset, name = queue.popleft()
            if offset in visited:
                raise FormatError("Repeated image directory pointer (cycle or shared IFD).")
            if offset < 8 or len(visited) >= MAX_IFDS:
                raise FormatError("Invalid IFD address or too many image directories.")
            visited.add(offset)
            count = self.unpack("H", self.read(offset, 2))[0]
            if count > MAX_ENTRIES:
                raise FormatError("Too many tags in an image directory.")
            buf = self.read(offset + 2, count * 12 + 4)
            tags = {}
            seen_tags = set()
            for index in range(count):
                tag, typ, length, field = self.unpack("HHI4s", buf[index*12:index*12+12])
                if tag not in TAGS:
                    continue
                if tag in seen_tags:
                    raise FormatError("Duplicate audited TIFF tag in an image directory.")
                seen_tags.add(tag)
                if tag == 330 and (typ not in (4, 13) or not 1 <= length <= MAX_IFDS):
                    raise FormatError("Invalid or excessive SubIFD pointers.")
                val = self.values(typ, length, field)
                if val is not None:
                    tags[tag] = val
            nxt = self.unpack("I", buf[-4:])[0]
            result.append((name, tags))
            for i, link in enumerate(tags.get(330, [])):
                if link:
                    queue.append((link, f"{name}/SubIFD{i}"))
            if nxt:
                queue.append((nxt, f"{name}/next"))
            if len(queue) + len(visited) > MAX_IFDS:
                raise FormatError("Too many image directories.")
        return result


def first(tags, tag, default=None):
    values = tags.get(tag)
    return values[0] if values and isinstance(values[0], int) else default


def classify(tags):
    photometric = first(tags, 262)
    subfile = first(tags, 254, 0)
    if subfile != 0:
        return "auxiliary", None
    if photometric == 34892:
        return "linear-raw", None
    if photometric != 32803:
        return "other", None
    color = tags.get(33422, [])
    repeat = tags.get(33421, [])
    plane = tags.get(50710, [0, 1, 2])
    layout = first(tags, 50711, 1)
    if (repeat == [2, 2] and len(color) == 4 and layout == 1
            and all(isinstance(i, int) and 0 <= i < len(plane) for i in color)):
        colors = [plane[i] for i in color]
        if colors in ([0, 1, 1, 2], [1, 0, 2, 1], [1, 2, 0, 1], [2, 1, 1, 0]):
            return "bayer-cfa", "".join("RGB"[p] for p in colors)
    return "other-cfa-or-unspecified", None


def audit(file: BinaryIO) -> dict:
    directories = ClassicTIFF(file).image_directories()
    version = directories[0][1].get(50706, [])
    if (len(version) != 4 or not all(isinstance(v, int) and 0 <= v <= 255 for v in version)
            or version[0] != 1):
        raise FormatError("No supported DNG 1.x version tag in IFD0.")
    candidates = []
    skipped = 0
    for name, tags in directories:
        kind, pattern = classify(tags)
        width, height = first(tags, 256, 0), first(tags, 257, 0)
        if kind in {"other", "auxiliary"} or min(width, height) < 1:
            skipped += 1
            continue
        candidates.append({
            "directory": name, "kind": kind, "width": width, "height": height,
            "bayer_pattern": pattern, "photometric": first(tags, 262),
            "bits_per_sample": tags.get(258), "samples_per_pixel": first(tags, 277),
            "compression_tag": first(tags, 259), "active_area": tags.get(50829),
            "black_level_repeat_dim": tags.get(50713), "black_level": tags.get(50714),
            "white_level": tags.get(50717),
        })
    candidates.sort(key=lambda x: x["width"] * x["height"], reverse=True)
    distinct = {c["kind"] for c in candidates}
    verdict = next(iter(distinct)) if len(distinct) == 1 else ("mixed" if distinct else "unknown")
    return {
        "schema_version": 1, "dng_version": ".".join(map(str, version)),
        "verdict": verdict, "raw_directories": candidates,
        "skipped_directories": skipped,
        "limitation": "Metadata evidence only; not proof of exposure count, capture API, or absence of prior processing."
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", action="version", version=VERSION)
    p.add_argument("file", type=Path)
    a = p.parse_args(argv)
    try:
        if not a.file.is_file():
            raise FormatError("Input must be a readable regular file.")
        with a.file.open("rb") as f:
            report = audit(f)
    except FormatError as e:
        print(json.dumps({"schema_version": 1, "error": str(e)}))
        return 2
    except OSError:
        # No filenames, user directories, serial numbers, or GPS in reports/errors.
        print(json.dumps({"schema_version": 1, "error": "Cannot open or read input."}))
        return 2
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
