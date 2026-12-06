"""Audit two synthetic metadata fixtures without any camera photos."""
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "tests"))
from test_audit import fixture  # noqa: E402

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        for kind, label in [(32803, "Synthetic Bayer metadata"),
                            (34892, "Synthetic LinearRaw metadata")]:
            print(f"=== {label} ===", flush=True)
            sample = Path(folder) / "sample.dng"
            sample.write_bytes(fixture(kind))
            subprocess.run([sys.executable, str(root / "scripts/raw_capture_audit.py"),
                            str(sample)], check=True)
