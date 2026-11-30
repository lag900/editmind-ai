# EditMind AI

Local-first, autonomous AI video editing studio. Record, import, understand,
direct, edit, review, publish - on your own machine, with no paid APIs and no
cloud upload of your footage.

Status: **Phase 0/1** - research lab and the smallest real end-to-end pipeline
(ingest -> silence detection -> rough cut -> captions -> render). Everything
here runs locally on Ubuntu; GPU-specific paths are explicitly labeled
**GPU-unvalidated** until they are benchmarked on the target machine
(HP Victus 16, RTX 4050 6 GB, 16 GB RAM).

**Run it on your own machine:** [docs/RUN_ON_YOUR_MACHINE.md](docs/RUN_ON_YOUR_MACHINE.md)
(Arabic + English, 4 copy-paste commands).

## Layout

- `docs/` - architecture, hardware plan, roadmap
- `research/` - Phase 0 Editing Research Lab: verified open-source evaluation,
  editing grammar, research report (all claims carry source URLs and
  verification dates)
- `editmind/` - the pipeline package
- `tests/` - real tests on real rendered media (pytest)
- `assets/` - local asset library (kept out of Git)

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m editmind.cli doctor            # inspect this machine
python -m editmind.cli analyze raw.mp4   # probe + silence map (+ transcript if model installed)
python -m editmind.cli edit raw.mp4 -o out.mp4   # rough cut + render
pytest tests/                            # run the test suite
```

## Rules this repo follows

- No fake AI features, no hardcoded analysis results, no placeholder
  implementations presented as complete.
- Every editing rule in `research/` distinguishes verified observation,
  hypothesis, and proposed design decision.
- Every external claim carries a source URL and the date it was verified.
- Tests must render and inspect actual video files.

Windows toolkit setup: [docs/WINDOWS_SETUP.md](docs/WINDOWS_SETUP.md)
