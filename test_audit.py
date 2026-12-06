import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "raw_capture_audit.py"


def fixture(kind=32803, endian="<", mixed=False, pattern=(0, 1, 1, 2),
            include_raw=True):
    """Build synthetic metadata-only DNG bytes (no image pixels)."""
    p = lambda fmt, *a: struct.pack(endian + fmt, *a)

    def entry(tag, typ, vals):
        data = p({1: "B", 3: "H", 4: "I"}[typ] * len(vals), *vals)
        assert len(data) <= 4
        return p("HHI", tag, typ, len(vals)) + data.ljust(4, b"\0")

    def ifd(tags, nxt=0):
        return p("H", len(tags)) + b"".join(entry(*t) for t in sorted(tags)) + p("I", nxt)

    thumbnail = [(254, 4, [1]), (256, 4, [500]), (257, 4, [400]),
                 (262, 3, [2]), (50706, 1, [1, 4, 0, 0]),
                 (34853, 4, [99999])]  # This GPS pointer must never be read.
    raw_offset = 8 + 6 + (len(thumbnail) + 1) * 12
    raw = [(256, 4, [4000]), (257, 4, [3000]), (258, 3, [16]),
           (259, 3, [1]), (262, 3, [kind]), (277, 3, [1]),
           (50714, 3, [64]), (50717, 3, [4095])]
    if kind == 32803:
        raw += [(33421, 3, [2, 2]), (33422, 1, pattern), (50710, 1, [0, 1, 2])]
    header = (b"II" if endian == "<" else b"MM") + p("HI", 42, 8)
    if not include_raw:
        return header + ifd(thumbnail)
    chain = raw_offset + 6 + len(raw) * 12 if mixed else 0
    return (header + ifd(thumbnail + [(330, 4, [raw_offset])]) + ifd(raw, chain)
            + (ifd([(256, 4, [4000]), (257, 4, [3000]), (262, 3, [34892])]) if mixed else b""))


class CaptureAuditTest(unittest.TestCase):
    def cli(self, payload):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "PRIVATE-device-photo.dng"
            f.write_bytes(payload)
            r = subprocess.run([sys.executable, str(SCRIPT), str(f)],
                               capture_output=True, text=True, check=False)
            self.assertNotIn("PRIVATE-device-photo", r.stdout + r.stderr)
            return r.returncode, json.loads(r.stdout)

    def test_bayer_subifd_and_preview(self):
        code, r = self.cli(fixture())
        self.assertEqual(code, 0)
        self.assertEqual(r["verdict"], "bayer-cfa")
        self.assertEqual(r["skipped_directories"], 1)
        raw, = r["raw_directories"]
        self.assertEqual((raw["directory"], raw["bayer_pattern"], raw["width"]),
                         ("IFD0/SubIFD0", "RGGB", 4000))
        self.assertEqual(raw["white_level"], [4095])

    def test_all_four_patterns_in_both_byte_orders(self):
        for endian in ("<", ">"):
            for pattern, name in [((0, 1, 1, 2), "RGGB"), ((1, 0, 2, 1), "GRBG"),
                                  ((1, 2, 0, 1), "GBRG"), ((2, 1, 1, 0), "BGGR")]:
                with self.subTest(endian=endian, pattern=pattern):
                    code, r = self.cli(fixture(endian=endian, pattern=pattern))
                    self.assertEqual(code, 0)
                    self.assertEqual(r["raw_directories"][0]["bayer_pattern"], name)

    def test_linear_is_not_bayer_or_vendor_name(self):
        code, r = self.cli(fixture(34892, endian=">"))
        self.assertEqual(code, 0)
        self.assertEqual(r["verdict"], "linear-raw")
        self.assertIsNone(r["raw_directories"][0]["bayer_pattern"])
        self.assertNotIn("ProRAW", json.dumps(r))

    def test_non_bayer_cfa(self):
        code, r = self.cli(fixture(pattern=(0, 0, 1, 2)))
        self.assertEqual(code, 0)
        self.assertEqual(r["verdict"], "other-cfa-or-unspecified")

    def test_mixed_directories_no_guess(self):
        code, r = self.cli(fixture(mixed=True))
        self.assertEqual(code, 0)
        self.assertEqual(r["verdict"], "mixed")
        self.assertEqual(len(r["raw_directories"]), 2)

    def test_preview_only_gives_unknown(self):
        code, r = self.cli(fixture(include_raw=False))
        self.assertEqual(code, 0)
        self.assertEqual(r["verdict"], "unknown")

    def test_truncated_and_non_tiff(self):
        for bad in (b"not tiff", fixture()[:-6], b"II" + struct.pack("<HI", 43, 8)):
            with self.subTest(length=len(bad)):
                code, r = self.cli(bad)
                self.assertEqual(code, 2)
                self.assertIn("error", r)

    def test_cycle_fails_closed(self):
        payload = fixture()[:-4] + struct.pack("<I", 8)
        code, r = self.cli(payload)
        self.assertEqual(code, 2)
        self.assertIn("directory pointer", r["error"])

    def test_bad_dng_version_fails_closed(self):
        payload = fixture().replace(b"\x01\x04\x00\x00", b"\x02\x04\x00\x00", 1)
        code, r = self.cli(payload)
        self.assertEqual(code, 2)
        self.assertIn("version", r["error"])


if __name__ == "__main__":
    unittest.main()
