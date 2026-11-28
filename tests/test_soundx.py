"""SoundX selection: context filters, no-repetition, attack sync."""

from editmind import soundx


def _idx():
    return {"assets": [
        {"asset_id": "a:whoosh1", "probe_ok": True, "duration": 0.8,
         "attack_s": 0.05,
         "sound": {"type": "whoosh", "feeling": "energetic",
                   "intensity": "medium", "suitable_use": "transition accent"}},
        {"asset_id": "a:whoosh2", "probe_ok": True, "duration": 1.4,
         "attack_s": 0.12,
         "sound": {"type": "whoosh", "feeling": "calm",
                   "intensity": "soft", "suitable_use": "transition accent"}},
        {"asset_id": "a:boom1", "probe_ok": True, "duration": 2.5,
         "attack_s": 0.01,
         "sound": {"type": "impact", "feeling": "tense",
                   "intensity": "hot", "suitable_use": "cut emphasis"}},
    ]}


def test_select_by_context():
    pick = soundx.select_sound(_idx(), sound_type="whoosh",
                               feeling="energetic", max_duration=1.0)
    assert pick["asset_id"] == "a:whoosh1"


def test_no_repetition_prefers_fresh():
    pick = soundx.select_sound(_idx(), sound_type="whoosh",
                               recent_ids={"a:whoosh1"})
    assert pick["asset_id"] == "a:whoosh2"


def test_fresh_pool_empty_falls_back():
    pick = soundx.select_sound(_idx(), sound_type="impact",
                               recent_ids={"a:boom1"})
    assert pick["asset_id"] == "a:boom1"  # fallback, no deadlock


def test_sync_lands_attack_on_cut():
    sound = {"attack_s": 0.12}
    assert soundx.sync_offset(sound, 5.0) == 4.88


def test_real_library_has_classified_sounds():
    idx = soundx.load_index()
    classified = [a for a in idx["assets"] if a.get("sound")]
    assert len(classified) >= 1912  # library may grow without breaking classification
    types = {a["sound"]["type"] for a in classified}
    assert "whoosh" in types
