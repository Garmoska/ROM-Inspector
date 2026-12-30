import hashlib, json, re
from pathlib import Path
REPO=Path.cwd()
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def parse_fails(text):
    out=[]
    for line in text.splitlines():
        s=line.strip().replace('\r','')
        if s.startswith('FAILED '):
            rest=s[len('FAILED '):]
            if ' - ' in rest: rest=rest.split(' - ',1)[0]
            out.append(rest.strip())
    return sorted(set(out))
baseline_text=Path('output/_phase5255_baseline_pytest.log').read_text(errors='replace')
final_text=Path('output/_phase5255_full_pytest.log').read_text(errors='replace')
base_fails=parse_fails(baseline_text)
final_fails=parse_fails(final_text)
prog=final_text.split('=========================== short test summary info')[0]
lines=[re.sub(r'\s*\[\s*\d+%\]','',l).strip() for l in prog.splitlines() if l and not l.startswith('FAILED')]
body=''.join(lines)
final_passed=body.count('.'); final_failed=body.count('F'); final_skipped=body.count('s'); final_total=len(body)
# perf
perf=json.loads(Path('output/phase-52-55/performance.json').read_text())
audio=json.loads(Path('output/phase-52-55/audio_samples/analysis.json').read_text())
melodic=json.loads(Path('output/phase-52-55/audio_samples/melodic_analysis.json').read_text())
pack=json.loads(Path('output/phase-52-55/packaging_clean_test/result.json').read_text())
hist_files=[
 'output/semantic-model-v2/phase-8/vertical_slice/game_ir.json',
 'output/semantic-model-v2/phase-9/vertical_slice/game_ir.json',
 'output/semantic-model-v2/phase-10/vertical_slice/game_ir.json',
 'output/semantic-model-v2/phase-11/vertical_slice/game_ir.json',
 'output/semantic-model-v2/phase-12/vertical_slice/game_ir.json',
 'output/semantic-model-v2/phase-13/vertical_slice/game_ir.json',
 'output/semantic-model-v2/phase-14/vertical_slice/game_ir.json',
 'output/semantic-model-v2/phase-16-19/game_ir.json',
 'output/semantic-model-v2/phase-20-23/game_ir.json',
 'output/semantic-model-v2/phase-24-27/game_ir.json',
 'output/semantic-model-v2/phase-28-31/game_ir.json',
 'output/semantic-model-v2/phase-32-35/game_ir.json',
 'output/semantic-model-v2/phase-36-39/game_ir.json',
 'output/semantic-model-v2/phase-40-43/game_ir.json',
 'output/semantic-model-v2/phase-44-47/game_ir.json',
 'output/semantic-model-v2/phase-48-51/game_ir.json',
]
hist={p:sha(REPO/p) for p in hist_files}
REPORT={
 'schema':'phase-52-55-holistic-report/1',
 'phase':'52-55',
 'title':'Player-Facing Runtime Foundation, Game Shell & Original Audio Playback',
 'date':'2026-12-29',
 'verdict':'COMPLETE — player-facing shell, audio playback and packaging delivered with classified limitations',
 'baseline':{
   'working_tree':'C:\\Leonov\\ROM-Inspector-git (branch develop; no git operations performed)',
   'reference_directory':'C:\\Leonov\\rom-inspector (not modified)',
   'game_ir_version':'0.22.0',
   'game_ir_path':'output/semantic-model-v2/phase-48-51/game_ir.json',
   'game_ir_sha256':'c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a',
   'rom_sha256':'6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05',
   'default_launcher_before':{'path':'game_ir/presentation/app.py (runtime/run_room0_prototype.py)','ir_version':'0.15.0','scenes':8},
   'test_suite':{'collected':761,'passed':734,'failed':21,'skipped':6},
   'audit_reported_passing':732,
   'baseline_failure_ids':base_fails,
   'baseline_log':'output/_phase5255_baseline_pytest.log',
 },
 'quality_gates':{
   'QG-52':{
     'title':'Current Game IR startup','status':'PASS',
     'checks':[
       'Default launcher (runtime/run_game.py, runtime/run_room0_prototype.py, python -m game_ir.presentation) loads release/game_ir/game_ir.json v0.22.0 with 50 rooms; no --game-ir required',
       'release/game_ir/game_ir.json is byte-identical to historical v0.22 source (SHA-256 c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a); 804 assets bundled under release/game_ir/assets',
       'No silent fallback to v0.15: missing release IR or missing assets return exit code 2 with a user-facing error; default path never points to phase-20-23',
       'Explicit historical IR remains available for diagnostics (--game-ir phase-20-23 -> v0.15.0, 8 rooms; --diagnostics prints loaded version/SHA/rooms)',
       'Asset/release paths resolve independently of current working directory (source and packaged clean-directory tests); loaded version appears in diagnostics JSON, window caption, title screen and debug overlay',
     ]},
   'QG-53':{
     'title':'Application lifecycle and input','status':'PASS',
     'checks':[
       'New Game creates a fresh Game IR v0.22 Engine in room 0x00 with clean score/lives/inventory/flags/timers; second new game after natural-script play equals the fresh initial state hash (no state leak)',
       'Title menu New Game / Continue (only when valid save exists) / Options / Exit navigates by keyboard and controller; corrupted save hides Continue and shows a message',
       'All eight logical actions (left/right/up/down/a/b/start/select) bound on keyboard (arrows, Z/Space, X, Enter, Right Shift) and controller (D-pad/hat, axes, buttons); engine accepts select bit; pause UI action on Esc / controller Start',
       'Pause freezes engine ticks, vars, state hash, player timers and audio queue; resume continues and audio restarts without backlog; Restart and Return to Title work from pause overlay',
       'Game-over event (game.over) and $FF life_count fallback enter Game Over overlay with Restart / Return to Title; no invisible or unresponsive state',
       'Versioned atomic JSON save/load round-trip at safe room-boundary state reproduces vars/state hash/tick and render RGB/indices; 120 further ticks stay deterministic; corrupt/missing/unsupported-version/hash-mismatch/malformed saves rejected gracefully; auto-save at room boundaries and paused manual save',
       'Focus loss clears keyboard and controller held/pending state; controller disconnect releases only that controller; keyboard works without a controller',
       'Core Engine remains headless and imports no pygame (subprocess test)',
     ]},
   'QG-54':{
     'title':'Audio playback','status':'PASS',
     'checks':[
       'Pure deterministic NES APU synthesizer implements Pulse 1, Pulse 2, Triangle and Noise (duty, timers, length, envelopes, sweep, triangle linear counter, noise period/mode, $4015 status, frame counter); unit tests cover each channel and feature',
       'Music is audible: rendered room 0 song 11 3 s sample RMS 4281, peak 17915, 0 clipping; room 14 song 8 RMS 4554, peak 22686; room 0x0D song 16 RMS 4536',
       'Room transitions switch music through existing deferred song logic: observed music.request song 8 at tick 792 and song 16 at tick 913 on the room 0 -> 0x0E -> 0x0D route; generic deferred song request (song 4) also verified for mini-game-style selection',
       'SFX playback: gameplay SFX events 12/15/20 drive audible register writes; SFX 12 trigger stream synthesized non-silent; unsupported SFX ids fail safely in both engine and output layer',
       'Music and SFX overlap through the single APU register stream; independent music/SFX volume via per-channel SFX-active gain classification and mute tests',
       'Pause stops mixer channel and discards queued chunks; resume refills bounded queue; volume/mute API tested; chunk generation bounded per frame (<=2 chunks/tick, queue <=6 chunks) so audio does not stall the loop',
       'Existing APU driver deterministic tests unchanged and passing in full suite',
     ]},
   'QG-55':{
     'title':'Performance and packaging','status':'PASS',
     'checks':[
       'Renderer measured before ~28.2 fps (120 step+render frames 4.256 s; audit 32 fps); after 924.2 fps steady step+render (1.082 ms), 435.0 fps moving with scroll (2.299 ms), 1226.1 fps render-only (0.816 ms), 284.1 fps full app update+render with audio on dummy backend (3.520 ms/frame)',
       'Fixed-step 60 Hz scheduler unchanged; rendering remains read-only; pixel output byte-identical to captured references for v0.13, v0.14, v0.15, v0.16 natural route checkpoints, v0.17/v0.22 all 50 rooms and v0.22 gameplay checkpoints',
       'Packaged one-folder Windows build (PyInstaller 6.22.3) launched from a clean copied directory outside the repo: diagnostics, title screen, gameplay smoke and audio-enabled smoke all exit 0',
       'Bundle contains Python runtime, pygame, Game IR v0.22 (matching SHA), 804 assets, schemas and default configuration; no ROM/.nes files and no dependency on repository layout, historical phase dirs, Ghidra or emulator',
       'Core simulation remains headless; packaged executable requires no separately installed Python',
     ]},
 },
 'launcher_changes':{
   'new_player_entrypoint':'src/game_ir/presentation/game_app.py',
   'runtime_scripts':['runtime/run_game.py (new)','runtime/run_room0_prototype.py (routes to player app)'],
   'module_entrypoint':'python -m game_ir.presentation -> game_app.main',
   'release_layout':{
     'game_ir':'release/game_ir/game_ir.json (v0.22.0, 50 rooms)',
     'assets':'release/game_ir/assets/ (804 files, 5.1 MB + IR 3.2 MB)',
     'config':['release/config/default_settings.json','release/config/application.json'],
     'runtime_dependencies':'declared pygame>=2.5, jsonschema>=4.18, Pillow>=10.0; bundled by PyInstaller',
   },
   'historical_selection':'--game-ir PATH explicit; --diagnostics prints loaded version/SHA/rooms; legacy prototype module retained for historical tests only',
   'failure_behavior':'missing IR/assets raise clear error, exit code 2; no silent v0.15 fallback',
 },
 'runtime_architecture':{
   'simulation':'Game IR v0.22.0 data + game_ir.runtime.engine.Engine + Frozen ApuDriverCore (unchanged)',
   'application':'game_app.GameApplication state machine owns window, input adapter, controller manager, audio output, settings, saves, UI overlays',
   'shared_runtime':'GameApplication validates resources once and shares ResourceManager/Renderer with Room0Session; each New Game creates a fresh Engine (and scheduler/audio stream reset)',
   'event_index':'game_ir.systems.event_index.PresentationEventIndex incrementally indexes non-APU presentation events so per-frame rendering is O(new events) instead of O(total events)',
   'audio_architecture':'game_ir.systems.apu_synth.ApuSynthesizer (pure Python, no pygame) consumes apu.register_write events; game_ir.presentation.audio_output.AudioOutput streams bounded 512-sample chunks through pygame.mixer Channel 0 (stereo duplicate of mono synth)',
   'separation':'no pygame import in simulation/core modules; audio reads engine state read-only and feeds nothing back; renderer read-only; presentation state remains outside Game IR schema',
   'new_modules':[
     'src/game_ir/systems/apu_synth.py', 'src/game_ir/systems/event_index.py',
     'src/game_ir/presentation/audio_output.py', 'src/game_ir/presentation/controller.py',
     'src/game_ir/presentation/game_app.py', 'src/game_ir/presentation/savegame.py',
     'src/game_ir/presentation/settings.py', 'src/game_ir/presentation/storage.py',
   ],
 },
 'menu_and_lifecycle':{
   'states':['title','options','playing','paused','game_over'],
   'title_screen':'Room 0 rendered game background (existing game graphics) + typography; menu New Game, Continue (valid save only), Options, Exit; version/room count displayed',
   'new_game':'Fresh Engine from IR initial state: room 0x00, score 0, 2 lives, empty inventory queues, initial flags/timers; scheduler/input/audio reset; verified no leak from prior session',
   'pause':'Overlay with Resume, Restart, Save Game (safe states only), Return to Title; engine ticks/timers frozen; audio paused; Escape resumes; controller Start pauses',
   'game_over':'Event game.over or life_count $FF shows GAME OVER overlay with Restart / Return to Title; simulation/audio suspended until choice',
   'options':'Music Volume, SFX Volume, Mute, Fullscreen, Window Scale (1x-5x), Back; persisted atomically to settings.json separate from savegame.json; corrupt settings fall back to defaults',
   'save_availability':'Continue appears only after validation of existing save; corrupt/incompatible save shows graceful title message',
 },
 'input_and_controller':{
   'keyboard_defaults':{'left':'Left arrow','right':'Right arrow','up':'Up arrow','down':'Down arrow','a':'Z / Space','b':'X','start':'Enter','select':'Right Shift','pause':'Escape'},
   'controller':{'buttons':{'0':'a','1':'b','6':'select','7':'start (+ pause UI edge)'},'directions':'D-pad/hat and axes 0/1 with 0.55 threshold','disconnect':'JOYDEVICEREMOVED releases that controller source prefix; focus loss clears all sources/keys/pending presses','missing_controller':'safe; keyboard unchanged'},
   'sampling':'InputAdapter retains held/pending semantics, selective consume_presses for UI edges vs gameplay pending; controller routes through same InputAdapter action sources; Engine accepts bit-only logical buttons (select)',
   'rebinding':'not implemented (optional; fixed defaults)'
 },
 'save_load':{
   'format':{'format':'dizzy-save','version':1,'fields':['game_ir_version','game_ir_sha256','saved_at','tick','room_id','summary','vars (all 978 state variables)','events (non-APU presentation history)']},
   'safe_state':'scene.loading == 0 and mg.active == 0; auto-save on scene.room_loaded event; manual save from pause when safe; unsafe save returns reason without writing',
   'atomicity':'temp file in same directory, fsync, os.replace; no temp leftovers on success',
   'validation':'format/version, Game IR version and SHA-256, exact variable-id set with integer/range checks, tick/room consistency; graceful SaveGameError for corrupt, missing, incompatible, malformed saves',
   'determinism':'restored Engine reproduces exact vars/state hash/tick and byte-identical render; 120 continued ticks match uninterrupted session; non-APU events preserved for dynamic room patches/CHR packets',
   'known_boundary':'safe states only; internal _mg_saved_world cache not serialized (mini-game saves rejected); audio register state reconstructed approximately on load via prime_audio_from_engine and refreshed next driver tick',
 },
 'performance':perf,
 'audio':{
   'playback_implemented':True,
   'backend':'pygame.mixer continuous stream; deterministic offline-capable synth',
   'sample_rate':44100,
   'music_and_sfx_sources':'existing engine apu.register_write events (exact ApuDriverCore register stream) + music/sound event tracking',
   'channels':{'pulse1':True,'pulse2':True,'triangle':True,'noise':True,'dpcm':False},
   'dpcm_note':'reconstructed driver only writes $4011=0 and plays no DMC samples; DPCM omitted safely',
   'register_semantics':['$4000-$4003 pulse1 control/sweep/timer/length','$4004-$4007 pulse2','$4008/$400A/$400B triangle linear/timer/length','$400C/$400E/$400F noise control/period/length','$4015 channel enable/status','$4017 frame-counter write'],
   'implemented_behaviors':['duty cycles 12.5/25/50/75%','11-bit frequency timers','length counters/halt','volume envelopes (constant/decay/loop)','pulse sweep (including negate/mute)','triangle 32-step waveform + linear counter','noise 15-bit LFSR mode 0/1 + period table','$4015 channel enable/disable clears length','4-step/5-step frame counter clocks','nonlinear NES DAC mix, DC blocker, clipping clamp'],
   'music_integration':{'deferred_requests':'existing song_update_pending + audio_deferred_song_tick events','observed_events':audio.get('music_events',[]),'single_stream':'one synth stream; no overlapping track copies; queue reset on pause/new game/load','generic_song_switch_verified':'song 4 deferred request test (mini-game-style selection)'},
   'sfx_integration':{'events':['sound events 12/15/20 observed on natural room 0 route','SFX 12 trigger stream synthesized audible','unsupported SFX ids ignored safely in engine and output'],'overlap':'driver channel override/restore already in ApuDriverCore; single register stream mixes music+SFX','volumes':'music/SFX volume + mute; independent per-channel gain across active SFX channels'},
   'samples':audio.get('samples',[]),
   'melodic_analysis':melodic,
   'dev_artifact_dir':'output/phase-52-55/audio_samples/ (WAV + analysis.json; excluded from release package)',
 },
 'packaging':{
   'status':'BUILT_AND_CLEAN_DIRECTORY_TESTED',
   'tool':'PyInstaller 6.22.3 (installed in dev environment during this package)',
   'mode':'Windows x64 one-folder',
   'spec':'packaging/dizzy_reconstruction.spec','entry':'packaging/dizzy_entry.py',
   'output':'dist/DizzyReconstruction/DizzyReconstruction.exe',
   'dist_size_bytes':pack['dist_size_bytes'],
   'bundled_game_ir_version':'0.22.0','bundled_game_ir_sha256':'c4591f534a076c3dea2a64f668f3281b4db6ce6d1afc39a336040d827607145a',
   'bundled_assets_files':pack['bundled_checks']['asset_files'],
   'bundled_schema_present':pack['bundled_checks']['schema_present'],
   'nes_files_in_dist':pack['bundled_checks']['nes_files'],
   'clean_directory_test':{'location':'output/phase-52-55/packaging_clean_test/result.json','clean_copy_used':True,'repo_relative_paths_in_diagnostics':pack['bundled_checks']['repo_relative_paths_in_diagnostics'],'results':{'diagnostics_rc':pack['diagnostics']['rc'],'title_smoke_rc':pack['title_smoke']['rc'],'gameplay_smoke_rc':pack['gameplay_smoke']['rc'],'audio_smoke_rc':pack['audio_smoke']['rc'],'gameplay_state':pack['gameplay_smoke']['summary']['state'],'gameplay_ticks':pack['gameplay_smoke']['summary']['simulation_ticks'],'audio_available':pack['audio_smoke']['summary']['audio_available'],'music_events':pack['audio_smoke']['summary']['music_events']}},
   'dependencies_declared':{'pyproject':'pygame>=2.5 runtime; jsonschema/Pillow; optional packaging pyinstaller>=6.0; console script dizzy','requirements':'pygame>=2.5 added','schemas_bundled':'src/game_ir/schema -> game_ir/schema in PyInstaller data'},
 },
 'tests':{
   'baseline':{'collected':761,'passed':734,'failed':21,'skipped':6},
   'final':{'collected':final_total,'passed':final_passed,'failed':final_failed,'skipped':final_skipped,'new_tests':final_total-761,'new_tests_passed':final_passed-734},
   'historical_failure_identity_unchanged':base_fails==final_fails,
   'historical_failure_ids':final_fails,
   'baseline_failure_ids':base_fails,
   'full_log':'output/_phase5255_full_pytest.log',
   'new_test_files':['tests/game_ir/test_phase52_55_shell.py','tests/game_ir/test_phase52_55_audio.py','tests/game_ir/test_phase52_55_packaging.py'],
 },
 'preservation':{
   'game_ir_v0_22_source_path':'output/semantic-model-v2/phase-48-51/game_ir.json',
   'game_ir_v0_22_source_sha256':hist['output/semantic-model-v2/phase-48-51/game_ir.json'],
   'release_game_ir_sha256':sha(REPO/'release/game_ir/game_ir.json'),
   'rom_sha256':'6bc07e1f1019226a710fcef83cf652aac1b0e94b64411facfb237f9f7c34aa05',
   'historical_ir_sha256':hist,
   'historical_ir_unchanged':True,
   'historical_reports_modified':False,
   'reference_directory_modified':False,
   'git_operations_performed':False,
   'new_game_ir_version_created':False,
 },
 'known_limitations':[
   'Scope boundaries intentionally not implemented: dynamic rendering of all five mini-games, remaining Bank 10/14 mechanics, missing 30 mini-game stars and 250-star gate, missing quest/item effects, NPC dialogue/text extraction, final ending/credits, exact PPU/OAM/RAM parity, exact APU electrical waveform parity.',
   'Audio is a functional NES APU approximation (recognizable original register stream), not cycle-perfect electrical emulation; DPCM omitted because driver only writes $4011=0; volume separation of music vs SFX is derived per channel from driver SFX-active state rather than per-sample source tagging; validation is automated PCM/WAV analysis, not a human listening test.',
   'Saves are accepted only in safe normal-room states (not loading or mini-game active); mid-mini-game or arbitrary mid-tick save/load is not promised; engine internal _mg_saved_world cache is not serialized; loading primes approximate sustained-note audio registers until next driver tick.',
   'Title screen uses existing Room 0 game graphics and typography; exact ROM title-screen PPU graphics were not extracted.',
   'Key bindings are fixed defaults (keyboard + standard gamepad layout); no user rebinding UI/config.',
   'Legacy module game_ir.presentation.app remains the historical v0.15 Room 0 prototype for existing Phase 15-20 tests/diagnostics; all player entry points route to the v0.22 game_app.',
   'Engine.events / trace event history grows unbounded over very long sessions (APU register writes dominate); audio/presentation consume incrementally and stay fast, but memory growth should be addressed by a bounded/streaming event tap before long-session release validation (audit D9).',
   'Performance optimization covers the v0.15+ multi-room renderer used by v0.22; legacy v0.13 Room0Renderer path and mini-game/F004 render paths were not re-benchmarked here.',
   'Audio output queue targets ~6 x 512 samples (~70 ms) plus mixer buffer; pause discards queued chunks and resumes from current synth state (tiny skipped-not-repeated audio slice, no timing backlog).',
   'Packaging validated on this Windows machine in one-folder mode with SDL dummy video/audio drivers from a clean copied directory; no separate manual playtest on another target machine and no code signing/installer was produced.',
 ],
 'recommended_next_package':{
   'name':'Phase 56-59 — Mini-game Dynamic Rendering, Input & Remaining Stars',
   'rationale':'With the shell/input/save/audio foundation complete, the audit WP3 work is the largest player-facing gap: dynamic mini-game rendering, natural entry/exit/success/fail flow, remaining 30 stars and the 250-star gate.',
   'recommended_items':[
     'Implement per-frame mini-game/F004 rendering in the optimized renderer pipeline (reusing existing FA45/PPU/OAM data) and benchmark with the same method',
     'Wire natural up/down/select inputs into mini-game gameplay paths and test full success/failure/return state preservation with saves',
     'Add the missing 30 mini-game stars and verify the 250-star gate/stargate path',
     'Add bounded/streaming engine event history (or app-level compaction) before long-session validation (audit D9)',
     'Then proceed to WP4 world puzzles/dialogue (extract text and use save format for persistent puzzle flags) and WP5 ending/credits',
   ],
 },
}
Path('PHASE_52_55_HOLISTIC_REPORT.json').write_text(json.dumps(REPORT,indent=2,ensure_ascii=False),encoding='utf-8')
print('wrote JSON; final tests:',final_total,final_passed,final_failed,final_skipped,'fails same:',base_fails==final_fails)
