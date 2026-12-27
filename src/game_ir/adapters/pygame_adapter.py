"""Optional pygame presentation adapter (display/input/approximate audio).

Game semantics remain entirely in the Game IR engine; this module only maps
keyboard input to IR actions, draws rendered RGB frames, and may play a
clearly-labelled approximate cue for SFX 9. It does not use the ROM or an NES emulator.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..loader import load_game_ir, load_scenario, scenario_actions_by_tick
from ..runtime.engine import Engine
from ..systems.audio import WaveApproxAudioSink
from ..systems.render import Renderer
from ..systems.resources import ResourceManager

KEY_ACTIONS = {
    "left": "left",
    "right": "right",
    "a": "a",
    "start": "start",
}


def run_interactive(game_ir_path: str | Path, scenario_path: str | Path | None = None,
                    *, scale: int = 2, max_frames: int | None = None, use_audio: bool = True,
                    scripted_demo: bool = False) -> dict[str, Any]:
    import pygame
    doc = load_game_ir(game_ir_path)
    resources = ResourceManager(doc.data, Path(game_ir_path).resolve().parent)
    renderer = Renderer(doc.data, resources)
    sink = WaveApproxAudioSink() if use_audio else None
    engine = Engine(doc.data, resources, audio_sink=sink)
    scenario = load_scenario(scenario_path) if scenario_path else None
    scripted_actions = scenario_actions_by_tick(scenario) if (scenario and (scripted_demo or max_frames is not None)) else None
    pygame.init()
    try:
        pygame.display.set_caption("Dizzy Room 0 — Game IR independent runtime")
        screen = pygame.display.set_mode((renderer.width * scale, renderer.height * scale))
        clock = pygame.time.Clock()
        font = pygame.font.SysFont("consolas", 12)
        running = True
        frames = 0
        scripted_tick = 0
        while running:
            actions: set[str] = set()
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        running = False
                    elif ev.key == pygame.K_r:
                        engine = Engine(doc.data, resources, audio_sink=sink)
                        scripted_tick = 0
                        frames = 0
            keys = pygame.key.get_pressed()
            if scripted_actions is not None and (scripted_demo or max_frames is not None):
                scripted_tick += 1
                if scripted_tick < len(scripted_actions):
                    actions = set(scripted_actions[scripted_tick])
                else:
                    actions = set()
            else:
                if keys[pygame.K_LEFT]:
                    actions.add("left")
                if keys[pygame.K_RIGHT]:
                    actions.add("right")
                if keys[pygame.K_z] or keys[pygame.K_SPACE]:
                    actions.add("a")
                if keys[pygame.K_RETURN]:
                    actions.add("start")
            if (scripted_actions is not None and (scripted_demo or max_frames is not None) and scripted_tick >= len(scripted_actions)):
                # hold final frame; allow quit or R
                pass
            else:
                engine.step(actions)
            frames += 1
            frame = renderer.render(engine.vars, events=engine.events, current_tick=engine.tick)
            surf = pygame.image.frombuffer(frame.rgb, (renderer.width, renderer.height), "RGB")
            if scale != 1:
                surf = pygame.transform.scale(surf, (renderer.width * scale, renderer.height * scale))
            screen.blit(surf, (0, 0))
            hud = font.render(
                f"tick {engine.tick:04d}  score {engine.vars.get('score', 0):04d}  anim {engine.vars.get('player.anim_state', 0):02X}  "
                f"worldX {engine.vars.get('player.world_x', 0):03d}  flag {engine.vars.get('script.flag_word', 0):02X}",
                True, (255, 255, 255),
            )
            screen.blit(hud, (6, 4))
            pygame.display.flip()
            clock.tick(60)
            if max_frames is not None and frames >= max_frames:
                running = False
        return {"frames_run": frames, "final_state": dict(engine.vars), "events": list(engine.events), "final_state_sha256": engine.state_hash()}
    finally:
        pygame.quit()
