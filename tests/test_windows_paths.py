import os
import subprocess
import sys
from pathlib import Path

import pytest

from editmind.ffutil import concat_line, ffpath, write_cmds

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


ASS_MIN = """[Script Info]
ScriptType: v4.00+
PlayResX: 128
PlayResY: 64

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,20,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,1,0,2,10,10,10,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:00.20,Default,,0,0,0,,Hello
"""


def test_concat_line_uses_forward_slashes():
    assert concat_line('C:\\Users\\me\\chunk 1.mp4') == "file 'C:/Users/me/chunk 1.mp4'\n"
    assert '\\' not in concat_line('C:\\Users\\me\\chunk.mp4')


def test_concat_line_escapes_apostrophe():
    assert concat_line("/tmp/it's/x.mp4") == "file '/tmp/it'\\''s/x.mp4'\n"


def test_concat_demuxer_reads_windows_style_list(tmp_path):
    import shutil
    if not shutil.which('ffmpeg'):
        pytest.skip('ffmpeg missing')
    d = tmp_path / "we ird:dir's"
    d.mkdir()
    chunks = []
    for i in range(2):
        p = d / f"chunk {i}.mp4"
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
                        'color=c=black:s=64x64:d=0.4:r=10', '-pix_fmt',
                        'yuv420p', str(p)], check=True)
        chunks.append(str(p))
    lst = d / 'concat.txt'
    lst.write_text("".join(concat_line(c) for c in chunks))
    out = d / 'out.mp4'
    r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat',
                        '-safe', '0', '-i', str(lst), '-c', 'copy', str(out)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert out.exists() and out.stat().st_size > 0


def test_subtitle_filter_escapes_windows_drive_colon():
    win = 'C:\\Users\\me\\x.ass'
    graph = "subtitles='" + ffpath(win) + "'"
    assert graph == "subtitles='C\\:/Users/me/x.ass'"
    assert '\\' not in graph.replace('\\:', '')


def test_subtitle_filter_parses_with_colon_apostrophe_dir(tmp_path):
    import shutil
    if not shutil.which('ffmpeg'):
        pytest.skip('ffmpeg missing')
    d = tmp_path / "we ird:dir's"
    d.mkdir()
    ass = d / 'a.ass'
    ass.write_text(ASS_MIN, encoding='utf-8')
    graph = f"subtitles='{ffpath(ass)}'"
    r = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                        'color=c=black:s=128x64:d=0.2', '-vf', graph,
                        '-f', 'null', '-'], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_staged_output_in_arabic_folder(tmp_path):
    from editmind.toolkit import staged_output
    d = tmp_path / 'مجلد' / 'مشروع'
    d.mkdir(parents=True)
    out = d / 'نتيجة.txt'
    with staged_output(out) as stage:
        Path(stage).write_text('x', encoding='utf-8')
    assert out.read_text(encoding='utf-8') == 'x'


def test_render_survives_arabic_deep_folder(tmp_path):
    import shutil
    if not shutil.which('ffmpeg'):
        pytest.skip('ffmpeg missing')
    from editmind.render import render
    from editmind.timeline import Clip, Timeline
    d = tmp_path
    for part in ['مجلد العمل', 'مشروع', 'مشروع', 'مشروع', 'مشروع']:
        d = d / part
    d.mkdir(parents=True)
    assert len(str(d)) > 60
    src = d / 'مقطع.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
                    'testsrc2=s=160x90:r=10:d=1.2', '-f', 'lavfi', '-i',
                    'sine=f=300:d=1.2', '-c:v', 'libx264', '-c:a', 'aac',
                    '-t', '1.2', str(src)], check=True)
    srt = d / 'ترجمة.srt'
    srt.write_text('1\n00:00:00,100 --> 00:00:01,000\nHello\n', encoding='utf-8')
    out = d / 'نتيجة.mp4'
    facts = render(Timeline(source_path=str(src), clips=[Clip(0.0, 1.0)]),
                   str(out), captions_srt=str(srt))
    assert out.exists() and out.stat().st_size > 0
    assert facts['duration'] > 0.9
