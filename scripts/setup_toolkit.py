#!/usr/bin/env python3
"""Toolkit-only setup for Python 3.10+ on Windows, macOS or Linux.
Installs only requirements-toolkit.txt. FFmpeg/ffprobe must already be on PATH.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import venv


def setup(root=None):
    root=Path(root or Path(__file__).resolve().parents[1])
    if sys.version_info<(3,10):raise RuntimeError('Python3.10 or newer required')
    missing=[name for name in ('ffmpeg','ffprobe') if not shutil.which(name)]
    if missing:raise RuntimeError('Install FFmpeg/ffprobe and add to PATH first: '+', '.join(missing))
    target=root/'.venv-toolkit'
    venv.EnvBuilder(with_pip=True).create(target)
    python=target/('Scripts/python.exe' if sys.platform=='win32' else 'bin/python')
    subprocess.run([str(python),'-m','pip','install','-r',str(root/'requirements-toolkit.txt')],check=True,cwd=root)
    subprocess.run([str(python),'-m','editmind.toolkit_doctor'],check=True,cwd=root)
    print('Start local toolkit:',python,'-m editmind.toolkit_ui')
    print('Only NumPy/Pillow installed. No GPU frameworks, models, media packs, Node or Chrome downloads.')


if __name__=='__main__':
    try:setup()
    except (RuntimeError,subprocess.SubprocessError,OSError) as error:
        print('Toolkit setup failed:',error,file=sys.stderr);sys.exit(1)
