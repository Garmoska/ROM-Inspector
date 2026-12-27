"""Deterministic Game IR interpreter / runtime engine.

Executes data-oriented Game IR behavior programs with explicit 8/16-bit integer
semantics. No host-language code is embedded in IR documents.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from ..errors import GameIrRuntimeError
from ..systems.resources import ResourceManager
from ..systems.audio_driver import ApuDriverCore, CHANNEL_OFFSETS, FIELD_OFFSETS, GLOBAL_OFFSETS

MASK = {8: 0xFF, 16: 0xFFFF}
SIGN = {8: 0x80, 16: 0x8000}
MAX_WHILE = 10000
MAX_CALL_DEPTH = 64
SCENE_COLLISION_SENTINEL = "$scene.collision"


class _BreakLoop(Exception):
    pass


class _ReturnProc(Exception):
    pass


def s8(v: int) -> int:
    v &= 0xFF
    return v - 256 if v >= 0x80 else v


def _signed(v: int, width: int) -> int:
    m = MASK[width]
    v &= m
    return v - (1 << width) if v & SIGN[width] else v


@dataclass
class TickTrace:
    tick: int
    input_actions: list[str]
    input_raw: int
    state: dict[str, int]
    events: list[dict[str, Any]]
    state_sha256: str


@dataclass
class RunTrace:
    snapshots: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    initial_state: dict[str, int] = field(default_factory=dict)
    final_state: dict[str, int] = field(default_factory=dict)
    state_hashes: list[str] = field(default_factory=list)


class Engine:
    def __init__(self, ir_data: dict[str, Any], resources: ResourceManager, *, audio_sink=None):
        self.ir = ir_data
        self.res = resources
        self.audio_sink = audio_sink
        self.procedures = ir_data["behaviors"]["procedures"]
        self.tick_steps = ir_data["behaviors"]["tick"]
        self.var_defs = {v["id"]: v for v in ir_data["state"]["variables"]}
        self.vars: dict[str, int] = {}
        for vid, vd in self.var_defs.items():
            init = int(vd["init"])
            width = 8 if vd["type"] == "u8" else 16
            if init < 0 or init > MASK[width]:
                raise GameIrRuntimeError(f"variable {vid} init {init} out of {vd['type']} range")
            self.vars[vid] = init & MASK[width]
        self.tick = 0
        self.events: list[dict[str, Any]] = []
        self.trace = RunTrace(initial_state=dict(self.vars), state_hashes=[self.state_hash()])
        self.scene = ir_data["scenes"][0] if ir_data.get("scenes") else None
        self._current_actions: set[str] = set()
        self._proc_stack: list[str] = []
        self._init_audio_driver(ir_data)
        # initial audio/music event (explicit scenario initial condition)
        ie = ir_data.get("audio", {}).get("initial_music_event")
        if ie:
            ev = {"type": "music", "event": ie["event"], "music_id": ie["music_id"], "resource": ie["resource"], "tick": 0}
            self.events.append(ev)
            self.trace.events.append(ev)

    # -- audio driver (v0.11) -----------------------------------------
    def _init_audio_driver(self, ir_data: dict[str, Any]) -> None:
        cfg = ir_data.get("audio", {}).get("driver")
        self.audio_driver_cfg = cfg
        self._audio_var_by_offset: dict[int, str] = {}
        self._audio_sfx_slot_vars: dict[int, str] = {}
        self._audio_core = None
        if not isinstance(cfg, dict):
            return
        globals_cfg = cfg.get("globals", {})
        for key, var in globals_cfg.items():
            if key not in GLOBAL_OFFSETS:
                raise GameIrRuntimeError(f"unknown audio driver global {key!r}")
            self._require_var(var)
            self._audio_var_by_offset[GLOBAL_OFFSETS[key]] = var
        for ch in cfg.get("channels", []):
            x = int(ch["offset"])
            if x not in CHANNEL_OFFSETS:
                raise GameIrRuntimeError(f"unknown audio channel offset {x}")
            fields = ch.get("fields", {})
            for field, var in fields.items():
                if field not in FIELD_OFFSETS:
                    raise GameIrRuntimeError(f"unknown audio channel field {field!r}")
                self._require_var(var)
                self._audio_var_by_offset[FIELD_OFFSETS[field] + x] = var
                if field == "sfx_id":
                    self._audio_sfx_slot_vars[x] = var
        tables: dict[str, Any] = {}
        tcfg = cfg.get("tables", {})
        for name, spec in tcfg.items():
            if isinstance(spec, str):
                tables[name] = list(self.res.table_values(spec))
            elif isinstance(spec, dict) and "table" in spec:
                tables[name] = list(self.res.table_values(spec["table"]))
            else:
                raise GameIrRuntimeError(f"invalid audio driver table spec {name!r}")
        for key in ("pattern_region_base_cpu", "arp_sequences_base_cpu", "arp_pointers_base_cpu",
                    "music_instruments_base_cpu", "sfx_instruments_base_cpu", "sfx_fixed_table_base_cpu"):
            if key in cfg:
                v = cfg[key]
                tables[key] = int(str(v).replace("$", ""), 16) if isinstance(v, str) and v.startswith("$") else int(v)
        if all(k in tables for k in ("pattern_region", "arp_sequences", "arp_pointers",
                                     "music_instruments", "sfx_instruments", "sfx_fixed_table")):
            self._audio_core = ApuDriverCore(tables)

    def _audio_load_state(self) -> bytearray:
        if self._audio_core is None:
            raise GameIrRuntimeError("audio driver tick requires audio.driver configuration")
        state = bytearray(0x100)
        for off, var in self._audio_var_by_offset.items():
            state[off] = self.get(var) & 0xFF
        self._audio_core.state = state
        return state

    def _audio_store_state(self, state: bytearray) -> None:
        for off, var in self._audio_var_by_offset.items():
            self.set(var, state[off])

    def _audio_f98d(self, sfx_id: int) -> None:
        """Apply fixed-bank $F98D trigger state writes when an SFX event is requested."""
        cfg = self.audio_driver_cfg
        if not isinstance(cfg, dict) or "sfx_channel_fixed" not in cfg.get("tables", {}):
            return
        sfx_id &= 0xFF
        fixed = self.res.table_values(cfg["tables"]["sfx_channel_fixed"])
        by_song = self.res.table_values(cfg["tables"]["sfx_channel_by_song"])
        off = fixed[sfx_id] if sfx_id < len(fixed) else 0
        if off == 0:
            song = self.get(self._audio_var_by_offset[GLOBAL_OFFSETS["song_current"]])
            off = by_song[song] if song < len(by_song) else 0
        if "last_sfx_id" in self.audio_driver_cfg.get("globals", {}):
            self.set(self.audio_driver_cfg["globals"]["last_sfx_id"], sfx_id)
        slot_var = self._audio_sfx_slot_vars.get(off)
        if slot_var is not None:
            self.set(slot_var, sfx_id)

    def _emit_apu(self, register: int, value: int) -> None:
        self._emit({"type": "apu", "event": "apu.register_write",
                    "register": int(register) & 0xFFFF, "value": int(value) & 0xFF})

    # -- helpers -------------------------------------------------------
    def state(self) -> dict[str, int]:
        return dict(self.vars)

    def state_by_mapping(self, mapping: dict[str, str]) -> dict[str, int]:
        return {orig: self.vars[sem] for sem, orig in mapping.items()}

    def state_hash(self, *, ephemeral: bool = False) -> str:
        if ephemeral:
            items = {k: self.vars[k] for k in sorted(self.vars)}
        else:
            items = {k: self.vars[k] for k in sorted(self.vars) if not self.var_defs[k].get("ephemeral")}
        return hashlib.sha256(json.dumps(items, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def _require_var(self, vid: str) -> dict[str, Any]:
        if vid not in self.var_defs:
            raise GameIrRuntimeError(f"reference to undefined variable {vid!r}")
        return self.var_defs[vid]

    def _var_mask(self, vid: str) -> int:
        vd = self._require_var(vid)
        return MASK[8 if vd["type"] == "u8" else 16]

    def get(self, vid: str) -> int:
        self._require_var(vid)
        return self.vars[vid]

    def set(self, vid: str, value: int) -> None:
        self._require_var(vid)
        self.vars[vid] = int(value) & self._var_mask(vid)

    def value(self, ref: dict[str, Any]) -> int:
        if "lit" in ref:
            return int(ref["lit"])
        if "var" in ref:
            return self.get(ref["var"])
        raise GameIrRuntimeError(f"invalid value reference {ref!r}")

    def _emit(self, event: dict[str, Any]) -> None:
        event = dict(event)
        event.setdefault("tick", self.tick)
        self.events.append(event)
        self.trace.events.append(event)
        if self.audio_sink is not None and event.get("type") in ("sound", "music"):
            try:
                self.audio_sink.on_event(event)
            except Exception:
                pass

    # -- scene helpers -------------------------------------------------
    def _scene_by_room(self) -> dict[str, Any] | None:
        scenes = self.ir.get("scenes", [])
        if "scene.room_id" in self.vars:
            rid = self.vars["scene.room_id"]
            for sc in scenes:
                if "room_id" in sc and int(sc["room_id"]) == rid:
                    return sc
            raise GameIrRuntimeError(f"no scene declared for room_id {rid}")
        return scenes[0] if scenes else None

    def _require_scene(self) -> dict[str, Any]:
        sc = self._scene_by_room()
        if sc is None:
            raise GameIrRuntimeError("Game IR has no active scene")
        return sc

    @staticmethod
    def _scene_load_cfg(scene: dict[str, Any]) -> dict[str, Any]:
        cfg = scene.get("load")
        if not isinstance(cfg, dict):
            raise GameIrRuntimeError(f"scene {scene.get('id')} has no load configuration")
        return cfg

    def _emit_sound(self, sfx_id: int, resource: str | None = None, *, target_var: str | None = None) -> None:
        sfx_id = int(sfx_id) & 0xFF
        self._audio_f98d(sfx_id)
        if target_var is not None:
            self.set(target_var, sfx_id)
        if resource is not None:
            self.res.audio_descriptor(resource)
        self._emit({"type": "sound", "channel": "sfx", "sfx_id": sfx_id, "resource": resource})

    def _scroll_apply(self, pending: int, ring_col: int, map_col: int, fine: int,
                      width_blocks: int, col_mask: int, left_mask: int,
                      left_limit: int) -> tuple[int, int, int, int, int]:
        """Pure state transition equivalent to the original $C9C4 scroll streamer."""
        boundary = 0
        delta = s8(pending)
        if delta < 0:
            count = (-delta) & 0xFF
            while count > 0:
                if (fine & col_mask) == 0:
                    if (fine & left_mask) == 0 and map_col == left_limit:
                        return 0, ring_col, map_col, fine, 2
                    ring_col = (ring_col - 1) & 0x3F
                    if (ring_col & 3) == 3:
                        map_col = (map_col - 1) & 0xFF
                        if map_col == 0xFF:
                            map_col = (width_blocks - 1) & 0xFF
                fine = (fine - 1) & 0xFF
                count -= 1
        elif delta > 0:
            count = delta
            while count > 0:
                if (fine & col_mask) == 0 and map_col == width_blocks:
                    return 0, ring_col, map_col, fine, 1
                if (fine & col_mask) == col_mask:
                    ring_col = (ring_col + 1) & 0x3F
                    if (ring_col & 3) == 0:
                        map_col = (map_col + 1) & 0xFF
                        if ((map_col - 1) & 0xFF) == width_blocks:
                            map_col = 0
                fine = (fine + 1) & 0xFF
                count -= 1
        return (pending & 0xFF), ring_col, map_col, fine, boundary

    # -- conditions ----------------------------------------------------
    def cond(self, c: dict[str, Any]) -> bool:
        kind = c["kind"]
        if kind == "compare":
            w = int(c["width"])
            left = self.value(c["left"]) & MASK[w]
            right = self.value(c["right"]) & MASK[w]
            if c.get("signed"):
                left, right = _signed(left, w), _signed(right, w)
            op = c["op"]
            if op == "eq": return left == right
            if op == "ne": return left != right
            if op == "lt": return left < right
            if op == "le": return left <= right
            if op == "gt": return left > right
            if op == "ge": return left >= right
            raise GameIrRuntimeError(f"unknown compare op {op}")
        if kind == "all":
            return all(self.cond(x) for x in c["conditions"])
        if kind == "any":
            return any(self.cond(x) for x in c["conditions"])
        if kind == "not":
            return not self.cond(c["condition"])
        if kind == "truthy":
            w = int(c["width"])
            return (self.value(c["value"]) & MASK[w]) != 0
        raise GameIrRuntimeError(f"unknown condition kind {kind}")

    # -- instruction execution ----------------------------------------
    def run_steps(self, steps: list[dict[str, Any]]) -> None:
        for ins in steps:
            self.exec_instruction(ins)

    def exec_instruction(self, ins: dict[str, Any]) -> None:
        op = ins["op"]
        if op == "set":
            self.set(ins["target"], self.value(ins["value"]))
        elif op in ("add", "sub", "and", "or", "xor"):
            w = int(ins["width"])
            m = MASK[w]
            a = self.get(ins["target"]) & m
            b = self.value(ins["value"]) & m
            if op == "add": r = a + b
            elif op == "sub": r = a - b
            elif op == "and": r = a & b
            elif op == "or": r = a | b
            else: r = a ^ b
            self.set(ins["target"], r & m)
        elif op in ("shl", "shr", "asr"):
            w = int(ins["width"])
            m = MASK[w]
            a = self.get(ins["target"]) & m
            n = self.value(ins["value"])
            if op == "shl":
                r = (a << n) & m
            elif op == "shr":
                r = (a >> n) & m
            else:
                r = (_signed(a, w) >> n) & m
            self.set(ins["target"], r)
        elif op == "neg":
            w = int(ins["width"])
            self.set(ins["target"], (-self.get(ins["target"])) & MASK[w])
        elif op == "if":
            if self.cond(ins["cond"]):
                self.run_steps(ins["then"])
            else:
                self.run_steps(ins.get("else", []))
        elif op == "while":
            guard = 0
            while self.cond(ins["cond"]):
                guard += 1
                if guard > MAX_WHILE:
                    raise GameIrRuntimeError(f"while loop iteration limit exceeded at tick {self.tick}")
                try:
                    self.run_steps(ins["body"])
                except _BreakLoop:
                    break
        elif op == "break":
            raise _BreakLoop()
        elif op == "call":
            proc = ins["process"]
            if proc not in self.procedures:
                raise GameIrRuntimeError(f"call to undefined process {proc!r}")
            if len(self._proc_stack) >= MAX_CALL_DEPTH:
                raise GameIrRuntimeError(f"call depth exceeded calling {proc!r}")
            self._proc_stack.append(proc)
            try:
                self.run_steps(self.procedures[proc]["steps"])
            except _ReturnProc:
                pass
            finally:
                self._proc_stack.pop()
        elif op == "return":
            raise _ReturnProc()
        elif op == "emit":
            vals = {k: self.value(v) for k, v in ins.get("values", {}).items()}
            for k, v in vals.items():
                self._require_var(k) if "." in k and k in self.var_defs else None
            self._emit({"type": "emit", "event": ins["event"], "values": vals})
        elif op == "sample_input":
            raw = 0
            bitpos = self.ir["input"]["action_bit_positions"]
            actions = {a["id"]: a for a in self.ir["input"]["actions"]}
            for act in self._current_actions:
                adef = actions.get(act)
                if adef is None:
                    raise GameIrRuntimeError(f"unknown input action {act!r}")
                for btn in adef["buttons"]:
                    if btn not in bitpos:
                        raise GameIrRuntimeError(f"input button {btn!r} has no bit position")
                    raw |= 1 << int(bitpos[btn])
            self.set(ins["target"], raw)
        elif op == "scroll_stream":
            self._op_scroll_stream(ins)
        elif op == "collision_pixel":
            self._op_collision_pixel(ins)
        elif op == "anim_script_byte":
            script = self.res.animation_script(ins["animation"], self.get(ins["state"]))
            idx = self.get(ins["index"])
            if idx < 0 or idx >= len(script):
                raise GameIrRuntimeError(
                    f"animation {ins['animation']} state {self.get(ins['state'])} index {idx} out of range (len {len(script)})"
                )
            self.set(ins["result"], script[idx])
        elif op == "table_lookup":
            vals = self.res.table_values(ins["table"])
            idx = self.value(ins["index"])
            if idx < 0 or idx >= len(vals):
                raise GameIrRuntimeError(f"table {ins['table']} index {idx} out of range (len {len(vals)})")
            w = int(ins["width"])
            self.set(ins["result"], vals[idx] & MASK[w])
        elif op == "score_add":
            amt = self.value(ins["amount"])
            digits = int(ins["digits"])
            mod = 10 ** digits
            cur = self.get(ins["target"])
            new = (cur + amt) % mod
            self.set(ins["target"], new)
            self._emit({"type": "score", "amount": amt, "score": new})
        elif op == "meter_add":
            self._op_meter_add(ins)
        elif op == "meter_tick":
            self._op_meter_tick(ins)
        elif op == "play_sfx":
            sfx_id = self.value(ins["id"]) & 0xFF
            res_id = ins["resource"]
            self._emit_sound(sfx_id, res_id, target_var=ins["target"])
        elif op == "scene_transition_check":
            self._op_scene_transition_check(ins)
        elif op == "scene_load_begin":
            self._op_scene_load_begin(ins)
        elif op == "scene_load_tick":
            self._op_scene_load_tick(ins)
        elif op == "scene_load_apply_header":
            self._op_scene_load_apply_header(ins)
        elif op == "scene_load_finalize_scroll":
            self._op_scene_load_finalize_scroll(ins)
        elif op == "scene_load_save_reset":
            self._op_scene_load_save_reset(ins)
        elif op == "scene_load_ready":
            self._op_scene_load_ready(ins)
        elif op == "inventory_queue_tick":
            self._op_inventory_queue_tick(ins)
        elif op == "world_objects_tick":
            self._op_world_objects_tick(ins)
        elif op == "item_use_attempt":
            self._op_item_use_attempt(ins)
        elif op == "rng_step":
            self._op_rng_step(ins)
        elif op == "t02_handlers_tick":
            self._op_t02_handlers_tick(ins)
        elif op == "room_visit_reward":
            self._op_room_visit_reward(ins)
        elif op == "audio_deferred_song_tick":
            self._op_audio_deferred_song_tick(ins)
        elif op == "song_update_pending":
            self._op_song_update_pending(ins)
        elif op == "b8c5_ambient_tick":
            self._op_b8c5_ambient_tick(ins)
        elif op == "audio_driver_tick":
            self._op_audio_driver_tick(ins)
        elif op == "room_scripts_tick":
            self._op_room_scripts_tick(ins)
        elif op == "exit_transition_check":
            self._op_exit_transition_check(ins)
        elif op == "hidden_secrets_tick":
            self._op_hidden_secrets_tick(ins)
        elif op == "t02_init_handlers":
            self._op_t02_init_handlers(ins)
        elif op == "oam_player_sprites":
            self._op_oam_player_sprites(ins)
        elif op == "room_entry_init":
            self._op_room_entry_init(ins)
        elif op == "camera_sync":
            self._op_camera_sync(ins)
        elif op == "fc11_tick":
            self._op_fc11_tick(ins)
        elif op == "metasprite_draw":
            self._op_metasprite_draw(ins)
        elif op == "ppu_tile_update_enqueue":
            self._op_ppu_tile_update_enqueue(ins)
        elif op == "ppu_tile_queue_tick":
            self._op_ppu_tile_queue_tick(ins)
        elif op == "ppu_patch_queue_tick":
            self._op_ppu_patch_queue_tick(ins)
        elif op == "vblank_wait_tick":
            self._op_vblank_wait_tick(ins)
        elif op == "load_complete_slot_init":
            self._op_load_complete_slot_init(ins)
        elif op == "death_respawn_tick":
            self._op_death_respawn_tick(ins)
        else:
            raise GameIrRuntimeError(f"unknown Game IR op {op!r}")

    # -- domain ops ----------------------------------------------------
    def _op_scroll_stream(self, ins: dict[str, Any]) -> None:
        pending = self.get(ins["pending"])
        ring_col = self.get(ins["ring_col"])
        map_col = self.get(ins["map_col"])
        fine = self.get(ins["fine"])
        width_blocks = self.get(ins["width_blocks"])
        pending, ring_col, map_col, fine, boundary = self._scroll_apply(
            pending, ring_col, map_col, fine, width_blocks,
            int(ins["column_fine_mask"]), int(ins["left_boundary_fine_mask"]),
            int(ins["left_limit_map_col"]),
        )
        self.set(ins["pending"], pending)
        self.set(ins["ring_col"], ring_col)
        self.set(ins["map_col"], map_col)
        self.set(ins["fine"], fine)
        self.set(ins["boundary"], boundary)

    def _op_collision_pixel(self, ins: dict[str, Any]) -> None:
        map_id = ins["collision_map"]
        if map_id == SCENE_COLLISION_SENTINEL:
            map_id = self._require_scene()["collision_map_ref"]
        tm = self.res.collision_map(map_id)
        x = self.value(ins["x"]) & 0xFF
        y = self.value(ins["y"]) & 0xFF
        left = (self.get(ins["scroll_left"]) | (self.get(ins["scroll_left_hi"]) << 8)) & 0xFFFF
        if y >= 0xC0:
            self.set(ins["result"], 0)
            return
        wx = left + x
        tx = wx >> 3
        ty = y >> 3
        if tx < 0 or tx >= tm.width or ty < 0 or ty >= tm.height:
            # Original $DF48 reads the 9-column screen map; out-of-range is not exercised in the slice.
            self._emit({"type": "collision.out_of_range", "world_x": wx, "y": y})
            self.set(ins["result"], 0)
            return
        solid = tm.collision[ty * tm.width + tx]
        self.set(ins["result"], 1 if solid else 0)

    def _meter_add_core(self, *, amount: int, value_var: str, display_var: str, timer_var: str,
                        mode_var: str, clear_vars: list[str], sound_id: int, hud_refresh_event: str,
                        decor_state_var: str | None = None, decor_state_on_increment: int = 0,
                        sound_target_var: str | None = None, dialog_mode_var: str | None = None,
                        retry_counter_var: str | None = None, retry_gate_var: str | None = None,
                        retry_gate_value: int | None = None) -> None:
        if self.get(mode_var) != 0:
            return
        amt = s8(amount & 0xFF)
        val = s8(self.get(value_var))
        total = amt + val
        tick_ins = {"value": value_var, "display": display_var, "timer": timer_var, "mode": mode_var,
                    "sound_id": sound_id, "hud_refresh_event": hud_refresh_event}
        if dialog_mode_var is not None:
            tick_ins["dialog_mode_var"] = dialog_mode_var
        if sound_target_var is not None:
            tick_ins["sound_target_var"] = sound_target_var
        if decor_state_var is not None:
            tick_ins["decor_state_var"] = decor_state_var
            tick_ins["decor_state_on_increment"] = decor_state_on_increment
        if amt >= 0:
            if total < 0:
                total = 0x60
        else:
            if total < 0:
                self.set(value_var, 0)
                self.set(timer_var, 0x64)
                self._op_meter_tick(tick_ins)
                return
        if total >= 0x60:
            self.set(mode_var, 1)
            if (retry_counter_var is not None and retry_gate_var is not None
                    and self.get(retry_gate_var) == int(retry_gate_value if retry_gate_value is not None else 0x80)):
                self.set(retry_counter_var, (self.get(retry_counter_var) + 1) & 0x07)
            for cv in clear_vars:
                self.set(cv, 0)
            total = 0x5F
        self.set(value_var, total & 0xFF)
        self.set(timer_var, 0x64)
        # $F2CD tail-calls $F374; only the meter state transition is modelled here.
        self._op_meter_tick(tick_ins)

    def _op_meter_add(self, ins: dict[str, Any]) -> None:
        w = int(ins["width"])
        if w != 8:
            raise GameIrRuntimeError("meter_add supports width 8 only")
        self._meter_add_core(amount=self.value(ins["amount"]), value_var=ins["value"],
                             display_var=ins["display"], timer_var=ins["timer"], mode_var=ins["mode"],
                             clear_vars=list(ins.get("clear_vars", [])), sound_id=int(ins["sound_id"]),
                             hud_refresh_event=ins.get("hud_refresh_event", "hud.refresh"),
                             decor_state_var=ins.get("decor_state_var"),
                             decor_state_on_increment=int(ins.get("decor_state_on_increment", 0)),
                             sound_target_var=ins.get("sound_target_var"),
                             dialog_mode_var=ins.get("dialog_mode_var"),
                             retry_counter_var=ins.get("retry_counter_var"),
                             retry_gate_var=ins.get("retry_gate_var"),
                             retry_gate_value=ins.get("retry_gate_value"))

    def _op_meter_tick(self, ins: dict[str, Any]) -> None:
        if ins.get("dialog_mode_var") is not None and self.get(ins["dialog_mode_var"]) != 0:
            return
        value = self.get(ins["value"])
        display = self.get(ins["display"])
        timer = self.get(ins["timer"])
        mode = self.get(ins["mode"])
        if timer != 0:
            timer = (timer - 1) & 0xFF
            if timer == 0:
                if mode == 0:
                    self._emit({"type": "emit", "event": ins["hud_refresh_event"], "values": {}})
                else:
                    timer = 0x64
        if display != value:
            if display > value:
                display = (display - 1) & 0xFF
            else:
                display = (display + 1) & 0xFF
                if ins.get("decor_state_var") is not None:
                    # $F3A0: LDA #$08; STA $B5 on every display increment.
                    self.set(ins["decor_state_var"], int(ins.get("decor_state_on_increment", 0)))
                sfx = int(ins["sound_id"]) & 0xFF
                if ins.get("sound_target_var") is not None:
                    # $F3A6 JSR $F98D writes $03D5 (last requested SFX id)
                    self.set(ins["sound_target_var"], sfx)
                self._audio_f98d(sfx)
                self._emit({"type": "sound", "channel": "sfx", "sfx_id": sfx, "resource": None})
            timer = (timer + 1) & 0xFF
        self.set(ins["display"], display)
        self.set(ins["timer"], timer)

    # -- Phase 9 scene / object / inventory operations -----------------
    @staticmethod
    def _f81a_overlap(trigger_x: int, trigger_y: int, x_half_extent: int, y_extent: int,
                      world_x: int, screen_y: int) -> bool:
        # $F81A: trigger_y <= screen_y <= trigger_y + y_extent and
        # trigger_x - x_half_extent < world_x <= trigger_x + x_half_extent
        y = screen_y & 0xFF
        if not (trigger_y <= y <= trigger_y + y_extent):
            return False
        return (trigger_x - x_half_extent) < world_x <= (trigger_x + x_half_extent)

    def _op_scene_transition_check(self, ins: dict[str, Any]) -> None:
        sc = self._require_scene()
        world_x = self.get(ins["player_world_x_var"])
        screen_y = self.get(ins["player_screen_y_var"])
        self.set(ins["result_var"], 0)
        for tr in sc.get("scene_transitions", []):
            flag_var = tr.get("visited_flag_var")
            if flag_var is not None:
                if flag_var not in self.var_defs:
                    raise GameIrRuntimeError(f"transition {tr.get('id')}: undefined visited_flag_var {flag_var}")
                if self.get(flag_var) == 0:
                    continue
            elif int(tr.get("visited_flag_index", 0)) != 255:
                raise GameIrRuntimeError(f"transition {tr.get('id')}: missing visited flag condition")
            if not self._f81a_overlap(int(tr["trigger_x"]), int(tr["trigger_y"]),
                                      int(tr["trigger_x_half_extent"]), int(tr["trigger_y_extent"]),
                                      world_x, screen_y):
                continue
            self.set(ins["result_var"], 1)
            self.set(ins["out_target_room_var"], int(tr["target_room"]))
            self.set(ins["out_spawn_x_var"], int(tr["spawn_world_x"]))
            self.set(ins["out_spawn_y_var"], int(tr["spawn_screen_y"]))
            self.set(ins["out_transition_index_var"], int(tr["transition_index"]))
            return

    def _op_scene_load_begin(self, ins: dict[str, Any]) -> None:
        sc = self._require_scene()
        cfg = self._scene_load_cfg(sc)
        self.set(ins["loading_var"], 1)
        self.set(ins["ticks_left_var"], int(cfg["ticks"]) & 0xFF)

    def _op_scene_load_tick(self, ins: dict[str, Any]) -> None:
        left = self.get(ins["ticks_left_var"])
        sc = self._require_scene()
        cfg = self._scene_load_cfg(sc)
        if left == 0:
            self.set(ins["result_var"], 0)
            return
        total = int(cfg["ticks"])
        if ins.get("short_load_var") is not None and self.get(ins["short_load_var"]) != 0:
            total -= 1
        if total <= 0:
            self.set(ins["result_var"], 0)
            return
        step = (total - left + 1) & 0xFF
        self.set(ins["ticks_left_var"], (left - 1) & 0xFF)
        self.set(ins["result_var"], step)

    def _op_scene_load_apply_header(self, ins: dict[str, Any]) -> None:
        sc = self._require_scene()
        cfg = self._scene_load_cfg(sc)
        start = int(cfg["start_coord"])
        if ins.get("adjust_world_x"):
            # $C51A-$C54B: saved = world_x + old room start_coord; if spawn_adjust_flag == 0
            # world_x = saved - new room start_coord.
            old_start = self.get(ins["start_lo_var"]) | (self.get(ins["start_hi_var"]) << 8)
            world_x = self.get(ins["world_x_var"])
            flag = self.get(ins["spawn_adjust_flag_var"])
            saved = (world_x + old_start) & 0xFFFF
            if flag == 0:
                self.set(ins["world_x_var"], (saved - start) & 0xFFFF)
        self.set(ins["width_var"], int(cfg["width_blocks"]))
        self.set(ins["start_lo_var"], start & 0xFF)
        self.set(ins["start_hi_var"], (start >> 8) & 0xFF)
        self.set(ins["spawn_adjust_flag_var"], 0)
        self.set(ins["script_start_var"], int(cfg["script_table_start_index"]) & 0xFF)
        self.set(ins["script_end_var"], int(cfg["script_table_end_index"]) & 0xFF)
        # C500 sets $4F=0x20 and $11=0 before the 32-column stream loop.
        self.set(ins["ring_col_var"], int(cfg["ring_init"]) & 0xFF)
        self.set(ins["fine_var"], 0)

    def _op_scene_load_finalize_scroll(self, ins: dict[str, Any]) -> None:
        sc = self._require_scene()
        cfg = self._scene_load_cfg(sc)
        width = self.get(ins["width_blocks_var"])
        world_x = self.get(ins["world_x_var"])
        stream_columns = int(cfg["stream_columns"])
        adjust_iterations = int(cfg["adjust_iterations"])
        col_mask = int(cfg["column_fine_mask"])
        left_mask = int(cfg["left_boundary_fine_mask"])
        left_limit = int(cfg["left_limit_map_col"])
        ring = int(cfg["ring_init"]) & 0xFF
        fine = 0
        # $C500: A = low byte of (world_x >> 5); if 4 <= A < 132 then
        # map_col = (A + 4) if (A + 4) < width else width, then - 8; else 0.
        a = (world_x >> 5) & 0xFF
        if 4 <= a <= 131:
            b = (a + 4) & 0xFF
            val = b if b < width else width
            map_col = (val - 8) & 0xFF
        else:
            map_col = 0
        # 32-column streaming loop increments $4E every fourth column.
        for i in range(1, stream_columns + 1):
            if (i & 3) == 0:
                map_col = (map_col + 1) & 0xFF
        # 32-iteration centering loop: $8624 -> $8726 -> $C9C4.
        left = 0
        screen_x = 0
        boundary = 0
        for _ in range(adjust_iterations):
            left = ((((map_col - 8) * 4) + (ring & 3)) * 8 + (fine & 7)) & 0xFFFF
            screen_x = (world_x - left) & 0xFF
            if screen_x == 0x80:
                delta = 0
            elif screen_x < 0x80:
                delta = -1 if screen_x == 0x7F else -2
            else:
                delta = 1 if screen_x == 0x81 else 2
            screen_x = (screen_x - delta) & 0xFF
            _, ring, map_col, fine, boundary = self._scroll_apply(
                delta & 0xFF, ring, map_col, fine, width, col_mask, left_mask, left_limit)
        left = ((((map_col - 8) * 4) + (ring & 3)) * 8 + (fine & 7)) & 0xFFFF
        self.set(ins["map_col_var"], map_col)
        self.set(ins["ring_col_var"], ring)
        self.set(ins["fine_var"], fine)
        self.set(ins["pending_var"], 0)
        self.set(ins["boundary_var"], boundary & 0xFF)
        self.set(ins["left_x_var"], left & 0xFF)
        self.set(ins["left_x_hi_var"], (left >> 8) & 0xFF)
        self.set(ins["screen_x_var"], screen_x)
        self.set(ins["screen_x_prev_var"], screen_x)

    def _op_scene_load_save_reset(self, ins: dict[str, Any]) -> None:
        sc = self._require_scene()
        cfg = self._scene_load_cfg(sc)
        world_x = self.get(ins["world_x_var"])
        self.set(ins["saved_world_x_lo_var"], world_x & 0xFF)
        self.set(ins["saved_world_x_hi_var"], (world_x >> 8) & 0xFF)
        self.set(ins["saved_screen_y_var"], self.get(ins["screen_y_var"]))
        for v, val in zip(ins["queue_a_vars"], cfg["queue_reset_a"]):
            self.set(v, int(val))
        if ins.get("reset_queue_b", True):
            for v, val in zip(ins["queue_b_vars"], cfg["queue_reset_b"]):
                self.set(v, int(val))

    def _op_scene_load_ready(self, ins: dict[str, Any]) -> None:
        self.set(ins["loading_var"], 0)
        self.set(ins["ready_var"], 1)
        if ins.get("audio_pause_var") is not None:
            self.set(ins["audio_pause_var"], 0)
        was_short = ins.get("short_load_var") is not None and self.get(ins["short_load_var"]) != 0
        if ins.get("short_load_var") is not None:
            self.set(ins["short_load_var"], 0)
        was_exit = False
        if ins.get("exit_load_var") is not None:
            was_exit = self.get(ins["exit_load_var"]) != 0
            self.set(ins["exit_load_var"], 0)
        if (was_short or was_exit) and ins.get("exit_resume_var") is not None:
            # After an exit-list load the first frame resumes inside the interrupted
            # player_update: the main loop continues with hidden secrets, T02, decor
            # and the auxiliary script stream, but skips sample/frame/scroll/player_update.
            self.set(ins["exit_resume_var"], 1)

    def _op_inventory_queue_tick(self, ins: dict[str, Any]) -> None:
        timers = ins["timers"]
        a = ins["slots_a"]
        b = ins["slots_b"]
        guard = self.get(ins["guard_var"])
        for x in range(3, -1, -1):
            tv = self.get(timers[x])
            if tv == 0:
                continue
            tv = (tv + 1) & 0xFF
            if tv == 25:
                tv = 0
                if x != 3:
                    self.set(a[x + 1], self.get(a[x]))
                    self.set(b[x + 1], self.get(b[x]))
                    self.set(a[x], 0)
                    self.set(b[x], 0)
                    check = guard if x == 2 else self.get(b[x + 2])
                    if check == 0:
                        self.set(timers[x + 1], 1)
            self.set(timers[x], tv)
        f2 = self.get(timers[0]) | self.get(timers[1]) | self.get(timers[2])
        self.set(ins["f2_var"], f2 & 0xFF)

    def _op_world_objects_tick(self, ins: dict[str, Any]) -> None:
        sc = self._require_scene()
        self.set(ins["result_var"], 0)
        px = self.get(ins["player_world_x_var"])
        py = self.get(ins["player_screen_y_var"])
        state = self.get(ins["anim_state_var"])
        idx = self.get(ins["anim_index_var"])
        raw = self.get(ins["input_raw_var"])
        if self.get(ins["timer0_var"]) != 0:
            return
        allowed = (state == 0x11 and idx == 0) or (3 <= state < 6 and (raw & 0x40) != 0)
        if not allowed:
            return
        for obj in sc.get("world_objects", []):
            inter = obj.get("interaction", {})
            if inter.get("kind") != "collectible":
                continue
            active_var = inter["active_var"]
            if self.get(active_var) == 0:
                continue
            obj_x = int(obj["world_x"])
            obj_y = int(obj["screen_y"])
            dx = (obj_x - px + 0x18) & 0xFFFF
            dy = (obj_y - py) & 0xFF
            if not (dx < 0x20 and dy >= 0xE0):
                continue
            # pickup: F2B0 + 8BA8 branch
            self.set(active_var, 0)
            self.set(ins["queue_a0_var"], int(obj["object_index"]))
            self.set(ins["queue_b0_var"], int(obj["record_index"]))
            self.set(ins["timer0_var"], 1)
            self.set(ins["f2_var"], 1)
            self._emit({"type": "emit", "event": "object.picked_up",
                        "values": {"object_index": int(obj["object_index"]),
                                   "record_index": int(obj["record_index"])}})
            sfx_id = int(inter.get("pickup_sfx_id", 12))
            res_id = inter.get("pickup_sfx_resource")
            if res_id is not None:
                self._emit_sound(sfx_id, res_id, target_var=ins["last_sfx_var"])
            else:
                self._emit_sound(sfx_id, None, target_var=ins["last_sfx_var"])
            self.set(ins["result_var"], 1)
            return

    def _op_item_use_attempt(self, ins: dict[str, Any]) -> None:
        if ins.get("use_handler_descriptors"):
            self._op_item_use_attempt_handlers(ins)
            return
        sc = self._require_scene()
        self.set(ins["result_var"], 0)
        room_id = self.get(ins["room_id_var"])
        world_x = self.get(ins["player_world_x_var"])
        screen_y = self.get(ins["player_screen_y_var"])
        transitions = {tr["id"]: tr for tr in sc.get("scene_transitions", [])}
        if ins.get("dispatch_unmatched"):
            # v0.13: original $8BC0 dispatch runs for ANY item in the active inventory slot:
            # SFX 12, timers $95-$98=1, F2=1, thrown-item display slot; then the record's handler runs.
            active = self.get(ins["inventory_record_var"])
            if active == 0:
                return
            self._emit_sound(int(ins.get("dispatch_sfx_id", 12)), ins.get("dispatch_sfx_resource", "audio.sfx_12"),
                             target_var=ins["last_sfx_var"])
            for tv in ins["dispatch_timers_vars"]:
                self.set(tv, 1)
            self.set(ins["dispatch_f2_var"], 1)
            for rule in sc.get("item_use_rules", []):
                if int(rule["source_room"]) != room_id or active != int(rule["required_record_index"]):
                    continue
                hk = rule.get("handler_kind")
                if hk == "room_table_item_handler":
                    ty = self.get(rule["trigger_y_var"]) & 0xFF
                    if not self._f81a_overlap(int(rule["trigger_x"]), ty, int(rule["half_x"]), int(rule["y_extent"]), world_x, screen_y):
                        continue
                    self.set(rule["set_flag_var"], int(rule["set_flag_value"]))
                    for cv in rule.get("clear_queue_vars", []):
                        self.set(cv, 0)
                elif hk == "hitbox_room_action":
                    if not self._f84c_overlap(int(rule["trigger_x"]), int(rule["half_x"]),
                                              int(rule["center_y"]), int(rule["half_y"]), world_x, screen_y):
                        continue
                    for sv in rule.get("set_vars", []):
                        self.set(sv["var"], int(sv["value"]))
                else:
                    tr = transitions.get(rule["transition_id"])
                    if tr is None:
                        raise GameIrRuntimeError(f"item rule {rule['id']}: unknown transition {rule['transition_id']}")
                    if not self._f81a_overlap(int(tr["trigger_x"]), int(tr["trigger_y"]),
                                              int(tr["trigger_x_half_extent"]), int(tr["trigger_y_extent"]), world_x, screen_y):
                        continue
                    self.set(rule["visited_flag_var"], int(rule["visited_flag_value"]))
                    for cv in rule.get("clear_queue_vars", []):
                        self.set(cv, 0)
                self._emit({"type": "emit", "event": "item.used",
                            "values": {"rule_room": room_id, "record_index": active,
                                       "rule_id": rule["id"], "handler_kind": hk or "scripted_transition"}})
                score_var = rule["score_var"]; amt = int(rule["score_add"]); digits = int(rule["score_digits"])
                new = (self.get(score_var) + amt) % (10 ** digits)
                self.set(score_var, new)
                self._emit({"type": "score", "amount": amt, "score": new})
                self.set(ins["result_var"], 1)
                return
            self._emit({"type": "emit", "event": "item.used",
                        "values": {"rule_room": room_id, "record_index": active,
                                   "rule_id": None, "handler_kind": "no_room_effect_or_unmodeled"}})
            self.set(ins["result_var"], 1)
            return
        for rule in sc.get("item_use_rules", []):
            if int(rule["source_room"]) != room_id:
                continue
            if self.get(rule["inventory_record_var"]) != int(rule["required_record_index"]):
                continue
            if rule.get("handler_kind") == "room_table_item_handler":
                ty = self.get(rule["trigger_y_var"]) & 0xFF
                if not self._f81a_overlap(int(rule["trigger_x"]), ty, int(rule["half_x"]), int(rule["y_extent"]), world_x, screen_y):
                    continue
                sfx_id = int(rule["sfx_id"])
                self._emit_sound(sfx_id, rule["sfx_resource"], target_var=ins["last_sfx_var"])
                self.set(rule["set_flag_var"], int(rule["set_flag_value"]))
                for tv in rule["timers_vars"]:
                    self.set(tv, 1)
                self.set(rule["f2_var"], 1)
                for cv in rule.get("clear_queue_vars", []):
                    self.set(cv, 0)
                self._emit({"type": "emit", "event": "item.used",
                            "values": {"rule_room": int(rule["source_room"]),
                                       "record_index": int(rule["required_record_index"]),
                                       "handler_kind": "room_table_item_handler"}})
                score_var = rule["score_var"]
                amt = int(rule["score_add"])
                digits = int(rule["score_digits"])
                new = (self.get(score_var) + amt) % (10 ** digits)
                self.set(score_var, new)
                self._emit({"type": "score", "amount": amt, "score": new})
                self.set(ins["result_var"], 1)
                return
            if rule.get("handler_kind") == "hitbox_room_action":
                if not self._f84c_overlap(int(rule["trigger_x"]), int(rule["half_x"]),
                                          int(rule["center_y"]), int(rule["half_y"]), world_x, screen_y):
                    continue
                sfx_id = int(rule["sfx_id"])
                self._emit_sound(sfx_id, rule["sfx_resource"], target_var=ins["last_sfx_var"])
                for tv in rule["timers_vars"]:
                    self.set(tv, 1)
                self.set(rule["f2_var"], 1)
                for sv in rule.get("set_vars", []):
                    self.set(sv["var"], int(sv["value"]))
                self._emit({"type": "emit", "event": "item.used",
                            "values": {"rule_room": int(rule["source_room"]),
                                       "record_index": int(rule["required_record_index"]),
                                       "handler_kind": "hitbox_room_action"}})
                score_var = rule["score_var"]
                amt = int(rule["score_add"])
                digits = int(rule["score_digits"])
                new = (self.get(score_var) + amt) % (10 ** digits)
                self.set(score_var, new)
                self._emit({"type": "score", "amount": amt, "score": new})
                self.set(ins["result_var"], 1)
                return
            tr = transitions.get(rule["transition_id"])
            if tr is None:
                raise GameIrRuntimeError(f"item rule {rule['id']}: unknown transition {rule['transition_id']}")
            if not self._f81a_overlap(int(tr["trigger_x"]), int(tr["trigger_y"]),
                                      int(tr["trigger_x_half_extent"]), int(tr["trigger_y_extent"]),
                                      world_x, screen_y):
                continue
            sfx_id = int(rule["sfx_id"])
            self._emit_sound(sfx_id, rule["sfx_resource"], target_var=ins["last_sfx_var"])
            self.set(rule["visited_flag_var"], int(rule["visited_flag_value"]))
            for tv in rule["timers_vars"]:
                self.set(tv, 1)
            self.set(rule["f2_var"], 1)
            for cv in rule["clear_queue_vars"]:
                self.set(cv, 0)
            self._emit({"type": "emit", "event": "item.used",
                        "values": {"rule_room": int(rule["source_room"]),
                                   "record_index": int(rule["required_record_index"]),
                                   "flag_index": int(tr["visited_flag_index"])}})
            # $D3F4(A=2,Y=3) decimal score add
            score_var = rule["score_var"]
            amt = int(rule["score_add"])
            digits = int(rule["score_digits"])
            new = (self.get(score_var) + amt) % (10 ** digits)
            self.set(score_var, new)
            self._emit({"type": "score", "amount": amt, "score": new})
            self.set(ins["result_var"], 1)
            return

    def _item_clear_display_slot(self, ins: dict[str, Any], active: int, offset: int) -> None:
        disp = list(ins.get("display_slot_vars", []))
        compact = list(ins.get("compact_vars", []))
        if offset + 2 < len(disp):
            self.set(disp[offset + 2], 0)
        if active * 5 + 3 < len(compact):
            self.set(compact[active * 5 + 3], 0)
        self._emit({"type": "emit", "event": "item.display_slot_cleared",
                    "values": {"record": active, "slot_offset": offset}})

    def _item_enqueue_tile(self, ins: dict[str, Any], tile: int, x: int, y: int) -> None:
        if not hasattr(self, "ppu_queue"):
            self.ppu_queue = []
        self.ppu_queue.append({"tile": int(tile) & 0xFF, "x": int(x) & 0xFF, "y": int(y) & 0xFF})
        if ins.get("ppu_queue_count_var"):
            self.set(ins["ppu_queue_count_var"], len(self.ppu_queue) & 0xFF)
        self._emit({"type": "emit", "event": "ppu.tile_update_enqueued",
                    "values": {"tile": int(tile) & 0xFF, "x": int(x) & 0xFF, "y": int(y) & 0xFF}})

    def _item_score_add(self, ins: dict[str, Any], rule_or_handler: dict[str, Any], amount: int) -> None:
        score_var = ins["score_var"]
        cur = self.get(score_var)
        new = (cur + int(amount)) % 10000
        self.set(score_var, new)
        self._emit({"type": "score", "amount": int(amount), "score": new})

    def _item_hitbox(self, hb: dict[str, Any], px: int, py: int) -> bool:
        if hb["kind"] == "f84c":
            return self._f84c_overlap(int(hb["center_x"]), int(hb["half_x"]), int(hb["center_y"]),
                                      int(hb["half_y"]), px, py)
        return self._f81a_overlap(int(hb["center_x"]), int(hb["center_y"]), int(hb["half_x"]),
                                  int(hb["half_y"]), px, py)

    def _item_guards_pass(self, desc: dict[str, Any], room: int, px: int) -> bool:
        if desc.get("required_room") is not None and room != int(desc["required_room"]):
            return False
        if desc.get("required_rooms") and room not in [int(x) for x in desc["required_rooms"]]:
            return False
        for gv in desc.get("guard_vars", []):
            v = gv["var"]
            if v not in self.var_defs:
                return False
            val = self.get(v)
            op = gv["op"]
            exp = int(gv["value"])
            if op == "eq" and val != exp: return False
            if op == "ne" and val == exp: return False
            if op == "lt" and not (val < exp): return False
            if op == "ge" and not (val >= exp): return False
        rx = desc.get("world_x_range")
        if rx is not None:
            if not (int(rx["min"]) <= px < int(rx["max_exclusive"])):
                return False
        return True

    def _item_apply_effects(self, desc: dict[str, Any], ins: dict[str, Any], active: int,
                            offset: int, px: int, py: int, rec_tab: list[int], base: int) -> None:
        if desc.get("clear_display_slot"):
            self._item_clear_display_slot(ins, active, offset)
        for sv in desc.get("set_vars", []):
            if sv["var"] in self.var_defs:
                self.set(sv["var"], int(sv["value"]) & 0xFF)
        for iv in desc.get("inc_vars", []):
            if iv in self.var_defs:
                self.set(iv, (self.get(iv) + 1) & 0xFF)
        for u in desc.get("deferred_tile_updates", []):
            self._item_enqueue_tile(ins, u["tile"], u["x"], u["y"])
        if desc.get("table_tile_updates") == "door_transition_table" and "door_table" in ins:
            door = self.res.table_values(ins["door_table"])
            entry_idx = rec_tab[base + 9] & 0xFF
            eb = (entry_idx + 1) * 13
            if eb + 13 <= len(door):
                self._item_enqueue_tile(ins, door[eb + 11], door[eb + 9], door[eb + 10])
                self._item_enqueue_tile(ins, door[eb + 12], door[eb + 9], (door[eb + 10] + 1) & 0xFF)
        if desc.get("visited_flag_index") is not None and desc.get("record_table_byte9"):
            idx = rec_tab[base + 9] & 0xFF
            flags = ins.get("visited_flag_vars", [])
            if idx < len(flags):
                self.set(flags[idx], 1)
        if desc.get("score_add"):
            self._item_score_add(ins, desc, int(desc["score_add"]))
        sfx_id = desc.get("sfx_id")
        if sfx_id is not None:
            self._emit_sound(int(sfx_id), desc.get("sfx_resource"), target_var=ins.get("last_sfx_var"))
        slot_scan = desc.get("slot_scan")
        if slot_scan is not None:
            disp = list(ins.get("display_slot_vars", []))
            for rec in slot_scan.get("record_filter", []):
                for slot in range(min(10, len(disp) // 5)):
                    if self.get(disp[slot * 5 + 4]) == int(rec) and self.get(disp[slot * 5 + 2]) != 0:
                        self.set(disp[slot * 5 + 2], int(slot_scan["display_y_set"]) & 0xFF)
                        break
        ar = desc.get("anim_request")
        if ar is not None and "tmp.arg_state" in self.var_defs and "request_animation_state" in self.procedures:
            self.set("tmp.arg_state", int(ar) & 0xFF)
            self._invoke_proc("request_animation_state")
        if desc.get("inc_anim_index") and "player.anim_index" in self.var_defs:
            self.set("player.anim_index", (self.get("player.anim_index") + 1) & 0xFF)
        if desc.get("song_request") is not None:
            self._emit({"type": "music", "event": "music.request", "music_id": int(desc["song_request"]), "resource": None})

    def _run_item_handler(self, desc: dict[str, Any], ins: dict[str, Any], active: int, room: int,
                          px: int, py: int, rec_tab: list[int], base: int) -> tuple[bool, bool]:
        kind = desc["kind"]
        offset = self.get(ins["display_slot_offset_var"]) if ins.get("display_slot_offset_var") and ins["display_slot_offset_var"] in self.var_defs else (self.get(ins["queue_a3_var"]) * 5) & 0xFF
        if kind in ("noop", "dispatch_guard_stub"):
            return False, False
        if kind == "door_transition_handler":
            door = self.res.table_values(ins["door_table"])
            idx = rec_tab[base + 9] & 0xFF
            eb = (idx + 1) * 13
            if eb + 13 > len(door):
                return False, True
            if int(door[eb + 3]) != room:
                return False, True
            tx = int(door[eb]) | (int(door[eb + 1]) << 8)
            if not self._f81a_overlap(tx, int(door[eb + 2]), 9, 26, px, py):
                return False, False
            self._item_apply_effects(desc, ins, active, offset, px, py, rec_tab, base)
            return True, False
        if kind == "lift_table_handler":
            lift = self.res.table_values(ins["lift_table"])
            idx = rec_tab[base + 9] & 0xFF
            eb = idx * 6
            if eb + 6 > len(lift):
                return False, True
            if int(lift[eb]) != room:
                return False, True
            tx = int(lift[eb + 1]) | (int(lift[eb + 2]) << 8)
            ty = self.get(ins["trigger_y_var"]) if ins.get("trigger_y_var") else 0
            if not self._f81a_overlap(tx, ty, 9, 26, px, py):
                return False, False
            flags = ins.get("lift_flag_vars", [])
            if idx < len(flags) and flags[idx] in self.var_defs:
                self.set(flags[idx], 1)
            self._item_apply_effects(desc, ins, active, offset, px, py, rec_tab, base)
            return True, False
        if kind == "cymbals_handler":
            for sid in desc.get("dispatch_sfx_chain", []):
                self._emit_sound(int(sid), None, target_var=ins.get("last_sfx_var"))
            if not self._item_guards_pass(desc, room, px):
                return False, True
            self._item_apply_effects(desc, ins, active, offset, px, py, rec_tab, base)
            return True, False
        # generic guarded handlers (hitbox_room_action, slot_scan_handler, room_animation_effect,
        # sliding_tile_effect, flag_room_action, scripted_room_gate, world_x_flag_handler)
        if not self._item_guards_pass(desc, room, px):
            return False, True
        hb = desc.get("hitbox")
        if hb is not None:
            if desc.get("hitbox_source", "static") != "static":
                hv = desc.get("hitbox_vars")
                if hv and all(v in self.var_defs for v in (hv["center_x_lo_var"], hv["center_x_hi_var"], hv["center_y_var"])):
                    cx = self.get(hv["center_x_lo_var"]) | (self.get(hv["center_x_hi_var"]) << 8)
                    cy = self.get(hv["center_y_var"])
                    hit = self._f84c_overlap(cx, int(hv["half_x"]), cy, int(hv["half_y"]), px, py)
                else:
                    return False, True
            else:
                hit = self._item_hitbox(hb, px, py)
                if not hit and desc.get("alt_hitbox") is not None:
                    hit = self._item_hitbox(desc["alt_hitbox"], px, py)
            if not hit:
                return False, False
        self._item_apply_effects(desc, ins, active, offset, px, py, rec_tab, base)
        return True, False

    def _op_item_use_attempt_handlers(self, ins: dict[str, Any]) -> None:
        """$8BC0-$8C2C generic dispatch with record->handler table and handler descriptors."""
        self.set(ins["result_var"], 0)
        room = self.get(ins["room_id_var"]) & 0xFF
        px = self.get(ins["player_world_x_var"]) & 0xFFFF
        py = self.get(ins["player_screen_y_var"]) & 0xFF
        active = self.get(ins["inventory_record_var"]) & 0xFF
        if active == 0:
            return
        rec_tab = self.res.table_values(ins["record_table"])
        base = active * 10
        if base + 10 > len(rec_tab):
            raise GameIrRuntimeError(f"item use: record {active} outside T13 record table")
        # optional $A199 rope presence note (no observable effect unless the rope auto table matches)
        self._emit_sound(int(ins.get("dispatch_sfx_id", 12)), ins.get("dispatch_sfx_resource", "audio.sfx_12"),
                         target_var=ins.get("last_sfx_var"))
        for tv in ins.get("dispatch_timers_vars", []):
            self.set(tv, 1)
        self.set(ins["dispatch_f2_var"], 1)
        compact = list(ins.get("compact_vars", []))
        disp = list(ins.get("display_slot_vars", []))
        a3 = self.get(ins["queue_a3_var"]) & 0xFF
        offset = (a3 * 5) & 0xFF
        wx_lo = px & 0xFF
        wx_hi = (px >> 8) & 0xFF
        x_lo = (wx_lo - 8) & 0xFF
        borrow = 1 if wx_lo < 8 else 0
        x_hi = (wx_hi - borrow) & 0xFF
        y = (py - 0x11) & 0xFF
        compact4 = self.get(compact[active * 5 + 4]) if compact else 0
        if offset + 5 <= len(disp):
            self.set(disp[offset + 0], x_lo)
            self.set(disp[offset + 1], x_hi)
            self.set(disp[offset + 2], y)
            self.set(disp[offset + 3], compact4)
            self.set(disp[offset + 4], active)
        if compact:
            self.set(compact[active * 5 + 0], room)
            self.set(compact[active * 5 + 1], x_lo)
            self.set(compact[active * 5 + 2], x_hi)
            self.set(compact[active * 5 + 3], y)
        if ins.get("display_slot_offset_var") and ins["display_slot_offset_var"] in self.var_defs:
            self.set(ins["display_slot_offset_var"], offset)
        handler_index = rec_tab[base + 6] & 0xFF
        desc = self._phase14_item_use_handler(handler_index)
        self._emit({"type": "emit", "event": "item.dispatch",
                    "values": {"record": active, "handler_index": handler_index,
                               "room": room, "slot_offset": offset}})
        hit, guarded = self._run_item_handler(desc, ins, active, room, px, py, rec_tab, base)
        self._emit({"type": "emit", "event": "item.handler_result",
                    "values": {"record": active, "handler_index": handler_index,
                               "hit": 1 if hit else 0, "guarded": 1 if guarded else 0}})
        self._emit({"type": "emit", "event": "item.used",
                    "values": {"rule_room": room, "record_index": active, "handler_kind": desc["kind"]}})
        self.set(ins["result_var"], 1)

    # -- Phase 10 RNG / T02 / ambient / visit / audio ops ---------------
    def _rng_step(self, state_vars: list[str], result_var: str) -> int:
        """Original $FC9E 3-byte LFSR; returns the A-register result and updates the state."""
        a = self.get(state_vars[0])
        b = self.get(state_vars[1])
        c = self.get(state_vars[2])
        # LDA $0A; SEC; SBC #$01
        a1 = (a - 1) & 0xFF
        carry = 1 if a >= 1 else 0
        # EOR $0B; ROL A
        t = a1 ^ b
        a2 = ((t << 1) | carry) & 0xFF
        carry2 = (t >> 7) & 1
        # ROR $0C
        c2 = ((carry2 << 7) | (c >> 1)) & 0xFF
        carry3 = c & 1
        # STA $0A; EOR #$FF; ROL A
        u = (a2 ^ 0xFF)
        a3 = ((u << 1) | carry3) & 0xFF
        # EOR #$30; EOR $0B; STA $0B; EOR $0C; RTS
        b2 = (a3 ^ 0x30 ^ b) & 0xFF
        result = b2 ^ c2
        self.set(state_vars[0], a2)
        self.set(state_vars[1], b2)
        self.set(state_vars[2], c2)
        self.set(result_var, result)
        return result

    def _op_rng_step(self, ins: dict[str, Any]) -> None:
        self._rng_step(list(ins["state_vars"]), ins["result_var"])

    def _f84c_overlap(self, center_x: int, half_w: int, center_y: int, half_h: int,
                      player_world_x: int, player_feet_y: int) -> bool:
        """$F84C object/player overlap: center_y-half_h < feet <= center_y+half_h (8-bit)
        and 16-bit center_x-half_w < world_x <= center_x+half_w."""
        cy = center_y & 0xFF
        feet = player_feet_y & 0xFF
        ylo = (cy - half_h) & 0xFF
        if ylo >= feet:
            return False
        yhi = (cy + half_h) & 0xFF
        if yhi < feet:
            return False
        cx = center_x & 0xFFFF
        px = player_world_x & 0xFFFF
        xlo = (cx - half_w) & 0xFFFF
        if xlo >= px:
            return False
        xhi = (cx + half_w) & 0xFFFF
        return xhi >= px

    def _op_t02_handlers_tick(self, ins: dict[str, Any]) -> None:
        sc = self._require_scene()
        self.set(ins["result_var"], 0)
        px = self.get(ins["player_world_x_var"]) & 0xFFFF
        feet = self.get(ins["player_screen_y_var"]) & 0xFF
        left = (self.get(ins["left_x_var"]) | (self.get(ins["left_x_hi_var"]) << 8)) & 0xFFFF
        rng_vars = list(ins["rng_vars"])
        cursor_var = ins.get("oam_cursor_var")
        cursor = self.get(cursor_var) if cursor_var else None
        for h in sc.get("script_handlers", []):
            kind = h["kind"]
            stride = int(h["table_stride"])
            if kind == "overlap_toggle_object":
                tvals = self.res.table_values(h["table_resource"])
                base = int(h["table_entry_index"]) * stride
                if base + stride > len(tvals):
                    raise GameIrRuntimeError(f"handler {h['id']}: table entry out of range")
                wx = tvals[base] | (tvals[base + 1] << 8)
                sy = tvals[base + 2]
                flag_var = h["flag_word_var"]
                flag_mask = int(h["flag_mask"])
                if (self.get(flag_var) & flag_mask) == 0:
                    continue
                diff = (wx - left) & 0xFFFF
                hi = (diff >> 8) & 0xFF
                lo = diff & 0xFF
                if not (hi == 0 or (hi == 0xFF and lo >= 0xF8)):
                    continue
                if cursor_var:
                    cursor = self._d7dd_advance(cursor, lo, hi)
                    self.set(cursor_var, cursor)
                cx = (wx + int(h["overlap_x_offset"])) & 0xFFFF
                cy = (sy + int(h["overlap_y_offset"])) & 0xFF
                if self._f84c_overlap(cx, int(h["overlap_x_extent"]), cy, int(h["overlap_y_extent"]), px, feet):
                    new_flag = (self.get(flag_var) ^ flag_mask) & 0xFF
                    self.set(flag_var, new_flag)
                    self.set(h["trigger_pending_var"], 1)
                    ev = {"type": "emit", "event": "t02.object_triggered",
                          "values": {"entry_index": int(h["entry_index"]), "handler_index": int(h["handler_index"]),
                                     "parameter": int(h["parameter"]), "flag_word": new_flag}}
                    self._emit(ev)
                    self.set(ins["result_var"], 1)
            elif kind == "oscillating_meter_object":
                tvals = self.res.table_values(h["table_resource"])
                base = int(h["table_entry_index"]) * stride
                if base + stride > len(tvals):
                    raise GameIrRuntimeError(f"handler {h['id']}: table entry out of range")
                wx = tvals[base] | (tvals[base + 1] << 8)
                min_y = tvals[base + 2]
                max_y = tvals[base + 3]
                margin = int(h["visibility_margin"])
                diff = (wx - left) & 0xFFFF
                hi = (diff >> 8) & 0xFF
                lo = diff & 0xFF
                if not (hi == 0 or (hi == 0xFF and lo >= ((0x100 - margin) & 0xFF))):
                    continue
                cur = self.get(h["state_y_var"])
                d = self.get(h["state_dir_var"])
                if min_y >= cur:
                    cur, d = min_y, 0
                elif cur > max_y:
                    cur, d = max_y, 0
                if d == 0:
                    r = self._rng_step(rng_vars, ins["rng_result_var"])
                    if r < int(h["rng_trigger_max"]):
                        d = 1 if (((cur - 1) & 0xFF) < min_y) else 0xFF
                        cur = (cur + d) & 0xFF
                elif d in (0xFF, 1):
                    cur = (cur + d) & 0xFF
                else:
                    d = 0
                    r = self._rng_step(rng_vars, ins["rng_result_var"])
                    if r < int(h["rng_trigger_max"]):
                        d = 1 if (((cur - 1) & 0xFF) < min_y) else 0xFF
                        cur = (cur + d) & 0xFF
                self.set(h["state_y_var"], cur)
                self.set(h["state_dir_var"], d)
                if cursor_var:
                    chains = 0
                    x_tail = lo + 4
                    if x_tail <= 0xFF:
                        a = cur
                        step = int(h["draw_chain_y_offset"])
                        guard = 0
                        while True:
                            guard += 1
                            if guard > 64:
                                break
                            a = (a + step) & 0xFF
                            if a >= min_y:
                                chains += 1
                            else:
                                break
                        chains += 1
                    cursor = self._d7dd_advance(cursor, lo, hi)
                    for _ in range(chains):
                        cursor = self._d7bf_advance(cursor)
                    self.set(cursor_var, cursor)
                cx = (wx + int(h["overlap_x_offset"])) & 0xFFFF
                cy = (cur + int(h["overlap_y_offset"])) & 0xFF
                if (self.get(h["meter_value_var"]) == self.get(h["meter_display_var"])
                        and self._f84c_overlap(cx, int(h["overlap_x_half_width"]), cy,
                                               int(h["overlap_y_half_height"]), px, feet)):
                    self._meter_add_core(amount=int(h["meter_add"]), value_var=h["meter_value_var"],
                                         display_var=h["meter_display_var"], timer_var=ins["meter_timer_var"],
                                         mode_var=ins["meter_mode_var"], clear_vars=list(ins["meter_clear_vars"]),
                                         sound_id=int(ins["meter_sound_id"]),
                                         hud_refresh_event=ins["meter_hud_refresh_event"],
                                         decor_state_var=ins.get("decor_state_var"),
                                         decor_state_on_increment=int(ins.get("decor_state_on_increment", 0)),
                                         sound_target_var=ins.get("sound_target_var"),
                                                 dialog_mode_var=ins.get("dialog_mode_var"),
                                                 retry_counter_var=ins.get("retry_counter_var"),
                                                 retry_gate_var=ins.get("retry_gate_var"),
                                                 retry_gate_value=ins.get("retry_gate_value"))
                    self.set(ins["result_var"], 1)
            elif kind == "moving_meter_platform":
                tvals = self.res.table_values(h["table_resource"])
                base = int(h["table_entry_index"]) * stride
                if base + stride > len(tvals):
                    raise GameIrRuntimeError(f"handler {h['id']}: table entry out of range")
                x_min = tvals[base] | (tvals[base + 1] << 8)
                x_max = tvals[base + 2] | (tvals[base + 3] << 8)
                tab_y = tvals[base + 4]
                move_interval = tvals[base + 6]
                meter_amt = tvals[base + 7]
                xlo_var, xhi_var = h["state_x_lo_var"], h["state_x_hi_var"]
                dir_var, timer_var = h["state_dir_var"], h["state_timer_var"]
                cur_x = self.get(xlo_var) | (self.get(xhi_var) << 8)
                d = self.get(dir_var)
                tmr = self.get(timer_var)
                p_hi = (px >> 8) & 0xFF
                visible = True
                min_hi = (x_min >> 8) & 0xFF
                if min_hi != 0 and ((min_hi - 1) & 0xFF) > p_hi:
                    visible = False
                max_hi = (x_max >> 8) & 0xFF
                if ((max_hi + 1) & 0xFF) < p_hi:
                    visible = False
                if visible:
                    # $9734-$97DB update/movement state machine
                    tmr = (tmr + 1) & 0xFF
                    if tmr >= move_interval:
                        tmr = 0
                        if d == 1:
                            cur_x = (cur_x + 1) & 0xFFFF
                        elif d == 0xFF:
                            cur_x = (cur_x - 1) & 0xFFFF
                        else:
                            d = 1
                        if cur_x < x_min:
                            cur_x, d = x_min, 1
                        elif cur_x >= x_max:
                            cur_x, d = x_max, 0xFF
                    self.set(xlo_var, cur_x & 0xFF)
                    self.set(xhi_var, cur_x >> 8)
                    self.set(dir_var, d & 0xFF)
                    self.set(timer_var, tmr & 0xFF)
                    diff = (cur_x - left) & 0xFFFF
                    hi = (diff >> 8) & 0xFF
                    lo = diff & 0xFF
                    # $97F5-$97FC: high byte + 1 < 3 (0, 1, $FF wrap accepted)
                    in_range = (((hi + 1) & 0xFF) < 3) or hi == 0xFF
                    if in_range and cursor_var:
                        cursor = self._d8d8_advance(cursor, lo, hi)
                        self.set(cursor_var, cursor)
                    if (hi == 0 and self.get(h["meter_value_var"]) == self.get(h["meter_display_var"])
                            and self._f81a_overlap((cur_x + 8) & 0xFFFF, (tab_y + 8) & 0xFF, 9, 26, px, feet)):
                        self._meter_add_core(amount=int(meter_amt), value_var=h["meter_value_var"],
                                             display_var=h["meter_display_var"], timer_var=ins["meter_timer_var"],
                                             mode_var=ins["meter_mode_var"], clear_vars=list(ins["meter_clear_vars"]),
                                             sound_id=int(ins["meter_sound_id"]),
                                             hud_refresh_event=ins["meter_hud_refresh_event"],
                                             decor_state_var=ins.get("decor_state_var"),
                                             decor_state_on_increment=int(ins.get("decor_state_on_increment", 0)),
                                             sound_target_var=ins.get("sound_target_var"),
                                                 dialog_mode_var=ins.get("dialog_mode_var"),
                                                 retry_counter_var=ins.get("retry_counter_var"),
                                                 retry_gate_var=ins.get("retry_gate_var"),
                                                 retry_gate_value=ins.get("retry_gate_value"))
                        self.set(ins["result_var"], 1)
            elif kind == "bouncing_meter_object":
                tvals = self.res.table_values(h["table_resource"])
                base = int(h["table_entry_index"]) * stride
                if base + stride > len(tvals):
                    raise GameIrRuntimeError(f"handler {h['id']}: table entry out of range")
                x_min = tvals[base] | (tvals[base + 1] << 8)
                x_max = tvals[base + 2] | (tvals[base + 3] << 8)
                y_min = tvals[base + 4]
                y_max = tvals[base + 5]
                sprite_attr = tvals[base + 6]
                xlo_var, xhi_var = h["state_x_lo_var"], h["state_x_hi_var"]
                y_var, rnd_var, cnt_var = h["state_y_var"], h["state_rnd_var"], h["state_counter_var"]
                p_hi = (px >> 8) & 0xFF
                visible = True
                min_hi = (x_min >> 8) & 0xFF
                if min_hi != 0:
                    if ((min_hi - 1) & 0xFF) != p_hi:
                        if ((x_max >> 8) + 1) & 0xFF < p_hi:
                            visible = False
                if not visible:
                    continue
                cur_x = self.get(xlo_var) | (self.get(xhi_var) << 8)
                cur_y = self.get(y_var)
                rnd = self.get(rnd_var)
                cnt = self.get(cnt_var)
                vec = self.res.table_values(h["vectors_table"])
                vlo = vec[0:4]; vhi = vec[4:8]; bounce = vec[8:24]
                if cur_x < x_min:
                    r = self._rng_step(rng_vars, ins["rng_result_var"]); rnd = r
                    cur_x = x_min
                if cur_x >= x_max:
                    r = self._rng_step(rng_vars, ins["rng_result_var"]); rnd = r
                    cur_x = x_max
                if cur_y < y_min:
                    r = self._rng_step(rng_vars, ins["rng_result_var"]); rnd = r
                    cur_y = y_min
                if cur_y >= y_max:
                    cur_y = y_max
                    r = self._rng_step(rng_vars, ins["rng_result_var"]); rnd = r
                frame = self.get(ins.get("frame_var", "frame"))
                if (frame & 0xFF) == 0:
                    r = self._rng_step(rng_vars, ins["rng_result_var"]); rnd = r
                    mask3 = rnd & 3
                else:
                    mask3 = frame & 3
                low = rnd & 0x0F
                if ((low & 3) & mask3) == 0:
                    idx = low >> 2
                    dx = vlo[idx] | (vhi[idx] << 8)
                    cur_x = (cur_x + dx) & 0xFFFF
                high = (rnd >> 4) & 0x0F
                if ((high & 3) & mask3) == 0:
                    idx = high >> 2
                    cur_y = (cur_y + vlo[idx]) & 0xFF
                cnt = (cnt + 1) & 0xFF
                self.set(xlo_var, cur_x & 0xFF); self.set(xhi_var, (cur_x >> 8) & 0xFF)
                self.set(y_var, cur_y); self.set(rnd_var, rnd); self.set(cnt_var, cnt)
                y_draw = (cur_y + bounce[cnt & 0x0F]) & 0xFF
                diff = (cur_x - left) & 0xFFFF
                hi = (diff >> 8) & 0xFF
                lo = diff & 0xFF
                if hi == 0:
                    if cursor_var:
                        cursor = self._d8d8_advance(cursor, lo, hi)
                        self.set(cursor_var, cursor)
                    if self._f84c_overlap(cur_x, 0x10, (y_draw + 0x10) & 0xFF, 0x0C, px, feet):
                        self._meter_add_core(amount=2, value_var=ins["meter_value_var"],
                                             display_var=ins["meter_display_var"], timer_var=ins["meter_timer_var"],
                                             mode_var=ins["meter_mode_var"], clear_vars=list(ins["meter_clear_vars"]),
                                             sound_id=int(ins["meter_sound_id"]),
                                             hud_refresh_event=ins["meter_hud_refresh_event"],
                                             decor_state_var=ins.get("decor_state_var"),
                                             decor_state_on_increment=int(ins.get("decor_state_on_increment", 0)),
                                             sound_target_var=ins.get("sound_target_var"),
                                                 dialog_mode_var=ins.get("dialog_mode_var"),
                                                 retry_counter_var=ins.get("retry_counter_var"),
                                                 retry_gate_var=ins.get("retry_gate_var"),
                                                 retry_gate_value=ins.get("retry_gate_value"))
                        self.set(ins["result_var"], 1)
                elif hi == 0xFF and lo >= 0xF8 and cursor_var:
                    cursor = self._d8d8_advance(cursor, lo, hi)
                    self.set(cursor_var, cursor)
            elif kind == "oscillating_bonus_object":
                # Handler 5 ($95D5-$9697, bank 1): table $8C8D stride 5 [wx_lo,wx_hi,y_min,y_max,rng_threshold].
                tvals = self.res.table_values(h["table_resource"])
                base = int(h["table_entry_index"]) * stride
                if base + stride > len(tvals):
                    raise GameIrRuntimeError(f"handler {h['id']}: table entry out of range")
                wx = tvals[base] | (tvals[base + 1] << 8)
                y_min = tvals[base + 2]; y_max = tvals[base + 3]; rng_threshold = tvals[base + 4]
                diff = (wx - left) & 0xFFFF
                if (diff >> 8) != 0:
                    continue
                cur = self.get(h["state_y_var"]); d = self.get(h["state_dir_var"])
                if y_min >= cur:
                    cur = (y_min + 1) & 0xFF; d = 0
                elif y_max < cur:
                    cur = (y_max + 1) & 0xFF; d = 0
                if d == 0:
                    frame = self.get(ins.get("frame_var", "frame")) & 0xFF
                    if (frame & 7) != 0:
                        continue
                    r = self._rng_step(rng_vars, ins["rng_result_var"])
                    if r >= rng_threshold:
                        continue
                    cur = y_min
                # $9632-$9662 movement
                if d < 0x10:
                    old = d
                    d = (d + 1) & 0xFF
                    if (old & 3) == 0:
                        cur = (cur + 1) & 0xFF
                elif d == 0x10:
                    cur = (cur + 1) & 0xFF
                    if cur == y_max:
                        d = (d + 1) & 0x1F
                else:
                    # $964E-$9654: INC $23; AND #$1F; STA $23 (dir becomes 0 at wrap; tile uses $1F)
                    d = (d + 1) & 0x1F
                self.set(h["state_y_var"], cur)
                self.set(h["state_dir_var"], d)
                if cursor_var:
                    cursor = self._d7bf_advance(cursor)
                    self.set(cursor_var, cursor)
                if self._f81a_overlap(wx, (cur + 0x10) & 0xFF, 9, 26, px, feet):
                    if self.get(h["meter_value_var"]) == self.get(h["meter_display_var"]):
                        held = h.get("umbrella_skip_vars", [])
                        if not any(self.get(v) == int(h.get("umbrella_record_index", 43)) for v in held):
                            self._meter_add_core(amount=2, value_var=h["meter_value_var"],
                                                 display_var=h["meter_display_var"], timer_var=ins["meter_timer_var"],
                                                 mode_var=ins["meter_mode_var"], clear_vars=list(ins["meter_clear_vars"]),
                                                 sound_id=int(ins["meter_sound_id"]),
                                                 hud_refresh_event=ins["meter_hud_refresh_event"],
                                                 decor_state_var=ins.get("decor_state_var"),
                                                 decor_state_on_increment=int(ins.get("decor_state_on_increment", 0)),
                                                 sound_target_var=ins.get("sound_target_var"),
                                                 dialog_mode_var=ins.get("dialog_mode_var"),
                                                 retry_counter_var=ins.get("retry_counter_var"),
                                                 retry_gate_var=ins.get("retry_gate_var"),
                                                 retry_gate_value=ins.get("retry_gate_value"))
                            self.set(ins["result_var"], 1)
            elif kind == "wandering_hazard_object":
                # Handler 9 ($9ADA-$9C2A, bank 1): table $8E01 stride 7, state 5 bytes, vectors $9C2B.
                tvals = self.res.table_values(h["table_resource"])
                base = int(h["table_entry_index"]) * stride
                if base + stride > len(tvals):
                    raise GameIrRuntimeError(f"handler {h['id']}: table entry out of range")
                x_min = tvals[base] | (tvals[base + 1] << 8)
                x_max = tvals[base + 2] | (tvals[base + 3] << 8)
                y_min = tvals[base + 4]; y_max = tvals[base + 5]
                vec = self.res.table_values(h["vectors_table"])
                vlo = vec[0:4]; vhi = vec[4:8]; bounce = vec[8:24]
                xlo_var, xhi_var = h["state_x_lo_var"], h["state_x_hi_var"]
                y_var, rnd_var, cnt_var = h["state_y_var"], h["state_rnd_var"], h["state_counter_var"]
                x = self.get(xlo_var) | (self.get(xhi_var) << 8)
                y = self.get(y_var); rnd = self.get(rnd_var); cnt = self.get(cnt_var)
                if x < x_min:
                    rnd = self._rng_step(rng_vars, ins["rng_result_var"]); x = x_min
                if x >= x_max:
                    rnd = self._rng_step(rng_vars, ins["rng_result_var"]); x = x_max
                a_y = y
                if y < y_min:
                    rnd = self._rng_step(rng_vars, ins["rng_result_var"]); y = y_min; a_y = y_min
                if a_y >= y_max:
                    y = y_max; rnd = self._rng_step(rng_vars, ins["rng_result_var"])
                frame = self.get(ins.get("frame_var", "frame")) & 0xFF
                a = frame & 0x3F
                if a == 0:
                    rnd = self._rng_step(rng_vars, ins["rng_result_var"])
                    a = rnd
                if (a & 1) == 0:
                    mask = (a >> 1) & 3
                    low = rnd & 0x0F
                    if ((low & 3) & mask) == 0:
                        idx = low >> 2
                        dx = vlo[idx] | (vhi[idx] << 8)
                        x = (x + dx) & 0xFFFF
                    high = (rnd >> 4) & 0x0F
                    if ((high & 3) & mask) == 0:
                        idx = high >> 2
                        y = (y + s8(vlo[idx])) & 0xFF
                cnt = (cnt + 1) & 0xFF
                self.set(xlo_var, x & 0xFF); self.set(xhi_var, (x >> 8) & 0xFF)
                self.set(y_var, y); self.set(rnd_var, rnd); self.set(cnt_var, cnt)
                y_draw = (y + bounce[cnt & 0x0F]) & 0xFF
                diff = (x - left) & 0xFFFF
                lo = diff & 0xFF; hi = (diff >> 8) & 0xFF
                if cursor_var:
                    cursor = self._d7dd_advance(cursor, lo, hi)
                    self.set(cursor_var, cursor)
                if self.get(h["fall_counter_var"]) == 0 and hi == 0:
                    if self._f84c_overlap(x, 12, (y_draw + 0x10) & 0xFF, 12, px, feet):
                        if self.get(ins["room_id_var"]) in tuple(h.get("friendly_rooms", [0x15, 0x16])):
                            self._meter_add_core(amount=2, value_var=h["meter_value_var"],
                                                 display_var=h["meter_display_var"], timer_var=ins["meter_timer_var"],
                                                 mode_var=ins["meter_mode_var"], clear_vars=list(ins["meter_clear_vars"]),
                                                 sound_id=int(ins["meter_sound_id"]),
                                                 hud_refresh_event=ins["meter_hud_refresh_event"],
                                                 decor_state_var=ins.get("decor_state_var"),
                                                 decor_state_on_increment=int(ins.get("decor_state_on_increment", 0)),
                                                 sound_target_var=ins.get("sound_target_var"),
                                                 dialog_mode_var=ins.get("dialog_mode_var"),
                                                 retry_counter_var=ins.get("retry_counter_var"),
                                                 retry_gate_var=ins.get("retry_gate_var"),
                                                 retry_gate_value=ins.get("retry_gate_value"))
                        else:
                            self.set(h["control_invert_var"], self.get(h["control_invert_var"]) ^ 0xFF)
                            self.set(h["fall_counter_var"], 0x0F)
                            self._emit_sound(int(h.get("hit_sfx_id", 14)), h.get("hit_sfx_resource", "audio.sfx_14"),
                                             target_var=ins.get("last_sfx_var"))
                        self.set(ins["result_var"], 1)
            elif kind == "horizontal_moving_platform":
                # Handler 10 ($9C51-$9D59, bank 1): table $8F94 stride 8, state 4 bytes (x_lo,x_hi,dir,timer).
                tvals = self.res.table_values(h["table_resource"])
                base = int(h["table_entry_index"]) * stride
                if base + stride > len(tvals):
                    raise GameIrRuntimeError(f"handler {h['id']}: table entry out of range")
                x_min = tvals[base] | (tvals[base + 1] << 8)
                x_max = tvals[base + 2] | (tvals[base + 3] << 8)
                tab_y = tvals[base + 4]; interval = tvals[base + 6]; meter_add = tvals[base + 7]
                xlo_var, xhi_var = h["state_x_lo_var"], h["state_x_hi_var"]
                dir_var, timer_var = h["state_dir_var"], h["state_timer_var"]
                x = self.get(xlo_var) | (self.get(xhi_var) << 8)
                d = self.get(dir_var); tmr = self.get(timer_var)
                tmr = (tmr + 1) & 0xFF
                self.set(timer_var, tmr)
                if tmr >= interval:
                    tmr = 0
                    self.set(timer_var, 0)
                    if d == 1:
                        x = (x + 1) & 0xFFFF
                    elif d == 0xFF:
                        x = (x - 1) & 0xFFFF
                    else:
                        d = 1
                        self.set(dir_var, 1)
                    if x < x_min:
                        x = x_min; d = 1; self.set(dir_var, 1)
                    elif x >= x_max:
                        x = x_max; d = 0xFF; self.set(dir_var, 0xFF)
                self.set(xlo_var, x & 0xFF); self.set(xhi_var, (x >> 8) & 0xFF)
                diff = (x - left) & 0xFFFF
                lo = diff & 0xFF; hi = (diff >> 8) & 0xFF
                if ((hi + 1) & 0xFF) >= 3:
                    continue
                if cursor_var:
                    cursor = self._d7dd_advance(cursor, lo, hi)
                    self.set(cursor_var, cursor)
                if (hi == 0 and self.get(h["meter_value_var"]) == self.get(h["meter_display_var"])
                        and self._f81a_overlap((x + 8) & 0xFFFF, (tab_y + 8) & 0xFF, 9, 26, px, feet)):
                    self._meter_add_core(amount=int(meter_add), value_var=h["meter_value_var"],
                                         display_var=h["meter_display_var"], timer_var=ins["meter_timer_var"],
                                         mode_var=ins["meter_mode_var"], clear_vars=list(ins["meter_clear_vars"]),
                                         sound_id=int(ins["meter_sound_id"]),
                                         hud_refresh_event=ins["meter_hud_refresh_event"],
                                         decor_state_var=ins.get("decor_state_var"),
                                         decor_state_on_increment=int(ins.get("decor_state_on_increment", 0)),
                                         sound_target_var=ins.get("sound_target_var"),
                                                 dialog_mode_var=ins.get("dialog_mode_var"),
                                                 retry_counter_var=ins.get("retry_counter_var"),
                                                 retry_gate_var=ins.get("retry_gate_var"),
                                                 retry_gate_value=ins.get("retry_gate_value"))
                    self.set(ins["result_var"], 1)
            elif kind == "visited_bonus_pickup":
                # Handler 12 ($9F13-$9F89, bank 1): table $9074 stride 3, no state.
                flag_var = h["flag_word_var"]; mask = int(h["flag_mask"])
                if (self.get(flag_var) & mask) == 0:
                    continue
                tvals = self.res.table_values(h["table_resource"])
                base = int(h["table_entry_index"]) * stride
                if base + stride > len(tvals):
                    raise GameIrRuntimeError(f"handler {h['id']}: table entry out of range")
                wx = tvals[base] | (tvals[base + 1] << 8)
                sy = tvals[base + 2]
                diff = (wx - left) & 0xFFFF
                hi = (diff >> 8) & 0xFF; lo = diff & 0xFF
                if not (hi == 0 or (hi == 0xFF and lo >= 0xF8)):
                    continue
                if cursor_var:
                    cursor = self._d7dd_advance(cursor, lo, hi)
                    self.set(cursor_var, cursor)
                if self._f84c_overlap((wx + 8) & 0xFFFF, 12, (sy + 0x10) & 0xFF, 10, px, feet):
                    self.set(flag_var, self.get(flag_var) ^ mask)
                    self._meter_add_core(amount=int(h.get("meter_add", 0xCE)), value_var=h["meter_value_var"],
                                         display_var=h["meter_display_var"], timer_var=ins["meter_timer_var"],
                                         mode_var=ins["meter_mode_var"], clear_vars=list(ins["meter_clear_vars"]),
                                         sound_id=int(ins["meter_sound_id"]),
                                         hud_refresh_event=ins["meter_hud_refresh_event"],
                                         decor_state_var=ins.get("decor_state_var"),
                                         decor_state_on_increment=int(ins.get("decor_state_on_increment", 0)),
                                         sound_target_var=ins.get("sound_target_var"),
                                                 dialog_mode_var=ins.get("dialog_mode_var"),
                                                 retry_counter_var=ins.get("retry_counter_var"),
                                                 retry_gate_var=ins.get("retry_gate_var"),
                                                 retry_gate_value=ins.get("retry_gate_value"))
                    score_var = ins.get("score_var")
                    if score_var is not None:
                        digits = int(ins.get("score_digits", 4))
                        new = (self.get(score_var) + int(h.get("score_add", 10))) % (10 ** digits)
                        self.set(score_var, new)
                        self._emit({"type": "score", "amount": int(h.get("score_add", 10)), "score": new})
                    self._emit_sound(int(h.get("pickup_sfx_id", 16)), h.get("pickup_sfx_resource", "audio.sfx_16"),
                                     target_var=ins.get("last_sfx_var"))
                    self.set(ins["result_var"], 1)
            else:
                raise GameIrRuntimeError(f"unknown T02 handler kind {kind!r}")

    @staticmethod
    def _d7dd_count(lo: int, hi: int) -> int:
        """Sprite count produced by $D7DD 2x2 draw for a visible screen X."""
        if hi != 0:
            if hi != 0xFF or lo < 0xF8:
                return 0
            return 2
        return 4 if lo + 8 <= 0xFF else 2

    @staticmethod
    def _d8d8_count(cursor: int, lo: int, hi: int) -> int:
        """Sprite count produced by $D8D8/$D931 2-tile draw for a visible screen X."""
        if cursor == 0 or cursor >= 0xF7:
            return 0
        if hi == 0:
            return 1 if lo + 8 > 0xFF else 2
        if hi == 0xFF and lo >= 0xF8:
            return 1
        return 0

    @staticmethod
    def _d7dd_advance(cursor: int, lo: int, hi: int) -> int:
        """$D7DD/$D85A OAM cursor advance: suppressed when cursor==0 or cursor>=$EF."""
        if cursor == 0 or cursor >= 0xEF:
            return cursor
        return (cursor + 4 * Engine._d7dd_count(lo, hi)) & 0xFF

    @staticmethod
    def _d8d8_advance(cursor: int, lo: int, hi: int) -> int:
        return (cursor + 4 * Engine._d8d8_count(cursor, lo, hi)) & 0xFF

    @staticmethod
    def _d7bf_advance(cursor: int) -> int:
        """$D7BF single-sprite OAM cursor advance (no-op when cursor==0)."""
        if cursor == 0:
            return cursor
        return (cursor + 4) & 0xFF


    # -- Phase 14 room-script handlers ---------------------------------
    def _room_script_t13_slot_scan(self, ins: dict[str, Any], cursor_var: str | None) -> None:
        """$8966-$8A62 T13 slot scan: draw active display slots and pick up collectibles."""
        disp = list(ins["display_slot_vars"])
        comp = list(ins["compact_vars"])
        cfg = ins["t13"]
        room = self.get(cfg["room_id_var"]) & 0xFF
        left = (self.get(ins["left_x_var"]) | (self.get(ins["left_x_hi_var"]) << 8)) & 0xFFFF
        frame = self.get(ins["frame_var"]) & 0xFF
        cursor = self.get(cursor_var) if cursor_var else 0
        order = range(10) if (frame & 1) == 0 else range(9, -1, -1)
        guard_var = ins.get("t13_dialog_guard_var")
        for k in order:
            base = k * 5
            y = self.get(disp[base + 2])
            if y == 0:
                continue
            x_lo = self.get(disp[base + 0])
            x_hi = self.get(disp[base + 1])
            aux = self.get(disp[base + 3])
            rec = self.get(disp[base + 4])
            sx = ((x_lo | (x_hi << 8)) - left) & 0xFFFF
            s_lo = sx & 0xFF
            s_hi = (sx >> 8) & 0xFF
            if s_hi == 0 or s_hi == 0xFF:
                if cursor_var:
                    cursor = self._d7dd_advance(cursor, s_lo, s_hi)
            anim_state = self.get(cfg["anim_state_var"])
            anim_index = self.get(cfg["anim_index_var"])
            raw = self.get(cfg["input_raw_var"])
            if anim_state == 0x11:
                allow = anim_index == 0
            elif 3 <= anim_state < 6:
                allow = (raw & 0x40) != 0
            else:
                allow = False
            if not allow:
                continue
            if self.get(cfg["timer0_var"]) != 0:
                continue
            px = self.get(cfg["player_world_x_var"]) & 0xFFFF
            py = self.get(cfg["player_screen_y_var"]) & 0xFF
            dx = ((x_lo | (x_hi << 8)) + 0x18 - px) & 0xFFFF
            if (dx >> 8) != 0 or (dx & 0xFF) >= 0x20:
                continue
            dy = (y - py) & 0xFF
            if dy < 0xE0:
                continue
            if guard_var and self.get(guard_var) != 0:
                continue
            # $8B22 -> $F2B0/$F2BC pickup
            self.set(disp[base + 2], 0)
            self.set(comp[rec * 5 + 3], 0)
            self.set(cfg["queue_a0_var"], aux)
            self.set(cfg["queue_b0_var"], rec)
            self.set(cfg["timer0_var"], 1)
            self.set(cfg["f2_var"], 1)
            self._emit({"type": "emit", "event": "object.picked_up",
                        "values": {"object_index": k, "record_index": rec}})
            self._emit_sound(12, "audio.sfx_12", target_var=cfg.get("last_sfx_var"))
            self.set(cfg["result_var"], 1)
        if cursor_var:
            self.set(cursor_var, cursor)

    def _meter_cfg_add(self, ins: dict[str, Any], meter_cfg: dict[str, Any], amount: int) -> None:
        self._meter_add_core(amount=int(amount), value_var=meter_cfg["value_var"],
                             display_var=meter_cfg["display_var"], timer_var=meter_cfg["timer_var"],
                             mode_var=meter_cfg["mode_var"], clear_vars=list(meter_cfg.get("clear_vars", [])),
                             sound_id=int(meter_cfg["sound_id"]),
                             hud_refresh_event=meter_cfg["hud_refresh_event"],
                             decor_state_var=meter_cfg.get("decor_state_var"),
                             decor_state_on_increment=int(meter_cfg.get("decor_state_on_increment", 0)),
                             sound_target_var=meter_cfg.get("sound_target_var"),
                             dialog_mode_var=meter_cfg.get("dialog_mode_var"),
                             retry_counter_var=meter_cfg.get("retry_counter_var"),
                             retry_gate_var=meter_cfg.get("retry_gate_var"),
                             retry_gate_value=meter_cfg.get("retry_gate_value"))

    def _room_script_control_machine(self, cfg: dict[str, Any], ins: dict[str, Any], cursor_var: str | None) -> None:
        if self.get(cfg["flag_var"]) == 0:
            return
        px = self.get(ins["player_world_x_var"]) & 0xFFFF
        hi = (px >> 8) & 0xFF
        if hi < 2 or hi >= 5:
            return
        frame = self.get(ins["frame_var"]) & 0xFF
        attrs = self.res.table_values(cfg["attr_table"])
        idx = (frame >> 3) & 3
        cursor = self.get(cursor_var) if cursor_var else 0
        left = (self.get(ins["left_x_var"]) | (self.get(ins["left_x_hi_var"]) << 8)) & 0xFFFF
        cols = int(cfg.get("columns", 4))
        for col in range(cols):
            sx = (int(cfg["world_x"]) + 8 * col - left) & 0xFFFF
            if ((sx >> 8) & 0xFF) != 0:
                continue
            if cursor_var:
                cursor = self._d7bf_advance(cursor)
            if ((frame >> 4) & 3) == col:
                if cursor_var:
                    cursor = self._d7bf_advance(cursor)
        if cursor_var:
            self.set(cursor_var, cursor)

    def _room_script_bridge(self, cfg: dict[str, Any], ins: dict[str, Any], cursor_var: str | None) -> None:
        st = self.get(cfg["state_var"])
        if st == 0:
            return
        if st != 0x10:
            st = (st + 1) & 0xFF
            self.set(cfg["state_var"], st)
        if not (cursor_var and "left_x_var" in cfg):
            return
        count = (st >> 1) & 0xFF
        left = (self.get(cfg["left_x_var"]) | (self.get(cfg["left_x_hi_var"]) << 8)) & 0xFFFF
        p26 = (int(cfg.get("world_x_base", 0x0350)) - left) & 0xFFFF
        p24 = (p26 - count) & 0xFFFF
        cursor = self.get(cursor_var)
        if ((p24 >> 8) & 0xFF) == 0:
            cursor = self._d7bf_advance(cursor)
        p24 = (p24 - count) & 0xFFFF
        p24 = (p24 + 8) & 0xFFFF
        if ((p24 >> 8) & 0xFF) == 0:
            cursor = self._d7bf_advance(cursor)
        p26 = (p26 + 0x20) & 0xFFFF
        p24 = (p26 + count) & 0xFFFF
        if ((p24 >> 8) & 0xFF) == 0:
            cursor = self._d7bf_advance(cursor)
        p24 = (p24 + count) & 0xFFFF
        p24 = (p24 - 8) & 0xFFFF
        if ((p24 >> 8) & 0xFF) == 0:
            cursor = self._d7bf_advance(cursor)
        self.set(cursor_var, cursor)

    def _room_script_cart(self, cfg: dict[str, Any], ins: dict[str, Any], cursor_var: str | None) -> None:
        anim = self.get(ins["player_anim_state_var"])
        px = self.get(ins["player_world_x_var"]) & 0xFFFF
        if anim != 0x1D:
            if cursor_var and cfg.get("metasprite_descriptor_table"):
                left = (self.get(ins["left_x_var"]) | (self.get(ins["left_x_hi_var"]) << 8)) & 0xFFFF
                wx = int(cfg.get("metasprite_world_x", 0x0068))
                sx = (wx - left) & 0xFFFF
                cur, _, _ = self._metasprite_draw_core(
                    cfg["metasprite_descriptor_table"], int(cfg.get("metasprite_descriptor_index", 0x36)),
                    sx & 0xFF, (sx >> 8) & 0xFF, int(cfg.get("metasprite_y", 0x32)), False,
                    self.get(cursor_var))
                self.set(cursor_var, cur)
            if (px >> 8) == 0 and (px & 0xFF) < int(cfg["trigger_world_x_lt"]):
                self.set(cfg["anim_arg_var"], 0x1D)
                self._invoke_proc(cfg["anim_proc"])
                self.set(cfg["counter_var"], int(cfg["start_counter"]) & 0xFF)
                self.set(cfg["cart_y_var"], int(cfg["start_screen_y"]) & 0xFF)
                self.set(ins["player_world_x_var"], int(cfg["start_counter"]) & 0xFF)
                self.set(ins["player_screen_y_var"], int(cfg["start_screen_y"]) & 0xFF)
                if cfg.get("grounded_var"):
                    self.set(cfg["grounded_var"], 0)
                if cfg.get("air_frames_var"):
                    self.set(cfg["air_frames_var"], 0)
        else:
            cnt = (self.get(cfg["counter_var"]) - 1) & 0xFF
            self.set(cfg["counter_var"], cnt)
            if cnt < int(cfg["release_counter"]):
                self.set(ins["player_screen_y_var"], 0x01)
            else:
                frame = self.get(ins.get("frame_var", "frame")) & 0xFF if "frame_var" in ins else 0
                if (frame & 1) == 0:
                    self.set(cfg["cart_y_var"], (self.get(cfg["cart_y_var"]) + 1) & 0xFF)
                self.set(ins["player_world_x_var"], cnt)
                self.set(ins["player_screen_y_var"], self.get(cfg["cart_y_var"]))
                if cfg.get("grounded_var"):
                    self.set(cfg["grounded_var"], 0)
                if cfg.get("air_frames_var"):
                    self.set(cfg["air_frames_var"], 0)

    def _room_script_dynamite(self, cfg: dict[str, Any], ins: dict[str, Any], cursor_var: str | None) -> None:
        s = self.get(cfg["state_var"])
        px = self.get(ins["player_world_x_var"]) & 0xFFFF
        py = self.get(ins["player_screen_y_var"]) & 0xFF
        anim = self.get(ins["player_anim_state_var"])
        if (px >> 8) == int(cfg["room_world_x_hi"]) and anim == 0x10 and s == 1:
            if self._f84c_overlap(int(cfg["overlap_x"]), int(cfg["overlap_half_x"]),
                                  int(cfg["overlap_y"]), int(cfg["overlap_half_y"]), px, py):
                self._emit_sound(int(cfg["trigger_sfx_id"]), cfg.get("trigger_sfx_resource"),
                                 target_var=ins.get("last_sfx_var"))
                s = 2
                self.set(cfg["state_var"], 2)
        if s == 0:
            return
        if s == 1:
            if cursor_var and "held_tile" in cfg:
                left = (self.get(ins["left_x_var"]) | (self.get(ins["left_x_hi_var"]) << 8)) & 0xFFFF
                sx = (int(cfg.get("held_world_x", 0x05DC)) - left) & 0xFFFF
                self.set(cursor_var, self._d7dd_advance(self.get(cursor_var), sx & 0xFF, (sx >> 8) & 0xFF))
            return
        if s == 0x16:
            return
        s = (s + 1) & 0xFF
        if s == 0x16:
            for u in cfg.get("deferred_tile_updates", []):
                if not hasattr(self, "ppu_queue"):
                    self.ppu_queue = []
                self.ppu_queue.append({"tile": int(u["tile"]), "x": int(u["x"]), "y": int(u["y"])})
                if cfg.get("ppu_queue_count_var"):
                    self.set(cfg["ppu_queue_count_var"], len(self.ppu_queue) & 0xFF)
                if cfg.get("deferred_emit_event"):
                    self._emit({"type": "emit", "event": cfg["deferred_emit_event"],
                                "values": {"tile": int(u["tile"]), "x": int(u["x"]), "y": int(u["y"])}})
            s = 0
        self.set(cfg["state_var"], s)
        if cursor_var and cfg.get("metasprite_descriptor_table"):
            left = (self.get(ins["left_x_var"]) | (self.get(ins["left_x_hi_var"]) << 8)) & 0xFFFF
            sx = (int(cfg.get("metasprite_world_x", 0x05EA)) - left) & 0xFFFF
            cur, _, _ = self._metasprite_draw_core(
                cfg["metasprite_descriptor_table"], int(cfg.get("metasprite_descriptor_index", 0x6A)),
                sx & 0xFF, (sx >> 8) & 0xFF, int(cfg.get("metasprite_y", 0x30)), False,
                self.get(cursor_var))
            self.set(cursor_var, cur)

    def _b9fa_collision(self, cfg: dict[str, Any], ins: dict[str, Any], screen_x: int, y: int) -> bool:
        left_vars = cfg.get("left_x_var"), cfg.get("left_x_hi_var")
        if not left_vars[0] or not left_vars[1]:
            return False
        left = (self.get(left_vars[0]) | (self.get(left_vars[1]) << 8)) & 0xFFFF
        world_x = (left + (screen_x & 0xFF)) & 0xFFFF
        try:
            sc = self._require_scene()
            tm = self.res.collision_map(sc["collision_map_ref"])
        except Exception:
            return False
        tx = world_x >> 3
        ty = (y & 0xFF) >> 3
        if tx < 0 or tx >= tm.width or ty < 0 or ty >= tm.height:
            return False
        return tm.collision[ty * tm.width + tx] != 0

    def _room_script_b9fa(self, cfg: dict[str, Any], ins: dict[str, Any], cursor_var: str | None) -> None:
        """Bank-8 $B9FA-$BB1E (via fixed $FC2B): scratch particles ($0517-$052E 8x3 B)."""
        scratch = list(cfg["scratch_vars"])
        decor = self.get(cfg["decor_state_var"]) & 0xFF
        a3 = self.get(cfg["player_screen_y_var"]) & 0xFF
        a2 = self.get(cfg["player_screen_x_var"]) & 0xFF
        frame = self.get(cfg["frame_var"]) & 0xFF
        qb = list(cfg["queue_b_vars"])
        ae_var = cfg["submode_var"]
        # $B9BF submode update
        if decor == 0xFA:
            self.set(ae_var, 0)
        elif ((decor + 0x18) & 0xFF) >= a3:
            self.set(ae_var, 0)
        else:
            if (frame & 0x1F) == 0:
                found = False
                for idx in (3, 2, 1):
                    if self.get(qb[idx]) == 0x1F:
                        self.set(qb[idx], 0x20)
                        found = True
                        break
                if found:
                    self.set(ae_var, 2)
                    # $B9F3 RTS skips the AE=1 fallback; continues in $B9FA
            else:
                has21 = any(self.get(qb[idx]) == 0x15 for idx in (3, 2, 1))
                self.set(ae_var, 2 if has21 else 1)
        # gate
        tmp = (a3 + 0xE4) & 0xFF
        if tmp < decor:
            if a3 >= 0x24:
                self.set(cfg["flag_03c5_var"], 0)
        gate_val = (tmp + 0x0A) & 0xFF
        if gate_val < decor:
            return
        has20 = False
        if (frame & 1) == 1:
            has20 = any(self.get(qb[idx]) == 0x14 for idx in (3, 2, 1))
        meter_cfg = cfg.get("meter")
        if has20:
            self.set(cfg["flag_03c5_var"], 0)
        else:
            c5 = (self.get(cfg["flag_03c5_var"]) + 1) & 0xFF
            self.set(cfg["flag_03c5_var"], c5)
            if c5 >= 0x80:
                self.set(cfg["flag_03c5_var"], 0x80)
                if (frame & 1) == 1 and meter_cfg is not None:
                    d9 = self.get(cfg["retry_counter_var"]) & 0xFF
                    do_add = False
                    if d9 == 0:
                        do_add = True
                    elif d9 == 1:
                        do_add = ((frame >> 1) & 1) == 0
                    elif d9 == 2:
                        do_add = ((frame >> 1) & 3) == 0
                    else:
                        do_add = ((frame >> 1) & 7) == 0
                    if do_add:
                        self._meter_cfg_add(ins, meter_cfg, 1)
            else:
                if cfg.get("b5_var"):
                    self.set(cfg["b5_var"], 5)
        # spawn
        if self.get(cfg["flag_03c5_var"]) == 0 and self.get(cfg["player_mode_var"]) == 0:
            r = self._rng_step(list(cfg["rng_vars"]), cfg["rng_result_var"])
            slot = r & 7
            base = slot * 3
            if self.get(scratch[base + 1]) == 0:
                self.set(scratch[base + 1], ((a3 - 0x14) & 0xFE))
                r2 = self._rng_step(list(cfg["rng_vars"]), cfg["rng_result_var"])
                self.set(scratch[base + 0], (((r2 & 0x0F) - 0x0C + a2) & 0xFF))
                c_state = self.get(cfg["rng_vars"][2]) & 0xFF
                self.set(scratch[base + 2], (((c_state >> 1) & 1) + 1) & 0xFF)
        # render 8 slots
        cursor = self.get(cursor_var) if cursor_var else 0
        scroll_gate = self.get(cfg["scroll_gate_var"]) if cfg.get("scroll_gate_var") else 0
        scroll_x = self.get(cfg["scroll_x_var"]) if cfg.get("scroll_x_var") else 0
        for slot in range(8):
            base = slot * 3
            y = self.get(scratch[base + 1])
            if y == 0:
                continue
            speed = self.get(scratch[base + 2])
            y2 = (y - speed) & 0xFF
            if y2 < decor:
                y2 = 0
            self.set(scratch[base + 1], y2)
            if y2 == 0:
                continue
            x = self.get(scratch[base + 0])
            if (y2 & 7) == 0 and self._b9fa_collision(cfg, ins, x, y2):
                self.set(scratch[base + 1], 0)
                continue
            if scroll_gate == 0:
                x2 = (x - scroll_x) & 0xFF
                if x2 < 8:
                    self.set(scratch[base + 1], 0)
                    continue
                x = x2
                self.set(scratch[base + 0], x)
            if cursor_var:
                cursor = self._d7bf_advance(cursor)
        if cursor_var:
            self.set(cursor_var, cursor)

    def _room_script_b252(self, cfg: dict[str, Any], ins: dict[str, Any], cursor_var: str | None) -> None:
        """Bank-0 $B252-$B33F bonus entity group (room 0x11), shared scratch 6x4 B."""
        px = self.get(cfg["player_world_x_var"]) & 0xFFFF
        if (px >> 8) >= 3:
            return
        scratch = list(cfg["scratch_vars"])
        frame = self.get(cfg["frame_var"]) & 0xFF
        left = (self.get(cfg["left_x_var"]) | (self.get(cfg["left_x_hi_var"]) << 8)) & 0xFFFF
        py = self.get(cfg["player_screen_y_var"]) & 0xFF
        cursor = self.get(cursor_var) if cursor_var else 0
        meter_cfg = cfg["meter"]
        rng_vars = list(cfg["rng_vars"])
        for i in range(6):
            base = i * 4
            y = self.get(scratch[base + 2])
            if y == 0xC8:
                r = self._rng_step(rng_vars, cfg["rng_result_var"])
                if (r & 0x80) != 0:
                    continue
                self.set(scratch[base + 3], (((r & 3) + 0xFB) & 0xFF))
                self.set(scratch[base + 0], 0xF3)
                self.set(scratch[base + 1], 0x01)
                self.set(scratch[base + 2], 0x60)
                y = 0x60
            x_lo = self.get(scratch[base + 0])
            x_hi = self.get(scratch[base + 1])
            if x_hi == 0 and x_lo < 0x40:
                x_hi = (x_hi + 2) & 0xFF
            disp = (i - 2) & 0xFF
            total = x_lo + disp
            x_lo = total & 0xFF
            if i >= 2:
                if total > 0xFF:
                    x_hi = (x_hi + 1) & 0xFF
            else:
                if total <= 0xFF:
                    x_hi = (x_hi - 1) & 0xFF
            self.set(scratch[base + 0], x_lo)
            self.set(scratch[base + 1], x_hi)
            sx = ((x_lo | (x_hi << 8)) - left) & 0xFFFF
            s_lo = sx & 0xFF
            s_hi = (sx >> 8) & 0xFF
            speed = self.get(scratch[base + 3])
            if (frame & 7) == 0:
                speed = (speed + 1) & 0xFF
                self.set(scratch[base + 3], speed)
            y = (y + speed) & 0xFF
            self.set(scratch[base + 2], y)
            if 0xBE <= y < 0xDC:
                self.set(scratch[base + 2], 0xC8)
                continue
            if s_hi != 0:
                continue
            if cursor_var:
                cursor = self._d7bf_advance(cursor)
            if self.get(cfg["fall_counter_var"]) != 0:
                continue
            if (speed & 0x80) != 0:
                continue
            if self._f81a_overlap(x_lo | (x_hi << 8), y, 9, 26, px, py):
                self._meter_cfg_add(ins, meter_cfg, 5)
        if cursor_var:
            self.set(cursor_var, cursor)

    def _room_script_b129(self, cfg: dict[str, Any], ins: dict[str, Any], cursor_var: str | None) -> None:
        """Bank-0 $B129-$B24F bonus entity group (room 0x2F), shared scratch 6x4 B."""
        px = self.get(cfg["player_world_x_var"]) & 0xFFFF
        if (px >> 8) >= 5:
            return
        scratch = list(cfg["scratch_vars"])
        frame = self.get(cfg["frame_var"]) & 0xFF
        left = (self.get(cfg["left_x_var"]) | (self.get(cfg["left_x_hi_var"]) << 8)) & 0xFFFF
        py = self.get(cfg["player_screen_y_var"]) & 0xFF
        cursor = self.get(cursor_var) if cursor_var else 0
        meter_cfg = cfg["meter"]
        rng_vars = list(cfg["rng_vars"])
        for i in range(6):
            base = i * 4
            y = self.get(scratch[base + 2])
            if y == 0:
                r = self._rng_step(rng_vars, cfg["rng_result_var"])
                if (r & 0x80) != 0:
                    continue
                self.set(scratch[base + 3], (((r & 1) + 0xFB) & 0xFF))
                self.set(scratch[base + 2], 0x96)
                y = 0x96
                guard = 0
                while True:
                    guard += 1
                    if guard > 4096:
                        raise GameIrRuntimeError("b129 bonus group spawn rejection loop overflow")
                    rr = self._rng_step(rng_vars, cfg["rng_result_var"])
                    x_lo = rr & 0xFF
                    x_hi = ((self.get(cfg["rng_vars"][2]) & 3) + 1) & 0xFF
                    ok = False
                    if x_hi == 1:
                        ok = 0x38 <= x_lo < 0xF2
                    elif x_hi == 2:
                        ok = x_lo >= 0x8A
                    elif x_hi == 3:
                        ok = x_lo < 0xCC
                    if ok:
                        self.set(scratch[base + 0], x_lo)
                        self.set(scratch[base + 1], x_hi)
                        break
            x_lo = self.get(scratch[base + 0])
            x_hi = self.get(scratch[base + 1])
            if x_hi == 0:
                continue
            disp = ((i >> 1) + 0xFF) & 0xFF
            total = x_lo + disp
            x_lo = total & 0xFF
            if (i >> 1) >= 1:
                if total > 0xFF:
                    x_hi = (x_hi + 1) & 0xFF
            else:
                if total <= 0xFF:
                    x_hi = (x_hi - 1) & 0xFF
            self.set(scratch[base + 0], x_lo)
            self.set(scratch[base + 1], x_hi)
            sx = ((x_lo | (x_hi << 8)) - left) & 0xFFFF
            s_lo = sx & 0xFF
            s_hi = (sx >> 8) & 0xFF
            if (frame & 7) == 0:
                self.set(scratch[base + 3], (self.get(scratch[base + 3]) + 1) & 0xFF)
            speed = self.get(scratch[base + 3])
            y = (self.get(scratch[base + 2]) + speed) & 0xFF
            self.set(scratch[base + 2], y)
            if 0xBE <= y < 0xDC:
                self.set(scratch[base + 2], 0)
                continue
            if s_hi != 0:
                continue
            if cursor_var:
                cursor = self._d7bf_advance(cursor)
            if self.get(cfg["fall_counter_var"]) != 0:
                continue
            if self.get(cfg["meter_timer_var"]) != 0:
                continue
            if self._f81a_overlap(x_lo | (x_hi << 8), y, 9, 26, px, py):
                self._meter_cfg_add(ins, meter_cfg, 8)
        if cursor_var:
            self.set(cursor_var, cursor)

    def _room_script_b43f(self, cfg: dict[str, Any], ins: dict[str, Any], cursor_var: str | None) -> None:
        """Bank-0 $B43F-$B7E1 dragon-egg lair effect (room 0x2E order 15)."""
        scratch = list(cfg["scratch_vars"])  # $0517..$0528 (18 bytes)
        STAGE, MASK, EGGX, EGGY, EGGST, FLASH, STUN, LATCH, EFF, NESTY = 8, 9, 10, 11, 12, 13, 14, 15, 16, 17

        def g(k: int) -> int:
            return self.get(scratch[k])

        def s_(k: int, v: int) -> None:
            self.set(scratch[k], v & 0xFF)

        rng_vars = list(cfg["rng_vars"])

        def rng() -> int:
            return self._rng_step(rng_vars, cfg["rng_result_var"])

        px = self.get(cfg["player_world_x_var"]) & 0xFFFF
        p_hi = (px >> 8) & 0xFF
        p_lo = px & 0xFF
        left = (self.get(cfg["left_x_var"]) | (self.get(cfg["left_x_hi_var"]) << 8)) & 0xFFFF
        frame = self.get(cfg["frame_var"]) & 0xFF
        psx = self.get(cfg["player_screen_x_var"]) & 0xFF
        psy = self.get(cfg["player_screen_y_var"]) & 0xFF
        cursor = self.get(cursor_var) if cursor_var else 0
        # N01 entry skip
        if p_hi < int(cfg.get("entry_world_x_hi_min", 5)):
            return
        # N02 completion scan + XOR
        egg_records = tuple(cfg.get("egg_records", [0x30, 0x31]))
        egg_present = any(self.get(v) in egg_records for v in cfg["queue_b_vars"][1:4])
        s_(EFF, (1 if egg_present else 0) ^ g(LATCH))
        # N03 latch
        comp_x = int(cfg.get("completion_world_x", 0x0670))
        if p_hi > 6 or (p_hi == 6 and p_lo >= (comp_x & 0xFF)):
            s_(LATCH, 1)
            s_(EFF, 1)
        # N04 first-frame init
        if g(0) == 0:
            s_(STAGE, 1)
            s_(MASK, 1)
        # N05 completion branch
        if g(EFF) != 0:
            if cursor_var:
                for d in cfg.get("completion_draws", []):
                    sx = (int(d["world_x"]) - left) & 0xFFFF
                    cursor = self._d7dd_advance(cursor, sx & 0xFF, (sx >> 8) & 0xFF)
                self.set(cursor_var, cursor)
            return
        # N06/N07 stage advance and trigger block
        cave_hi = int(cfg.get("cave_world_x_hi", 6))
        cave_y = int(cfg.get("cave_y_threshold", 0x10))
        cave_mask_y = int(cfg.get("cave_mask_y_threshold", 0x40))
        cave = (p_hi == cave_hi) and p_lo >= cave_y
        trigger = False
        if cave:
            if g(STAGE) != 2:
                s_(STAGE, (g(STAGE) + 1) & 0xFF)
            trigger = True
        elif (frame & g(MASK)) == 0:
            s_(STAGE, (g(STAGE) + 1) & 0xFF)
            trigger = True
        if trigger:
            sfx_id = int(cfg.get("sfx_id", 4))
            if g(EGGST) == 0:
                st = g(STAGE)
                cave_40 = (p_hi == cave_hi) and p_lo >= int(cfg.get("cave_y_mask_threshold", 0x40))
                if st == 0x0D:
                    if not cave_40:
                        r = rng()
                        s_(EGGST, 1 + (r & 1))
                        s_(FLASH, 4)
                        s_(EGGX, int(cfg.get("egg_trigger_x_13", 0xF0)))
                        s_(EGGY, int(cfg.get("egg_trigger_y_13", 0x64)))
                        self._emit_sound(sfx_id, None)
                        self._emit({"type": "emit", "event": "b43f.trigger",
                                    "values": {"site": 1, "stage": st, "egg_state": g(EGGST)}})
                elif st == 0x02:
                    if cave_40:
                        s_(EGGST, 4)
                        s_(STAGE, 0x1E)
                        s_(FLASH, 4)
                        s_(EGGX, int(cfg.get("egg_trigger_x_02", 0xF8)))
                        s_(EGGY, int(cfg.get("egg_trigger_y_02", 0x3C)))
                        self._emit_sound(sfx_id, None)
                        self._emit({"type": "emit", "event": "b43f.trigger",
                                    "values": {"site": 2, "stage": st, "egg_state": g(EGGST)}})
                    else:
                        r1 = rng()
                        if (r1 & 1) == 0:
                            r2 = rng()
                            s_(EGGST, 3 + (r2 & 1))
                            s_(STAGE, 0x1E)
                            s_(FLASH, 4)
                            s_(EGGX, int(cfg.get("egg_trigger_x_02", 0xF8)))
                            s_(EGGY, int(cfg.get("egg_trigger_y_02", 0x3C)))
                            self._emit_sound(sfx_id, None)
                            self._emit({"type": "emit", "event": "b43f.trigger",
                                        "values": {"site": 2, "stage": st, "egg_state": g(EGGST)}})
            if g(STAGE) == 0x1F:
                r = rng()
                masks = self.res.table_values(cfg["stage_masks_table"])
                s_(MASK, masks[r & 7] & 0xFF)
                s_(STAGE, 1)
        # N12 render prefix
        stage = g(STAGE)
        if stage < 1:
            stage = 1
        desc_tab = self.res.table_values(cfg["nest_descriptors_table"])
        didx = stage - 1 if stage <= 15 else 30 - stage
        base = didx * 6
        for k in range(6):
            s_(k, desc_tab[base + k])
        if p_hi == cave_hi:
            if p_lo >= int(cfg.get("cave_mask_y_threshold", 0x20)):
                s_(MASK, 1)
            else:
                masks = self.res.table_values(cfg["stage_masks_table"])
                s_(MASK, masks[self.get(cfg["rng_vars"][0]) & 1] & 0xFF)
        if g(FLASH) != 0 and (frame & 3) == 0:
            s_(FLASH, (g(FLASH) - 1) & 0xFF)
        # N13 egg cluster + N14 nest (stage draw table)
        draws = self.res.table_values(cfg["stage_draws_table"])
        sbytes = int(cfg.get("stage_draw_bytes", 25))
        sb = (stage - 1) * sbytes
        x1e = 0
        x1f = 0
        # N13: egg cluster (2 D7DD)
        off = sb + 9 + (8 if g(FLASH) == 0 else 0)
        for j in range(2):
            eb = off + j * 4
            wx = draws[eb + 1] | (draws[eb + 2] << 8)
            sx = (wx - left) & 0xFFFF
            x1e, x1f = sx & 0xFF, (sx >> 8) & 0xFF
            if cursor_var:
                cursor = self._d7dd_advance(cursor, x1e, x1f)
        # N14: nest (3 D7DD) + scratch $051D/$051E
        for j in range(3):
            eb = sb + j * 3
            wx = draws[eb] | (draws[eb + 1] << 8)
            sx = (wx - left) & 0xFFFF
            x1e, x1f = sx & 0xFF, (sx >> 8) & 0xFF
            if j == 0:
                s_(6, x1e)   # $051D
                s_(7, x1f)   # $051E
            if cursor_var:
                cursor = self._d7dd_advance(cursor, x1e, x1f)
        s_(NESTY, draws[sb + 9 + 3] & 0xFF)  # $0528 = stage table y (first egg-cluster draw y)
        # N15/N16 falling egg draw
        if g(EGGST) != 0:
            wx = (int(cfg.get("egg_screen_world_base", 0x055C)) + g(EGGX)) & 0xFFFF
            sx = (wx - left) & 0xFFFF
            x1e, x1f = sx & 0xFF, (sx >> 8) & 0xFF
            if cursor_var:
                cursor = self._d7dd_advance(cursor, x1e, x1f)
        if cursor_var:
            self.set(cursor_var, cursor)
        # N17/N18/N19 hit handling
        def tail_d0c8_5() -> None:
            if "tmp.arg_state" in self.var_defs and cfg.get("anim_request_proc") in self.procedures:
                self.set("tmp.arg_state", 5)
                self._invoke_proc(cfg["anim_request_proc"])

        def hit_tail() -> None:
            tail_d0c8_5()
            s_(STUN, (g(STUN) - 1) & 0xFF)
            self.set(cfg["dir_request_var"], 0xFF)
            self.set(cfg["dir_active_var"], 0xFF)
            self.set(cfg["accel_var"], 0x1E)

        if g(STUN) != 0:
            hit_tail()
        elif x1f == 0:
            dx = (x1e - psx) & 0xFF
            hit_dx = (dx < 0x0C) or (dx >= 0xEC)
            if hit_dx:
                dy = (g(EGGY) - psy) & 0xFF
                if 0xD4 <= dy < 0xF8 and self.get(cfg["player_mode_var"]) == 0:
                    meter_cfg = cfg.get("meter")
                    m_before = self.get(meter_cfg["value_var"]) if meter_cfg else 0
                    mode_before = self.get(cfg["player_mode_var"])
                    self.set(cfg["player_anim_desired_var"], 0xFF)
                    tail_d0c8_5()
                    self.set(cfg["player_vel_y_var"], 0xF0)
                    s_(STUN, 0x0F)
                    self.set(cfg["fall_counter_var"], 0x0F)
                    if meter_cfg is not None:
                        self._meter_cfg_add(ins, meter_cfg, 15)
                    if cfg.get("anim_request_proc") in self.procedures and cfg.get("player_air_frames_var"):
                        pass
                    self._emit({"type": "emit", "event": "b43f.hit",
                                "values": {"meter_before": m_before,
                                           "meter_after": self.get(meter_cfg["value_var"]) if meter_cfg else 0,
                                           "mode_before": mode_before,
                                           "mode_after": self.get(cfg["player_mode_var"]),
                                           "state_before": 0, "state_after": g(STUN)}})
                    hit_tail()
        # N20 falling-egg motion
        if g(EGGST) != 0:
            motion = self.res.table_values(cfg["egg_motion_table"])
            yidx = ((g(EGGST) - 1) & 0xFF) * 2
            dx = (motion[yidx] << 1) & 0xFF
            dy = (motion[yidx + 1] << 1) & 0xFF
            s_(EGGX, (g(EGGX) + dx) & 0xFF)
            ny = (g(EGGY) + dy) & 0xFF
            s_(EGGY, ny)
            if ny >= 0xC0:
                s_(EGGST, 0)

    def _op_room_visit_reward(self, ins: dict[str, Any]) -> None:
        room = self.get(ins["room_id_var"]) & 0xFF
        groups = self.res.table_values(ins["group_table"])
        masks = self.res.table_values(ins["mask_table"])
        if room >= len(groups):
            raise GameIrRuntimeError(f"room_visit_reward: room {room} outside group table")
        group = groups[room] & 0xFF
        mask = masks[room & 7] & 0xFF
        vvars = list(ins["visited_vars"])
        if group >= len(vvars):
            raise GameIrRuntimeError(f"room_visit_reward: visit group {group} outside visited vars")
        byte = self.get(vvars[group])
        if byte & mask:
            return
        self.set(vvars[group], (byte | mask) & 0xFF)
        amt = int(ins["score_add"])
        digits = int(ins["score_digits"])
        cur = self.get(ins["score_var"])
        new = (cur + amt) % (10 ** digits)
        self.set(ins["score_var"], new)
        self._emit({"type": "score", "amount": amt, "score": new})

    def _op_song_update_pending(self, ins: dict[str, Any]) -> None:
        """Deferred room-change song compare/update ($84D7-$84E6): performed at the start of the tick
        that follows the room-change commit, before the NMI-equivalent audio tick decrements the
        freshly loaded countdown (the original $84D7 runs before the next vblank NMI)."""
        pending_var = ins["pending_var"]
        if self.get(pending_var) == 0:
            return
        self.set(pending_var, 0)
        table = self.res.table_values(ins["song_table"])
        rid = self.get(ins["room_id_var"]) & 0xFF
        if rid >= len(table):
            raise GameIrRuntimeError(f"song_update_pending: room {rid} outside song table")
        song = table[rid] & 0xFF
        if song != self.get(ins["desired_var"]):
            self.set(ins["desired_var"], song)
            self.set(ins["countdown_var"], int(ins.get("countdown_value", 120)) & 0xFF)

    def _op_audio_deferred_song_tick(self, ins: dict[str, Any]) -> None:
        # $CFC6/$D427: on the final blocking-load frame the vblank falls before $2000 NMI re-enable
        # ($84FE), so no NMI (and therefore no $03D0 decrement) occurs on that frame.
        flv = ins.get("finalize_loading_var")
        if flv is not None and self.get(flv) != 0 and self.get(ins["finalize_ticks_left_var"]) <= 1:
            exv = ins.get("finalize_exit_load_var")
            if exv is None or self.get(exv) != 0:
                return
        cd = self.get(ins["countdown_var"])
        if cd == 0:
            return
        cd = (cd - 1) & 0xFF
        self.set(ins["countdown_var"], cd)
        if cd != 0:
            return
        desired = self.get(ins["desired_var"])
        current = self.get(ins["current_var"])
        if desired == current:
            return
        res = ins["song_resources"].get(str(desired))
        if res is not None:
            self.res.audio_descriptor(res)
        self.set(ins["current_var"], desired)
        song_req_var = ins.get("song_request_var")
        if song_req_var is not None:
            # $EFF0 song request API side effects: $0300=id, $4011=0, $4015=$0F.
            self.set(song_req_var, desired)
            self._emit_apu(0x4011, 0)
            self._emit_apu(0x4015, 0x0F)
        self._emit({"type": "music", "event": "music.request", "music_id": desired, "resource": res})

    def _op_b8c5_ambient_tick(self, ins: dict[str, Any]) -> None:
        """Bank-0 $B88B-$BA4B ambient decorative state machine: state transitions and RNG
        calls only (sprite drawing is presentation and not part of semantic OAM)."""
        frame = self.get(ins["frame_var"]) & 0xFF
        if self.get(ins["lock_var"]) != 0:
            return
        star_var = ins["star_timer_var"]
        rng_vars = list(ins["rng_vars"])
        if self.get(star_var) != 0:
            if (frame & 1) == 0:
                self.set(star_var, (self.get(star_var) - 1) & 0xFF)
            self._b8c5_tail(ins)
            return
        if (frame & 0x0F) == 0:
            r = self._rng_step(rng_vars, ins["rng_result_var"])
            if r >= int(ins["rng_result_threshold"]) and self.get(ins["effect_var"]) < int(ins["star_effect_limit"]):
                a_after = self.get(rng_vars[0])
                self.set(star_var, ((a_after & int(ins["rng_result_mask"])) + int(ins["star_timer_base"])) & 0xFF)
        # $B8C5 sequence advance
        etab = self.res.table_values(ins["effect_table"])
        mtab = self.res.table_values(ins["move_table"])
        if self.get(ins["timer_var"]) == 0:
            seq = self.get(ins["seq_var"])
            y = ((seq + 1) << 1) & 0xFF
            if y + 1 >= len(etab):
                raise GameIrRuntimeError("b8c5 effect table entry out of range")
            eff = etab[y] & 0xFF
            if eff == 0xFF:
                self.set(ins["seq_var"], 0)
                rx = int(ins["reset_x"])
                self.set(ins["pos_x_lo_var"], rx & 0xFF)
                self.set(ins["pos_x_hi_var"], (rx >> 8) & 0xFF)
                self.set(ins["pos_y_var"], int(ins["reset_y"]) & 0xFF)
                seq = 0
                y = ((seq + 1) << 1) & 0xFF
                eff = etab[y] & 0xFF
                if eff == 0xFF:
                    raise GameIrRuntimeError("b8c5 effect table reset loops on 0xFF")
            self.set(ins["effect_var"], eff)
            self.set(ins["seq_var"], (seq + 1) & 0xFF)
            self.set(ins["timer_var"], etab[y + 1] & 0xFF)
        eff = self.get(ins["effect_var"])
        xlo = ins["pos_x_lo_var"]
        xhi = ins["pos_x_hi_var"]
        yvar = ins["pos_y_var"]
        tvar = ins["timer_var"]

        def inc_x() -> None:
            v = (self.get(xlo) + 1) & 0xFF
            self.set(xlo, v)
            if v == 0:
                self.set(xhi, (self.get(xhi) + 1) & 0xFF)

        def dec_x() -> None:
            v = (self.get(xlo) - 1) & 0xFF
            self.set(xlo, v)
            if v == 0xFF:
                self.set(xhi, (self.get(xhi) - 1) & 0xFF)

        def add_x_0x80(hi_adjust: int) -> None:
            # x_lo += 0x80; x_hi += hi_adjust + carry (hi_adjust = 0xFF for -0x80, 0 for +0x80)
            lo = self.get(xlo)
            total = lo + 0x80
            carry = 1 if total > 0xFF else 0
            self.set(xlo, total & 0xFF)
            self.set(xhi, (self.get(xhi) + hi_adjust + carry) & 0xFF)

        def tail_b948() -> None:
            tv = self.get(tvar)
            if tv >= len(mtab):
                raise GameIrRuntimeError("b8c5 move table entry out of range")
            mv = mtab[tv] & 0xFF
            self.set(yvar, (self.get(yvar) + ((0x100 - mv) & 0xFF)) & 0xFF)

        def tail_b961() -> None:
            self.set(tvar, (self.get(tvar) - 1) & 0xFF)
            tv = self.get(tvar)
            idx = (0x1C - tv) & 0xFF
            if idx >= len(mtab):
                raise GameIrRuntimeError("b8c5 move table entry out of range")
            self.set(yvar, (self.get(yvar) + (mtab[idx] & 0xFF)) & 0xFF)

        def tail_dec_y() -> bool:
            """$B993: shared tail for effects 1/7; returns True if processing continues to tail."""
            if (frame & 3) != 0:
                return False
            yv = (self.get(yvar) - 1) & 0xFF
            self.set(yvar, yv)
            if yv != int(ins["effect1_y_min"]):
                return False
            self.set(yvar, int(ins["effect1_y_wrap"]) & 0xFF)
            self.set(ins["room_var"], (self.get(ins["room_var"]) - 1) & 0xFF)
            add_x_0x80(0xFF)
            return False

        def tail_inc_y() -> bool:
            """$B9E0: shared tail for effects 3/5."""
            if (frame & 3) != 0:
                return False
            yv = (self.get(yvar) + 1) & 0xFF
            self.set(yvar, yv)
            if yv != int(ins["y_wrap_max"]):
                return False
            self.set(yvar, int(ins["y_wrap_min"]) & 0xFF)
            self.set(ins["room_var"], (self.get(ins["room_var"]) + 1) & 0xFF)
            add_x_0x80(0)
            return False

        if eff == 0x0C:
            self.set(tvar, (self.get(tvar) - 1) & 0xFF)
            if (frame & 1) == 0:
                inc_x()
            tail_b948()
        elif eff == 0x0B:
            if (frame & 1) == 0:
                inc_x()
            tail_b961()
        elif eff == 0x0A:
            self.set(tvar, (self.get(tvar) - 1) & 0xFF)
            if (frame & 1) == 0:
                dec_x()
            tail_b948()
        elif eff == 0x09:
            tail_b961()
        else:
            if (frame & 1) != 0:
                self._b8c5_tail(ins)
                return
            self.set(tvar, (self.get(tvar) - 1) & 0xFF)
            if eff == 1:
                inc_x()
                tail_dec_y()
            elif eff == 2:
                inc_x()
            elif eff == 3:
                inc_x()
                tail_inc_y()
            elif eff == 5:
                dec_x()
                tail_inc_y()
            elif eff == 6:
                dec_x()
            elif eff == 7:
                dec_x()
                tail_dec_y()
        self._b8c5_tail(ins)

    def _b8c5_tail(self, ins: dict[str, Any]) -> None:
        cv = ins["cooldown_var"]
        if self.get(cv) != 0:
            self.set(cv, (self.get(cv) - 1) & 0xFF)

    # -- Phase 11 operations -------------------------------------------
    def _op_audio_driver_tick(self, ins: dict[str, Any]) -> None:
        if self._audio_core is None:
            raise GameIrRuntimeError("audio_driver_tick: IR has no audio.driver configuration")
        state = self._audio_load_state()
        writes = self._audio_core.tick()
        self._audio_store_state(state)
        # The driver's own $4015=$0F/zero-initialisation writes are included after the
        # $4015 from the channel-loop helper in the exact execution order produced above.
        for reg, val in writes:
            self._emit_apu(reg, val)

    def _room_script_meter_add(self, ins: dict[str, Any], cfg: dict[str, Any], amount: int) -> None:
        self._meter_add_core(amount=int(amount), value_var=cfg["value_var"], display_var=cfg["display_var"],
                             timer_var=cfg["timer_var"], mode_var=cfg["mode_var"],
                             clear_vars=list(cfg.get("clear_vars", [])), sound_id=int(cfg["sound_id"]),
                             hud_refresh_event=cfg["hud_refresh_event"],
                             decor_state_var=cfg.get("decor_state_var"),
                             decor_state_on_increment=int(cfg.get("decor_state_on_increment", 0)),
                             sound_target_var=cfg.get("sound_target_var"),
                             dialog_mode_var=cfg.get("dialog_mode_var"),
                             retry_counter_var=cfg.get("retry_counter_var"),
                             retry_gate_var=cfg.get("retry_gate_var"),
                             retry_gate_value=cfg.get("retry_gate_value"))

    def _invoke_proc(self, name: str) -> None:
        if name not in self.procedures:
            raise GameIrRuntimeError(f"call to undefined process {name!r}")
        if len(self._proc_stack) >= MAX_CALL_DEPTH:
            raise GameIrRuntimeError(f"call depth exceeded calling {name!r}")
        self._proc_stack.append(name)
        try:
            self.run_steps(self.procedures[name]["steps"])
        except _ReturnProc:
            pass
        finally:
            self._proc_stack.pop()

    def _op_room_scripts_tick(self, ins: dict[str, Any]) -> None:
        sc = self._require_scene()
        stream = sc.get("room_script_stream")
        if not isinstance(stream, dict):
            return
        self.set(ins["result_var"], 0)
        frame = self.get(ins["frame_var"])
        px = self.get(ins["player_world_x_var"]) & 0xFFFF
        py = self.get(ins["player_screen_y_var"]) & 0xFF
        anim_state = self.get(ins["player_anim_state_var"])
        anim_index = self.get(ins["player_anim_index_var"])
        raw = self.get(ins["input_raw_var"])
        left = (self.get(ins["left_x_var"]) | (self.get(ins["left_x_hi_var"]) << 8)) & 0xFFFF
        room_id = self.get(ins["room_id_var"]) & 0xFF
        meter_cfg = ins["meter"]
        svars = ins["vars"]
        cursor_var = ins.get("oam_cursor_var")
        cursor = self.get(cursor_var) if cursor_var else None
        for entry in stream.get("entries", []):
            kind = entry["kind"]
            params = entry.get("parameters", {})
            if kind == "meter_bonus_object":
                wx = int(params["world_x"]) & 0xFFFF
                sy = int(params["screen_y"]) & 0xFF
                if ((wx - left) & 0xFFFF) >> 8 != 0:
                    continue
                if cursor_var:
                    c = self.get(cursor_var)
                    c = self._d7bf_advance(self._d7bf_advance(c))
                    self.set(cursor_var, c)
                if self._f81a_overlap(wx, (sy + 8) & 0xFF, 9, 26, px, py):
                    # $87E4 -> LDA #2; JMP $F328
                    self._room_script_meter_add(ins, meter_cfg, 2)
                    self.set(ins["result_var"], 1)
            elif kind == "ambient_b8c5":
                self._op_b8c5_ambient_tick(ins["ambient"])
                if cursor_var:
                    amb_room = self.get(svars["ambient_room_var"])
                    if amb_room == room_id:
                        ax = self.get(svars["ambient_x_lo_var"]) | (self.get(svars["ambient_x_hi_var"]) << 8)
                        diff = (ax - left) & 0xFFFF
                        c = self._d7dd_advance(self.get(cursor_var), diff & 0xFF, (diff >> 8) & 0xFF)
                        self.set(cursor_var, c)
            elif kind == "ambient_overlap_cooldown":
                # $9390: player state $10, no ambient lock/cooldown, queue B3 != $32,
                # ambient in current room, F84C box center (ambient.x+8, ambient.y) half 10x30,
                # ambient effect < 8 -> cooldown=$1C and SFX 6.
                if anim_state != 0x10:
                    continue
                if self.get(svars["ambient_lock_var"]) != 0:
                    continue
                if self.get(svars["ambient_cooldown_var"]) != 0:
                    continue
                if self.get(ins["queue_b3_var"]) == 0x32:
                    continue
                if self.get(svars["ambient_room_var"]) != room_id:
                    continue
                ax = self.get(svars["ambient_x_lo_var"]) | (self.get(svars["ambient_x_hi_var"]) << 8)
                ay = self.get(svars["ambient_y_var"])
                if not self._f84c_overlap((ax + 8) & 0xFFFF, 0x0A, ay, 0x1E, px, py):
                    continue
                if self.get(svars["ambient_effect_var"]) >= 8:
                    continue
                self.set(svars["ambient_cooldown_var"], 0x1C)
                self._emit_sound(6, ins.get("sfx_ambient_resource", "audio.sfx_6"),
                                 target_var=ins["last_sfx_var"])
                self.set(ins["result_var"], 1)
            elif kind == "region_meter_effect":
                # $AE0B-$AE9E fixed room-0x0E region effect: gameplay meter trigger/gate, $35 offset,
                # $D63E metasprite draw at world x 0x051C and the $D7BF vertical run at 0x0518.
                tvar = svars["ae0b_timer_var"]
                tmr = self.get(tvar)
                v35 = 0
                if tmr != 0:
                    if tmr != 1 and (frame & 3) == 0:
                        tmr = (tmr - 1) & 0xFF
                        self.set(tvar, tmr)
                    index = 0x78
                else:
                    index = 0x74
                    if self._f84c_overlap(1300, 40, 176, 40, px, py):
                        dx = (1300 - px) & 0xFFFF
                        if not (dx & 0x8000):
                            if dx < 0x1E:
                                if dx < 3 and self.get(meter_cfg["mode_var"]) == 0:
                                    self._room_script_meter_add(ins, meter_cfg, 0x60)
                                    self.set(ins["result_var"], 1)
                                v35 = 0x1E if dx < 3 else (0x1E - dx) & 0xFF
                            # $AE68 magic check ($C3/$C4 == $A7/$AD) never matched in captures;
                            # when unmatched the index is frame-derived ($AE8A).
                            index = (0x74 + ((frame >> 3) & 3)) & 0xFF
                        else:
                            index = (0x74 + ((frame >> 3) & 3)) & 0xFF
                y31 = ((0x8F + (tmr - 4 if tmr != 0 else 0) + v35) & 0xFF)
                if cursor_var and self.ir.get("resources", {}).get("metasprite_descriptors"):
                    cursor = self.get(cursor_var)
                    x1 = (0x051C - left) & 0xFFFF
                    cursor, _, _ = self._metasprite_draw_core(
                        "metasprite.descriptors_E383", index, x1 & 0xFF, (x1 >> 8) & 0xFF, y31, False, cursor)
                    x2 = (0x0518 - left) & 0xFFFF
                    if ((x2 >> 8) & 0xFF) == 0:
                        y33 = (y31 + 0xEC) & 0xFF
                        while True:
                            cursor = self._d7bf_advance(cursor)
                            y33 = (y33 - 8) & 0xFF
                            if y33 < 0x77:
                                break
                    self.set(cursor_var, cursor)
            elif kind == "t13_slot_scan":
                if ins.get("display_slot_offset_var"):
                    # $8966 scans slots 0..9 (even frame, ends at 45) or 9..0 (odd frame, ends at 0)
                    self.set(ins["display_slot_offset_var"], 45 if (frame & 1) == 0 else 0)
                if ins.get("display_slot_vars"):
                    self._room_script_t13_slot_scan(ins, cursor_var)
                else:
                    if cursor_var:
                        c = self.get(cursor_var)
                        for obj in sc.get("world_objects", []):
                            inter = obj.get("interaction", {})
                            if inter.get("kind") == "collectible" and inter.get("active_var"):
                                if self.get(inter["active_var"]) == 0:
                                    continue
                            diff = (int(obj["world_x"]) - left) & 0xFFFF
                            c = self._d7dd_advance(c, diff & 0xFF, (diff >> 8) & 0xFF)
                        self.set(cursor_var, c)
                    self._op_world_objects_tick(ins["t13"])
            elif kind in ("oam_priority_pass", "room_ready_banner"):
                # $F4B8/$B8A3 OAM priority-bit attribute pass and $BDE3 room-ready banner:
                # presentation-only; no mapped gameplay state or sound request.
                continue
            elif kind == "vertical_lift_object":
                cfg = ins.get("lift")
                if not isinstance(cfg, dict):
                    raise GameIrRuntimeError("vertical_lift_object requires room_scripts_tick.lift config")
                self._room_script_vertical_lift(cfg, room_id, px, py, left, cursor_var, ins)
            elif kind in ("ambient_bank14_effect", "ambient_bank14_effect_befc", "ambient_bank14_effect_bee1", "ambient_bank14_effect_bed4"):
                cfg = ins.get("ambient_bee1")
                if not isinstance(cfg, dict):
                    raise GameIrRuntimeError("ambient_bank14_effect requires room_scripts_tick.ambient_bee1 config")
                self._room_script_ambient_bee1(cfg, room_id, px, cursor_var, ins, kind)
            elif kind == "secret_trigger_99fd":
                cfg = ins.get("secret_99fd")
                if not isinstance(cfg, dict):
                    raise GameIrRuntimeError("secret_trigger_99fd requires room_scripts_tick.secret_99fd config")
                self._room_script_secret_99fd(cfg, px, py, ins)
            elif kind == "region_damage_effect":
                cfg = ins.get("region_b036")
                if not isinstance(cfg, dict):
                    raise GameIrRuntimeError("region_damage_effect requires room_scripts_tick.region_b036 config")
                self._room_script_region_b036(cfg, px, py, ins, meter_cfg)
            elif kind == "region_decor_b1":
                cfg = ins.get("region_decor_b1")
                if not isinstance(cfg, dict):
                    raise GameIrRuntimeError("region_decor_b1 requires room_scripts_tick.region_decor_b1 config")
                prof = cfg
                if isinstance(cfg.get("profiles"), dict):
                    prof = cfg["profiles"].get(entry.get("handler_cpu"), cfg)
                target = self.get(cfg["target_var"])
                for rule in prof["rules"]:
                    if px >= int(rule["min_x"]) and (rule.get("max_x") is None or px < int(rule["max_x"])):
                        target = int(rule["value"])
                        break
                else:
                    target = int(prof.get("default", target))
                self.set(cfg["target_var"], target)
            elif kind == "bridge_animation":
                cfg = ins.get("bridge_animation")
                if not isinstance(cfg, dict):
                    raise GameIrRuntimeError("bridge_animation requires room_scripts_tick.bridge_animation config")
                self._room_script_bridge(cfg, ins, cursor_var)
            elif kind == "mine_cart_trigger":
                cfg = ins.get("mine_cart_trigger")
                if not isinstance(cfg, dict):
                    raise GameIrRuntimeError("mine_cart_trigger requires room_scripts_tick.mine_cart_trigger config")
                self._room_script_cart(cfg, ins, cursor_var)
            elif kind == "dynamite_blast_sequence":
                cfg = ins.get("dynamite_blast_sequence")
                if not isinstance(cfg, dict):
                    raise GameIrRuntimeError("dynamite_blast_sequence requires room_scripts_tick.dynamite_blast_sequence config")
                self._room_script_dynamite(cfg, ins, cursor_var)
            elif kind == "control_machine_draw":
                cfg = ins.get("control_machine_draw")
                if not isinstance(cfg, dict):
                    raise GameIrRuntimeError("control_machine_draw requires room_scripts_tick.control_machine_draw config")
                self._room_script_control_machine(cfg, ins, cursor_var)
            elif kind == "bank8_scratch_particles":
                cfg = ins.get("b9fa_scratch_particles")
                if not isinstance(cfg, dict):
                    raise GameIrRuntimeError("bank8_scratch_particles requires room_scripts_tick.b9fa_scratch_particles config")
                self._room_script_b9fa(cfg, ins, cursor_var)
            elif kind == "bonus_entity_group_room11":
                cfg = ins.get("b252_bonus_group")
                if not isinstance(cfg, dict):
                    raise GameIrRuntimeError("bonus_entity_group_room11 requires room_scripts_tick.b252_bonus_group config")
                self._room_script_b252(cfg, ins, cursor_var)
            elif kind == "bonus_entity_group_room2f":
                cfg = ins.get("b129_bonus_group")
                if not isinstance(cfg, dict):
                    raise GameIrRuntimeError("bonus_entity_group_room2f requires room_scripts_tick.b129_bonus_group config")
                self._room_script_b129(cfg, ins, cursor_var)
            elif kind == "dragon_egg_lair_effect":
                cfg = ins.get("dragon_egg_lair")
                if not isinstance(cfg, dict):
                    raise GameIrRuntimeError("dragon_egg_lair_effect requires room_scripts_tick.dragon_egg_lair config")
                self._room_script_b43f(cfg, ins, cursor_var)
            elif kind in ("presentation_only", "oam_priority_pass_alt", "bank8_presentation",
                          "decor_animation", "unmodeled_script_handler"):
                # Declared presentation-only handlers (no gameplay state, cursor or RNG effect).
                continue
            else:
                raise GameIrRuntimeError(f"unknown room script handler kind {kind!r}")

    def _room_script_vertical_lift(self, cfg: dict[str, Any], room_id: int, px: int, py: int,
                                   left: int, cursor_var: str | None, ins: dict[str, Any]) -> None:
        """Bank-0 $9DDC-$9FED vertical lift object (room table $9DA6 stride 6)."""
        vals = self.res.table_values(cfg["table_resource"])
        stride = int(cfg["table_stride"])
        idx = -1
        n = len(vals) // stride
        for i in range(n):
            if vals[i * stride] == room_id:
                idx = i
                break
        if idx < 0:
            return
        p_hi = (px >> 8) & 0xFF
        if vals[idx * stride] == 0x2F and p_hi >= 6:
            idx += 1
            if idx >= n:
                return
        b = idx * stride
        wx = vals[b + 1] | (vals[b + 2] << 8)
        y_top = vals[b + 3]
        y_alt = vals[b + 4]
        y_enable = vals[b + 5]
        flag_vars = cfg["flag_vars"]
        if idx >= len(flag_vars):
            raise GameIrRuntimeError("vertical_lift_object: flag_vars too short")
        flag_var = flag_vars[idx]
        sy = self.get(cfg["state_y_var"])
        mode = self.get(cfg["state_mode_var"])
        if sy == 0:
            sy = y_top
            if self.get(flag_var) == 0 or py >= 0x5A:
                if y_enable != 0:
                    sy = y_alt
        overlap = self._f81a_overlap(wx, sy, 9, 26, px, py)
        diff = (wx - left) & 0xFFFF
        sx_hi = (diff >> 8) & 0xFF
        if overlap:
            if mode == 0x80:
                mode = 0
        else:
            if mode == 0:
                mode = 0x80
        if mode == 0x80:
            if sx_hi == 0 and self.get(flag_var) != 0:
                if sy == y_top:
                    if py > ((y_alt + 0xCE) & 0xFF):
                        mode = 2
                else:
                    if py <= ((y_top + 0x1E) & 0xFF):
                        mode = 0xFE
        if mode != 0x80:
            activate = True
            if mode == 0:
                if self.get(flag_var) != 0 and self.get(cfg["player_anim_state_var"]) == 0x11 and overlap:
                    # $9ED3-$9EF1: engage ride; D0C8(A=$12) sets riding state, mode = +1/-1
                    self._emit_sound(int(cfg["sfx_start_id"]), cfg.get("sfx_start_resource"),
                                     target_var=cfg.get("last_sfx_var"))
                    self.set(cfg["player_b5_var"], 6)
                    self.set(cfg["anim_arg_var"], 0x12)
                    self._invoke_proc(cfg["anim_proc"])
                    if sy != y_top:
                        self.set(cfg["player_b5_var"], 5)
                        mode = 0xFF
                    else:
                        mode = 0x01
                else:
                    activate = False
            if activate:
                new_y = (sy + mode) & 0xFF
                if new_y == y_top or new_y == y_alt:
                    sy = new_y
                    mode = 0
                    if overlap:
                        self._emit_sound(int(cfg["sfx_arrive_id"]), cfg.get("sfx_arrive_resource"),
                                         target_var=cfg.get("last_sfx_var"))
                        self.set(cfg["player_b5_var"], 0)
                        self.set(cfg["anim_arg_var"], 0)
                        self._invoke_proc(cfg["anim_proc"])
                else:
                    sy = new_y
        self.set(cfg["state_y_var"], sy)
        self.set(cfg["state_mode_var"], mode & 0xFF)
        self.set(cfg["state_overlap_var"], 1 if overlap else 0)
        # drawing ($9F25-$9FD6): D7BF sprites increment the OAM cursor
        if cursor_var:
            cnt = 0
            lo = diff & 0xFF
            hi = sx_hi
            # $9F25: $26/$27 = screen x; then low += F4 (-12) and high += FF + carry
            t = lo + 0xF4
            lo = t & 0xFF
            hi = (hi + 0xFF + (1 if t > 0xFF else 0)) & 0xFF
            if hi == 0:
                cnt += 2
            t = lo + 8
            lo = t & 0xFF
            hi = (hi + (1 if t > 0xFF else 0)) & 0xFF
            if hi == 0:
                cnt += 2
            t = lo + 8
            lo = t & 0xFF
            hi = (hi + (1 if t > 0xFF else 0)) & 0xFF
            if hi == 0:
                cnt += 2
            t = lo + 0xF8
            lo = t & 0xFF
            hi = (hi + 0xFF + (1 if t > 0xFF else 0)) & 0xFF
            if hi == 0:
                y_cur = (sy - 0x20 + 0xF8) & 0xFF
                y_lim = (((y_top + 0xF8 + 0xF8) & 0xFF) + 0xE8) & 0xFF
                cnt += 1
                guard = 0
                while True:
                    guard += 1
                    if guard > 64:
                        break
                    if y_cur >= y_lim:
                        y_cur = (y_cur - 8) & 0xFF
                        cnt += 1
                    else:
                        break
            if cnt:
                # $9F47-$9FCE: each visible lift sprite is drawn through $D7BF, which writes +4 to
                # $15 and stops (keeps 0) once the cursor has wrapped to zero.
                cursor = self.get(cursor_var)
                for _ in range(cnt):
                    cursor = self._d7bf_advance(cursor)
                self.set(cursor_var, cursor)
        if self.get(cfg["player_anim_state_var"]) == 0x12:
            self.set(cfg["player_screen_y_var"], (sy + 2) & 0xFF)

    def _room_script_ambient_bee1(self, cfg: dict[str, Any], room_id: int, px: int,
                                  cursor_var: str | None, ins: dict[str, Any], kind: str = "ambient_bank14_effect") -> None:
        """Fixed $F9DE/$F9D6/$F9E6 -> bank-14 $BEE1/$BEFC/$BED4 ambient: $B4/$B5 update and RNG OAM loop."""
        if kind == "ambient_bank14_effect_bed4":
            if not (3 <= (px >> 8) < 7):
                return
        elif kind in ("ambient_bank14_effect", "ambient_bank14_effect_bee1"):
            gate_room = cfg.get("gate_room_id")
            if gate_room is not None and room_id == int(gate_room) and (px >> 8) < int(cfg["gate_world_x_hi_lt"]):
                return
        if cfg.get("gate_world_x_hi_range") is not None:
            wxh = px >> 8
            rng = cfg["gate_world_x_hi_range"]
            if not (int(rng[0]) <= wxh < int(rng[1])):
                return
        b4_var = cfg["b4_var"]
        b4 = self.get(b4_var)
        skip_clamp = kind == "ambient_bank14_effect_befc" or bool(cfg.get("skip_negative_clamp", False))
        if not skip_clamp and (b4 & 0x80) and b4 < 0xDC:
            b4 = 0xDC
        frame = self.get(ins["frame_var"])
        if (frame & 3) == 0:
            if b4 == 0:
                if (self.get(cfg["rng_b_var"]) & 3) == 0:
                    b4 = 0x7F
            b4 = (b4 + 1) & 0xFF
        self.set(b4_var, b4)
        cursor = self.get(cursor_var) if cursor_var else 0
        if cursor != 0:
            rng_vars = list(cfg["rng_vars"])
            rng_res = cfg["rng_result_var"]
            x = cursor & 0xFF
            guard = 0
            while x != 0:
                guard += 1
                if guard > 64:
                    raise GameIrRuntimeError("ambient_bank14_effect RNG loop overflow")
                self._rng_step(rng_vars, rng_res)
                x = (x + 4) & 0xFF
        if (b4 & 0x80) and b4 != 0x80 and b4 < 0xC8:
            self.set(cfg["b5_var"], 4)

    def _room_script_secret_99fd(self, cfg: dict[str, Any], px: int, py: int, ins: dict[str, Any]) -> None:
        """Bank-0 $99FD-$9A7A: Room 0x0F special secret draw/trigger (gameplay branch)."""
        if (px >> 8) >= int(cfg["gate_world_x_hi_lt"]):
            return
        if self.get(cfg["secret_flag_var"]) != 0:
            return
        if self.get(cfg["player_anim_state_var"]) == 0x10 and self.get(cfg["queue_b3_var"]) != 0x24:
            # original loads A=$0599 (LDX #$B0 is overwritten by LDX #$14, leaving A=queue.b3)
            cy = self.get(cfg["queue_b3_var"])
            if self._f84c_overlap(int(cfg["overlap_x"]), int(cfg["overlap_half_x"]), cy,
                                  int(cfg["overlap_half_y"]), px, py):
                self.set(cfg["anim_arg_var"], 0x11)
                self._invoke_proc(cfg["anim_proc"])
                self.set(cfg["player_anim_index_var"], (self.get(cfg["player_anim_index_var"]) + 1) & 0xFF)

    def _room_script_region_b036(self, cfg: dict[str, Any], px: int, py: int,
                                 ins: dict[str, Any], meter_cfg: dict[str, Any]) -> None:
        """Bank-0 $B036-$B061 region hazard: F84C box, screen_y=$BA, F328(+$60), anim request 6."""
        if not self._f84c_overlap(int(cfg["center_x"]), int(cfg["half_width"]), int(cfg["center_y"]),
                                  int(cfg["half_height"]), px, py):
            return
        self.set(cfg["player_screen_y_var"], int(cfg["screen_y_set"]) & 0xFF)
        self._room_script_meter_add(ins, meter_cfg, int(cfg["meter_add"]))
        ad = self.get(cfg["player_anim_desired_var"])
        if ad in tuple(cfg["anim_forbidden"]):
            return
        self.set(cfg["anim_arg_var"], int(cfg["anim_request"]))
        self._invoke_proc(cfg["anim_proc"])

    @staticmethod
    def _d521_advance(cursor: int, count: int) -> int:
        """$D521/$D522 sprite cursor advance: stop when cursor wraps to 0."""
        for _ in range(count):
            if cursor == 0:
                break
            cursor = (cursor + 4) & 0xFF
            if cursor == 0:
                break
        return cursor

    def _op_oam_player_sprites(self, ins: dict[str, Any]) -> None:
        """Advance the OAM cursor by the player metasprite sprite count ($D02C/$D521/D522)."""
        cursor = self.get(ins["cursor_var"])
        frame = self.get(ins["frame_var"]) & 0xFF
        tile = self.get(ins["tile_var"]) & 0xFF
        flip = bool(self.get(ins["flip_var"]) & 0x80)
        b5 = self.get(ins["b5_var"]) & 0xFF
        ic = ins.get("idle_composite")
        vr = ins.get("variant_rule")
        n = 0
        sd = ins.get("stun_draw")
        if sd is not None:
            if (self.get(sd["screen_y_var"]) >= int(sd["screen_y_min"])
                    and self.get(sd["anim_state_var"]) >= int(sd["min_anim_state"])
                    and self.get(sd["fall_counter_var"]) != 0):
                sidx = (int(sd["frame_base"]) + ((frame >> int(sd["frame_shift"])) & int(sd["frame_mask"]))) & 0xFF
                sn = len(self.res.metasprite(ins["metasprite_table_ref"], sidx, False))
                cursor = self._d521_advance(cursor, sn)
                n += sn
        if ic is not None and tile < int(ic["threshold"]):
            fa = ic["frame_a"]
            frame_a = (frame >> int(fa["shift"])) & int(fa["mask"])
            frame_b = (int(ic["frame_b_base"]) + self.get(ic["frame_b_add_var"])) & 0xFF
            na = len(self.res.metasprite(ins["metasprite_table_ref"], frame_a, False))
            nb = len(self.res.metasprite(ins["metasprite_table_ref"], frame_b, False))
            cursor = self._d521_advance(cursor, na + nb)
            n += na + nb
        else:
            frame_sel = tile
            if vr is not None:
                lo, hi = int(vr["tile_range"][0]), int(vr["tile_range"][1])
                if lo <= frame_sel <= hi and self.get(vr["var"]) >= int(vr["min"]):
                    frame_sel = (frame_sel + int(vr["add"])) & 0xFF
            nn = len(self.res.metasprite(ins["metasprite_table_ref"], frame_sel, flip))
            cursor = self._d521_advance(cursor, nn)
            n += nn
        self.set(ins["cursor_var"], cursor)
        if ins.get("count_var") is not None:
            self.set(ins["count_var"], n & 0xFF)


    def _op_exit_transition_check(self, ins: dict[str, Any]) -> None:
        sc = self._require_scene()
        self.set(ins["result_var"], 0)
        if ins.get("nmi_skip_var") is not None:
            self.set(ins["nmi_skip_var"], 0)
        room_id = self.get(ins["room_id_var"]) & 0xFF
        wx = self.get(ins["player_world_x_var"]) & 0xFFFF
        sy = self.get(ins["player_screen_y_var"]) & 0xFF
        anim_state = self.get(ins["anim_state_var"]) & 0xFF
        exit_kind = None
        if sy >= 0xBE:
            exit_kind = "bottom"
        elif sy < 0x1C:
            if anim_state in (3, 4, 5) and sy >= 0x14:
                exit_kind = None
            else:
                exit_kind = "top"
        if exit_kind is None:
            # $83E4: lock cleared when the player is not in an exit zone/branch.
            if 0x1C <= sy < 0xBE:
                self.set(ins["lock_var"], 0)
            return
        if self.get(ins["lock_var"]) != 0:
            return
        lists = sc.get("exit_lists") or {}
        spec = lists.get(exit_kind)
        if not isinstance(spec, dict):
            return
        target = 0xFF
        selected_rec = None
        for rec in spec.get("records", []):
            if int(rec["threshold"]) >= wx:
                target = int(rec["target_room"]) & 0xFF
                selected_rec = rec
                break
        if target == 0xFF:
            self.set(ins["lock_var"], 1)
            return
        # Optional declarative timing rule: a long exit-load path can miss the next vblank NMI.
        if ins.get("nmi_skip_var") is not None and selected_rec is not None:
            limit = selected_rec.get("resume_nmi_skip_world_x_lt")
            if limit is not None and wx < int(limit):
                self.set(ins["nmi_skip_var"], 1)
        # $83E9/$83B6 commit
        self.set(ins["room_id_var"], target)
        if exit_kind == "bottom":
            self.set(ins["player_screen_y_var"], (sy - 0xA0) & 0xFF)
        else:
            if self.get(ins["submode_var"]) != 0:
                self.set(ins["vel_y_var"], 0xF8)
            self.set(ins["player_screen_y_var"], (sy + 0xA0) & 0xFF)
        if ins.get("scroll_fine_var"):
            self.set(ins["scroll_fine_var"], 0)
        self.set(ins["out_exit_kind_var"], 1 if exit_kind == "top" else 2)
        # 845E -> F8E6 room-visit reward
        score_add = int(ins["score_add"])
        digits = int(ins["score_digits"])
        groups = self.res.table_values(ins["group_table"])
        masks = self.res.table_values(ins["mask_table"])
        group = groups[target] & 0xFF
        mask = masks[target & 7] & 0xFF
        vvars = list(ins["visited_vars"])
        if group < len(vvars):
            b = self.get(vvars[group])
            if not (b & mask):
                self.set(vvars[group], (b | mask) & 0xFF)
                cur = self.get(ins["score_var"])
                new = (cur + score_add) % (10 ** digits)
                self.set(ins["score_var"], new)
                self._emit({"type": "score", "amount": score_add, "score": new})
        # 84CF/84D2: deferred song request on room change. With song_pending_var the compare/set
        # ($84D7-$84E6) is deferred to the start of the next tick (before that tick's NMI audio
        # decrement), matching the original blocking routine crossing the vblank boundary.
        song_table = self.res.table_values(ins["song_table"])
        song = song_table[target] & 0xFF
        if ins.get("song_pending_var"):
            if song != self.get(ins["desired_song_var"]):
                self.set(ins["song_pending_var"], 1)
        elif song != self.get(ins["desired_song_var"]):
            self.set(ins["desired_song_var"], song)
            self.set(ins["countdown_var"], 120)
        # C500 load begins on the next tick; $83F2/845E/84CF run at this tick's game phase.
        # $84C2-$84CC: every room change resets the $9DDC lift state bytes
        for rv in ins.get("room_change_reset", []):
            self.set(rv["var"], int(rv["value"]))
        rei = ins.get("room_entry_init")
        if isinstance(rei, dict):
            self._apply_room_entry_init(rei)
        target_scene = None
        for s2 in self.ir.get("scenes", []):
            if int(s2.get("room_id", -1)) == target:
                target_scene = s2
                break
        if target_scene is None or "load" not in target_scene:
            raise GameIrRuntimeError(f"exit transition to unmodeled room {target}")
        self.set(ins["loading_var"], 1)
        if ins.get("exit_load_var") is not None:
            self.set(ins["exit_load_var"], 1)
        base_ticks = int(target_scene["load"]["ticks"])
        load_ticks = int(selected_rec.get("load_ticks", 13)) if selected_rec is not None else 13
        if ins.get("short_load_var") is not None and load_ticks < base_ticks:
            # Exit-path C500 begins inside player_update rather than at the end-of-frame
            # transition path; the blocking load normally completes one vblank sooner (13 ticks
            # for Rooms 0x0D/0x0E, observed frames 1979->1993 / 2094->2108 / 2279->2293).
            # Target Room 0x0F carries an 8-entry inline CHR list and takes 14 ticks
            # (observed C500 frame 1844 -> 888D frame 1857 in the Room 0x0E bottom exit probe).
            self.set(ins["short_load_var"], 1)
            self.set(ins["ticks_left_var"], (base_ticks - 1) & 0xFF)
        else:
            if ins.get("short_load_var") is not None:
                self.set(ins["short_load_var"], 0)
            self.set(ins["ticks_left_var"], base_ticks & 0xFF)
        if ins.get("audio_pause_var") is not None:
            pause_step = selected_rec.get("audio_pause_step") if selected_rec is not None else None
            if pause_step is not None:
                total_steps = base_ticks if not (ins.get("short_load_var") is not None and self.get(ins["short_load_var"]) != 0 and load_ticks < base_ticks) else base_ticks - 1
                left_at_step = total_steps - int(pause_step) + 1
                self.set(ins["audio_pause_var"], left_at_step & 0xFF if left_at_step > 0 else 0)
            else:
                self.set(ins["audio_pause_var"], 0)
        self.set(ins["result_var"], 1)
        self._emit({"type": "emit", "event": "scene.exit_transition",
                    "values": {"room": target, "from_room": room_id,
                               "exit_kind": 1 if exit_kind == "top" else 2,
                               "world_x": wx, "screen_y": self.get(ins["player_screen_y_var"])}})

    def _op_t02_init_handlers(self, ins: dict[str, Any]) -> None:
        """$868F T02 room-enter init-handler scan ($9FA9 table), including the
        handler-6 init routine $969A.  Handlers 0/2/3 use the no-op stub $9FC3
        which does not advance the shared $D5 state pointer; handler-6 writes its
        initial x/dir bytes at the current pointer (as observed: Room 0x0D load
        leaves $04E5=$B0, $04E6=$04, $04E7=$FF)."""
        sc = self._require_scene()
        cfg = sc.get("load") or {}
        handlers = cfg.get("t02_init_handlers")
        if not handlers:
            return
        base_svars = list(ins["state_byte_vars"])
        ptr = 0
        for h in handlers:
            kind = h["init_kind"]
            if kind == "noop_no_advance":
                continue
            svars = list(h.get("target_vars", base_svars))
            if kind == "moving_meter_platform_init":
                vals = self.res.table_values(h["table_resource"])
                base = int(h["table_entry_index"]) * int(h["table_stride"])
                x_max_lo = vals[base + 2]; x_max_hi = vals[base + 3]
                # init compares current x against table min/max in the original
                # inverted order; for every possible current value it ends by
                # writing x_max (table+2/+3) and dir=$FF at pointer+2.
                if ptr + 2 >= len(svars):
                    raise GameIrRuntimeError("t02_init_handlers: state pointer out of range")
                self.set(svars[ptr], x_max_lo)
                self.set(svars[ptr + 1], x_max_hi)
                self.set(svars[ptr + 2], 0xFF)
                ptr += 4
            elif kind == "bouncing_meter_object_init":
                vals = self.res.table_values(h["table_resource"])
                base = int(h["table_entry_index"]) * int(h["table_stride"])
                x_max_lo = vals[base + 2]; x_max_hi = vals[base + 3]
                # $9924-$9980: the inverted min/max clamp ends with x=x_max for every
                # table with x_min < x_max; only x low/high are written to ($D5) and
                # the state pointer advances by 4 (end of room 15 T02 scan).
                if ptr + 2 >= len(svars):
                    raise GameIrRuntimeError("t02_init_handlers: state pointer out of range")
                self.set(svars[ptr], x_max_lo)
                self.set(svars[ptr + 1], x_max_hi)
                ptr += 4
            else:
                raise GameIrRuntimeError(f"unknown t02 init kind {kind!r}")

    def _op_hidden_secrets_tick(self, ins: dict[str, Any]) -> None:
        """Bank-13 $B31F hidden-secret scan/draw routine (gameplay side only).

        Runs after player_update / before T02 dispatch whenever the main-loop $0590
        cooldown is zero.  Presentation drawing ($D7BF), popup state ($058B/$076F/
        $0770) and the $0590 cooldown are not mapped gameplay state; the secret
        availability bitfield ($074F-$0756, grouped by $C200 and masked by $F918),
        overlap test, +10 score ($D3F4 A=1,Y=2) and SFX 20 ($F98D A=20) are exact.
        """
        room = self.get(ins["room_id_var"]) & 0xFF
        px = self.get(ins["player_screen_x_var"]) & 0xFF
        py = self.get(ins["player_screen_y_var"]) & 0xFF
        cooldown_var = ins.get("cooldown_var")
        popup_var = ins.get("popup_var")
        if cooldown_var is not None:
            cd = self.get(cooldown_var)
            if cd != 0:
                cd = (cd - 1) & 0xFF
                self.set(cooldown_var, cd)
                if cd != 0:
                    return
        if popup_var is not None and self.get(popup_var) != 0 and ins.get("increment_popup", True):
            pv = (self.get(popup_var) + 1) & 0xFF
            if pv == 0x96:
                pv = 0
            self.set(popup_var, pv)
        anim_tick_var = ins.get("anim_tick_var")
        if anim_tick_var is not None:
            at = (self.get(anim_tick_var) + 1) & 0xFF
            if at == 0x1C:
                at = 0
            self.set(anim_tick_var, at)
        left = (self.get(ins["left_x_var"]) | (self.get(ins["left_x_hi_var"]) << 8)) & 0xFFFF
        rooms = self.res.table_values(ins["room_table"])
        xlos = self.res.table_values(ins["x_lo_table"])
        xhis = self.res.table_values(ins["x_hi_table"])
        ys = self.res.table_values(ins["y_table"])
        groups = self.res.table_values(ins["group_table"])
        masks = self.res.table_values(ins["mask_table"])
        flags = list(ins["secret_flags"])
        i = 0
        while i < len(rooms) and rooms[i] != room:
            i += 1
        while i < len(rooms) and rooms[i] == room:
            group = groups[i] & 0xFF
            mask = masks[i & 7] & 0xFF
            if group >= len(flags):
                raise GameIrRuntimeError(f"hidden secret index {i}: group {group} outside secret_flags")
            fv = flags[group]
            if (self.get(fv) & mask) != 0:
                wx = xlos[i] | (xhis[i] << 8)
                off = (wx - left) & 0xFFFF
                if (off >> 8) == 0:
                    sx = off & 0xFF
                    sy = ys[i] & 0xFF
                    if ins.get("oam_cursor_var"):
                        cv = ins["oam_cursor_var"]
                        self.set(cv, (self.get(cv) + 4) & 0xFF)
                    if (((sx - px + 0x14) & 0xFF) < 0x20) and (((sy - py + 0x1E) & 0xFF) < 0x10):
                        self.set(fv, self.get(fv) ^ mask)
                        amt = int(ins["score_add"])
                        digits = int(ins["score_digits"])
                        new = (self.get(ins["score_var"]) + amt) % (10 ** digits)
                        self.set(ins["score_var"], new)
                        self._emit({"type": "score", "amount": amt, "score": new})
                        self._emit_sound(int(ins["sfx_id"]), ins.get("sfx_resource"))
                        if popup_var is not None:
                            self.set(popup_var, 1)
                            if ins.get("popup_tile_var"):
                                self.set(ins["popup_tile_var"], int(ins.get("popup_tile_value", 0x4F)) & 0xFF)
                            if ins.get("popup_y_var"):
                                self.set(ins["popup_y_var"], (py + int(ins.get("popup_y_offset", 0xEE))) & 0xFF)
                            if ins.get("popup_x_var"):
                                self.set(ins["popup_x_var"], (px + int(ins.get("popup_x_offset", 0xF8))) & 0xFF)
                            if ins.get("popup_step_var"):
                                self.set(ins["popup_step_var"], 0xFF if py < 0x50 else 0x01)
                            if (ins.get("scratch_vars") and ins.get("popup_value_var")
                                    and self.get(ins["popup_value_var"]) == int(ins.get("popup_clear_scratch_value", 1))):
                                for sv in ins["scratch_vars"]:
                                    self.set(sv, 0)
                            if ins.get("song_request") is not None:
                                self._emit({"type": "music", "event": "music.request",
                                            "music_id": int(ins["song_request"]), "resource": None})
                            if ins.get("popup_value_var"):
                                self.set(ins["popup_value_var"], (self.get(ins["popup_value_var"]) - 1) & 0xFF)
            i += 1

    # -- Phase 14 operations (v0.13.0) ---------------------------------
    def _apply_room_entry_init(self, cfg: dict[str, Any]) -> None:
        for v in cfg["scratch_vars"]:
            self.set(v, 0)
        self.set(cfg["decor_state_var"], int(cfg["decor_state_value"]) & 0xFF)
        self.set(cfg["submode_var"], 0)
        self.set(cfg["popup_var"], 0)

    def _op_room_entry_init(self, ins: dict[str, Any]) -> None:
        self._apply_room_entry_init(ins)
        if ins.get("emit_event"):
            self._emit({"type": "emit", "event": ins["emit_event"],
                        "values": {"b1": int(ins["decor_state_value"]) & 0xFF, "ae": 0, "popup": 0}})

    def _camera_left(self, ring: int, mapc: int, fine: int) -> int:
        """Exact $865F-$8694 8/16-bit rotate chain (ADC carry into hi is discarded)."""
        a = (mapc - 8) & 0xFF
        hi = 0
        for _ in range(2):
            c = (a >> 7) & 1
            a = (a << 1) & 0xFF
            hi = ((hi << 1) | c) & 0xFF
        a = (a + (ring & 3)) & 0xFF
        for _ in range(3):
            c = (a >> 7) & 1
            a = (a << 1) & 0xFF
            hi = ((hi << 1) | c) & 0xFF
        a = (a + (fine & 7)) & 0xFF
        return ((hi << 8) | a) & 0xFFFF

    def _op_camera_sync(self, ins: dict[str, Any]) -> None:
        left = self._camera_left(self.get(ins["ring_col_var"]), self.get(ins["map_col_var"]),
                                 self.get(ins["fine_var"]))
        self.set(ins["left_x_var"], left & 0xFF)
        self.set(ins["left_x_hi_var"], (left >> 8) & 0xFF)

    def _op_fc11_tick(self, ins: dict[str, Any]) -> None:
        """$FC11 -> bank 3 $B8ED-$BA31 celebration popup tick (exact cursor count)."""
        if self.get(ins["script_mode_var"]) != 0:
            return
        popup = self.get(ins["popup_var"])
        if popup == 0:
            return
        popup = (popup + 1) & 0xFF
        self.set(ins["popup_var"], popup)
        if popup == int(ins["wrap_value"]):
            self.set(ins["popup_var"], 0)
            return
        frame = self.get(ins["frame_var"]) & 0xFF
        ef = self.get(ins["popup_x_var"])
        if ef != 0x80:
            if ef < 0x80:
                ef = (ef + 1) & 0xFF
            else:
                ef = (ef - 1) & 0xFF
                if ef == 0:
                    ef = 1
            self.set(ins["popup_x_var"], ef)
        f0 = self.get(ins["popup_y_var"])
        f1 = self.get(ins["popup_step_var"])
        if (f1 & 0x80) != 0:
            if f0 != 0x80:
                self.set(ins["popup_y_var"], (f0 - f1) & 0xFF)
        else:
            if f0 != 0x30:
                self.set(ins["popup_y_var"], (f0 - f1) & 0xFF)
        f0 = self.get(ins["popup_y_var"])
        ef = self.get(ins["popup_x_var"])
        ee = popup >> int(ins.get("shift", 2))
        if ee > int(ins["max_stride"]):
            ee = int(ins["max_stride"])
        value = self.get(ins["popup_value_var"]) & 0xFF
        thresholds = [int(x) for x in ins["digit_thresholds"]]
        hundreds = value // thresholds[0]
        rem = value % thresholds[0]
        tens = rem // thresholds[1]
        units = rem % thresholds[1]
        stride = (ee << 1) & 0xFF
        a0 = (ef - stride) & 0xFF
        x_h = x_t = x_u = None
        if (hundreds | tens) == 0:
            x_u = a0
        else:
            a1 = (a0 - stride) & 0xFF
            if hundreds == 0:
                x_t = a1
                x_u = (a1 + 2 * stride) & 0xFF
            else:
                a2 = (a1 - stride) & 0xFF
                x_h = a2
                x_t = (a2 + stride) & 0xFF
                x_u = (a2 + 3 * stride) & 0xFF
        cursor = self.get(ins["cursor_var"])
        cursor_before = cursor
        masks = self.res.table_values(ins["mask_table"])
        row_count = int(ins.get("row_count", 3))
        col_count = int(ins.get("col_count", 5))
        sprite_count = 0

        def draw_digit(digit: int, start_x: int) -> None:
            nonlocal cursor, sprite_count
            if cursor == 0:
                return
            cur_x = start_x
            for r in range(row_count):
                ed = ((ee << 1) + f0) & 0xFF
                m = masks[(digit * row_count + r) % len(masks)]
                for _c in range(col_count):
                    if m & 1:
                        # $B9FC-$BA17: write sprite at Y=cursor; TYA+4; if zero ($15==0xFC wrap)
                        # the original branches to $BA2F storing the OLD Y (252) and returns, so
                        # the cursor remains 252 (never 0). A following digit call with Y=252
                        # emits one more sprite at offset 252 and returns the same way.
                        sprite_count += 1
                        if cursor == 0xFC:
                            return
                        cursor = (cursor + 4) & 0xFF
                    m >>= 1
                    ed = (ed - ee) & 0xFF
                cur_x = (cur_x + ee) & 0xFF

        if (frame & 1) != 0:
            # odd frame: hundreds, tens, units
            if hundreds != 0:
                draw_digit(hundreds, x_h)
            if (tens | hundreds) != 0:
                draw_digit(tens, x_t)
            draw_digit(units, x_u)
        else:
            draw_digit(units, x_u)
            if (tens | hundreds) != 0:
                draw_digit(tens, x_t)
            if hundreds != 0:
                draw_digit(hundreds, x_h)
        self.set(ins["cursor_var"], cursor)
        if ins.get("emit_event"):
            self._emit({"type": "emit", "event": ins["emit_event"],
                        "values": {"popup": popup, "sprite_count": sprite_count,
                                   "cursor_before": cursor_before, "cursor_after": cursor}})

    def _phase14_metasprite_descriptors(self, table_id: str) -> list[dict[str, Any]]:
        """Lazily load a v0.13 metasprite descriptor resource without extending ResourceManager."""
        cache = self.__dict__.setdefault("_phase14_res_cache", {})
        key = ("meta", table_id)
        if key not in cache:
            rec = next((r for r in self.ir.get("resources", {}).get("metasprite_descriptors", [])
                        if r.get("id") == table_id), None)
            if rec is None:
                raise GameIrRuntimeError(f"unknown metasprite descriptor table {table_id}")
            path = self.res._resolve(rec["path"])
            if "sha256" in rec:
                h = hashlib.sha256(path.read_bytes()).hexdigest()
                if h != rec["sha256"]:
                    raise GameIrRuntimeError(f"hash mismatch for metasprite descriptors {table_id}")
            doc = json.loads(path.read_text(encoding="utf-8"))
            if doc.get("format") != "game_ir_metasprite_descriptors_v1":
                raise GameIrRuntimeError(f"metasprite descriptors {table_id}: bad format")
            descs = doc.get("descriptors")
            if not isinstance(descs, list) or len(descs) != int(rec.get("descriptor_count", len(descs))):
                raise GameIrRuntimeError(f"metasprite descriptors {table_id}: descriptor count mismatch")
            cache[key] = descs
        return cache[key]

    def _phase14_item_use_handler(self, handler_index: int) -> dict[str, Any]:
        """Return a v0.13 item-use handler descriptor stored inline in resources.item_use_handlers."""
        cache = self.__dict__.setdefault("_phase14_res_cache", {})
        key = ("handler", int(handler_index))
        if key not in cache:
            rec = next((h for h in self.ir.get("resources", {}).get("item_use_handlers", [])
                        if int(h.get("handler_index", -1)) == int(handler_index)), None)
            if rec is None:
                raise GameIrRuntimeError(f"unknown item use handler {handler_index}")
            cache[key] = rec
        return cache[key]

    def _metasprite_draw_core(self, table_id: str, index: int, x_lo: int, x_hi: int, y: int,
                              mirror: bool, cursor: int) -> tuple[int, int, int]:
        """$D63F-$D7BE metasprite draw; returns (cursor, sprites_emitted, clipped_sprites)."""
        descs = self._phase14_metasprite_descriptors(table_id)
        if index < 0 or index >= len(descs):
            raise GameIrRuntimeError(f"metasprite_draw: descriptor index {index} out of range")
        desc = descs[index]
        if ((x_hi + 1) & 0xFF) >= 3:
            return cursor, 0, 0
        emitted = 0
        clipped = 0
        stopped = False
        for sub in desc.get("subdescriptors", []):
            x_step = int(sub["x_step"])
            y_step = int(sub["y_step"])
            x_off = int(sub["x_offset"])
            y_off = int(sub["y_offset"])
            if mirror:
                x_step = -x_step
            off = x_off if x_step >= 0 else (x_step - x_off)
            y_off_eff = y_off if y_step >= 0 else (y_step - y_off)
            base_x = ((x_lo | (x_hi << 8)) + off) & 0xFFFF
            y_cur = (y + y_off_eff) & 0xFF
            cols = int(sub["columns"])
            rows = int(sub["rows"])
            tiles = sub.get("tiles_row_major", [])
            for r in range(rows):
                cx = base_x
                for c in range(cols):
                    if (r * cols + c) < len(tiles):
                        if ((cx >> 8) & 0xFF) == 0:
                            if cursor != 0:
                                cursor = (cursor + 4) & 0xFF
                                emitted += 1
                                if cursor == 0:
                                    stopped = True
                        else:
                            clipped += 1
                    if stopped:
                        break
                    cx = (cx + x_step) & 0xFFFF
                if stopped:
                    break
                y_cur = (y_cur + y_step) & 0xFF
            if stopped:
                break
        return cursor, emitted, clipped

    def _op_metasprite_draw(self, ins: dict[str, Any]) -> None:
        if "world_x" in ins:
            wx = self.value(ins["world_x"]) & 0xFFFF
            cam = (self.get(ins["camera_left_var"]) | (self.get(ins["camera_left_hi_var"]) << 8)) & 0xFFFF
            sx = (wx - cam) & 0xFFFF
            x_lo, x_hi = sx & 0xFF, (sx >> 8) & 0xFF
        else:
            x_lo = self.get(ins["x_var"]) & 0xFF
            x_hi = self.get(ins["x_hi_var"]) & 0xFF
        index = self.value(ins["descriptor_index"]) & 0xFF
        y = self.value(ins["y"]) & 0xFF
        mirror = bool(self.value(ins["mirror_x"]) & 1) if "mirror_x" in ins else False
        cursor = self.get(ins["cursor_var"])
        cursor_before = cursor
        cursor, emitted, clipped = self._metasprite_draw_core(
            ins["descriptor_table"], index, x_lo, x_hi, y, mirror, cursor)
        self.set(ins["cursor_var"], cursor)
        if ins.get("result_sprites_var"):
            self.set(ins["result_sprites_var"], emitted & 0xFF)
        if ins.get("result_cursor_delta_var"):
            self.set(ins["result_cursor_delta_var"], (cursor - cursor_before) & 0xFF)
        if ins.get("emit_event"):
            self._emit({"type": "emit", "event": ins["emit_event"],
                        "values": {"descriptor": index, "sprites": emitted, "clipped": clipped,
                                   "cursor_before": cursor_before, "cursor_after": cursor}})

    def _op_ppu_tile_update_enqueue(self, ins: dict[str, Any]) -> None:
        if not hasattr(self, "ppu_queue"):
            self.ppu_queue = []
        entry = {"tile": self.value(ins["tile"]) & 0xFF, "x": self.value(ins["x"]) & 0xFF,
                 "y": self.value(ins["y"]) & 0xFF}
        self.ppu_queue.append(entry)
        self.set(ins["queue_count_var"], len(self.ppu_queue) & 0xFF)
        if ins.get("emit_event"):
            self._emit({"type": "emit", "event": ins["emit_event"], "values": dict(entry)})

    def _op_ppu_tile_queue_tick(self, ins: dict[str, Any]) -> None:
        if not hasattr(self, "ppu_queue"):
            self.ppu_queue = []
        consumed = len(self.ppu_queue)
        self.ppu_queue = []
        self.set(ins["queue_count_var"], 0)
        self.set(ins["consumed_count_var"], consumed & 0xFF)
        if ins.get("emit_event") and consumed:
            self._emit({"type": "emit", "event": ins["emit_event"], "values": {"count": consumed}})

    def _op_ppu_patch_queue_tick(self, ins: dict[str, Any]) -> None:
        """v0.14: fixed-bank $976C deferred-update drain (one entry per frame).

        Unlike the v0.13 ``ppu_tile_queue_tick`` bulk-consume abstraction, the
        original per-frame routine processes at most one queued ``$9754``
        entry per frame and enqueues its VRAM packets into the next NMI.
        Presentation state consumes the ``patch_event`` emissions; gameplay
        state variables are unaffected.
        """
        if not hasattr(self, "ppu_queue"):
            self.ppu_queue = []
        consumed = 0
        if self.ppu_queue:
            entry = self.ppu_queue.pop(0)
            consumed = 1
            patch_event = ins.get("patch_event")
            if patch_event:
                self._emit({
                    "type": "emit",
                    "event": patch_event,
                    "values": {
                        "patch": int(entry["tile"]) & 0xFF,
                        "x": int(entry["x"]) & 0xFF,
                        "y": int(entry["y"]) & 0xFF,
                        "remaining": len(self.ppu_queue) & 0xFF,
                    },
                })
        self.set(ins["consumed_count_var"], consumed & 0xFF)
        self.set(ins["queue_count_var"], len(self.ppu_queue) & 0xFF)
        if ins.get("emit_event") and consumed:
            self._emit({"type": "emit", "event": ins["emit_event"], "values": {"count": consumed}})

    def _op_vblank_wait_tick(self, ins: dict[str, Any]) -> None:
        if ins.get("enable_cooldown_write"):
            pv = ins.get("popup_var")
            cv = ins.get("cooldown_var")
            if pv and cv and self.get(pv) != 0:
                self.set(cv, int(ins.get("cooldown_value", 0)) & 0xFF)
        if ins.get("emit_event"):
            self._emit({"type": "emit", "event": ins["emit_event"], "values": {}})

    def _op_load_complete_slot_init(self, ins: dict[str, Any]) -> None:
        """$888D load-completion display slot rebuild (queue a reset + compact scan)."""
        room = self.get(ins["room_id_var"]) & 0xFF
        compact = list(ins["compact_vars"])
        slots = list(ins["display_slot_vars"])
        for v in slots:
            self.set(v, 0)
        qa = list(ins["queue_a_vars"])
        qb = list(ins["queue_b_vars"])
        max_objects = int(ins.get("max_objects", 10))

        def cget(rec: int, k: int) -> int:
            return self.get(compact[rec * 5 + k])

        def cset(rec: int, k: int, val: int) -> None:
            self.set(compact[rec * 5 + k], val & 0xFF)

        def sset(slot: int, k: int, val: int) -> None:
            if slot * 5 + k < len(slots):
                self.set(slots[slot * 5 + k], val & 0xFF)

        tile_base = 0xD7
        slot_counter = 0

        def place(rec: int, slot: int, copy_slot: bool) -> None:
            nonlocal tile_base, slot_counter
            if tile_base >= 0xFD:
                return
            cset(rec, 4, slot)
            if copy_slot and rec != 0:
                for k in range(1, 5):
                    sset(slot, k - 1, cget(rec, k))
                sset(slot, 4, rec)
            slot_counter = (slot + 1) & 0xFF
            tile_base = (tile_base + 4) & 0xFF

        # record 0 / queue slot 0 path
        self.set(qa[0], 0)
        cset(0, 3, 0)
        place(0, 0, False)
        for x in range(1, 4):
            self.set(qa[x], x)
            rec = self.get(qb[x]) & 0xFF
            cset(rec, 3, 0)
            place(rec, x, False)
            if tile_base >= 0xFD:
                break
        # record scan (up to max_objects display slots)
        if tile_base < 0xFD:
            for rec in range(64):
                if slot_counter >= max_objects or tile_base >= 0xFD:
                    break
                if cget(rec, 0) == room and cget(rec, 3) != 0:
                    place(rec, slot_counter, True)
        if ins.get("emit_event"):
            self._emit({"type": "emit", "event": ins["emit_event"],
                        "values": {"slots_filled": min(slot_counter, max_objects)}})

    def _op_death_respawn_tick(self, ins: dict[str, Any]) -> None:
        """$8130 mode/death axis + $8162 respawn sequence (v0.13)."""
        mode = self.get(ins["mode_var"])
        if mode == 0:
            return
        if self.get(ins["grounded_var"]) != 0:
            self.set(ins["accel_var"], 0)
            self.set(ins["dir_request_var"], 0)
        anim_state = self.get(ins["anim_state_var"])
        if anim_state not in (7, 9):
            return
        prev = mode
        mode = (mode + 1) & 0xFF
        self.set(ins["mode_var"], mode)
        if ins.get("song_request_var"):
            sr = ins["song_request_var"]
            self.set(sr, 0x0E)
            self._emit_apu(0x4011, 0)
            self._emit_apu(0x4015, 0x0F)
            self._emit({"type": "music", "event": "music.request", "music_id": 0x0E, "resource": None})
        if ins.get("emit_mode_event"):
            self._emit({"type": "emit", "event": ins["emit_mode_event"],
                        "values": {"from": prev, "to": mode, "cause": 1}})
        if mode != 0x80:
            return
        # $8162 respawn
        wx = self.get(ins["checkpoint_world_x_lo_var"]) | (self.get(ins["checkpoint_world_x_hi_var"]) << 8)
        self.set(ins["world_x_var"], wx)
        self.set(ins["screen_y_var"], self.get(ins["checkpoint_screen_y_var"]))
        self.set(ins["meter_value_var"], 0)
        life = (self.get(ins["life_count_var"]) - 1) & 0xFF
        self.set(ins["life_count_var"], life)
        if life == 0xFF:
            if ins.get("emit_game_over_event"):
                self._emit({"type": "emit", "event": ins["emit_game_over_event"], "values": {"lives": 0xFF}})
            return
        for v in ins.get("reset_vars", []):
            self.set(v, 0)
        rei = ins.get("room_entry_init")
        if isinstance(rei, dict):
            self._apply_room_entry_init(rei)
        room = self.get(ins["room_id_var"]) & 0xFF
        songs = self.res.table_values(ins["song_table"])
        song = songs[room] if room < len(songs) else 0
        if ins.get("song_request_var"):
            sr = ins["song_request_var"]
            self.set(sr, song)
            self._emit_apu(0x4011, 0)
            self._emit_apu(0x4015, 0x0F)
            self._emit({"type": "music", "event": "music.request", "music_id": song, "resource": None})
        if ins.get("emit_respawn_event"):
            self._emit({"type": "emit", "event": ins["emit_respawn_event"],
                        "values": {"room_id": room, "checkpoint_x": wx,
                                   "checkpoint_y": self.get(ins["screen_y_var"]),
                                   "lives_after": life}})
        sc = self._require_scene()
        cfg = self._scene_load_cfg(sc)
        self.set(ins["loading_var"], 1)
        self.set(ins["ticks_left_var"], int(cfg["ticks"]) & 0xFF)

    # -- tick execution ------------------------------------------------
    def step(self, actions: set[str] | list[str] | tuple[str, ...] | None = None) -> TickTrace:
        self._current_actions = set(actions or [])
        self.tick += 1
        before_events = len(self.events)
        try:
            self.run_steps(self.tick_steps)
        except _ReturnProc:
            pass
        # ephemeral scratch reset is intentionally not automatic; behavior initializes before use.
        new_events = self.events[before_events:]
        snap = dict(self.vars)
        h = self.state_hash()
        self.trace.snapshots.append(snap)
        self.trace.state_hashes.append(h)
        self.trace.final_state = dict(snap)
        return TickTrace(self.tick, sorted(self._current_actions), self.vars.get("input_raw", 0), snap, list(new_events), h)

    def apply_reset_profile(self, name: str) -> dict[str, Any]:
        """Apply a declarative reset_profiles entry (v0.13): zero cleared variables."""
        rps = self.ir.get("reset_profiles", [])
        rp = next((r for r in rps if r.get("id") == name or r.get("profile_kind") == name), None)
        if rp is None:
            raise GameIrRuntimeError(f"unknown reset profile {name!r}")
        for vid in rp.get("cleared_vars", []):
            self.set(vid, 0)
        self._emit({"type": "emit", "event": "reset.profile_applied", "values": {"profile": rp.get("profile_kind")}})
        return rp

    def run(self, actions_per_tick: list[set[str]]) -> RunTrace:
        for t in range(1, len(actions_per_tick)):
            self.step(actions_per_tick[t])
        return self.trace
