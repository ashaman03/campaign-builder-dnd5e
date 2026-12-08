"""Template-export fallback (Q2): packed skill text must rebuild the installed home byte for byte.
Run from the build folder:  python3 -m unittest discover -s export-fallback -p 'test_*.py'"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(HERE))
import unpack_skill  # noqa: E402

PACKED_DIRS = ("scripts", "supplies", "templates", "routines")


class ExportFallbackTests(unittest.TestCase):
    def parts(self):
        ps = sorted((HERE / "skills").glob("campaign-scripts*/SKILL.md"))
        self.assertTrue(ps)
        return ps

    def test_roundtrip_matches_home(self):
        d = Path(tempfile.mkdtemp(prefix="cb-fallback-"))
        try:
            written = unpack_skill.unpack([p.read_text() for p in self.parts()], d)
            self.assertGreater(len(written), 40)
            for w in written:
                rel = Path(w).relative_to(d)
                src = HERE / "unpack_skill.py" if rel.as_posix() == "scripts/unpack_skill.py" else BASE / rel
                self.assertEqual(Path(w).read_bytes(), src.read_bytes(), str(rel))
            # every installed script and supply file was packed
            for sub in ("scripts", "supplies"):
                for f in (BASE / sub).rglob("*"):
                    if f.is_file() and "__pycache__" not in f.parts:
                        self.assertTrue((d / f.relative_to(BASE)).exists(), f"not packed: {f.relative_to(BASE)}")
            r = subprocess.run([sys.executable, str(d / "scripts" / "bootstrap.py"), "--home", str(d), "check"],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_altered_block_refused(self):
        d = Path(tempfile.mkdtemp(prefix="cb-fallback-"))
        try:
            texts = [p.read_text() for p in self.parts()]
            texts[0] = texts[0].replace("import argparse", "import  argparse", 1)
            with self.assertRaises(SystemExit):
                unpack_skill.unpack(texts, d)
            self.assertEqual(list(d.iterdir()), [])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_part_sizes(self):
        for p in self.parts():
            self.assertLess(len(p.read_text()), 50000)


if __name__ == "__main__":
    unittest.main()
