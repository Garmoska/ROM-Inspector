# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent

hidden_imports = [
    "game_ir.loader",
    "game_ir.runtime.engine",
    "game_ir.runtime.engine_mg_v22",
    "game_ir.runtime.event_log",
    "game_ir.runtime.mg_scroll",
    "game_ir.runtime.rom_constants_mg",
    "game_ir.presentation.minigame_dynamic",
    "game_ir.systems.apu_synth",
    "game_ir.systems.audio",
    "game_ir.systems.audio_driver",
    "game_ir.systems.event_index",
    "game_ir.systems.render",
    "game_ir.systems.resources",
    "game_ir.presentation.audio_output",
    "game_ir.presentation.controller",
    "game_ir.presentation.fa45",
    "game_ir.presentation.game_app",
    "game_ir.presentation.input_adapter",
    "game_ir.presentation.minigame_oam",
    "game_ir.presentation.minigame_presentation",
    "game_ir.presentation.oam_composer_v15",
    "game_ir.presentation.overlay",
    "game_ir.presentation.playability",
    "game_ir.presentation.presentation_model",
    "game_ir.presentation.presentation_model_v15",
    "game_ir.presentation.renderer",
    "game_ir.presentation.renderer_v15",
    "game_ir.presentation.savegame",
    "game_ir.presentation.session",
    "game_ir.presentation.settings",
    "game_ir.presentation.storage",
    "jsonschema",
]

a = Analysis(
    [str(ROOT / "packaging" / "dizzy_entry.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[
        (str(ROOT / "release"), "release"),
        (str(ROOT / "src" / "game_ir" / "schema"), str(Path("game_ir") / "schema")),
    ],
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["rom_inspector", "PIL", "tkinter", "matplotlib", "numpy"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="DizzyReconstruction",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="DizzyReconstruction",
)
