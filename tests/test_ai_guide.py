import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_guide_is_up_to_date_and_its_game_works(tmp_path):
    guide = ROOT / "docs" / "AI_GUIDE.md"
    before = guide.read_text(encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "tools" / "make_ai_guide.py")], check=True)
    assert guide.read_text(encoding="utf-8") == before, "run tools/make_ai_guide.py"

    build, check = re.findall(r"```python\n(.*?)```", before, re.S)[:2]
    env = {"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin", "HOME": str(tmp_path),
           "PYENGINE_DATA": str(tmp_path), "QT_QPA_PLATFORM": "offscreen"}
    subprocess.run([sys.executable, "-c", build], cwd=tmp_path, env=env, check=True)
    done = subprocess.run([sys.executable, "-c", check], cwd=tmp_path, env=env, check=True,
                          capture_output=True, text=True, timeout=60)
    assert done.stdout.strip().endswith("You win! []"), done.stdout + done.stderr


def test_every_script_name_is_in_the_guide():
    from pyengine.core import Game
    from pyengine.runtime.scripting import Runtime

    text = (ROOT / "docs" / "AI_GUIDE.md").read_text(encoding="utf-8")
    runtime = Runtime(Game(), lambda *a: None)
    script = type("S", (), {"name": "s"})()
    missing = [n for n in runtime._globals(script)
               if n not in ("__name__", "Gadget") and not re.search(rf"\b{n}\b", text)]
    assert missing == []
