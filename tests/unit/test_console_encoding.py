"""El servidor no debe caerse en una consola de Windows (cp1252) por los emojis de sus mensajes."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _run(code, tmp_path):
    env = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONPATH=os.pathsep.join(filter(None, [str(ROOT / "src"), os.environ.get("PYTHONPATH", "")])), OMNIA_DATA_DIR=str(tmp_path))
    env.pop("PYTHONUTF8", None)
    return subprocess.run([sys.executable, "-c", code], capture_output=True, env=env, cwd=str(tmp_path), timeout=120)


def test_cp1252_console_baseline_would_crash(tmp_path):
    """Control: sin la corrección, imprimir un emoji en cp1252 sí falla (así que la prueba de abajo vale algo)."""
    r = _run("print('\\U0001f31f hola')", tmp_path)
    assert r.returncode != 0 and b"UnicodeEncodeError" in r.stderr


def test_importing_the_server_makes_emoji_output_safe(tmp_path):
    r = _run("import api.main_flask\nprint('\\U0001f31f OMNIA MENTIS  sesi\\u00f3n')\n", tmp_path)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-800:]
    assert "OMNIA MENTIS".encode() in r.stdout and "\U0001f31f".encode("utf-8") in r.stdout
    assert b"Logging error" not in r.stderr


def test_logger_setup_alone_also_fixes_the_console(tmp_path):
    code = ("import logging\nfrom core.logging.logger_setup import setup_logging\n"
            "setup_logging(log_dir=r'%s', console=True)\nprint('\\U0001f31f ok')\n" % (tmp_path / "logs"))
    r = _run(code, tmp_path)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-800:]
    assert b"Logging error" not in r.stderr
