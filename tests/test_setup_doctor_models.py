"""Tests for Model Manager, job resume, styles, and the resource monitor."""
import json

import pytest

from editmind.job import Job
from editmind.models import REGISTRY, download, list_models, status
from editmind.monitor import ResourceMonitor
from editmind.styles import StyleError, available, load


# --- models ---

def test_registry_has_verified_fields():
    for m in list_models():
        assert m["licence"] and m["licence_url"].startswith("http")
        assert m["size_bytes"] > 0 and m["url"].startswith("http")


def test_bgmv2_reports_installed_with_real_size():
    assert status("bgmv2_onnx_mobilenetv2_hd")["status"] == "installed"


def test_download_without_approve_downloads_nothing():
    r = download("whisper_tiny", approve=False)
    assert r["result"] == "approval required"
    assert r["licence"] == "MIT" and r["size_mb"] > 0


# --- job resume ---

def test_job_resume_skips_only_valid_artifacts(tmp_path):
    job = Job(tmp_path / "j.json")
    job.begin("in.mp4", "signature-tech")
    artifact = tmp_path / "a.json"
    artifact.write_text("{}")
    job.mark("analyze", artifact=str(artifact))
    assert job.done("analyze")
    assert not job.done("render")

    # a fresh Job on the same file sees the same state (crash recovery)
    job2 = Job(tmp_path / "j.json")
    assert job2.matches("in.mp4", "signature-tech")
    assert job2.done("analyze")
    assert not job2.matches("other.mp4", "signature-tech")

    # lost artifact forces the stage to rerun
    artifact.unlink()
    assert not job2.done("analyze")


# --- styles ---

def test_signature_tech_loads_and_consumes_only_real_params():
    style = load("signature-tech")
    assert style["transcribe"] is True
    assert set(style) <= {"noise_db", "min_silence", "cut_silence",
                          "transcribe", "burn_captions", "model", "encoder",
                          "caption_profile"}
    assert "signature-tech" in available()


def test_unknown_style_rejected():
    with pytest.raises(StyleError):
        load("no-such-style")


# --- monitor ---

def test_monitor_collects_real_samples():
    import time
    with ResourceMonitor(interval=0.05) as mon:
        time.sleep(0.2)
    rep = mon.report()
    assert rep["samples"] >= 1
    assert rep["peak_ram_used_mb"] > 0
    # sandbox has no NVIDIA GPU: vram must be None with an explanatory note
    assert rep["peak_vram_used_mb"] is None
    assert "no NVIDIA" in rep["vram_note"]
