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


def concat_line(path):
    """One `file '...'` line for the FFmpeg concat demuxer.

    The demuxer reads the list as quoted text, so a Windows backslash path
    breaks it (backslash is its escape character). Forward slashes work on
    every platform; an apostrophe in the path closes, escapes and reopens
    the quote.
    """
    text=Path(path).as_posix().replace('\\','/').replace("'","'\\''")
    return f"file '{text}'\n"


def write_cmds(path,text):
    """Write an FFmpeg command file as UTF-8 with LF newlines on every platform."""
    with open(path,'w',encoding='utf-8',newline='\n') as handle:handle.write(text)
