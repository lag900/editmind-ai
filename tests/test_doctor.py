"""Doctor/hardware report tests."""

from editmind.hardware import doctor


def test_doctor_returns_machine_facts():
    report = doctor()
    assert report["python"]
    assert report["ffmpeg"]
    assert report["disk_free_gb"] > 0
    assert isinstance(report["gpu"], dict)
    assert "present" in report["gpu"]
    assert "environment_note" in report
