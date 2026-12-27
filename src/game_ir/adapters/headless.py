"""Headless deterministic driver for Game IR scenarios."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from ..loader import load_game_ir, load_scenario, scenario_actions_by_tick
from ..runtime.engine import Engine
from ..systems.audio import HeadlessAudioSink
from ..systems.render import Renderer
from ..systems.resources import ResourceManager


def run_headless(game_ir_path: str | Path, scenario_path: str | Path | None = None,
                 *, ticks: int | None = None, actions_per_tick: list[set[str]] | None = None,
                 render_checkpoints: list[int] | None = None, png_dir: str | Path | None = None) -> dict[str, Any]:
    doc = load_game_ir(game_ir_path)
    base_dir = Path(game_ir_path).resolve().parent
    resources = ResourceManager(doc.data, base_dir)
    engine = Engine(doc.data, resources, audio_sink=HeadlessAudioSink())
    scenario = None
    if scenario_path is not None:
        scenario = load_scenario(scenario_path)
        if actions_per_tick is None:
            actions_per_tick = scenario_actions_by_tick(scenario)
        if ticks is None:
            ticks = int(scenario["ticks"])
    if actions_per_tick is None:
        if ticks is None:
            ticks = 250
        actions_per_tick = [set() for _ in range(ticks + 1)]
    if ticks is not None and len(actions_per_tick) > ticks + 1:
        actions_per_tick = actions_per_tick[: ticks + 1]
    renderer = Renderer(doc.data, resources)
    snapshots = [dict(engine.vars)]
    oam_snapshots: dict[int, Any] = {}
    render_snapshots: dict[int, Any] = {}
    png_paths = []
    cps = set(render_checkpoints or [])
    if 0 in cps:
        oam_snapshots[0] = renderer.build_semantic_oam(engine.vars, events=engine.events, current_tick=0)
        if png_dir:
            Path(png_dir).mkdir(parents=True, exist_ok=True)
            p = Path(png_dir) / "frame_0000.png"
            renderer.render(engine.vars, events=engine.events, current_tick=0).save_png(p)
            png_paths.append(str(p))
    for t in range(1, len(actions_per_tick)):
        engine.step(actions_per_tick[t])
        snapshots.append(dict(engine.vars))
        if t in cps:
            oam_snapshots[t] = renderer.build_semantic_oam(engine.vars, events=engine.events, current_tick=t)
            render_snapshots[t] = {
                "background": renderer.visible_background_tiles(engine.vars),
                "hud": renderer.visible_hud_tiles(engine.vars),
            }
            if png_dir:
                Path(png_dir).mkdir(parents=True, exist_ok=True)
                p = Path(png_dir) / f"frame_{t:04d}.png"
                renderer.render(engine.vars, events=engine.events, current_tick=t).save_png(p)
                png_paths.append(str(p))
    return {
        "game_ir": str(Path(game_ir_path)),
        "scenario": str(scenario_path) if scenario_path else None,
        "ticks": len(actions_per_tick) - 1,
        "initial_state": snapshots[0],
        "final_state": snapshots[-1],
        "snapshots": snapshots,
        "events": engine.events,
        "state_hashes": engine.trace.state_hashes,
        "oam_snapshots": oam_snapshots,
        "render_snapshots": render_snapshots,
        "png_paths": png_paths,
        "final_state_sha256": engine.state_hash(),
    }
