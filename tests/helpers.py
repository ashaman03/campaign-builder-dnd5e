import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
SCRIPTS = BASE / "scripts"
CONTENT = BASE / "content" / "test-campaign"
sys.path.insert(0, str(SCRIPTS))


def run(script, *args, root=None, check=True, stdin=None):
    cmd = [sys.executable, str(SCRIPTS / script)] + (["--root", str(root)] if root else []) + [str(a) for a in args]
    r = subprocess.run(cmd, capture_output=True, text=True, input=stdin, timeout=60)
    if check and r.returncode != 0:
        raise AssertionError(f"{script} {args} -> {r.returncode}\n{r.stdout}\n{r.stderr}")
    return r


class TempRoot:
    def __enter__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="cb-test-"))
        return self.dir / "camp"

    def __exit__(self, *exc):
        shutil.rmtree(self.dir, ignore_errors=True)


def init_party(root, place="Marlow Crossing"):
    run("campaign.py", "init", "--party", CONTENT / "party.json", "--campaign-id", "t-01", "--region", "Marrowdale",
        "--place", place, "--day", "1", "--hour", "16", root=root)
