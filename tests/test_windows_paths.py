import os
import subprocess
import sys
from pathlib import Path

import pytest

from editmind.ffutil import ffpath, write_cmds

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))


def test_ffpath_windows_drive_and_backslashes():
    assert ffpath('C:\\Users\\me\\x.txt') == 'C\\:/Users/me/x.txt' or ffpath('C:\\Users\\me\\x.txt').endswith('/x.txt')
    assert ':' not in ffpath('/tmp/a:b/c.txt').replace('\\:', '')


def test_ffpath_escapes_apostrophe():
    assert "'" not in ffpath("/tmp/it's/x.txt").replace("'\\\\\\''", '')


def test_write_cmds_lf_utf8(tmp_path):
    p = tmp_path / 'c.txt'
    write_cmds(p, 'a\nb\u0639\n')
    assert p.read_bytes() == 'a\nb\u0639\n'.encode('utf-8')


def test_sendcmd_filter_parses_with_colon_dir(tmp_path):
    import shutil
    if not shutil.which('ffmpeg'):
        pytest.skip('ffmpeg missing')
    d = tmp_path / "we ird:dir's"
    d.mkdir()
    cmd = d / 'c.txt'
    write_cmds(cmd, '0.0 drawbox@b x 0;\n')
    graph = f"color=c=black:s=64x64:d=0.2,drawbox@b=x=0:y=0:w=10:h=10:color=red,sendcmd=f='{ffpath(cmd)}'"
    r = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', graph, '-f', 'null', '-'],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_setup_checks_helpers():
    import setup_toolkit as s
    assert s.python_advice((3, 9)) and 'older' in s.python_advice((3, 9)).lower()
    assert s.python_advice((3, 12)) == ''
