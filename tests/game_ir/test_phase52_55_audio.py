"""Phase 52-55 NES APU synthesizer and audio playback integration tests."""
from __future__ import annotations

import array
import json
import math
import os
import struct
import sys
import wave
from pathlib import Path

import pytest

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from game_ir.presentation import Room0Session  # noqa: E402
from game_ir.presentation.audio_output import AudioOutput, NullAudioOutput  # noqa: E402
from game_ir.systems.apu_synth import ApuSynthesizer  # noqa: E402

RELEASE_IR = REPO / "release/game_ir/game_ir.json"
M1_SCENARIO = REPO / "output/semantic-model-v2/phase-20-23/scenarios/m1_room0e_room0d.json"
GPU_TEST_RATE = 44100


def _stats(pcm):
    n = len(pcm)
    peak = max(max(pcm), -min(pcm))
    rms = math.sqrt(sum(int(x) * int(x) for x in pcm) / max(1, n))
    mean = sum(pcm) / max(1, n)
    zc = sum(1 for i in range(1, n) if (pcm[i - 1] < 0) != (pcm[i] < 0))
    clipping = sum(1 for x in pcm if x >= 32767 or x <= -32768)
    return {"n": n, "peak": peak, "rms": rms, "mean": mean, "zc": zc, "clipping": clipping}


def _pulse_tone(duty=2, timer=0x140, **kw):
    s = ApuSynthesizer(kw.pop("sample_rate", GPU_TEST_RATE))
    s.write(0x4015, 0x0F)
    s.write(0x4000, (duty << 6) | 0x30 | 0x0F)  # halt + constant volume 15
    s.write(0x4002, timer & 0xFF)
    s.write(0x4003, ((timer >> 8) & 7) | 0x08)
    return s


def _scenario_actions(path: Path) -> dict[int, set[str]]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    acts: dict[int, set[str]] = {}
    for w in doc.get("windows", []):
        for t in range(int(w["start_tick"]), int(w["end_tick"]) + 1):
            acts.setdefault(t, set()).update(w.get("actions", []))
    return acts


# ---------------- pure synthesizer tests ----------------

def test_pulse_channels_duty_frequency_and_enable_disable():
    s = _pulse_tone(duty=2, timer=0x140)
    pcm = s.render(GPU_TEST_RATE // 2)  # 0.5 s
    st = _stats(pcm)
    assert st["rms"] > 500 and st["peak"] > 2000
    expected_freq = 1789773.0 / (16.0 * (0x140 + 1))
    measured = st["zc"] / 2.0 / 0.5
    assert measured == pytest.approx(expected_freq, rel=0.03)
    # %4015 disable clears all channels and silences output.
    s.write(0x4015, 0x00)
    tail = s.render(GPU_TEST_RATE // 5)
    # DC blocker fades briefly (~50 ms); the steady tail must be silent.
    assert _stats(tail[GPU_TEST_RATE // 10:])["rms"] < 2.0

    # Pulse 2 uses $4004-$4007 and a different duty/frequency.
    s2 = ApuSynthesizer()
    s2.write(0x4015, 0x0F)
    s2.write(0x4004, (2 << 6) | 0x30 | 0x0F)
    s2.write(0x4006, 0xC0)
    s2.write(0x4007, 0x01)
    pcm2 = s2.render(8000)
    assert _stats(pcm2)["rms"] > 500
    # 50% duty vs 12.5% duty have different positive-sample occupancy.
    d0 = _pulse_tone(duty=0).render(16000)
    d2 = _pulse_tone(duty=2).render(16000)
    occ0 = sum(1 for x in d0 if x > 0) / len(d0)
    occ2 = sum(1 for x in d2 if x > 0) / len(d2)
    assert occ0 < occ2
    assert occ0 < 0.30 and occ2 > 0.35


def test_triangle_channel_linear_counter_and_length():
    s = ApuSynthesizer()
    s.write(0x4015, 0x0F)
    s.write(0x4008, 0xFF)  # control=1 reload=127 (continuous)
    s.write(0x400A, 0x40)
    s.write(0x400B, 0x01)
    pcm = s.render(12000)
    st = _stats(pcm)
    assert st["rms"] > 200 and st["peak"] > 1000
    # No reload/control leaves linear counter at 0 -> silent.
    s0 = ApuSynthesizer()
    s0.write(0x4015, 0x0F)
    s0.write(0x4008, 0x00)
    s0.write(0x400A, 0x40)
    s0.write(0x400B, 0x01)
    assert _stats(s0.render(8000))["rms"] < 2.0
    # Length counter expiry silences the channel when halt is not set.
    sl = ApuSynthesizer()
    sl.write(0x4015, 0x0F)
    sl.write(0x4008, 0x00)
    sl.write(0x4008, 0x80 | 0x7F)  # control=1 keeps linear active
    sl.write(0x400A, 0x40)
    sl.write(0x400B, 0x00)  # length index 0 => 10 ticks, but control flag halts length
    assert _stats(sl.render(8000))["rms"] > 100
    # Pulse length expiry with halt clear (control=0x9F, length index 0 -> 10).
    sp = ApuSynthesizer()
    sp.write(0x4015, 0x0F)
    sp.write(0x4000, 0x80 | 0x10 | 0x0F)  # duty2, halt=0, const, vol15
    sp.write(0x4002, 0x40)
    sp.write(0x4003, 0x00)  # length table[0]=10
    head = sp.render(2000)
    tail = sp.render(16000)
    assert _stats(head)["rms"] > 500
    # Length counter expires after ~83 ms; check the later silent portion.
    assert _stats(tail[-8000:])["rms"] < 2.0


def test_noise_channel_period_mode_and_envelope():
    def noise_synth(period=8, mode=0, control=0x3F):
        s = ApuSynthesizer()
        s.write(0x4015, 0x0F)
        s.write(0x400C, control)
        s.write(0x400E, (mode << 7) | period)
        s.write(0x400F, 0x08)
        return s
    a = noise_synth(8, 0).render(16000)
    b = noise_synth(12, 0).render(16000)
    c = noise_synth(8, 1).render(16000)
    assert _stats(a)["rms"] > 200 and _stats(a)["peak"] > 500
    assert bytes(a) != bytes(b)
    assert bytes(a) != bytes(c)
    # Envelope mode (constant flag clear, loop set) changes amplitude over time.
    env = noise_synth(period=8, control=0x20 | 0x03).render(24000)
    const = noise_synth(period=8, control=0x30 | 0x03).render(24000)
    win = 3000
    env_w = [math.sqrt(sum(x * x for x in env[i:i + win]) / win) for i in range(0, len(env) - win, win)]
    const_w = [math.sqrt(sum(x * x for x in const[i:i + win]) / win) for i in range(0, len(const) - win, win)]
    assert max(env_w) - min(env_w) > 50
    assert max(const_w) - min(const_w) < 50


def test_pulse_envelope_and_sweep_behavior():
    # Envelope decay/loop vs constant volume.
    e = ApuSynthesizer()
    e.write(0x4015, 0x0F)
    e.write(0x4000, (2 << 6) | 0x20 | 0x01)  # halt/loop, constant=0, env period 1
    e.write(0x4002, 0x40)
    e.write(0x4003, 0x08)
    pcm = e.render(30000)
    win = 1500
    rms_w = [math.sqrt(sum(x * x for x in pcm[i:i + win]) / win) for i in range(0, len(pcm) - win, win)]
    assert max(rms_w) > min(rms_w) * 2

    # Sweep changes the pulse period over time.
    sw = ApuSynthesizer()
    sw.write(0x4015, 0x0F)
    sw.write(0x4000, (2 << 6) | 0x30 | 0x0F)
    sw.write(0x4001, 0x80 | 0x08 | 0x01)  # enabled, negate, shift=1
    sw.write(0x4002, 0x80)
    sw.write(0x4003, 0x01)
    first = sw.render(6000)
    rest = sw.render(20000)
    z_first = _stats(first)["zc"] / 2.0 / (len(first) / GPU_TEST_RATE)
    z_rest = _stats(rest)["zc"] / 2.0 / (len(rest) / GPU_TEST_RATE)
    assert z_first != pytest.approx(z_rest, rel=0.01)
    # Periodic sweep mute when timer < 8.
    muted = ApuSynthesizer()
    muted.write(0x4015, 0x0F)
    muted.write(0x4000, (2 << 6) | 0x30 | 0x0F)
    muted.write(0x4002, 0x04)
    muted.write(0x4003, 0x08)
    assert _stats(muted.render(8000))["rms"] < 2.0


def test_synth_determinism_and_no_clipping_or_dc():
    s1 = _pulse_tone()
    s2 = _pulse_tone()
    writes = [(0x4002, 0x80), (0x4000, 0xF0), (0x4004, 0x7F)]
    for reg, val in writes:
        s1.write(reg, val)
        s2.write(reg, val)
    assert s1.render_bytes(22050) == s2.render_bytes(22050)

    # Real room 0 music stream: non-silent, stable, no clipping, low DC.
    sess = Room0Session(RELEASE_IR, key_bindings={})
    synth = ApuSynthesizer()
    pcm = array.array("h")
    for _ in range(180):
        i0 = len(sess.engine.events)
        sess.step(set())
        for ev in sess.engine.events[i0:]:
            if ev.get("type") == "apu" and ev.get("event") == "apu.register_write":
                synth.write(int(ev["register"]), int(ev["value"]))
        pcm.extend(synth.render(735))
    st = _stats(pcm)
    assert st["n"] == 180 * 735
    assert st["rms"] > 1000 and st["peak"] > 8000
    assert st["clipping"] == 0
    assert abs(st["mean"]) < st["peak"] * 0.02
    # Pitch activity: zero-crossing rate varies across one-second windows.
    zcs = []
    for i in range(0, len(pcm) - GPU_TEST_RATE, GPU_TEST_RATE):
        zcs.append(_stats(pcm[i:i + GPU_TEST_RATE])["zc"])
    assert len(zcs) >= 2 and max(zcs) > min(zcs)


def test_channel_gains_volume_mute_and_independent_sfx_mask():
    # Two simultaneous pulses; zeroing pulse2 via channel gain leaves pulse1.
    def build(gains):
        s = ApuSynthesizer()
        s.channel_gains = list(gains)
        s.write(0x4015, 0x0F)
        s.write(0x4000, 0xBF)
        s.write(0x4002, 0x40)
        s.write(0x4003, 0x01)
        s.write(0x4004, 0xBF)
        s.write(0x4006, 0x90)
        s.write(0x4007, 0x01)
        return s
    both = build([1.0, 1.0, 1.0, 1.0]).render(12000)
    p1only = build([1.0, 0.0, 1.0, 1.0]).render(12000)
    assert _stats(p1only)["rms"] < _stats(both)["rms"]
    assert _stats(p1only)["rms"] > 200
    silent = build([0.0, 0.0, 0.0, 0.0]).render(12000)
    assert _stats(silent)["rms"] < 2.0

    out = AudioOutput(enabled=False, music_volume=0.8, sfx_volume=0.3, muted=False)
    v = {"audio.ch1.sfx_active": 0xAB, "audio.ch1.sfx_id": 0xAB}
    gains = out._channel_gains(v)
    assert gains[0] == pytest.approx(0.8)
    assert gains[1] == pytest.approx(0.3)
    assert gains[2] == pytest.approx(0.8)
    out.set_muted(True)
    assert out._channel_gains(v) == (0.0, 0.0, 0.0, 0.0)
    out.set_muted(False)
    out.set_music_volume(0.5)
    out.set_sfx_volume(0.25)
    assert out._channel_gains(v)[0] == pytest.approx(0.5)
    assert out._channel_gains(v)[1] == pytest.approx(0.25)


# ---------------- output/backend and integration tests ----------------

def test_audio_output_queue_pause_resume_volume_and_mute():
    out = AudioOutput(enabled=True, music_volume=0.8, sfx_volume=0.6)
    try:
        assert out.available is True, out.error
        # Feed pulse tone writes and check bounded queue/no blocking.
        out.feed_writes([(0x4015, 0x0F), (0x4000, 0xBF), (0x4002, 0x40), (0x4003, 0x01)])
        assert out.chunks_generated > 0
        assert out.queued_chunks() <= out.target_chunks
        assert out.apu_writes_seen == 4
        # Pause stops queue generation and discards pending chunks.
        out.pause()
        assert out.paused is True
        assert out.queued_chunks() == 0
        chunks = out.chunks_generated
        for _ in range(10):
            out.update()
        assert out.chunks_generated == chunks
        # Resume restarts without a backlog.
        out.resume()
        assert out.paused is False
        assert out.chunks_generated > chunks
        assert out.queued_chunks() <= out.target_chunks
        # Volume/mute API updates without errors.
        out.set_volumes(0.5, 0.25, True)
        assert out.muted is True and out.music_volume == 0.5 and out.sfx_volume == 0.25
        out.set_muted(False)
        out.reset_stream()
        assert out.current_music_id is None
        assert out.queued_chunks() <= out.target_chunks
    finally:
        out.close()

    off = AudioOutput(enabled=False)
    assert off.available is False
    off.feed_writes([(0x4000, 0xBF)])
    off.process_engine_events([{"type": "apu", "event": "apu.register_write",
                                "register": 0x4000, "value": 0xBF}], 0, {})
    off.pause(); off.resume(); off.update(); off.close()
    null = NullAudioOutput()
    assert null.available is False


def test_engine_integration_room_transitions_music_and_sfx():
    acts = _scenario_actions(M1_SCENARIO)
    sess = Room0Session(RELEASE_IR, key_bindings={})
    out = AudioOutput(enabled=False, music_volume=0.8, sfx_volume=0.5)
    cursor = 0
    rooms = []
    prev_room = None
    sfx_ever_active = False
    music_requests = []
    for t in range(1, 960):
        tr = sess.step(acts.get(t, set()))
        room = int(sess.engine.vars["scene.room_id"])
        if room != prev_room:
            rooms.append((t, room))
            prev_room = room
        for ev in tr.events:
            if ev.get("type") == "music":
                music_requests.append((t, ev.get("event"), ev.get("music_id")))
        cursor = out.process_engine_events(sess.engine.events, cursor, sess.engine.vars)
        if any(out.sfx_channels_active):
            sfx_ever_active = True
    assert (672, 14) in rooms
    assert out.music_events_seen >= 1
    assert any(ev == "music.request" and mid == 8 for _, ev, mid in music_requests)
    assert any(ev == "music.request" and mid == 16 for _, ev, mid in music_requests)
    assert out.apu_writes_seen > 1000
    assert out.sfx_events_seen >= 3
    assert sfx_ever_active is True
    # Unsupported/missing SFX id must fail safely (no exception).
    out.process_engine_events([
        {"type": "sound", "sfx_id": 250, "tick": 1},
        {"type": "apu", "event": "apu.register_write", "register": 0x4015, "value": 0x0F},
    ], 0, {})
    assert out.last_sfx_id == 250
    # The engine itself also ignores unsupported SFX ids without crashing.
    e_unsup = sess.engine
    e_unsup._emit_sound(250)
    for _ in range(5):
        e_unsup.step(set())
    assert e_unsup.tick > 0


def test_sfx_trigger_generates_audible_register_stream():
    # Drive the real engine SFX trigger API and synthesize the register stream.
    sess = Room0Session(RELEASE_IR, key_bindings={})
    sess.engine._emit_sound(12)
    assert any(sess.engine.vars.get(f"audio.ch{i}.sfx_active") == 0xAB
               or sess.engine.vars.get(f"audio.ch{i}.sfx_id") not in (0, 0xAB)
               for i in range(4))
    out = AudioOutput(enabled=False, music_volume=0.8, sfx_volume=0.5)
    out.process_engine_events(sess.engine.events, 0, sess.engine.vars)
    synth = ApuSynthesizer()
    pcm = array.array("h")
    cursor = len(sess.engine.events)
    for _ in range(45):
        sess.step(set())
        for ev in sess.engine.events[cursor:]:
            if ev.get("type") == "apu":
                synth.write(int(ev["register"]), int(ev["value"]))
        cursor = len(sess.engine.events)
        pcm.extend(synth.render(735))
    st = _stats(pcm)
    assert st["rms"] > 500 and st["clipping"] == 0
    # SFX channel uses the SFX gain while the other channels use music gain.
    gains = out._channel_gains(sess.engine.vars)
    assert all(g == pytest.approx(0.8) or g == pytest.approx(0.5) for g in gains)


def test_deferred_song_request_switches_music_for_any_song_id():
    # The same deferred song-request mechanism serves rooms and mini-games.
    sess = Room0Session(RELEASE_IR, key_bindings={})
    out = AudioOutput(enabled=False)
    cursor = out.process_engine_events(sess.engine.events, 0, sess.engine.vars)
    assert out.current_music_id == 11
    v = sess.engine.vars
    v["audio.desired_song"] = 4
    v["audio.song_countdown"] = 1
    v["audio.current_song"] = 11
    requests = []
    synth = ApuSynthesizer()
    pcm = array.array("h")
    for t in range(1, 61):
        tr = sess.step(set())
        for ev in tr.events:
            if ev.get("type") == "music":
                requests.append((t, ev.get("event"), ev.get("music_id")))
            if ev.get("type") == "apu":
                synth.write(int(ev["register"]), int(ev["value"]))
        pcm.extend(synth.render(735))
        cursor = out.process_engine_events(sess.engine.events, cursor, sess.engine.vars)
    assert requests and requests[0][2] == 4
    assert out.current_music_id == 4
    assert out.music_events_seen >= 2
    assert out.apu_writes_seen > 100
    st = _stats(pcm)
    # First tick contains reset writes; subsequent song 4 output is audible.
    assert _stats(pcm[2000:]) ["rms"] > 300
    assert st["clipping"] == 0


def test_wav_sample_generation_and_analysis(tmp_path):
    # Render room 0 music to a WAV and inspect it as a real audio artifact.
    sess = Room0Session(RELEASE_IR, key_bindings={})
    synth = ApuSynthesizer()
    pcm = array.array("h")
    ticks = 120
    for _ in range(ticks):
        i0 = len(sess.engine.events)
        sess.step(set())
        for ev in sess.engine.events[i0:]:
            if ev.get("type") == "apu":
                synth.write(int(ev["register"]), int(ev["value"]))
        pcm.extend(synth.render(735))
    wav_path = tmp_path / "song11.wav"
    with wave.open(str(wav_path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(GPU_TEST_RATE)
        w.writeframes(pcm.tobytes())
    with wave.open(str(wav_path), "rb") as w:
        assert w.getnchannels() == 1 and w.getsampwidth() == 2
        assert w.getframerate() == GPU_TEST_RATE
        frames = w.readframes(w.getnframes())
    assert len(frames) == ticks * 735 * 2
    back = array.array("h")
    back.frombytes(frames)
    st = _stats(back)
    assert st["rms"] > 1000 and st["clipping"] == 0
    assert abs(len(back) / GPU_TEST_RATE - 2.0) < 0.01
