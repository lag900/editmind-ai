"""Small platform helpers for FFmpeg filter strings and command files."""
from pathlib import Path


def ffpath(path):
    """Path text safe inside a single-quoted FFmpeg filter option (e.g. sendcmd=f='...').

    Forward slashes work on Windows, and the drive colon must be escaped, so
    C:\\Users\\me\\x.txt becomes C\\:/Users/me/x.txt. Single quotes in the path
    are escaped for the filter parser.
    """
    text=Path(path).as_posix().replace('\\','/').replace(':','\\:').replace("'","'\\\\\\''")
    return text


def write_cmds(path,text):
    """Write an FFmpeg command file as UTF-8 with LF newlines on every platform."""
    with open(path,'w',encoding='utf-8',newline='\n') as handle:handle.write(text)
