# Windows setup (toolkit only)

Status: written without a Windows machine. Every command here is unverified on real Windows. See "Not tested on Windows" at the end.

The toolkit runs on the CPU through FFmpeg. The RTX 4050 is not used. No admin rights are needed. Install size is about 105 MB plus FFmpeg.

## 1. Install Python 3.12
Install Python 3.12 from python.org (tick "Add python.exe to PATH" and keep the `py` launcher). 3.13 also works. Check in PowerShell:

    py -3.12 --version

## 2. Install FFmpeg
    winget install Gyan.FFmpeg

Close PowerShell and open a new one so PATH updates. Check:

    ffmpeg -version
    ffprobe -version
    ffmpeg -hide_banner -encoders | findstr libx264

If winget is missing, download the "full" build from gyan.dev, unzip it, and add its `bin` folder to your user PATH.

## 3. Get the code and run setup
    git clone https://github.com/lag900/editmind-ai
    cd editmind-ai
    py -3.12 scripts\setup_toolkit.py

The script runs FFmpeg to check it, creates `.venv-toolkit`, installs NumPy and Pillow, and runs the doctor. It prints a clear reason if anything is missing.

## 4. Check and start
    .venv-toolkit\Scripts\python.exe -m editmind.toolkit_doctor --smoke
    .venv-toolkit\Scripts\python.exe -m editmind.toolkit_ui

Open the address it prints in your browser. Footage stays on your machine.

## Tips
- Prefer a short folder such as `C:\editmind`. OneDrive-synced folders can lock files mid-render.
- Windows allows 260 characters in a path unless long paths are enabled. `editmind.toolkit_doctor` prints your folder length and the length the toolkit needs beside the output, and tells you what to do if they do not fit.
- Spaces and Arabic in file names are handled in code but untested on Windows.
- The source, second-file and output boxes are left-to-right, and a `Reads as:` line under each box shows a path that contains Arabic in its real order, one folder at a time. A bare left-to-right box still shows an all-Arabic run with its folders reversed, so read the `Reads as:` line to confirm the folder.
- If PowerShell blocks scripts you do not need to activate the venv; the commands above call its python directly.

## Not tested on Windows
- The whole install, end to end.
- Whether the Windows FFmpeg build has every filter and encoder used.
- Real Windows paths (OneDrive, spaces or non-ASCII in the user name). The drive-colon fix was tested only with colon paths on Linux.
- Caption paths inside the `subtitles=` filter and the chunked-render concat list. Both now go through one escaper (`editmind/ffutil.py`) and were checked with a colon-and-apostrophe folder on Linux. Not checked on a real `C:\` drive.
- Hard-link behaviour on NTFS, and the copy fallback.
- The browser UI on Windows, and Defender or SmartScreen prompts.
- Default-encoding (cp1252) fixes: reasoned and tested on Linux only.
- Arabic folder and file names end to end. A deep Arabic-named folder renders, stages and burns captions on Linux; no Windows run has happened.
