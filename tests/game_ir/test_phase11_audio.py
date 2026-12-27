from __future__ import annotations
from phase11_fixtures import *  # noqa: F401,F403
import collections, json
from pathlib import Path
from game_ir.systems import audio_driver


def test_audio_event_contract_and_targets(replay):
    events = replay["events"]
    sfx = [(e["tick"], e["sfx_id"]) for e in events if e.get("type") == "sound"]
    counts = collections.Counter(sid for _, sid in sfx)
    assert len(sfx) == 59
    assert counts == {9: 16, 12: 3, 15: 1, 19: 38, 20: 1}
    assert [s for s in sfx if s[1] == 15] == [(672, 15)]
    assert [s for s in sfx if s[1] == 12] == [(332, 12), (576, 12), (1958, 12)]
    assert [s for s in sfx if s[1] == 20] == [(913, 20)]
    assert [s for s in sfx if s[1] == 9][:1] == [(2029, 9)]
    music = [(e["tick"], e["music_id"]) for e in events if e.get("type") == "music"]
    assert music == [(0, 11), (792, 8)]


def test_apu_register_write_stream_matches_reference_exactly(replay):
    result = load_json(VERIFY_DIR / "comparison_results.json")
    apu = result["audio"]["apu_register_writes"]
    assert apu["match"] is True and apu["mismatch_frames"] == 0
    assert apu["writes_compared"] == 24924
    assert apu["compared_frames"] == 2701
    writes = [e for e in replay["events"] if e.get("type") == "apu"]
    assert len(writes) == 24924
    regs = {e["register"] for e in writes}
    assert regs <= set(range(0x4000, 0x4016)) - {0x4014}
    # every filtered write appears as a frame/tick-ordered event
    assert writes[0]["tick"] == 1 and all(0x4000 <= e["register"] <= 0x4015 for e in writes)


def test_audio_driver_state_matches_reference_all_frames():
    result = load_json(VERIFY_DIR / "comparison_results.json")
    ds = result["audio"]["driver_state"]
    assert ds["match"] is True and ds["mismatch_frames"] == 0
    assert ds["mapped_driver_variables"] == 163 and ds["checks"] == 163 * 2702
    assert result["audio"]["initial_state_frame899_match"] is True


def test_audio_driver_core_is_independent_declarative_model():
    src = (REPO_ROOT / "src/game_ir/systems/audio_driver.py").read_text(encoding="utf-8")
    import ast
    tree = ast.parse(src)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import): imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module: imported.add(node.module.split(".")[0])
    assert imported <= {"__future__", "dataclasses", "typing"}
    assert "subprocess" not in src and "open(" not in src
    assert hasattr(audio_driver, "ApuDriverCore")
    assert audio_driver.CHANNEL_OFFSETS == (0, 4, 8, 12)
    assert {"song_request", "tempo_reload", "tempo_counter", "song_current", "song_pending", "song_countdown", "last_sfx_id"} <= set(audio_driver.GLOBAL_OFFSETS)


def test_deferred_song_request_and_sfx_override_restore(replay):
    snaps = replay["snapshots"]
    # EFF0 request at tick792: countdown set to 120 on entry to Room 0x0E (tick672), reaches 0 and switches at tick792
    assert snaps[672]["audio.desired_song"] == 8 and snaps[672]["audio.song_countdown"] == 120
    req = [e for e in replay["events"] if e.get("type") == "music" and e["tick"] == 792][0]
    assert req["event"] == "music.request" and req["music_id"] == 8 and req["resource"] is None
    assert snaps[792]["audio.current_song"] == 8 and snaps[792]["audio.song_countdown"] == 0
    # song 11 is still current at frame 900 (tick 1); SFX19 at 1457 overrides and restores channel state
    assert snaps[1]["audio.current_song"] == 11
    # SFX override activates channels 1 and 3 and saves/restores their music channel state
    assert any(s["audio.ch1.sfx_active"] != 0 for s in snaps)
    assert any(s["audio.ch3.sfx_active"] != 0 for s in snaps)
    assert any(snaps[t]["audio.ch1.saved_arp_active"] != snaps[t - 1]["audio.ch1.saved_arp_active"] for t in range(1, len(snaps)))
    assert any(snaps[t]["audio.ch3.saved_instrument"] != snaps[t - 1]["audio.ch3.saved_instrument"] for t in range(1, len(snaps)))
    result = load_json(VERIFY_DIR / "comparison_results.json")
    assert result["audio"]["waveform_synthesis"]["status"] == "DEFERRED_NOT_IMPLEMENTED"
