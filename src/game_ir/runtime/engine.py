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
from .engine_mg_v22 import MinigameV22Mixin
from .mg_scroll import apply_row_to_shadow, build_scroll_row
from .event_log import EventLog
from ..systems.audio_driver import ApuDriverCore, CHANNEL_OFFSETS, FIELD_OFFSETS, GLOBAL_OFFSETS

MASK = {8: 0xFF, 16: 0xFFFF}
SIGN = {8: 0x80, 16: 0x8000}
MAX_WHILE = 10000
MAX_CALL_DEPTH = 64
_TRACE_SNAPSHOT_LIMIT = 512
_TRACE_HASH_LIMIT = 4096
SCENE_COLLISION_SENTINEL = "$scene.collision"


class _BreakLoop(Exception):
    pass


class _ReturnProc(Exception):
    pass


_BANK0_SCRIPT_KINDS = frozenset({
    "special_warp_bb7e", "region_screen_shift", "ppu_chr_packet_animation", "chest_draw_949c",
    "floor_drift_9afe", "state_draw_9c0c", "rising_platform_952e", "launch_9793", "ride_9850",
    "bounce_9906", "rug_launch_a845", "spring_a996", "crumble_a4b6", "burn_b0f2",
    "popup_spin_aeee", "river_aaf2", "winch_8e75", "portcullis_draw_8fef", "overlay_bbc8",
    "pogie_trigger_aa2b", "medicine_use_9a7d", "cymbals_use_9c92", "rope_use_9311",
})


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


class Engine(MinigameV22Mixin):
    def __init__(self, ir_data: dict[str, Any], resources: ResourceManager, *, audio_sink=None):
        self.ir = ir_data
        self.res = resources
        self.audio_sink = audio_sink
        self.procedures = ir_data["behaviors"]["procedures"]
        self.tick_steps = ir_data["behaviors"]["tick"]
        self.var_defs = {v["id"]: v for v in ir_data["state"]["variables"]}
        self.vars: dict[str, int] = {}
        self._masks: dict[str, int] = {}
        for vid, vd in self.var_defs.items():
            init = int(vd["init"])
            width = 8 if vd["type"] == "u8" else 16
            if init < 0 or init > MASK[width]:
                raise GameIrRuntimeError(f"variable {vid} init {init} out of {vd['type']} range")
            self.vars[vid] = init & MASK[width]
            self._masks[vid] = MASK[width]
        # Cached deterministic hashing/input tables (pure functions of var_defs / IR).
        self._hash_all_ids = sorted(self.var_defs)
        self._hash_ids = sorted(vid for vid, vd in self.var_defs.items() if not vd.get("ephemeral"))
        _inp = ir_data.get("input", {}) if isinstance(ir_data.get("input"), dict) else {}
        self._input_bitpos = dict(_inp.get("action_bit_positions", {}))
        self._input_action_buttons = {a["id"]: list(a.get("buttons", [])) for a in _inp.get("actions", [])}
        self.tick = 0
        self.events: EventLog = EventLog()
        self.trace = RunTrace(initial_state=dict(self.vars), events=EventLog(), state_hashes=[self.state_hash()])
        self.scene = ir_data["scenes"][0] if ir_data.get("scenes") else None
        # Phase 20-23 additive presentation event hooks (v0.15.0 only).  Older
        # Game IR versions keep exactly their historical event stream.
        pres_cfg = ir_data.get("presentation") if isinstance(ir_data.get("presentation"), dict) else {}
        self._meter_redraw_event: str | None = None
        self._v15_additive = str(ir_data.get("ir_version", "")).startswith(("0.15.", "0.16.", "0.17.", "0.18.", "0.19.", "0.20.", "0.21.", "0.22."))
        # Phase 36-39 additive mini-game subsystem (v0.19.0+).
        self._v19 = str(ir_data.get("ir_version", "")).startswith(("0.19.", "0.20.", "0.21.", "0.22."))
        self._v20 = str(ir_data.get("ir_version", "")).startswith(("0.20.", "0.21.", "0.22."))
        # Phase 44-47 additive complete mini-game mechanics / shared F004 / presentation.
        self._v21 = str(ir_data.get("ir_version", "")).startswith(("0.21.", "0.22."))
        self._v22 = str(ir_data.get("ir_version", "")).startswith("0.22.")
        # Phase 60-63 additive semantics (v0.22.1+ / phase60_63 extension):
        # item animation slot vectors, modal dialogues, world star dialog 16,
        # minigame hidden star collection and Showdown ending trigger.
        _ext60 = ir_data.get("extensions", {}).get("phase60_63") if isinstance(ir_data.get("extensions"), dict) else None
        self._v23 = isinstance(_ext60, dict) and str(ir_data.get("ir_version", "")).startswith(("0.22.1", "0.22.2", "0.23."))
        self._phase60 = _ext60 if isinstance(_ext60, dict) else {}
        self._dialog_prev_mask = 0
        self._audio_driver_ins: dict[str, Any] | None = None
        if self._v23:
            _search_steps = list(ir_data.get("behaviors", {}).get("tick", []))
            _nmi = ir_data.get("behaviors", {}).get("procedures", {}).get("nmi_tick")
            if isinstance(_nmi, dict):
                _search_steps = _search_steps + list(_nmi.get("steps", []))
            self._audio_driver_ins = self._find_tick_instruction(_search_steps, "audio_driver_tick")
            self._audio_deferred_ins = self._find_tick_instruction(_search_steps, "audio_deferred_song_tick")
        self._mg_saved_world: dict[int, dict[str, int]] = {}
        if self._v15_additive:
            mh = pres_cfg.get("meter_hud") if isinstance(pres_cfg, dict) else None
            if isinstance(mh, dict):
                events_cfg = mh.get("events")
                if isinstance(events_cfg, dict) and isinstance(events_cfg.get("redraw_event"), str):
                    self._meter_redraw_event = events_cfg["redraw_event"]
        self._current_actions: set[str] = set()
        self._proc_stack: list[str] = []
        self._init_audio_driver(ir_data)
        # initial audio/music event (explicit scenario initial condition)
        ie = ir_data.get("audio", {}).get("initial_music_event")
        if ie:
            ev = {"type": "music", "event": ie["event"], "music_id": ie["music_id"], "resource": ie["resource"], "tick": 0}
            self.events.append(ev)
            self.trace.events.append(ev)

    # -- Phase 60-63 helpers -------------------------------------------
    def _find_tick_instruction(self, steps: list[dict[str, Any]], op_name: str) -> dict[str, Any] | None:
        for ins in steps:
            if not isinstance(ins, dict):
                continue
            if ins.get("op") == op_name:
                return ins
            for key in ("then", "else", "body"):
                child = ins.get(key)
                if isinstance(child, list):
                    found = self._find_tick_instruction(child, op_name)
                    if found is not None:
                        return found
        return None

    def _dialogue_pages(self, dialog_id: int) -> list[str]:
        dlg = self._phase60.get("dialogues", {}).get(str(int(dialog_id) & 0xFF), {})
        pages = dlg.get("pages") if isinstance(dlg, dict) else None
        return list(pages) if isinstance(pages, list) else []

    def _open_dialogue(self, dialog_id: int) -> None:
        did = int(dialog_id) & 0xFF
        pages = self._dialogue_pages(did)
        if not pages:
            pages = [""]
        if "dialog.mode" in self.var_defs:
            self.set("dialog.mode", 1)
            self.set("dialog.id", did)
            self.set("dialog.page", 0)
            self.set("dialog.pages", len(pages) & 0xFF)
            self.set("dialog.input_prev", 0)
        self._dialog_prev_mask = 0

    def _dialogue_modal_tick(self) -> None:
        """Advance a modal bank-11 dialogue (fixed $F01C blocks in $D3A1 wait)."""
        actions = self._current_actions
        mask = 0
        if "a" in actions:
            mask |= 1
        if "b" in actions:
            mask |= 2
        if "start" in actions:
            mask |= 4
        prev = self._dialog_prev_mask
        pressed = mask & ~prev
        self._dialog_prev_mask = mask
        if "dialog.input_prev" in self.var_defs:
            self.set("dialog.input_prev", mask & 0xFF)
        # NMI-equivalent frame/audio update while the dialogue blocks gameplay
        # (fixed $D427-$D4E9 runs every frame even while $F01C waits in $D3A1).
        if "nmi_tick" in self.procedures:
            self._invoke_proc("nmi_tick")
        else:
            if self._audio_driver_ins is not None:
                self._op_audio_driver_tick(self._audio_driver_ins)
            if "frame" in self.var_defs and self.get("scene.loading") == 0:
                self.set("frame", (self.get("frame") + 1) & 0xFF)
        if pressed and self.get("dialog.mode") == 1:
            did = self.get("dialog.id") & 0xFF
            page = (self.get("dialog.page") + 1) & 0xFF
            pages = self.get("dialog.pages") & 0xFF
            if page >= pages:
                self.set("dialog.mode", 0)
                self.set("dialog.input_prev", 0)
                self._dialog_prev_mask = 0
                self._emit({"type": "emit", "event": "dialog.closed",
                            "values": {"dialog_id": did, "page": pages}})
            else:
                self.set("dialog.page", page)
                self._emit({"type": "emit", "event": "dialog.page_changed",
                            "values": {"dialog_id": did, "page": page}})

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
        vars_ = self.vars
        for off, var in self._audio_var_by_offset.items():
            state[off] = vars_[var] & 0xFF
        self._audio_core.state = state
        return state

    def _audio_store_state(self, state: bytearray) -> None:
        vars_ = self.vars
        masks = self._masks
        for off, var in self._audio_var_by_offset.items():
            vars_[var] = state[off] & masks[var]

    def _audio_f98d(self, sfx_id: int) -> None:
        """Apply fixed-bank $F98D trigger state writes when an SFX event is requested."""
        cfg = self.audio_driver_cfg
        if not isinstance(cfg, dict) or "sfx_channel_fixed" not in cfg.get("tables", {}):
            return
        sfx_id &= 0xFF
        fixed = self.res.table_values(cfg["tables"]["sfx_channel_fixed"])
        by_song = self.res.table_values(cfg["tables"]["sfx_channel_by_song"])
        # Unsupported SFX ids have no fixed-bank instrument/duration data;
        # ignore them safely instead of corrupting driver state.
        if sfx_id >= len(fixed):
            return
        fixed_table = cfg["tables"].get("sfx_fixed_table")
        if fixed_table is not None:
            try:
                if sfx_id * 2 + 1 >= len(self.res.table_values(fixed_table)):
                    return
            except Exception:
                return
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
        # Byte-identical to json.dumps(items, sort_keys=True, separators=(",", ":"))
        # for the identifier/integer domain of Game IR state variables.
        ids = self._hash_all_ids if ephemeral else self._hash_ids
        vars_ = self.vars
        body = ",".join('"%s":%d' % (k, vars_[k]) for k in ids)
        return hashlib.sha256(("{" + body + "}").encode()).hexdigest()

    def _require_var(self, vid: str) -> dict[str, Any]:
        if vid not in self.var_defs:
            raise GameIrRuntimeError(f"reference to undefined variable {vid!r}")
        return self.var_defs[vid]

    def _var_mask(self, vid: str) -> int:
        m = self._masks.get(vid)
        if m is None:
            self._require_var(vid)
        return m  # type: ignore[return-value]

    def get(self, vid: str) -> int:
        try:
            return self.vars[vid]
        except KeyError:
            self._require_var(vid)
            raise

    def set(self, vid: str, value: int) -> None:
        m = self._masks.get(vid)
        if m is None:
            self._require_var(vid)
        self.vars[vid] = int(value) & m  # type: ignore[operator]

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
            bitpos = self._input_bitpos
            actions = self._input_action_buttons
            for act in self._current_actions:
                btns = actions.get(act)
                if btns is None:
                    # Logical NES buttons that the document exposes only as a
                    # controller bit position (e.g. select in historical IRs)
                    # map directly to their declared bit; unknown actions keep
                    # the historical error behavior.
                    if act in bitpos:
                        btns = [act]
                    else:
                        raise GameIrRuntimeError(f"unknown input action {act!r}")
                for btn in btns:
                    bpos = bitpos.get(btn)
                    if bpos is None:
                        raise GameIrRuntimeError(f"input button {btn!r} has no bit position")
                    raw |= 1 << int(bpos)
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
        elif op == "minigame_tick":
            if self._v19:
                self._op_minigame_tick(ins)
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
                self._emit_meter_redraw(value_var, timer_var, mode_var)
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
        # $F2CD builds the meter OAM/VRAM state then tail-calls $F374; only the
        # meter state transition is modelled here.  A v0.15 presentation event
        # records the $F2CD invocation for the read-only presentation layer.
        self._emit_meter_redraw(value_var, timer_var, mode_var)
        self._op_meter_tick(tick_ins)

    def _emit_meter_redraw(self, value_var: str, timer_var: str, mode_var: str) -> None:
        if self._meter_redraw_event:
            self._emit({"type": "emit", "event": self._meter_redraw_event,
                        "values": {"value": self.get(value_var) & 0xFF,
                                   "timer": self.get(timer_var) & 0xFF,
                                   "mode": self.get(mode_var) & 0xFF,
                                   "source": "meter_add"}})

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
        emit_ev = ins.get("emit_event")
        room_var = ins.get("room_id_var")
        room_val = None
        if isinstance(room_var, str) and room_var in self.var_defs:
            room_val = self.get(room_var) & 0xFF
        if isinstance(emit_ev, str) and emit_ev:
            vals = {} if room_val is None else {"room": room_val}
            inv_vars = ins.get("inventory_chr_vars")
            if isinstance(inv_vars, list) and inv_vars:
                vals["inventory_queue_b"] = [self.get(v) & 0xFF for v in inv_vars
                                             if isinstance(v, str) and v in self.var_defs]
            self._emit({"type": "emit", "event": emit_ev, "values": vals})
        mt_var = ins.get("meter_timer_var")
        mr_ev = ins.get("meter_redraw_event")
        if (isinstance(mr_ev, str) and mr_ev and isinstance(mt_var, str)
                and mt_var in self.var_defs and self.get(mt_var) != 0):
            vals = {"source": "room_load"}
            if room_val is not None:
                vals["room"] = room_val
            self._emit({"type": "emit", "event": mr_ev, "values": vals})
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
            if self._v23 and self._pickup_hook_8b30(int(obj["record_index"]),
                                                    int(self.get("scene.room_id")), int(py)):
                self.set(ins["result_var"], 1)
                return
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
            y_set = int(slot_scan["display_y_set"]) & 0xFF
            for rec in slot_scan.get("record_filter", []):
                for slot in range(min(10, len(disp) // 5)):
                    if self.get(disp[slot * 5 + 4]) == int(rec) and self.get(disp[slot * 5 + 2]) != 0:
                        self.set(disp[slot * 5 + 2], y_set)
                        break
                if self._v23:
                    # Persist the moved reward/object position in the compact
                    # T13 record so it survives room re-entry (bank0 $F8B5 /
                    # $059D,X + compact active byte writes in handlers 11/14/19/22/24).
                    av = f"t13.record_{int(rec):02d}_active"
                    if av in self.var_defs:
                        self.set(av, y_set)
        ar = desc.get("anim_request")
        if ar is not None and "tmp.arg_state" in self.var_defs and "request_animation_state" in self.procedures:
            self.set("tmp.arg_state", int(ar) & 0xFF)
            self._invoke_proc("request_animation_state")
        if desc.get("inc_anim_index") and "player.anim_index" in self.var_defs:
            self.set("player.anim_index", (self.get("player.anim_index") + 1) & 0xFF)
        if desc.get("song_request") is not None:
            self._emit({"type": "music", "event": "music.request", "music_id": int(desc["song_request"]), "resource": None})

    # -- Phase 60-63 item animation slot + dialogue helpers -------------
    _COMPACT_BASE_ADDR = 0x05CD

    def _compact_addr(self, rec: int) -> int:
        return (self._COMPACT_BASE_ADDR + (int(rec) & 0xFF) * 5) & 0xFFFF

    def _set_compact_ptr(self, rec: int) -> None:
        if "tmp.c0c5" in self.var_defs and "tmp.c0c6" in self.var_defs:
            addr = self._compact_addr(rec)
            self.set("tmp.c0c5", addr & 0xFF)
            self.set("tmp.c0c6", (addr >> 8) & 0xFF)

    def _compact_rec_from_ptr(self) -> int | None:
        if "tmp.c0c5" not in self.var_defs or "tmp.c0c6" not in self.var_defs:
            return None
        ptr = self.get("tmp.c0c5") | (self.get("tmp.c0c6") << 8)
        if ptr < self._COMPACT_BASE_ADDR:
            return None
        rec = (ptr - self._COMPACT_BASE_ADDR) // 5
        return rec if 0 <= rec < 64 else None

    def _compact_get(self, rec: int) -> dict[str, int] | None:
        if rec is None or not (0 <= rec < 64):
            return None
        names = {
            "room": f"t13.compact_{rec:02d}_b0",
            "x_lo": f"t13.compact_{rec:02d}_b1",
            "x_hi": f"t13.compact_{rec:02d}_b2",
            "y": f"t13.record_{rec:02d}_active",
            "aux": f"t13.compact_{rec:02d}_b4",
        }
        if not all(n in self.var_defs for n in names.values()):
            return None
        return {k: self.get(v) for k, v in names.items()}

    def _compact_set(self, rec: int, **kw: int) -> None:
        if rec is None or not (0 <= rec < 64):
            return
        mapping = {
            "room": f"t13.compact_{rec:02d}_b0",
            "x_lo": f"t13.compact_{rec:02d}_b1",
            "x_hi": f"t13.compact_{rec:02d}_b2",
            "y": f"t13.record_{rec:02d}_active",
            "aux": f"t13.compact_{rec:02d}_b4",
        }
        for k, v in kw.items():
            vid = mapping.get(k)
            if vid and vid in self.var_defs:
                self.set(vid, int(v) & 0xFF)

    def _anim_slot_get(self, offset: int) -> dict[str, int] | None:
        idx = (int(offset) & 0xFF) // 5
        if idx < 0 or idx >= 10:
            return None
        names = {f: f"item_display.slot{idx}.{f}" for f in ("x_lo", "x_hi", "y", "aux", "record")}
        if not all(n in self.var_defs for n in names.values()):
            return None
        return {k: self.get(v) for k, v in names.items()}

    def _anim_slot_set(self, offset: int, **kw: int) -> None:
        idx = (int(offset) & 0xFF) // 5
        if idx < 0 or idx >= 10:
            return
        for k, v in kw.items():
            vid = f"item_display.slot{idx}.{k}"
            if vid in self.var_defs:
                self.set(vid, int(v) & 0xFF)

    def _find_display_slot_by_record(self, rec: int) -> int | None:
        for idx in range(10):
            if f"item_display.slot{idx}.record" not in self.var_defs:
                continue
            if self.get(f"item_display.slot{idx}.record") == (int(rec) & 0xFF):
                return idx * 5
        return None

    def _anim_writeback_slot(self, rec: int | None, slot: dict[str, int]) -> None:
        if rec is None:
            return
        self._compact_set(rec, x_lo=slot["x_lo"], x_hi=slot["x_hi"], y=slot["y"], aux=slot["aux"])

    def _anim_write_compact_xy(self, rec: int | None, slot: dict[str, int]) -> None:
        if rec is None:
            return
        self._compact_set(rec, x_lo=slot["x_lo"], x_hi=slot["x_hi"], y=slot["y"])

    def _start_item_animation(self, handler_index: int, desc: dict[str, Any], active: int,
                              offset: int, px: int, py: int) -> None:
        if not self._v23:
            return
        cfg = self._phase60.get("item_animation_slots", {}).get(str(handler_index))
        if not isinstance(cfg, dict):
            return
        vector = int(cfg.get("vector", 0)) & 0xFFFF
        bf = int(cfg.get("bf_value", 0)) & 0xFF
        rec = active
        if handler_index == 19:
            found = None
            for r in (29,):
                off = self._find_display_slot_by_record(r)
                if off is not None:
                    found = off
                    rec = r
                    break
            if found is not None:
                offset = found
        c0 = int(offset) & 0xFF
        if "mine.cart_screen_y" in self.var_defs:
            self.set("mine.cart_screen_y", c0)
        if "queue.display_slot_offset" in self.var_defs:
            self.set("queue.display_slot_offset", c0)
        if "dialog.active" in self.var_defs:
            self.set("dialog.active", bf)
        if "item.anim.vector_lo" in self.var_defs:
            self.set("item.anim.vector_lo", vector & 0xFF)
            self.set("item.anim.vector_hi", (vector >> 8) & 0xFF)
        c2 = int(cfg.get("c2_value", 0)) & 0xFF
        if "c2_from_world_x_lt" in cfg:
            c2 = 1 if (px & 0xFFFF) < int(cfg["c2_from_world_x_lt"]) else 0
        if "item.anim.c2" in self.var_defs:
            self.set("item.anim.c2", c2)
        c1 = 0
        if handler_index == 8:
            primary = self._item_hitbox(desc["hitbox"], px, py)
            c1 = 1 if primary else 0xFF
        elif handler_index == 9:
            c1 = self.get("item.flag_00FC") if "item.flag_00FC" in self.var_defs else 0
        if "tmp.c0c1" in self.var_defs:
            self.set("tmp.c0c1", c1 & 0xFF)
        self._set_compact_ptr(rec)
        self._emit({"type": "emit", "event": "item.animation_started",
                    "values": {"handler_index": int(handler_index), "vector": vector,
                               "record": int(rec), "bf": bf, "slot_offset": c0}})

    def _handler20_catch(self, desc: dict[str, Any], ins: dict[str, Any], active: int,
                         offset: int, px: int, py: int) -> None:
        """Handler 20 bank0:$93DD-$9449: cage catches Pogie at ambient position."""
        if desc.get("clear_display_slot"):
            self._item_clear_display_slot(ins, active, offset)
        if desc.get("score_add"):
            self._item_score_add(ins, desc, int(desc["score_add"]))
        if desc.get("sfx_id") is not None:
            self._emit_sound(int(desc["sfx_id"]), desc.get("sfx_resource"),
                             target_var=ins.get("last_sfx_var"))
        if "ambient.lock" in self.var_defs:
            self.set("ambient.lock", 1)
        placed = False
        for rec in (51, 52):
            soff = self._find_display_slot_by_record(rec)
            if soff is not None:
                idx = soff // 5
                comp = self._compact_get(rec)
                x_lo = px & 0xFF
                x_hi = (px >> 8) & 0xFF
                y = (py - 0x10) & 0xFF
                self._anim_slot_set(soff, x_lo=x_lo, x_hi=x_hi, y=y)
                self._compact_set(rec, x_lo=x_lo, x_hi=x_hi, y=y)
                self._emit({"type": "emit", "event": "item.pogie_caged",
                            "values": {"record": rec, "x_lo": x_lo, "x_hi": x_hi, "y": y}})
                placed = True
                break
        if not placed:
            self._emit({"type": "emit", "event": "item.pogie_caged",
                        "values": {"record": 0, "x_lo": px & 0xFF, "x_hi": (px >> 8) & 0xFF,
                                   "y": (py - 0x10) & 0xFF}})

    def _handler21_start(self, desc: dict[str, Any], ins: dict[str, Any], active: int,
                         offset: int, px: int, py: int) -> None:
        """Handler 21 bank0:$921E-$9273: dry match ignites the placed straw animation."""
        soff = self._find_display_slot_by_record(54)
        if soff is None:
            return
        slot = self._anim_slot_get(soff)
        if slot is None:
            return
        c0 = soff & 0xFF
        if "mine.cart_screen_y" in self.var_defs:
            self.set("mine.cart_screen_y", c0)
        if "queue.display_slot_offset" in self.var_defs:
            self.set("queue.display_slot_offset", c0)
        if "tmp.c0c1" in self.var_defs:
            self.set("tmp.c0c1", slot["y"])
        if "dialog.active" in self.var_defs:
            self.set("dialog.active", 0xFF)
        if "item.anim.vector_lo" in self.var_defs:
            self.set("item.anim.vector_lo", 0x74)
            self.set("item.anim.vector_hi", 0x92)
        if "item.anim.c2" in self.var_defs:
            self.set("item.anim.c2", 0)
        self._set_compact_ptr(54)
        self._emit({"type": "emit", "event": "item.animation_started",
                    "values": {"handler_index": 21, "vector": 0x9274,
                               "record": 54, "bf": 0xFF, "slot_offset": c0}})

    def _item_animation_slot_tick(self) -> None:
        """Bank-0 main-loop JMP ($00C3) item animation slot vector tick (v0.22.1)."""
        if not self._v23:
            return
        if self.get("scene.loading") != 0:
            return
        if "mg.active" in self.var_defs and self.get("mg.active") != 0:
            return
        vector = ((self.get("item.anim.vector_hi") & 0xFF) << 8) | (self.get("item.anim.vector_lo") & 0xFF)
        if vector in (0, 0x8C7D):
            return
        if "dialog.active" not in self.var_defs:
            return
        c0 = self.get("mine.cart_screen_y") & 0xFF if "mine.cart_screen_y" in self.var_defs else 0
        if "queue.display_slot_offset" in self.var_defs:
            self.set("queue.display_slot_offset", c0)
        slot = self._anim_slot_get(c0)
        rec_ptr = self._compact_rec_from_ptr()

        def reset_vector() -> None:
            if "item.anim.vector_lo" in self.var_defs:
                self.set("item.anim.vector_lo", 0x7D)
                self.set("item.anim.vector_hi", 0x8C)

        def set_vector(addr: int) -> None:
            if "item.anim.vector_lo" in self.var_defs:
                self.set("item.anim.vector_lo", addr & 0xFF)
                self.set("item.anim.vector_hi", (addr >> 8) & 0xFF)

        def clear_slot(off: int) -> None:
            self._anim_slot_set(off, y=0)

        def add_signed_x_lo(sl: dict[str, int], delta_u8: int) -> None:
            # 8-bit low add with carry/borrow into x_hi (ROM ADC #delta / BCC/BCS).
            lo = (sl["x_lo"] + delta_u8) & 0xFF
            carry = 1 if (sl["x_lo"] + delta_u8) > 0xFF else 0
            hi = sl["x_hi"]
            if delta_u8 & 0x80:
                if carry == 0:
                    hi = (hi - 1) & 0xFF
            else:
                if carry == 1:
                    hi = (hi + 1) & 0xFF
            sl["x_lo"] = lo
            sl["x_hi"] = hi

        if vector == 0x8D3F:  # handler 2 phase 1 (medicine cauldron)
            if slot is None:
                reset_vector(); return
            bf = (self.get("dialog.active") - 1) & 0xFF
            self.set("dialog.active", bf)
            if bf == 0:
                cnt_v = "item.anim.counter_03c2"
                cnt = ((self.get(cnt_v) + 1) & 0xFF) if cnt_v in self.var_defs else 1
                if cnt_v in self.var_defs:
                    self.set(cnt_v, cnt)
                if cnt != 3:
                    clear_slot(c0)
                    reset_vector()
                    return
                saved_y = slot["y"]
                clear_slot(c0)
                if "mine.cart_screen_y" in self.var_defs:
                    self.set("mine.cart_screen_y", 0x14)
                if "queue.display_slot_offset" in self.var_defs:
                    self.set("queue.display_slot_offset", 0x14)
                self._anim_slot_set(0x14, y=(saved_y - 2) & 0xFF)
                self.set("dialog.active", 0x38)
                self._set_compact_ptr(3)
                set_vector(0x8DA9)
                self._emit({"type": "emit", "event": "item.animation_phase2",
                            "values": {"handler_index": 2, "slot_offset": 0x14}})
                return
            delta = ((-(bf >> 2)) + 3) & 0xFF
            self._anim_slot_set(c0, y=(slot["y"] + delta) & 0xFF)
            return

        if vector == 0x8DA9:  # handler 2 phase 2
            if slot is None:
                reset_vector(); return
            bf = (self.get("dialog.active") - 1) & 0xFF
            self.set("dialog.active", bf)
            if bf == 0:
                self._anim_writeback_slot(rec_ptr, slot)
                reset_vector()
                return
            delta = ((-(bf >> 3)) + 3) & 0xFF
            y = (slot["y"] + delta) & 0xFF
            x = (slot["x_lo"] | (slot["x_hi"] << 8)) + 1
            slot["x_lo"] = x & 0xFF; slot["x_hi"] = (x >> 8) & 0xFF; slot["y"] = y
            self._anim_slot_set(c0, x_lo=slot["x_lo"], x_hi=slot["x_hi"], y=y)
            return

        if vector == 0x9B9B:  # handler 8 salt
            if slot is None:
                reset_vector(); return
            bf = (self.get("dialog.active") - 1) & 0xFF
            self.set("dialog.active", bf)
            if bf == 0:
                self._anim_writeback_slot(rec_ptr, slot)
                reset_vector()
                return
            if bf == 5:
                if "script.handler_072F" in self.var_defs:
                    self.set("script.handler_072F", (self.get("script.handler_072F") + 1) & 0xFF)
                self._bc_enqueue_patch(0xA1, 0x1A, 3)
                self._bc_enqueue_patch(0xA1, 0x1B, 3)
            t = ((((bf ^ 0xFF) + 1) & 0xFF) + 0x48) & 0xFF
            t = (t >> 3)
            t = (t + 0xFD) & 0xFF
            y = (slot["y"] + t) & 0xFF
            c1 = self.get("tmp.c0c1") if "tmp.c0c1" in self.var_defs else 0
            add_signed_x_lo(slot, c1 & 0xFF)
            slot["y"] = y
            self._anim_slot_set(c0, x_lo=slot["x_lo"], x_hi=slot["x_hi"], y=y)
            return

        if vector == 0xA7C8:  # handler 9 chicken
            if slot is None:
                reset_vector(); return
            if slot["y"] >= 0xF0:
                reset_vector()
                self.set("dialog.active", 0)
                if "item.flag_00FC" in self.var_defs:
                    self.set("item.flag_00FC", 0xFF)
                return
            bf = (self.get("dialog.active") - 1) & 0xFF
            self.set("dialog.active", bf)
            c1 = self.get("tmp.c0c1") if "tmp.c0c1" in self.var_defs else 0
            if c1 == 1:
                if "item.flag_00FE" in self.var_defs:
                    self.set("item.flag_00FE", 2)
                add_signed_x_lo(slot, 0xFD)
            else:
                if "item.flag_00FE" in self.var_defs:
                    self.set("item.flag_00FE", 0xFE)
                add_signed_x_lo(slot, 0xFD)
            t = (((bf ^ 0xFF) + 1) & 0xFF)
            t = (t + 0xB9) & 0xFF
            t >>= 4
            t = (t + 0xFD) & 0xFF
            y = (slot["y"] + t) & 0xFF
            slot["y"] = y
            self._anim_slot_set(c0, x_lo=slot["x_lo"], x_hi=slot["x_hi"], y=y)
            self._anim_write_compact_xy(rec_ptr, slot)
            return

        if vector == 0x91F5:  # handler 19 cow/coin -> green bean slot rise
            if slot is None:
                reset_vector(); return
            bf = (self.get("dialog.active") - 1) & 0xFF
            self.set("dialog.active", bf)
            if bf == 0:
                self._anim_writeback_slot(rec_ptr, slot)
                reset_vector()
                return
            delta = ((-(bf >> 3)) + 3) & 0xFF
            y = (slot["y"] + delta) & 0xFF
            x = (slot["x_lo"] | (slot["x_hi"] << 8)) + 1
            slot["x_lo"] = x & 0xFF; slot["x_hi"] = (x >> 8) & 0xFF; slot["y"] = y
            self._anim_slot_set(c0, x_lo=slot["x_lo"], x_hi=slot["x_hi"], y=y)
            return

        if vector == 0x9274:  # handler 21 dry match on straw
            if slot is None:
                reset_vector(); return
            bf = (self.get("dialog.active") - 1) & 0xFF
            self.set("dialog.active", bf)
            if bf != 0:
                return
            # $92BE completion
            straw = self._compact_get(54)
            clear_slot(c0)
            if straw is not None and straw["room"] == 7 and straw["y"] >= 0x80                     and straw["x_hi"] == 0 and (straw["x_lo"] & 0x80) != 0:
                if "script.handler_0726" in self.var_defs:
                    self.set("script.handler_0726", 1)
                flip_off = self._find_display_slot_by_record(21)
                comp21 = self._compact_get(21)
                if flip_off is not None:
                    self._anim_slot_set(flip_off, y=0x90)
                elif comp21 is not None:
                    for idx in range(10):
                        if "item_display.slot%d.record" % idx not in self.var_defs:
                            continue
                        if self.get("item_display.slot%d.y" % idx) == 0:
                            self._anim_slot_set(idx * 5, x_lo=comp21["x_lo"], x_hi=comp21["x_hi"],
                                                y=0x90, aux=comp21["aux"], record=21)
                            break
                self._compact_set(21, y=0x90)
                self._emit({"type": "emit", "event": "item.denzil_thawed",
                            "values": {"room": 7, "x_lo": straw["x_lo"], "y": straw["y"]}})
                self._bc_dialog(4)
            reset_vector()
            return

        if vector == 0xAC19:  # handler 23 shamrock
            if slot is None:
                reset_vector(); return
            c2 = self.get("item.anim.c2") if "item.anim.c2" in self.var_defs else 0
            x_lo = (slot["x_lo"] + (1 if c2 else -1)) & 0xFF
            slot["x_lo"] = x_lo
            bf = (self.get("dialog.active") - 1) & 0xFF
            self.set("dialog.active", bf)
            if bf == 0:
                clear_slot(c0)
                reset_vector()
                if "script.handler_0746" in self.var_defs:
                    self.set("script.handler_0746", 1)
                return
            delta = ((((bf ^ 0xFF) + 1) & 0xFF) + 0x1F) & 0xFF
            delta = (delta >> 3)
            delta = (delta + 0xFE) & 0xFF
            y = (slot["y"] + delta) & 0xFF
            slot["y"] = y
            self._anim_slot_set(c0, x_lo=x_lo, y=y)
            self._anim_write_compact_xy(rec_ptr, slot)
            return

        if vector == 0xACCE:  # handler 26 gold coins -> 0x2B bounce object
            if slot is None:
                reset_vector(); return
            xv = self.get("script.handler_072C") if "script.handler_072C" in self.var_defs else 0
            x_lo = (slot["x_lo"] - xv) & 0xFF
            slot["x_lo"] = x_lo
            bf = (self.get("dialog.active") - 1) & 0xFF
            self.set("dialog.active", bf)
            if bf == 0:
                clear_slot(c0)
                reset_vector()
                if "script.handler_072C" in self.var_defs:
                    neg = ((-xv) & 0xFF)
                    self.set("script.handler_072C", neg)
                    if "script.handler_072B" in self.var_defs:
                        self.set("script.handler_072B", (self.get("script.handler_072B") + neg) & 0xFF)
                return
            delta = ((((bf ^ 0xFF) + 1) & 0xFF) + 0x24) & 0xFF
            delta = (delta >> 3)
            delta = (delta + 0xFE) & 0xFF
            y = (slot["y"] + delta) & 0xFF
            slot["y"] = y
            self._anim_slot_set(c0, x_lo=x_lo, y=y)
            self._anim_write_compact_xy(rec_ptr, slot)
            return

        if vector == 0xAFA7:  # handler 27 rum -> 0x1F launch
            if slot is None:
                reset_vector(); return
            x = (slot["x_lo"] | (slot["x_hi"] << 8)) + 1
            slot["x_lo"] = x & 0xFF; slot["x_hi"] = (x >> 8) & 0xFF
            bf = (self.get("dialog.active") - 1) & 0xFF
            self.set("dialog.active", bf)
            if bf == 0:
                clear_slot(c0)
                reset_vector()
                if "script.handler_0729" in self.var_defs:
                    self.set("script.handler_0729", 1)
                return
            t = ((-bf) & 0xFF)
            t = (t + 0x1F) & 0xFF
            t >>= 3
            t = (t + 0xFE) & 0xFF
            y = (slot["y"] + t) & 0xFF
            slot["y"] = y
            self._anim_slot_set(c0, x_lo=slot["x_lo"], x_hi=slot["x_hi"], y=y)
            self._anim_write_compact_xy(rec_ptr, slot)
            return

        if vector == 0xADA7:  # handler 28 weed killer sparkle (presentation residual)
            bf = (self.get("dialog.active") - 1) & 0xFF
            self.set("dialog.active", bf)
            if bf == 0:
                reset_vector()
            return

        if vector == 0xB0A7:  # handler 30 water bucket -> extinguish fire
            if slot is None:
                reset_vector(); return
            x = (slot["x_lo"] | (slot["x_hi"] << 8)) + 1
            slot["x_lo"] = x & 0xFF; slot["x_hi"] = (x >> 8) & 0xFF
            bf = (self.get("dialog.active") - 1) & 0xFF
            self.set("dialog.active", bf)
            if bf == 0:
                clear_slot(c0)
                reset_vector()
                if "script.handler_0749" in self.var_defs:
                    self.set("script.handler_0749", 1)
                self._emit({"type": "emit", "event": "item.fire_extinguished",
                            "values": {"room": 0x24, "flag_0749": 1}})
                return
            t = ((-bf) & 0xFF)
            t = (t + 0x23) & 0xFF
            t >>= 3
            t = (t + 0xFE) & 0xFF
            y = (slot["y"] + t) & 0xFF
            slot["y"] = y
            self._anim_slot_set(c0, x_lo=slot["x_lo"], x_hi=slot["x_hi"], y=y)
            self._anim_write_compact_xy(rec_ptr, slot)
            return

        # Unknown vector: behave like the ROM no-op trampoline.
        reset_vector()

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
            if self._v23:
                hi = int(desc.get("handler_index", -1))
                if str(hi) in self._phase60.get("handler_dialogs", {}):
                    self._bc_dialog(int(self._phase60["handler_dialogs"][str(hi)]))
            return True, False
        # generic guarded handlers (hitbox_room_action, slot_scan_handler, room_animation_effect,
        # sliding_tile_effect, flag_room_action, scripted_room_gate, world_x_flag_handler)
        if not self._item_guards_pass(desc, room, px):
            return False, True
        hb = desc.get("hitbox")
        if hb is not None:
            hb_src = desc.get("hitbox_source", "static")
            if hb_src == "ambient_position":
                if not all(v in self.var_defs for v in ("ambient.x_lo", "ambient.x_hi", "ambient.y")):
                    return False, True
                cx = self.get("ambient.x_lo") | (self.get("ambient.x_hi") << 8)
                cy = self.get("ambient.y")
                hit = self._f84c_overlap(cx, int(hb["half_x"]), cy, int(hb["half_y"]), px, py)
            elif hb_src != "static":
                hv = desc.get("hitbox_vars")
                _alias = {
                    "item.flag_06DB": "t13.compact_54_b0",
                    "item.flag_06DC": "t13.compact_54_b1",
                    "item.flag_06DD": "t13.compact_54_b2",
                    "item.flag_06DE": "t13.record_54_active",
                }
                def _hv_name(name: str) -> str:
                    return _alias.get(name, name)
                if hv:
                    n_lo, n_hi, n_y = (_hv_name(hv["center_x_lo_var"]),
                                       _hv_name(hv["center_x_hi_var"]),
                                       _hv_name(hv["center_y_var"]))
                    if all(v in self.var_defs for v in (n_lo, n_hi, n_y)):
                        if self._v23 and int(desc.get("handler_index", -1)) == 21:
                            if self.get(_alias["item.flag_06DB"]) != (room & 0xFF):
                                return False, False
                        cx = self.get(n_lo) | (self.get(n_hi) << 8)
                        cy = self.get(n_y)
                        hit = self._f84c_overlap(cx, int(hv["half_x"]), cy, int(hv["half_y"]), px, py)
                    else:
                        return False, True
                else:
                    return False, True
            else:
                hit = self._item_hitbox(hb, px, py)
                if not hit and desc.get("alt_hitbox") is not None:
                    hit = self._item_hitbox(desc["alt_hitbox"], px, py)
            if not hit:
                return False, False
        hi = int(desc.get("handler_index", -1))
        if self._v23 and hi == 20:
            self._handler20_catch(desc, ins, active, offset, px, py)
            return True, False
        if self._v23 and hi == 21:
            self._handler21_start(desc, ins, active, offset, px, py)
            return True, False
        if self._v23 and hi in (20, 21):
            pass
        self._item_apply_effects(desc, ins, active, offset, px, py, rec_tab, base)
        if self._v23:
            if str(hi) in self._phase60.get("handler_dialogs", {}):
                self._bc_dialog(int(self._phase60["handler_dialogs"][str(hi)]))
            self._start_item_animation(hi, desc, active, offset, px, py)
        return True, False

    def _archery_doorway_trigger(self, ins: dict[str, Any]) -> bool:
        """ROM bank-0 $944A-$9479 room-0x1D doorway trigger (archery entry).

        When room 0x1D, portcullis winch flag $0722 == $82, and the player
        overlaps F84C(center 0x06F8, 0x90, half 0x28, 0x0A) during the item-use
        scan, the ROM requests animation state 0, forces world_x high byte $FF
        and screen_y $0A; the next top-exit check dispatches special entry
        0x7C with the $9D==$FF crossbow-inventory argument branch.
        """
        room = self.get(ins["room_id_var"]) & 0xFF
        if room != 0x1D:
            return False
        if self.get("item.flag_0722") != 0x82:
            return False
        px = self.get(ins["player_world_x_var"]) & 0xFFFF
        py = self.get(ins["player_screen_y_var"]) & 0xFF
        if not self._f84c_overlap(0x06F8, 0x28, 0x90, 0x0A, px, py):
            return False
        self._bc_req_anim(0)
        self.set(ins["player_world_x_var"], (px & 0x00FF) | 0xFF00)
        self.set(ins["player_screen_y_var"], 0x0A)
        self._emit({"type": "emit", "event": "script.room1d_archery_doorway",
                    "values": {"world_x": (px & 0x00FF) | 0xFF00, "screen_y": 0x0A}})
        return True

    def _op_item_use_attempt_handlers(self, ins: dict[str, Any]) -> None:
        """$8BC0-$8C2C generic dispatch with record->handler table and handler descriptors."""
        if self._v23 and self._archery_doorway_trigger(ins):
            self.set(ins["result_var"], 1)
            return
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
            if kind == "unmodeled_t02_handler":
                continue
            stride = int(h.get("table_stride", 0) or 0)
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
                    min_hi_m1 = (min_hi - 1) & 0xFF
                    if min_hi_m1 != p_hi:
                        # Bank-1 $99B6-$99C3: skip when (x_min_hi-1) > p_hi (BCS)
                        # or when (x_max_hi+1) < p_hi (BCC).
                        if min_hi_m1 > p_hi or (((x_max >> 8) + 1) & 0xFF) < p_hi:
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
            elif kind == "oscillating_object_h1":
                # Handler 1 ($929A-$9362, bank 1): table $8B97 stride 3
                # [world_x_lo, world_x_hi, min_y]; state 2 bytes [y, dir].
                tvals = self.res.table_values(h["table_resource"])
                base = int(h["table_entry_index"]) * stride
                if base + stride > len(tvals):
                    raise GameIrRuntimeError(f"handler {h['id']}: table entry out of range")
                wx = tvals[base] | (tvals[base + 1] << 8)
                min_y = tvals[base + 2]
                margin = int(h.get("visibility_margin", 8))
                diff = (wx - left) & 0xFFFF
                hi = (diff >> 8) & 0xFF
                lo = diff & 0xFF
                if not (hi == 0 or (hi == 0xFF and lo >= ((0x100 - margin) & 0xFF))):
                    continue
                cur = self.get(h["state_y_var"])
                d = self.get(h["state_dir_var"])
                ymax = (min_y + 0x40) & 0xFF
                if min_y >= cur:
                    cur, d = min_y, 0
                elif cur > ymax:
                    cur, d = ymax, 0
                move = True
                if d == 0:
                    r = self._rng_step(rng_vars, ins["rng_result_var"])
                    if r < int(h.get("rng_trigger_max", 5)):
                        d = 2 if (((cur - 1) & 0xFF) < min_y) else 0xFF
                    else:
                        move = False
                elif d == 0xFF:
                    pass
                elif d == 2:
                    pass
                else:
                    d = 0
                    r = self._rng_step(rng_vars, ins["rng_result_var"])
                    if r < int(h.get("rng_trigger_max", 5)):
                        d = 2 if (((cur - 1) & 0xFF) < min_y) else 0xFF
                    else:
                        move = False
                if move and d == 0xFF:
                    frame = self.get(ins.get("frame_var", "frame")) & 0xFF
                    if frame & 1:
                        move = False
                    else:
                        r = self._rng_step(rng_vars, ins["rng_result_var"])
                        if r < int(h.get("rng_even_trigger_max", 4)):
                            d = 2
                if move and d != 0:
                    cur = (cur + d) & 0xFF
                self.set(h["state_y_var"], cur)
                self.set(h["state_dir_var"], d)
                if cursor_var:
                    cursor = self._d7dd_advance(cursor, lo, hi)
                    self.set(cursor_var, cursor)
                cx = (wx + int(h.get("overlap_x_offset", 8))) & 0xFFFF
                cy = (cur + int(h.get("overlap_y_offset", 16))) & 0xFF
                if (d == 2 and self.get(h["meter_value_var"]) == self.get(h["meter_display_var"])
                        and self._f81a_overlap(cx, cy, int(h.get("overlap_x_half_width", 9)),
                                               int(h.get("overlap_y_extent", 26)), px, feet)):
                    self._meter_add_core(amount=int(h.get("meter_add", 0x32)),
                                         value_var=h["meter_value_var"], display_var=h["meter_display_var"],
                                         timer_var=ins["meter_timer_var"], mode_var=ins["meter_mode_var"],
                                         clear_vars=list(ins["meter_clear_vars"]),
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
            elif kind == "wandering_object_h4":
                # Handler 4 ($942F init / $9462-$95AD, bank 1): 4-byte state
                # [x_lo, x_hi, screen_y, phase]; 8-direction table $95B0,
                # per-room horizontal clamp table $95C0[(room+$DB)&$FF].
                vec = self.res.table_values(h["vectors_table"])
                xlo = self.get(h["state_x_lo_var"])
                xhi_raw = self.get(h["state_x_hi_var"])
                y = self.get(h["state_y_var"])
                phase = self.get(h["state_phase_var"])
                xhi = xhi_raw if xhi_raw < 2 else 1
                ph = phase & 7
                dx = vec[(ph * 2) & 0xFF] if (ph * 2) < len(vec) else 0
                dy = vec[(ph * 2 + 1) & 0xFF] if (ph * 2 + 1) < len(vec) else 0
                x = (xhi << 8) | xlo
                # signed 8-bit dx added to 16-bit x
                x = (x + s8(dx)) & 0xFFFF
                xlo = x & 0xFF
                xhi = (x >> 8) & 0xFF
                if xhi == 0 and xlo < int(h.get("x_min_threshold", 0x28)):
                    xlo = int(h.get("x_min_clamp", 0x29))
                room_id = self.get(h["room_id_var"]) & 0xFF
                lim_tab = self.res.table_values(h["room_limit_table"])
                t_idx = (room_id + int(h.get("room_table_offset", 0xDB))) & 0xFF
                tval = lim_tab[t_idx] if t_idx < len(lim_tab) else 0
                thresh = int(h.get("x_max_threshold", 0xD4))
                clampv = int(h.get("x_max_clamp", 0xD2))
                if tval != 0:
                    if xhi == 1:
                        if xlo >= thresh:
                            xlo = clampv
                    elif xhi >= 2:
                        xlo = clampv
                else:
                    xhi = 0
                    if xlo >= thresh:
                        xlo = clampv
                frame = self.get(ins.get("frame_var", "frame")) & 0xFF
                if (frame & 3) == 0:
                    y = (y + dy) & 0xFF
                    if y < int(h.get("y_min_threshold", 0x68)):
                        y = int(h.get("y_min_clamp", 0x69))
                    elif y >= int(h.get("y_max_threshold", 0x8C)):
                        y = int(h.get("y_max_clamp", 0x8A))
                    r = self._rng_step(rng_vars, ins["rng_result_var"])
                    phase = (((r & 3) + 2 + phase) & 7)
                else:
                    r = self._rng_step(rng_vars, ins["rng_result_var"])
                    if r < 8:
                        phase = r
                self.set(h["state_x_lo_var"], xlo)
                self.set(h["state_x_hi_var"], xhi)
                self.set(h["state_y_var"], y)
                self.set(h["state_phase_var"], phase)
                x = (xhi << 8) | xlo
                diff = (x - left) & 0xFFFF
                lo = diff & 0xFF
                hi = (diff >> 8) & 0xFF
                if cursor_var:
                    cursor = self._d8d8_advance(cursor, lo, hi)
                    self.set(cursor_var, cursor)
                py = feet
                ymin = int(h.get("overlap_y_min", 0x72))
                ymax = int(h.get("overlap_y_max_exclusive", 0x7C))
                half = int(h.get("overlap_x_half_width", 8))
                if (py >= int(h.get("overlap_player_y_min", 0x7C))
                        and ymin <= y < ymax
                        and ((x - half) & 0xFFFF) <= px < ((x + half) & 0xFFFF)):
                    self._meter_add_core(amount=int(h.get("meter_add", 1)),
                                         value_var=h["meter_value_var"], display_var=h["meter_display_var"],
                                         timer_var=ins["meter_timer_var"], mode_var=ins["meter_mode_var"],
                                         clear_vars=list(ins["meter_clear_vars"]),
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
            elif kind == "falling_object_h7":
                # Handler 7 ($985F-$9921, bank 1): table $8D23 stride 5
                # [wx_lo, wx_hi, y_base, state_init, attr]; 1 state byte
                # (vertical length / rider position counter).
                tvals = self.res.table_values(h["table_resource"])
                base = int(h["table_entry_index"]) * stride
                if base + stride > len(tvals):
                    raise GameIrRuntimeError(f"handler {h['id']}: table entry out of range")
                wx = tvals[base] | (tvals[base + 1] << 8)
                y_base = tvals[base + 2]
                state_init = tvals[base + 3]
                attr = tvals[base + 4]
                diff = (wx - left) & 0xFFFF
                lo = diff & 0xFF
                hi = (diff >> 8) & 0xFF
                if hi != 0:
                    continue
                anim = self.get(h["player_anim_state_var"]) & 0xFF
                cur = self.get(h["state_len_var"])
                if anim != 9:
                    cur = state_init
                    self.set(h["state_len_var"], cur)
                # draw chain $88 from y_base while y < cur, then cap $8D at y=cur
                if cursor_var:
                    count = 1
                    yy = (y_base + 8) & 0xFF
                    guard = 0
                    while yy < cur and guard < 64:
                        count += 1
                        yy = (yy + 8) & 0xFF
                        guard += 1
                    count += 1  # bottom cap
                    for _ in range(count):
                        cursor = self._d7bf_advance(cursor)
                    self.set(cursor_var, cursor)
                # $98B2-$98B9: proceed only when (lo + $88) & $FF < $10
                if ((lo + int(h.get("proximity_add", 0x88))) & 0xFF) >= int(h.get("proximity_limit", 0x10)):
                    continue
                if anim == 9:
                    ns = (cur - 1) & 0xFF
                    if ns != y_base:
                        self.set(h["state_len_var"], ns)
                    self.set(h["player_screen_y_var"], (ns + int(h.get("ride_y_offset", 0x14))) & 0xFF)
                    self.set(h["player_world_x_var"], (wx + int(h.get("ride_world_x_offset", 4))) & 0xFFFF)
                    continue
                # anim != 9: overlap using A=state_init (table field 3) and centre x=wx
                if self._f81a_overlap(wx, state_init, int(h.get("overlap_x_half_width", 9)),
                                      int(h.get("overlap_y_extent", 0x1A)), px, feet):
                    old = self.get(h["state_len_var"])
                    self.set(h["state_len_var"], (old - int(h.get("trigger_state_sub", 0x14))) & 0xFF)
                    self.set(h["player_screen_y_var"], old & 0xFF)
                    self.set(h["player_world_x_var"], (wx - int(h.get("trigger_world_x_sub", 4))) & 0xFFFF)
                    if h.get("anim_proc") and h.get("anim_arg_var"):
                        self.set(h["anim_arg_var"], int(h.get("trigger_anim_state", 9)) & 0xFF)
                        self._invoke_proc(h["anim_proc"])
                    self._meter_add_core(amount=int(h.get("meter_add", 0x61)),
                                         value_var=h["meter_value_var"], display_var=h["meter_display_var"],
                                         timer_var=ins["meter_timer_var"], mode_var=ins["meter_mode_var"],
                                         clear_vars=list(ins["meter_clear_vars"]),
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
            elif kind == "moving_object_h11":
                # Handler 11 ($9D5C init / $9DF6-$9F10, bank 1): table $908F
                # stride 8 [x_min_lo,x_min_hi,x_max_lo,x_max_hi,y,sprite_attr,
                # timer_limit,meter_add]; state 4 bytes [x_lo,x_hi,dir,timer].
                tvals = self.res.table_values(h["table_resource"])
                base = int(h["table_entry_index"]) * stride
                if base + stride > len(tvals):
                    raise GameIrRuntimeError(f"handler {h['id']}: table entry out of range")
                x_min = tvals[base] | (tvals[base + 1] << 8)
                x_max = tvals[base + 2] | (tvals[base + 3] << 8)
                tab_y = tvals[base + 4]
                timer_limit = tvals[base + 6]
                meter_add = tvals[base + 7]
                p_hi = (px >> 8) & 0xFF
                x_min_hi = (x_min >> 8) & 0xFF
                x_max_hi = (x_max >> 8) & 0xFF
                visible = True
                if x_min_hi != 0:
                    if x_min_hi - 1 > p_hi:
                        visible = False
                if ((x_max_hi + 1) & 0xFF) < p_hi:
                    visible = False
                if not visible:
                    continue
                xlo = self.get(h["state_x_lo_var"])
                xhi = self.get(h["state_x_hi_var"])
                d = self.get(h["state_dir_var"])
                tmr = self.get(h["state_timer_var"])
                x = (xhi << 8) | xlo
                tmr = (tmr + 1) & 0xFF
                self.set(h["state_timer_var"], tmr)
                if tmr >= timer_limit:
                    self.set(h["state_timer_var"], 0)
                    changed = True
                    if d == 1:
                        x = (x + 1) & 0xFFFF
                    elif d == 0xFF:
                        x = (x - 1) & 0xFFFF
                    else:
                        d = 1
                        self.set(h["state_dir_var"], 1)
                    if x < x_min:
                        x, d = x_min, 1
                        self.set(h["state_dir_var"], 1)
                    elif x >= x_max:
                        x, d = x_max, 0xFF
                        self.set(h["state_dir_var"], 0xFF)
                    self.set(h["state_x_lo_var"], x & 0xFF)
                    self.set(h["state_x_hi_var"], (x >> 8) & 0xFF)
                    self.set(h["state_dir_var"], d)
                else:
                    self.set(h["state_x_lo_var"], x & 0xFF)
                    self.set(h["state_x_hi_var"], (x >> 8) & 0xFF)
                    self.set(h["state_dir_var"], d)
                diff = (x - left) & 0xFFFF
                lo = diff & 0xFF
                hi = (diff >> 8) & 0xFF
                if cursor_var:
                    cursor = self._d8d8_advance(cursor, lo, hi)
                    self.set(cursor_var, cursor)
                if (self.get(h["meter_value_var"]) == self.get(h["meter_display_var"])
                        and hi == 0
                        and self._f81a_overlap(x, (tab_y + 8) & 0xFF,
                                               int(h.get("overlap_x_half_width", 9)),
                                               int(h.get("overlap_y_extent", 0x1A)), px, feet)):
                    self._meter_add_core(amount=meter_add,
                                         value_var=h["meter_value_var"], display_var=h["meter_display_var"],
                                         timer_var=ins["meter_timer_var"], mode_var=ins["meter_mode_var"],
                                         clear_vars=list(ins["meter_clear_vars"]),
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
    def _pickup_hook_8b30(self, rec: int, room: int, py: int) -> bool:
        """Bank-0 $8B22-$8BA7 pickup hook.  Returns True when the record is a
        special non-inventory trigger (hidden checkpoint records 22..27)."""
        if not self._v23:
            return False
        if rec == 0x24:  # frog: dialog 1 once via $0591
            if "item.flag_0591" in self.var_defs and self.get("item.flag_0591") == 0:
                self.set("item.flag_0591", 1)
                self._bc_dialog(1)
            return False
        if rec == 8:  # one-ton weight pickup resets the $8E2F guard
            if "item.flag_03C3" in self.var_defs and self.get("item.flag_03C3") != 0:
                self.set("item.flag_03C3", 0)
                for vid in list(self.var_defs):
                    if vid.startswith("scratch.03C4") or vid == "item.flag_03C4":
                        self.set(vid, 0)
            return False
        if 0x16 <= rec <= 0x1B:  # hidden checkpoint/fall trigger records 22..27
            # $FCBD: clear item queue timers and F2
            for vid in ("queue.timer0", "queue.timer1", "queue.timer2", "queue.timer3",
                        "queue.f2"):
                if vid in self.var_defs:
                    self.set(vid, 0)
            arg = (rec - 0x16) % 3
            if "checkpoint.room_0088" in self.var_defs:
                self.set("checkpoint.room_0088", room & 0xFF)
            if "checkpoint.y_0089" in self.var_defs:
                self.set("checkpoint.y_0089", py & 0xFF)
            if "player.screen_y" in self.var_defs:
                self.set("player.screen_y", 0xC8)
            if "item.flag_03D7" in self.var_defs:
                pass
            if "scratch.03DD" in self.var_defs:
                self.set("scratch.03DD", 0x3F)
            if "scratch.03DE" in self.var_defs:
                self.set("scratch.03DE", 0xC7)
            self._emit({"type": "emit", "event": "item.checkpoint_trigger",
                        "values": {"record": rec, "room": room, "arg": arg}})
            self._invoke_special_entry(0x7A, result=arg, via_exit=False)
            return True
        return False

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
            if self._v23 and self._pickup_hook_8b30(rec, room, py):
                self.set(cfg["result_var"], 1)
                continue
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
        draw_rng = [-1] * 6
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
            draw_rng[i] = self.get(rng_vars[0]) & 0xFF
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
        if cfg.get("draw_event"):
            self._emit({"type": "emit", "event": cfg["draw_event"],
                        "values": {"rng_a": draw_rng}})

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
        draw_rng = [-1] * 6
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
            draw_rng[i] = self.get(rng_vars[0]) & 0xFF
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
        if cfg.get("draw_event"):
            self._emit({"type": "emit", "event": cfg["draw_event"],
                        "values": {"rng_a": draw_rng}})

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

    # -- Phase 32-35 bank-0 room-script handlers ---------------------------
    def _bc_cursor(self, cursor_var: str | None) -> int:
        return self.get(cursor_var) if cursor_var and cursor_var in self.var_defs else 0

    def _bc_set_cursor(self, cursor_var: str | None, value: int) -> None:
        if cursor_var and cursor_var in self.var_defs:
            self.set(cursor_var, value & 0xFF)

    def _bc_emit_draw(self, order: int, prim: str, cursor_before: int, cursor_after: int,
                      **vals: Any) -> None:
        values = {"order": int(order), "prim": prim, "cursor_before": cursor_before,
                  "cursor_after": cursor_after}
        for k, v in vals.items():
            values[k] = int(v) & 0xFF if k in ("x_lo", "x_hi", "y", "tile", "attr", "x", "index") else v
        if prim == "metasprite":
            values["mirror"] = 1 if vals.get("mirror") else 0
        self._emit({"type": "emit", "event": "oam.bank0_draw", "values": values})

    def _bc_draw_d7dd(self, order: int, cursor_var: str | None, x_lo: int, x_hi: int,
                      y: int, tile: int, attr: int) -> None:
        cb = self._bc_cursor(cursor_var)
        ca = self._d7dd_advance(cb, x_lo & 0xFF, x_hi & 0xFF)
        self._bc_set_cursor(cursor_var, ca)
        self._bc_emit_draw(order, "d7dd", cb, ca, x_lo=x_lo, x_hi=x_hi, y=y, tile=tile, attr=attr)

    def _bc_draw_d8d8(self, order: int, cursor_var: str | None, x_lo: int, x_hi: int,
                      y: int, tile: int, attr: int, reverse: bool = False) -> None:
        cb = self._bc_cursor(cursor_var)
        ca = self._d8d8_advance(cb, x_lo & 0xFF, x_hi & 0xFF)
        self._bc_set_cursor(cursor_var, ca)
        self._bc_emit_draw(order, "d8d8", cb, ca, x_lo=x_lo, x_hi=x_hi, y=y, tile=tile,
                           attr=attr, reverse=1 if reverse else 0)

    def _bc_draw_d7bf(self, order: int, cursor_var: str | None, y: int, tile: int,
                      attr: int, x: int) -> None:
        cb = self._bc_cursor(cursor_var)
        ca = self._d7bf_advance(cb)
        self._bc_set_cursor(cursor_var, ca)
        self._bc_emit_draw(order, "d7bf", cb, ca, y=y, tile=tile, attr=attr, x=x)

    def _bc_draw_meta_screen(self, order: int, cursor_var: str | None, index: int,
                             x_lo: int, x_hi: int, y: int, mirror: bool = False) -> None:
        cb = self._bc_cursor(cursor_var)
        if self.ir.get("resources", {}).get("metasprite_descriptors"):
            ca, _, _ = self._metasprite_draw_core(
                "metasprite.descriptors_E383", int(index) & 0xFF,
                int(x_lo) & 0xFF, int(x_hi) & 0xFF, int(y) & 0xFF, bool(mirror), cb)
        else:
            ca = cb
        self._bc_set_cursor(cursor_var, ca)
        self._bc_emit_draw(order, "metasprite", cb, ca, index=index, x_lo=x_lo, x_hi=x_hi,
                           y=y, mirror=1 if mirror else 0)

    def _bc_draw_meta_world(self, order: int, cursor_var: str | None, index: int,
                            world_x: int, y: int, mirror: bool = False) -> None:
        left = (self.get("scroll.left_x") | (self.get("scroll.left_x_hi") << 8)) & 0xFFFF
        sx = (int(world_x) - left) & 0xFFFF
        self._bc_draw_meta_screen(order, cursor_var, index, sx & 0xFF, (sx >> 8) & 0xFF, y, mirror)

    def _bc_draw_meta522(self, order: int, cursor_var: str | None, index: int,
                         x_lo: int, y: int, mirror: bool = False) -> None:
        """$D522 world-space metasprite draw variant (8-bit coordinates, no x clipping)."""
        cb = self._bc_cursor(cursor_var)
        ca = cb
        if self.ir.get("resources", {}).get("metasprite_descriptors"):
            descs = self._phase14_metasprite_descriptors("metasprite.descriptors_E383")
            idx = int(index) & 0xFF
            if 0 <= idx < len(descs):
                total = 0
                for sub in descs[idx].get("subdescriptors", []):
                    cols = int(sub["columns"]); rows = int(sub["rows"])
                    total += min(cols * rows, len(sub.get("tiles_row_major", [])))
                for _ in range(total):
                    if ca == 0:
                        break
                    ca = (ca + 4) & 0xFF
        self._bc_set_cursor(cursor_var, ca)
        self._bc_emit_draw(order, "metasprite522", cb, ca, index=index, x_lo=x_lo, y=y,
                           mirror=1 if mirror else 0)

    def _bc_chr_write(self, ppu_addr: int, data: list[int]) -> None:
        self._emit({"type": "emit", "event": "ppu.chr_write",
                    "values": {"addr": int(ppu_addr) & 0x1FFF, "data": [int(b) & 0xFF for b in data]}})

    def _bc_cff9_packet(self, tile: int, data: list[int]) -> None:
        """$CFF9 16-byte packet to pattern-table-1 tile *tile*."""
        self._bc_chr_write(0x1000 + (int(tile) & 0xFF) * 16, data)

    def _bc_dialog(self, dialog_id: int) -> None:
        did = int(dialog_id) & 0xFF
        if self._v23:
            self._open_dialogue(did)
            pages = self._dialogue_pages(did)
            self._emit({"type": "emit", "event": "dialog.open",
                        "values": {"dialog_id": did, "page": 0,
                                   "pages": (len(pages) if pages else 1)}})
            return
        # $F01C bank-11 dialog/screen dispatch: trigger event only; the bank-switched
        # sub-screen body remains classified as an unresolved subsystem.
        self._emit({"type": "emit", "event": "dialog.open", "values": {"dialog_id": did}})

    def _bc_sfx(self, sfx_id: int, ins: dict[str, Any]) -> None:
        rid = f"audio.sfx_{int(sfx_id)}"
        exists = any(isinstance(a, dict) and a.get("id") == rid
                     for a in self.ir.get("resources", {}).get("audio", []))
        self._emit_sound(int(sfx_id), rid if exists else None,
                         target_var=ins.get("last_sfx_var") if ins.get("last_sfx_var") in self.var_defs else None)

    def _bc_req_anim(self, state: int) -> None:
        if "tmp.arg_state" in self.var_defs and "request_animation_state" in self.procedures:
            self.set("tmp.arg_state", int(state) & 0xFF)
            self._invoke_proc("request_animation_state")

    def _bc_meter(self, ins: dict[str, Any], amount: int) -> None:
        meter_cfg = ins.get("meter")
        if isinstance(meter_cfg, dict):
            self._room_script_meter_add(ins, meter_cfg, int(amount))

    def _bc_enqueue_patch(self, tile: int, x: int, y: int) -> None:
        if not hasattr(self, "ppu_queue"):
            self.ppu_queue = []
        entry = {"tile": int(tile) & 0xFF, "x": int(x) & 0xFF, "y": int(y) & 0xFF}
        self.ppu_queue.append(entry)
        self._emit({"type": "emit", "event": "ppu.tile_update_enqueued", "values": dict(entry)})

    def _bc_commit_room(self, target_room: int, world_x: int, screen_y: int, *,
                        short_load: bool = False, exit_load: bool = False,
                        room_entry_init: bool = True, reset_lift: bool = True) -> None:
        """$83F2/$8444/$845E room-change commit used by bank-0 special warp and special entries."""
        self.set("scene.room_id", target_room & 0xFF)
        self.set("player.world_x", world_x & 0xFFFF)
        self.set("player.screen_y", screen_y & 0xFF)
        # $845E->$F8E6 first-visit reward
        groups = self.res.table_values("table.room_visit_group")
        masks = self.res.table_values("table.room_visit_bit_masks")
        vvars = [f"progress.visit_byte{i}" for i in range(8)]
        if target_room < len(groups) and all(v in self.var_defs for v in vvars):
            grp = groups[target_room] & 0xFF
            mask = masks[target_room & 7] & 0xFF
            if grp < len(vvars):
                b = self.get(vvars[grp])
                if not (b & mask):
                    self.set(vvars[grp], (b | mask) & 0xFF)
                    cur = self.get("score")
                    new = (cur + 10) % 10000
                    self.set("score", new)
                    self._emit({"type": "score", "amount": 10, "score": new})
        # $84C2 lift reset; $84CF $8782 scratch/decor reset; $84D2 popup reset
        if reset_lift:
            for vid, val in (("script.lift.pos_y", 0), ("script.lift.mode", 0x80),
                             ("script.lift.overlap", 0)):
                if vid in self.var_defs:
                    self.set(vid, val)
        if room_entry_init:
            for a in range(0x0517, 0x052F):
                vid = f"scratch.{a:04X}"
                if vid in self.var_defs:
                    self.set(vid, 0)
            if "script.decor_state_b1" in self.var_defs:
                self.set("script.decor_state_b1", 0xFA)
            if "player.submode" in self.var_defs:
                self.set("player.submode", 0)
            if "secret.popup" in self.var_defs:
                self.set("secret.popup", 0)
        # $84D7 song request
        songs = self.res.table_values("table.song_request_by_room")
        if target_room < len(songs) and "audio.desired_song" in self.var_defs:
            song = songs[target_room] & 0xFF
            if song != self.get("audio.desired_song"):
                self.set("audio.desired_song", song)
                if "audio.song_countdown" in self.var_defs:
                    self.set("audio.song_countdown", 120)
        scene = self._scene_by_room()
        ticks = int((scene.get("load") or {}).get("ticks", 14)) if scene else 14
        self.set("scene.loading", 1)
        if "scene.room_ready" in self.var_defs:
            self.set("scene.room_ready", 0)
        if "loader.exit_load" in self.var_defs:
            self.set("loader.exit_load", 1 if exit_load else 0)
        if "loader.exit_resume" in self.var_defs:
            self.set("loader.exit_resume", 0)
        if "loader.short_load" in self.var_defs:
            self.set("loader.short_load", 1 if short_load else 0)
        self.set("scene.load_ticks_left", (ticks - (1 if short_load else 0)) & 0xFF)

    def _special_entry_cfg(self, entry_id: int) -> dict[str, Any] | None:
        ext = self.ir.get("extensions", {}).get("phase32_35") or {}
        se = ext.get("special_entries") or {}
        return se.get(f"0x{entry_id:02X}") or se.get(f"0x{entry_id:02x}")

    def _invoke_special_entry(self, entry_id: int, *, result: int | None = None,
                              via_exit: bool = False) -> bool:
        """$E190-$E382 special-entry stubs (0x7A-0x7F, 0x32, 0x33)."""
        cfg = self._special_entry_cfg(entry_id)
        if cfg is None:
            return False
        # Phase 36-39 (v0.19.0): special entries with an implemented mini-game
        # body start the mini-game state machine instead of resolving the stub
        # with a default result.  The stub's JSR $8001 body runs over subsequent
        # ticks; completion re-enters here with an explicit ROM result.
        if self._v19 and result is None and self._mg_cfg_for_entry(entry_id) is not None:
            return self._mg_start(entry_id, via_exit=via_exit)
        kind = cfg.get("kind", "result_transition")
        unresolved = False
        wx = self.get("player.world_x") & 0xFFFF
        sy = self.get("player.screen_y") & 0xFF
        if kind == "checkpoint_respawn":
            room = self.get("checkpoint.room_0088") & 0xFF if "checkpoint.room_0088" in self.var_defs else 0
            sy = self.get("checkpoint.y_0089") & 0xFF if "checkpoint.y_0089" in self.var_defs else 0
            self._bc_req_anim(0)
            if "player.control_invert" in self.var_defs:
                self.set("player.control_invert", 0)
            if "player.b5" in self.var_defs:
                self.set("player.b5", 0)
            if "player.vel_y" in self.var_defs:
                self.set("player.vel_y", 0)
            if "dir.request" in self.var_defs:
                self.set("dir.request", 0)
            if "loader.spawn_adjust_flag" in self.var_defs:
                self.set("loader.spawn_adjust_flag", 1)
            self._emit({"type": "emit", "event": "scene.special_entry",
                        "values": {"entry": entry_id, "kind": kind, "room": room,
                                   "world_x": wx, "screen_y": sy, "via_exit": 1 if via_exit else 0}})
            self._bc_commit_room(room, wx, sy, short_load=via_exit, exit_load=via_exit)
            return True
        if kind == "special_32_rewrite":
            if sy < 0x32 and (wx >> 8) == 0 and (wx & 0xFF) < 0xC0:
                wx = (wx & 0xFF00) | 0xC0
            room = 0x18
            self._emit({"type": "emit", "event": "scene.special_entry",
                        "values": {"entry": entry_id, "kind": kind, "room": room,
                                   "world_x": wx, "screen_y": sy, "via_exit": 1 if via_exit else 0}})
            self._bc_commit_room(room, wx, sy, short_load=via_exit, exit_load=via_exit)
            return True
        if kind == "special_33":
            room = 0x2E
            wx = 0xA2
            sy = 0x40
            if "player.world_x" in self.var_defs:
                self.set("player.world_x", wx)
            if "player.screen_y" in self.var_defs:
                self.set("player.screen_y", sy)
            if "player.screen_y_prev" in self.var_defs:
                self.set("player.screen_y_prev", sy)
            if "item.flag_03D7" in self.var_defs:
                self.set("item.flag_03D7", 0)
            if "loader.spawn_adjust_flag" in self.var_defs:
                self.set("loader.spawn_adjust_flag", 1)
            self._emit({"type": "emit", "event": "scene.special_entry",
                        "values": {"entry": entry_id, "kind": kind, "room": room,
                                   "world_x": wx, "screen_y": sy, "via_exit": 1 if via_exit else 0}})
            self._bc_commit_room(room, wx, sy, short_load=via_exit, exit_load=via_exit)
            return True
        # result_transition / fixed_transition
        if "result_paths" in cfg:
            if result is None:
                result = int(cfg.get("default_result", 0))
                unresolved = True
            key = str(int(result))
            path = cfg["result_paths"].get(key) or cfg["result_paths"].get("*")
        else:
            path = cfg.get("target")
        if not isinstance(path, dict):
            return False
        room = int(path["room_id"])
        if "world_x" in path:
            wx = int(path["world_x"])
        if "screen_y" in path:
            sy = int(path["screen_y"])
        for eff in path.get("effects", []):
            if "request_anim" in eff:
                self._bc_req_anim(int(eff["request_anim"]))
            elif "var" in eff and eff["var"] in self.var_defs:
                self.set(eff["var"], int(eff["value"]) & 0xFF)
        if "pre_world_x_effects" in cfg:
            pass
        self._emit({"type": "emit", "event": "scene.special_entry",
                    "values": {"entry": entry_id, "kind": kind, "room": room,
                               "world_x": wx, "screen_y": sy, "via_exit": 1 if via_exit else 0,
                               "result": int(result) if result is not None else -1,
                               "result_unresolved": 1 if unresolved else 0}})
        if unresolved:
            self._emit({"type": "emit", "event": "special_entry.unresolved_minigame",
                        "values": {"entry": entry_id, "default_branch_used": 1}})
        self._bc_commit_room(room, wx, sy, short_load=via_exit, exit_load=via_exit)
        return True

    def _room_script_bank0(self, kind: str, entry: dict[str, Any], ins: dict[str, Any],
                           cursor_var: str | None) -> None:
        order = int(entry.get("order", 0))
        params = entry.get("parameters", {})
        cfg = entry.get("script_config") or {}
        frame = self.get(ins["frame_var"]) & 0xFF
        left = (self.get(ins["left_x_var"]) | (self.get(ins["left_x_hi_var"]) << 8)) & 0xFFFF
        px = self.get(ins["player_world_x_var"]) & 0xFFFF
        py = self.get(ins["player_screen_y_var"]) & 0xFF
        p_hi = (px >> 8) & 0xFF
        p_lo = px & 0xFF
        anim_state = self.get(ins["player_anim_state_var"]) & 0xFF
        raw = self.get(ins["input_raw_var"]) & 0xFF
        room_id = self.get(ins["room_id_var"]) & 0xFF
        c200 = lambda v: (v >> 3) & 0xFF  # fixed $C200[v] = v >> 3

        if kind == "special_warp_bb7e":
            sx = self.get("player.screen_x") & 0xFF
            off = 0
            if sx < 0x14:
                off = 0
            elif sx >= 0xF0:
                off = 4
            else:
                return
            tab = self.res.table_values(cfg.get("table_resource", "table.special_warp_bb7e"))
            idx = (((room_id + 0xDC) & 0xFF) * 8 + off) & 0xFF
            if idx + 3 >= len(tab):
                return
            target = tab[idx] & 0xFF
            wx = tab[idx + 1] | (tab[idx + 2] << 8)
            sy = tab[idx + 3] & 0xFF
            self.set("player.screen_y", sy)
            self.set("player.world_x", wx)
            self._bc_req_anim(0)
            if "room.start_coord_lo" in self.var_defs:
                self.set("room.start_coord_lo", 0)
            if "room.start_coord_hi" in self.var_defs:
                self.set("room.start_coord_hi", 0)
            if "loader.spawn_adjust_flag" in self.var_defs:
                self.set("loader.spawn_adjust_flag", 1)
            self._emit({"type": "emit", "event": "scene.special_warp",
                        "values": {"handler": "BB7E", "from_room": room_id, "to_room": target,
                                   "world_x": wx, "screen_y": sy, "side": "left" if off == 0 else "right"}})
            if self._special_entry_cfg(target) is not None:
                self._invoke_special_entry(target, result=None, via_exit=False)
            else:
                self._bc_commit_room(target, wx, sy, short_load=False)

        elif kind == "region_screen_shift":
            xmin = int(params["x_min"]) & 0xFFFF
            xmax = int(params["x_max"]) & 0xFFFF
            thr_param = int(params["threshold"]) & 0xFF
            if py < 4:
                return
            if not (xmin <= px < xmax):
                return
            thr = thr_param if thr_param != 0 else self.get("script.decor_state_b1")
            if thr >= py:
                return
            new_b1 = (thr - 0x14) & 0xFF
            self.set("script.decor_state_b1", new_b1)
            self.set("player.submode", 2)
            meter_cfg = ins.get("meter") or {}
            mode_var = meter_cfg.get("mode_var", "player.mode")
            if self.get(mode_var) != 0:
                return
            self._bc_meter(ins, 0x61)
            self.set("player.anim_desired", 0xFF)
            self._bc_req_anim(8)
            if py >= 0xB4:
                self.set("player.screen_y", 0xB4)
                if "player.screen_y_prev" in self.var_defs:
                    self.set("player.screen_y_prev", 0xB4)
            self._emit({"type": "emit", "event": "script.region_screen_shift",
                        "values": {"room": room_id, "old_b1": thr, "new_b1": new_b1,
                                   "world_x": px, "screen_y": py}})

        elif kind == "ppu_chr_packet_animation":
            tab = self.res.table_values(cfg.get("table_resource", "table.f9f5_chr_frames"))
            phase = ((frame << 3) & 0x60)
            base = phase
            if (frame & 1) == 0:
                base = (base + 0x80) & 0xFF
                t1, t2 = 0xBA, 0xBB
            else:
                t1, t2 = 0xB8, 0xB9
            if base + 32 <= len(tab):
                self._bc_cff9_packet(t1, tab[base:base + 16])
                self._bc_cff9_packet(t2, tab[base + 16:base + 32])

        elif kind == "chest_draw_949c":
            if self.get("item.flag_0727") != 0:
                diff = (0x0BA8 - left) & 0xFFFF
                self._bc_draw_d7dd(order, cursor_var, diff & 0xFF, (diff >> 8) & 0xFF, 0x3E, 0xC8, 0x02)

        elif kind == "floor_drift_9afe":
            if self.get("player.grounded") != 0 and anim_state < 3:
                if (frame & 3) == 0:
                    self.set("player.screen_y_prev", (self.get("player.screen_y_prev") + 1) & 0xFF)
                self.set("player.screen_y", self.get("player.screen_y_prev") & 0xFF)

        elif kind == "state_draw_9c0c":
            if p_hi < 5:
                st = self.get("script.handler_072F")
                a = st
                if st != 0:
                    a = (st + 1) & 0xFF
                    if a != 0xFE:
                        self.set("script.handler_072F", a)
                attr = (a >> 3) & 0xFF
                self.set("script.decor_state_b1", 0x88)
                y = (0x99 + ((frame >> 4) & 1) - attr) & 0xFF
                self._bc_draw_meta_world(order, cursor_var, 0x47, 0x0364, y, False)

        elif kind == "rising_platform_952e":
            attr = (((frame >> 3) & 1) + 0x61) & 0xFF
            f8 = self.get("item.flag_00F8")
            if f8 != 0:
                restart = False
                f8 = (f8 + 1) & 0xFF
                if (f8 & 0x80) != 0:
                    a = ((((f8 + 0x80) & 0xFF) >> 3) + 0x63) & 0xFF
                    attr = a
                    if a == 0x65:
                        f8 = (f8 - 1) & 0xFF
                        if (frame & 0x0F) == 0:
                            r = self._rng_step(list(ins.get("rng_vars", ["rng.a", "rng.b", "rng.c"])),
                                               ins.get("rng_result_var", "tmp.rng"))
                            if (r & 7) == 0:
                                f8 = 1
                                # $9566 JMP $952E re-enters handler: attr recomputed, f8 incremented again
                                attr = (((frame >> 3) & 1) + 0x61) & 0xFF
                                f8 = (f8 + 1) & 0xFF
                            else:
                                return
                        else:
                            return
                    # else falls through to draw
                self.set("item.flag_00F8", f8)
            y = (0xC0 - f8) & 0xFF
            diff = (0x0610 - left) & 0xFFFF
            self._bc_draw_meta_screen(order, cursor_var, attr, diff & 0xFF, (diff >> 8) & 0xFF, y, False)
            if self._f84c_overlap(0x0610, 8, y, 0x10, px, py):
                self.set("player.screen_y", (y + 0xF8) & 0xFF)
                self.set("player.grounded", 1)
                self.set("player.air_frames", 0)

        elif kind == "launch_9793":
            marker = 0
            st = self.get("script.handler_0729")
            if st != 0:
                if st == 0x7F:
                    return
                st = (st + 1) & 0xFF
                self.set("script.handler_0729", st)
            else:
                if self._f84c_overlap(0x0B44, 0x1E, 0x40, 0x3C, px, py):
                    self.set("player.grounded", 0)
                    self.set("player.vel_y", 0xF8)
                    self._bc_req_anim(5 - 1)
                    self.set("dir.request", 0xFF)
                    self.set("dir.active", 0xFF)
                    self.set("accel", 0x1E)
                    self.set("fall.counter", 0x0F)
                    self._bc_meter(ins, 0x0F)
                    self.set("player.vel_y", 0xF2)
                    self.set("dir.request", 0xFF)
                    self.set("accel", 0x1E)
                    marker = 1
            # draw ($97D0-$9819)
            wx = 0x0B44 + 2 * st
            y = (0x40 - st - 3 * marker) & 0xFF
            mirror = False
            if st != 0:
                y &= 0xFC
                wx -= 0x20
                mirror = False
            else:
                mirror = True
            idx = (0x41 + ((st >> 4) & 1) + marker) & 0xFF
            self._bc_draw_meta_world(order, cursor_var, idx, wx & 0xFFFF, y, mirror)

        elif kind == "ride_9850":
            st = self.get("script.handler_072A")
            if st == 0:
                if not (p_hi == 4 and p_lo >= 0xA8):
                    return
                self.set("script.handler_072A", 1)
                self.set("dialog.active", 1)
                self.set("tmp.c0c1", 1)
                self.set("tmp.c0c5", 0x88)
                self.set("tmp.c0c6", 4)
                st = 1
            if st == 0xFF:
                c1 = (self.get("tmp.c0c1") + 1) & 0xFF
                self.set("tmp.c0c1", c1)
                if c1 == 0x80:
                    self.set("player.screen_y", 0xC8)
                    self.set("dialog.active", 0)
                y = 0x30
            else:
                self._bc_req_anim(0x1B)
                self.set("player.b5", 8)
                self.set("dir.request", 0)
                self.set("dir.active", 0)
                self.set("accel", 0)
                c5 = (self.get("tmp.c0c5") + 1) & 0xFF
                c6 = self.get("tmp.c0c6")
                if c5 == 0:
                    c6 = (c6 + 1) & 0xFF
                self.set("tmp.c0c5", c5)
                self.set("tmp.c0c6", c6)
                cart_x = (c6 << 8) | c5
                if cart_x >= px:
                    self.set("script.handler_072A", 0xFF)
                    self._bc_req_anim(0x16)
                    self.set("fall.counter", 0x32)
                    y = 0x30
                else:
                    c1 = (self.get("tmp.c0c1") + 1) & 0xFF
                    self.set("tmp.c0c1", c1)
                    st = (self.get("script.handler_072A") + c1) & 0xFF
                    if st >= 0x60:
                        c1 = (-(c1 >> 1)) & 0xFF
                        self.set("tmp.c0c1", c1)
                    self.set("script.handler_072A", st)
                    y = (st >> 1) & 0xFF
            wx = (self.get("tmp.c0c5") | (self.get("tmp.c0c6") << 8)) - 0x2A
            idx = (0x41 + ((frame >> 3) & 1)) & 0xFF
            self._bc_draw_meta_world(order, cursor_var, idx, wx & 0xFFFF, y, False)

        elif kind == "bounce_9906":
            st = self.get("script.handler_072B")
            if st == 0x80:
                d = 1 if (self.get("player.world_x") & 0x80) else 0xFF
                self.set("script.handler_072C", d)
            tmr = self.get("script.handler_072D")
            if tmr != 0:
                self.set("script.handler_072D", (tmr - 1) & 0xFF)
            if st == 0:
                return
            if st != 0x80:
                st = (st + self.get("script.handler_072C")) & 0xFF
                self.set("script.handler_072B", st)
            d = self.get("script.handler_072C")
            # 16-bit x = ($34<<8) | st; $34 = 1 if dir negative else 0 (carry of ASL dir)
            x_hi = 1 if (d & 0x80) else 0
            cx = (x_hi << 8) | st
            if self._f84c_overlap(cx, 0x10, 0x90, 0x32, px, py):
                self.set("player.grounded", 0)
                self.set("player.vel_y", 0xF8)
                self._bc_req_anim(5 - x_hi)
                dirv = 0xFF if x_hi else 1
                self.set("dir.request", dirv)
                self.set("dir.active", dirv)
                self.set("accel", 0x1E)
                self.set("fall.counter", 0x0F)
                self._bc_meter(ins, 0x0F)
                self.set("script.handler_072D", 0x64)
            idx = (((((st + self.get("script.handler_072D")) & 0xFF) >> 2) + 2) & 3) + 0x4B
            self._bc_draw_meta522(order, cursor_var, idx, st, 0x80, bool(d & 0x80))

        elif kind == "rug_launch_a845":
            fc = self.get("item.flag_00FC")
            if fc == 0xFF:
                return
            if fc == 0:
                x = 2 if px >= 0x03E8 else 1
                self.set("item.flag_00FC", x)
                self.set("item.flag_00FE", 0)
                fc = x
            if "item_display.slot0.x_lo" in self.var_defs:
                self._emit({"type": "emit", "event": "ppu.palette_write",
                            "values": {"addr": 0x3F1D, "data": list(cfg.get("static_palette", [0x0D, 0x25, 0x20]))}})
            fe = self.get("item.flag_00FE")
            fa = self.get("item.flag_00FA")
            fb = self.get("item.flag_00FB")
            if fe not in (2, 0xFE):
                if fc == 1:
                    if px >= 0x0393:
                        fe = 0xFF
                        self.set("item.flag_00FE", fe)
                else:
                    if px < 0x04A1:
                        fe = 1
                        self.set("item.flag_00FE", fe)
            if fe != 0 and self.get("player.mode") == 0:
                delta = fe if fe < 0x80 else (fe - 256)
                fx_cur = ((self.get("item.flag_00FB") << 8) | self.get("item.flag_00FA"))
                fx_new = (fx_cur + delta) & 0xFFFF
                self.set("item.flag_00FA", fx_new & 0xFF)
                self.set("item.flag_00FB", (fx_new >> 8) & 0xFF)
                if delta < 0:
                    if fx_new < 0x0393:
                        self.set("item.flag_00FE", 1)
                        if self.get("item.flag_00F9") != 0:
                            self.set("item.flag_00FC", 0xFF)
                else:
                    if fx_new >= 0x04A1:
                        self.set("item.flag_00FE", 0xFF)
                        if self.get("item.flag_00F9") != 0:
                            self.set("item.flag_00FC", 0xFF)
            fx = (self.get("item.flag_00FB") << 8) | self.get("item.flag_00FA")
            y3c = 0x90
            if self._f84c_overlap(fx, 0x28, 0x90, 0x50, px, py):
                y3c = self.get("player.screen_y")
                if self._f84c_overlap(fx, 0x10, py, 0x20, px, py):
                    if self.get("player.mode") == 0:
                        self.set("player.anim_desired", 0xFF)
                        self.set("player.grounded", 0)
                        self.set("player.vel_y", 0xF8)
                        self._bc_req_anim(3 + fc)
                        dv = 1 if (fc & 2) else 0xFF
                        self.set("dir.request", dv); self.set("dir.active", dv)
                        self.set("accel", 0x1E)
                        self.set("fall.counter", 0x0F)
                        self._bc_meter(ins, 0x0F)
            idx = (0x43 + ((self.get("item.flag_00FA") >> 2) & 3)) & 0xFF
            mirror = bool(self.get("item.flag_00FE") & 0x80)
            self._bc_draw_meta_world(order, cursor_var, idx, fx & 0xFFFF, y3c, mirror)

        elif kind == "spring_a996":
            ad = self.get("player.air_frames")
            if ad >= 0x40:
                self.set("player.air_frames", 0x25)
            if (self.get("player.vel_y") & 0x80) != 0:
                return
            self.set("fall.counter", 0)
            disp = ["item_display.slot%d.%s" % (i, f) for i in range(10) for f in ("x_lo", "x_hi", "y", "aux", "record")]
            rec_var = None
            for i in range(10):
                rv = f"item_display.slot{i}.record"
                if self.get(rv) == 0x2C:
                    rec_var = i
                    break
            if rec_var is None:
                return
            sx = self.get(f"item_display.slot{rec_var}.x_lo") | (self.get(f"item_display.slot{rec_var}.x_hi") << 8)
            sy = self.get(f"item_display.slot{rec_var}.y")
            cx = (sx + 8) & 0xFFFF
            cy = (sy + 8) & 0xFF
            if self._f84c_overlap(cx, 8, cy, 4, px, py):
                self.set("player.vel_y", 0xE7)
                self._bc_sfx(5, ins)
                left_down = (raw & 1) != 0
                right = (raw & 2) != 0
                if left_down or right:
                    dv = 1 if left_down else 0xFF
                    self.set("dir.request", dv); self.set("dir.active", dv)
                    self.set("accel", 0x0A)
                else:
                    self.set("accel", 0)
                self._bc_req_anim(0)
            return

        elif kind == "crumble_a4b6":
            tab = self.res.table_values(cfg.get("table_resource", "table.a4b6_chr_blocks"))
            if self.get("item.flag_073C") != 0:
                base = int(cfg.get("flag_block_offset", 0))
            else:
                base = int(cfg.get("anim_block_offset", 0x10)) + ((frame << 1) & 0x30)
            if base + 16 <= len(tab):
                self._bc_cff9_packet(0x12, tab[base:base + 16])
            if self.get("item.flag_073C") != 0:
                return
            if p_hi == 1 and p_lo < 0x50 and py == 0x90:
                self._bc_meter(ins, 0x60)

        elif kind == "burn_b0f2":
            if self.get("script.handler_0749") != 0:
                return
            if self._f84c_overlap(0x0340, 0x10, 0x80, 0x28, px, py):
                self._bc_meter(ins, 0x60)
            t = (frame >> 2) & 0xFF
            mirror = bool(t & 1)
            t >>= 1
            self._bc_draw_meta_world(order, cursor_var, 0x6D, 0x0340, 0x86, mirror)

        elif kind == "popup_spin_aeee":
            if self.get("secret.popup_value") == 0:
                return
            if self._f84c_overlap(0x0410, 0x08, 0xB0, 0x3C, px, py):
                wx = (self.get("player.world_x") - 2) & 0xFFFF
                self.set("player.world_x", wx)
                self._bc_dialog(0x0F)
                self._bc_req_anim(5)
                self.set("player.vel_y", 0xFD)
                self.set("dir.request", 0xFF); self.set("dir.active", 0xFF)
                self.set("accel", 0x0A)
            diff = (0x0410 - left) & 0xFFFF
            if (diff >> 8) & 0xFF != 0:
                return
            t = (self.get("script.ae0b_timer") + 1) & 0x1F
            self.set("script.ae0b_timer", t)
            y = 0x70
            k = (t >> 2) & 0xFF
            while True:
                tile = 0xB8 + (k & 7)
                self._bc_draw_d7bf(order, cursor_var, y, tile, 0, diff & 0xFF)
                k = (k + 1) & 0xFF
                y = (y + 8) & 0xFF
                if y == 0xB0:
                    break

        elif kind == "river_aaf2":
            if not (5 <= p_hi <= 7):
                # $AAFB JMP $ABAC -> advance state/draw skipped? $ABAC is tail of draw routine (JMP F4AF)
                return
            st = self.get("script.handler_0746")
            if st != 0:
                a = (st + 1) & 0xFF
                if a != 0:
                    self.set("script.handler_0746", a)
                ptr = 0x05A9 + st
            else:
                ptr = 0x05A9
            px_less = 1 if px < ptr else 0
            x35 = 0xFF if px_less else 0
            if self.get("fall.counter") == 0 and st in (0, 0xFF):
                cy = self.get("script.handler_0747")
                if self._f84c_overlap(ptr, 0x19, cy, 0x30, px, py):
                    self.set("player.grounded", 0)
                    self.set("player.vel_y", 0xF8)
                    self._bc_req_anim(5 + x35)
                    dv = 1 if x35 == 0 else 0xFF
                    self.set("dir.request", dv); self.set("dir.active", dv)
                    self.set("accel", 0x1E)
                    self.set("fall.counter", 0x1E)
                    self._bc_meter(ins, 0x1E)
            y = 0x50
            if st >= 0x78:
                y = 0xB0
                if st < 0xD2:
                    tab = self.res.table_values(cfg.get("table_resource", "table.aaf2_y_table"))
                    idx = ((st + 0x88) & 0xFF) >> 2
                    if idx < len(tab):
                        y = tab[idx] & 0xFF
            idx = (0x5D + ((st >> 2) & 3)) & 0xFF
            if st == 0:
                mirror = bool(x35 & 1)
            elif st == 0xFF:
                mirror = True
            else:
                mirror = False
            self.set("script.handler_0747", y)
            self._bc_draw_meta_world(order, cursor_var, idx, ptr & 0xFFFF, y, mirror)

        elif kind == "winch_8e75":
            st = self.get("item.flag_0722")
            if st == 0 or st == 0x82:
                return
            st = (st + 1) & 0xFF
            self.set("item.flag_0722", st)
            if st & 1:
                return
            self._bc_sfx(4, ins)
            tab = self.res.table_values(cfg.get("chr_table", "table.8e75_winch_chr"))
            base = ((st & 0x0E) << 3) & 0xFF
            if base + 16 <= len(tab):
                self._bc_cff9_packet(0x3A, tab[base:base + 16])
            if (st & 0x0E) == 4:
                if len(tab) >= 0x90:
                    self._bc_cff9_packet(0x43, tab[0x80:0x90])
            else:
                val = (((0x0F - (st & 0x0F)) & 0xFF) >> 1) + 0x38
                addr = 0x1400 | (val & 0xFF)
                self._bc_chr_write(addr, [0xFF])
            if (st & 0x0F) == 0:
                rows = self.res.table_values(cfg.get("row_table", "table.8e75_patch_rows"))
                idx = ((st >> 3) & 0xFE)
                for k in range(2):
                    if idx + k < len(rows):
                        pass
                if idx + 1 < len(rows):
                    yrow = rows[idx] & 0xFF
                    add = rows[idx + 1] & 0xFF
                    b1 = ((idx) & 0xFF) + 0xCE  # A still c200(st)&FE = (st>>3)&FE = idx
                    b1 = (idx + 0xCE) & 0xFF
                    x72 = (self.get("script.handler_0723") + add) & 0xFF
                    self.set("script.handler_0723", (self.get("script.handler_0723") + add) & 0xFF)
                    # ROM stores $C7=$C8=x72; queue patch ids
                    self._bc_enqueue_patch(b1, 0x37, yrow)
                    self._bc_enqueue_patch((b1 + 1) & 0xFF, 0x38, yrow)
                    if st == 0x20:
                        self._bc_enqueue_patch(0xE5, 0x37, 3)
                        self._bc_enqueue_patch(0xE6, 0x38, 3)
                    elif st == 0x60:
                        self._bc_enqueue_patch(0xE7, 0x37, 2)
                        self._bc_enqueue_patch(0xE8, 0x38, 2)

        elif kind == "portcullis_draw_8fef":
            if self.get("item.flag_0722") != 0:
                diff = (0x06BF - left) & 0xFFFF
                self._bc_draw_d7dd(order, cursor_var, diff & 0xFF, (diff >> 8) & 0xFF, 0x6F, 0xA8, 0x02)

        elif kind == "overlay_bbc8":
            if p_hi >= 2:
                return
            st = self.get("scratch.0517")
            if st == 0:
                r = self._rng_step(list(ins.get("rng_vars", ["rng.a", "rng.b", "rng.c"])),
                                   ins.get("rng_result_var", "tmp.rng"))
                if r >= 4:
                    return
            tab = self.res.table_values(cfg.get("table_resource", "table.bbc8_y_sequence"))
            k = st >> 1
            base_y = tab[k] if k < len(tab) else 0x90
            diff = (0x014A - left) & 0xFFFF
            if (diff >> 8) & 0xFF != 0:
                return
            self.set("scratch.0517", (st + 1) & 0xFF)
            k = (self.get("scratch.0517")) >> 1  # $BC02 reads incremented state for branch/size
            if k < 8:
                self._bc_draw_d8d8(order, cursor_var, diff & 0xFF, 0, base_y, 0x6A, 2, False)
                return
            if k < 0x30:
                self._bc_draw_d8d8(order, cursor_var, diff & 0xFF, 0, base_y, 0x68, 2, False)
                return
            if k < 0x48:
                return
            if k >= 0x6C:
                xsel = 3
            elif k >= 0x60:
                xsel = 2
            elif k >= 0x54:
                xsel = 1
            else:
                xsel = 0
            y = base_y
            if k < 0x6C:
                v = (frame >> 2) & 3
                adj = 0 if v == 0 else (v - 2) & 0xFF
                y = (base_y + adj) & 0xFF
            idx = (xsel + 0x6E) & 0xFF
            self._bc_draw_meta_world(order, cursor_var, idx, 0x0152, y, False)
            if self.get("player.mode") != 0:
                return
            if self._f84c_overlap(0x0152, 0x14, y, 0x0C, px, py):
                self.set("player.grounded", 0)
                self.set("player.air_frames", 0)
                self.set("player.screen_y", (y + 0xF9) & 0xFF)
                self._bc_req_anim(anim_state & 3)

        elif kind == "pogie_trigger_aa2b":
            if "ppu.palette_write" not in ():  # static per-frame $DA5A packet $AA25
                pass
            self._emit({"type": "emit", "event": "ppu.palette_write",
                        "values": {"addr": 0x3F1D,
                                   "data": list(cfg.get("static_packet", [0x0D, 0x10, 0x23]))}})
            if anim_state == 0x10 and self._f84c_overlap(0x00DF, 0x13, 0xB0, 0x28, px, py):
                flag = self.get("item.flag_0745")
                skip = False
                if flag != 0:
                    did = 0x0A
                else:
                    if self.get(ins["queue_b3_var"]) in (0x33, 0x34):
                        skip = True
                    did = 0x08
                if not skip:
                    self._bc_dialog(did)
                    self._bc_req_anim(0x11)
                    self.set("player.anim_index", (self.get("player.anim_index") + 1) & 0xFF)
            idx = (0x56 + ((frame >> 3) & 1)) & 0xFF
            self._bc_draw_meta_world(order, cursor_var, idx, 0x00D6, 0xA0, False)
            if self.get("item.flag_0745") != 0:
                diff = (0x00E6 - left) & 0xFFFF
                self._bc_draw_d7dd(order, cursor_var, diff & 0xFF, (diff >> 8) & 0xFF, 0x7E, 0xBC, 0x03)

        elif kind == "medicine_use_9a7d":
            if anim_state == 0x10 and self._f84c_overlap(0x0064, 0x28, 0xB0, 0x0A, px, py):
                if self.get(ins["queue_b3_var"]) != 3:
                    self._bc_dialog(0x0E if self.get("item.flag_072E") != 0 else 0x06)
                    self._bc_req_anim(0x11)
                    self.set("player.anim_index", (self.get("player.anim_index") + 1) & 0xFF)
            if self.get("item.flag_072E") != 0:
                diff = (0x0089 - left) & 0xFFFF
                self._bc_draw_meta_screen(order, cursor_var, 0x55, diff & 0xFF, (diff >> 8) & 0xFF, 0xB0, False)
            else:
                diff = (0x0064 - left) & 0xFFFF
                lo = diff & 0xFF
                idx = 0x54 + ((lo >> 7) & 1)
                self._bc_draw_meta_screen(order, cursor_var, idx, lo, (diff >> 8) & 0xFF, 0x97, False)

        elif kind == "cymbals_use_9c92":
            if anim_state == 0x10 and self._f84c_overlap(0x00DC, 0x14, 0xA0, 0x28, px, py):
                self._bc_dialog(0x0D if self.get("item.flag_0731") != 0 else 0x0B)
                self._bc_req_anim(0x11)
                self.set("player.anim_index", (self.get("player.anim_index") + 1) & 0xFF)
            idx = (0x52 + self.get("item.flag_0731")) & 0xFF
            self._bc_draw_meta_world(order, cursor_var, idx, 0x00DC, 0x99, False)
            if self.get("item.flag_0731") == 0:
                idx2 = (0x66 + ((frame >> 3) & 3)) & 0xFF
                self._bc_draw_meta_world(order, cursor_var, idx2, 0x00DC, 0x9F, False)

        elif kind == "rope_use_9311":
            if anim_state == 0x10 and self._f84c_overlap(0x00B4, 0x0A, 0xA0, 0x0A, px, py):
                q = self.get(ins["queue_b3_var"])
                if q not in (0x35, 0x36):
                    self._bc_dialog(5 if self.get("script.handler_0726") != 0 else 3)
                    self._bc_req_anim(0x11)
                    self.set("player.anim_index", (self.get("player.anim_index") + 1) & 0xFF)
            if self.get("script.handler_0726") == 0:
                y = (0x9F + ((frame >> 1) & 1)) & 0xFF
                self._bc_draw_meta_world(order, cursor_var, 0x65, 0x00B4, y, False)
            else:
                b = (frame >> 3) & 1
                y = (0x9F + b) & 0xFF
                self._bc_draw_meta_world(order, cursor_var, 0x50, 0x00B4, y, False)
                self._bc_draw_meta_world(order, cursor_var, b, 0x00B4, 0x9F, False)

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
            elif kind == "screen_y_clamp":
                wx = int(params.get("world_x", 0)) & 0xFFFF
                cy = int(params.get("screen_y", 0)) & 0xFF
                if ((px >> 8) & 0xFF) == ((wx >> 8) & 0xFF) and px >= wx and py > cy:
                    self.set(ins["player_screen_y_var"], cy)
            elif kind == "screen_y_clamp_bottom":
                sy_set = int(params.get("screen_y", 0xBD)) & 0xFF
                if py >= 0xB0:
                    self.set(ins["player_screen_y_var"], sy_set)
                    if "player.screen_y_prev" in self.var_defs:
                        self.set("player.screen_y_prev", sy_set)
                    if "player.vel_y" in self.var_defs:
                        self.set("player.vel_y", 0)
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
            elif kind in _BANK0_SCRIPT_KINDS:
                self._room_script_bank0(kind, entry, ins, cursor_var)
            elif kind in ("presentation_only", "oam_priority_pass_alt", "bank8_presentation",
                          "decor_animation", "unmodeled_script_handler"):
                # Declared presentation-only handlers (no gameplay state, cursor or RNG effect).
                continue
            else:
                raise GameIrRuntimeError(f"unknown room script handler kind {kind!r}")
        if self._v23:
            # Fixed main loop $EFB5: JMP ($00C3) item animation vector runs right
            # after the $F482 room-script stream dispatch.
            self._item_animation_slot_tick()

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
        if self._special_entry_cfg(target) is not None:
            # Phase 32-35: ROM-defined special entry (0x7A-0x7F / 0x32 / 0x33) dispatch.
            self._emit({"type": "emit", "event": "scene.exit_transition",
                        "values": {"room": target, "from_room": room_id,
                                   "exit_kind": 1 if exit_kind == "top" else 2,
                                   "world_x": wx, "screen_y": sy, "special_entry": 1}})
            self._invoke_special_entry(target, result=None, via_exit=True)
            self.set(ins["result_var"], 1)
            return
        # Optional declarative timing rule: a long exit-load path can miss the next vblank NMI.
        if ins.get("nmi_skip_var") is not None and selected_rec is not None:
            limit = selected_rec.get("resume_nmi_skip_world_x_lt")
            if limit is not None and wx < int(limit):
                self.set(ins["nmi_skip_var"], 1)
        # Phase 20-23 additive v0.15 presentation hook: remember the previous
        # room scroll window so the priority-table presentation can reproduce
        # the original one-frame table refresh lag across room loads.
        from_map_col = None
        from_scroll_fine = None
        if self._v15_additive:
            if "scroll.map_col" in self.vars:
                from_map_col = self.get("scroll.map_col") & 0xFF
            if "scroll.fine" in self.vars:
                from_scroll_fine = self.get("scroll.fine") & 0xFF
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
        ev_values = {"room": target, "from_room": room_id,
                     "exit_kind": 1 if exit_kind == "top" else 2,
                     "world_x": wx, "screen_y": self.get(ins["player_screen_y_var"])}
        if self._v15_additive and from_map_col is not None:
            ev_values["from_map_col"] = from_map_col
            if from_scroll_fine is not None:
                ev_values["from_scroll_fine"] = from_scroll_fine
        self._emit({"type": "emit", "event": "scene.exit_transition",
                    "values": ev_values})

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
            elif kind == "wandering_object_h4_init":
                # $942F-$9451: clamp state[2] (screen_y) to [$69,$8A] (values
                # below $68 -> $69, >= $8C -> $8A) and advance state pointer 4.
                if ptr + 2 >= len(svars):
                    raise GameIrRuntimeError("t02_init_handlers: state pointer out of range")
                cur = self.get(svars[ptr + 2])
                if cur < int(h.get("y_min_threshold", 0x68)):
                    cur = int(h.get("y_min_clamp", 0x69))
                elif cur >= int(h.get("y_max_threshold", 0x8C)):
                    cur = int(h.get("y_max_clamp", 0x8A))
                self.set(svars[ptr + 2], cur)
                ptr += 4
            elif kind == "moving_object_h11_init":
                # $9D5C-$9DE5: clamp state x to table [x_min,x_max] and set
                # direction 1 (at/below min) or $FF (at/above max); ptr += 4.
                vals = self.res.table_values(h["table_resource"])
                base = int(h["table_entry_index"]) * int(h["table_stride"])
                x_min = vals[base] | (vals[base + 1] << 8)
                x_max = vals[base + 2] | (vals[base + 3] << 8)
                if ptr + 3 >= len(svars):
                    raise GameIrRuntimeError("t02_init_handlers: state pointer out of range")
                x = self.get(svars[ptr]) | (self.get(svars[ptr + 1]) << 8)
                d = self.get(svars[ptr + 2])
                # $9DAD-$9DD0: original inverted-order comparisons.  For every
                # table with x_min < x_max this ends with x=x_max, dir=$FF.
                if x >= x_min:
                    x = x_min
                    d = 1
                if x < x_max:
                    x = x_max
                    d = 0xFF
                self.set(svars[ptr], x & 0xFF)
                self.set(svars[ptr + 1], (x >> 8) & 0xFF)
                self.set(svars[ptr + 2], d & 0xFF)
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
                            if self._v23 and ins.get("popup_value_var") and \
                                    self.get(ins["popup_value_var"]) == 1:
                                # bank13:$B393-$B39F: last star collected -> dialog 16
                                self._bc_dialog(0x10)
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

    # -- Phase 36-39 mini-game subsystem (v0.19.0) ----------------------
    # All per-bank state machines below are reconstructed from the bank
    # disassembly cited in extensions.phase36_39.minigames[banks].  They run
    # inside the shared Engine, use the shared RAM-mapped variables, preserve
    # deterministic execution and emit event records; presentation stays
    # read-only.  Mechanics that remain unresolved are listed explicitly in the
    # IR extension and are not simulated here.
    _MG_WORLD_SAVE = (
        "player.world_x", "player.world_x_prev", "player.screen_y_prev", "player.anim_tile",
        "player.screen_x", "player.screen_y", "player.screen_x_prev", "player.anim_state",
        "player.anim_desired",
    )

    def _mgv(self, vid: str, default: int = 0) -> int:
        return self.get(vid) if vid in self.var_defs else default

    def _mgs(self, vid: str, value: int) -> None:
        if vid in self.var_defs:
            self.set(vid, value)

    def _mg_ext(self) -> dict[str, Any]:
        ext = self.ir.get("extensions", {})
        p = ext.get("phase36_39") if isinstance(ext, dict) else None
        if not isinstance(p, dict):
            return {}
        mg = p.get("minigames")
        return mg if isinstance(mg, dict) else {}

    def _mg_cfg_for_entry(self, entry_id: int) -> dict[str, Any] | None:
        for cfg in self._mg_ext().values():
            if not isinstance(cfg, dict):
                continue
            se = cfg.get("special_entry")
            try:
                if se is not None and int(str(se), 16) == (entry_id & 0xFF):
                    return cfg
            except ValueError:
                continue
        return None

    def _mg_bank_cfg(self, bank: int) -> dict[str, Any]:
        cfg = self._mg_ext().get(str(bank))
        return cfg if isinstance(cfg, dict) else {}

    def _mg_raw(self) -> int:
        return self._mgv("input_raw", 0) & 0xFF

    def _mg_score_tick(self, amount: int, digits: int) -> None:
        cur = self._mgv("score", 0)
        new = (cur + amount) % (10 ** digits)
        self._mgs("score", new)
        self._emit({"type": "score", "amount": amount, "score": new})

    def _mg_bank11_motion_table(self) -> list[int]:
        return self.res.table_values("table.minigame_bank11_motion")

    def _mg_start(self, entry_id: int, *, via_exit: bool = False) -> bool:
        cfg = self._mg_cfg_for_entry(entry_id)
        if cfg is None:
            return False
        bank = int(cfg["bank"])
        # $E129: copy $9C-$A5 (10 bytes) to $0577-$0580 and $FCBD clears
        # $95-$98/$F2; $F5=0, $9A=1.
        ctx = getattr(self, "_mg_ctx", None)
        if ctx is None:
            ctx = {}
            self._mg_ctx = ctx
        saved = {vid: self.get(vid) for vid in self._MG_WORLD_SAVE if vid in self.var_defs}
        # $E11F clears $5F-$8A (all minigame scratch cells modelled as mg.cXX).
        cleared = {}
        for addr in list(range(0x60, 0x8B)):
            vid = f"mg.c{addr:02x}" if addr not in (0x88, 0x89) else ("checkpoint.room_0088" if addr == 0x88 else "checkpoint.y_0089")
            if vid in self.var_defs:
                cleared[vid] = self.get(vid)
                self.set(vid, 0)
        for vid in ("queue.timer0", "queue.timer1", "queue.timer2", "queue.timer3",
                    "queue.f2", "meter.timer"):
            if vid in self.var_defs:
                cleared[vid] = self.get(vid)
                self.set(vid, 0)
        self._mgs("system.dialog_mode_9a", 1)
        self.set("mg.active", 1)
        self.set("mg.entry", entry_id & 0xFF)
        self.set("mg.bank", bank & 0xFF)
        self.set("mg.phase", 0)
        self.set("mg.result", 0xFF)
        self.set("mg.ticks", 0)
        # $E2F6-$E31C: entry 0x7C computes the bank-11 argument A.
        arg = 0
        if entry_id == 0x7C:
            ca = self._mgv("mg.c3ca", 0)
            wx_hi = (self.get("player.world_x") >> 8) & 0xFF if "player.world_x" in self.var_defs else 0
            if ca != 0:
                arg = 1
            elif wx_hi != 0xFF:
                arg = 2
            else:
                q = [self._mgv(f"queue.b{i}") for i in (1, 2, 3)]
                arg = 1 if any(v == 0x25 for v in q) else 0
        self.set("mg.arg", arg & 0xFF)
        if int(cfg.get("prologue_ticks", 0)) > 0 and "system.script_mode_8e" in self.var_defs:
            cleared.setdefault("system.script_mode_8e", self.get("system.script_mode_8e"))
            self.set("system.script_mode_8e", 1)
        ctx[entry_id] = {"saved": saved, "cleared": cleared, "via_exit": bool(via_exit)}
        init_fn = getattr(self, f"_mg_init_bank{bank}", None)
        if init_fn is not None:
            init_fn(cfg)
        if self._v20:
            init20 = getattr(self, f"_mg20_init_bank{bank}", None)
            if init20 is not None:
                init20(cfg)
        if self._v21:
            init21 = getattr(self, f"_mg21_init_bank{bank}", None)
            if init21 is not None:
                init21(cfg)
        if self._v22:
            init22 = getattr(self, f"_mg22_init_bank{bank}", None)
            if init22 is not None:
                init22(cfg)
        self._emit({"type": "emit", "event": "minigame.start",
                    "values": {"bank": bank, "entry": entry_id & 0xFF, "arg": arg & 0xFF}})
        return True

    def _mg23_secret_scan_bank13(self) -> None:
        """Bank-13 $8C3F-$8D0E hidden-secret scan (exact 0..0x13 overlap boxes)."""
        at = (self._mgv("secret.anim_tick", 0) + 1) & 0xFF
        if at == 0x1C:
            at = 0
        self._mgs("secret.anim_tick", at)
        mc = self._mgv("scroll.map_col", 0) & 0xFF
        fine = self._mgv("mg.c0f", 0) & 0xFF
        b8 = self._mgv("mg.c03b8", 0) & 0xFF
        coord = (((mc << 2) + (b8 & 3)) & 0xFFFF)
        coord = ((coord << 3) + (fine & 7)) & 0xFFFF
        px = self._mgv("player.screen_x", 0) & 0xFF
        py = self._mgv("player.screen_y", 0) & 0xFF
        for i in range(20):
            idx = (0xDC + i) & 0xFF
            self._mgs("mg.c771", idx)
            if not self._mg22_secret_available(idx):
                continue
            lo = self._mg20_r(13, 0x8D0F + 3 * i)
            hi = self._mg20_r(13, 0x8D10 + 3 * i)
            sy = self._mg20_r(13, 0x8D11 + 3 * i) & 0xFF
            diff = ((hi << 8) | lo) - coord
            if diff < 0 or diff > 0xFF:
                continue
            sx = diff & 0xFF
            if not (0 <= ((sx - px) & 0xFF) < 0x14):
                continue
            if not (0 <= ((sy - py) & 0xFF) < 0x14):
                continue
            self._mg22_secret_toggle(idx)
            self._mgs("secret.popup_tile", 0xF0)
            self._cset(0x00F0, py)
            self._cset(0x00EF, px)
            self._mgs("secret.popup", 1)
            self._cset(0x00F1, 0xFF if py < 0x50 else 0x01)
            self._emit({"type": "emit", "event": "minigame.bank13.hidden_secret",
                        "values": {"index": i, "x": sx, "y": sy,
                                   "popup_value": self._mgv("secret.popup_value", 0)}})

    def _mg_finish(self, result: int) -> None:
        result &= 0xFF
        entry = self.get("mg.entry") & 0xFF
        bank = self.get("mg.bank") & 0xFF
        if self._v23 and bank == 9 and entry == 0x7B and result != 0xFF:
            # Showdown in Zaks' Tower completed.  ROM stub $E350 ignores the
            # result and returns to room 0x22 (1046,176); the reconstruction
            # requires the literal 250-star condition ($0770 == 0, the same
            # condition that opens the room 0x22 stargate) and marks the
            # ROM cast/credits ending as ready.
            pv = self.get("secret.popup_value") if "secret.popup_value" in self.var_defs else 0xFF
            if pv == 0:
                if "ending.ready" in self.var_defs:
                    self.set("ending.ready", 1)
                self._emit({"type": "emit", "event": "ending.ready",
                            "values": {"entry": entry, "result": result,
                                       "popup_value": pv}})
        self.set("mg.result", result)
        self._emit({"type": "emit", "event": "minigame.result",
                    "values": {"bank": bank, "entry": entry, "result": result,
                               "ticks": self.get("mg.ticks")}})
        ctx = (getattr(self, "_mg_ctx", {}) or {}).get(entry, {})
        # $E158/$E142 walk back: restore $9C-$A5 from $0577, reset $D0/$AB/$03CB/$B5,
        # request animation state 0 via $D0C8(0).
        for vid, val in (ctx.get("saved") or {}).items():
            if vid in self.var_defs:
                self.set(vid, val)
        for vid in ("player.vel_y", "player.b5"):
            if vid in self.var_defs:
                self.set(vid, 0)
        self._mgs("player.anim_desired", 0)
        self._mgs("system.script_mode_8e", 0)
        if self._v21:
            # $E142 JMP D0C8(0) resets script index for the main-world animation.
            self._mgs("player.anim_state", 0)
            self._mgs("player.anim_index", 0)
            # v0.21: body returns at $E142 tick; destination commit occurs after the
            # literal $E142 restore/load latency measured from captured emulator runs.
            self._mg21_schedule_result(bank, entry, result)
            return
        self.set("mg.active", 0)
        self.set("mg.bank", 0)
        # Stub tail: result path selection and destination room commit.
        # The stub body returns after its own restore phase; the destination
        # room change uses the full (non-short) load ticks (reference-capture result-1
        # return: physics resumes 14 ticks after commit, matching via_exit=False).
        self._invoke_special_entry(entry, result=result, via_exit=False)
        # Observed reference-capture mini-game result return: physics resumes one tick
        # after the standard 14-tick destination load (stub restore + room
        # change boundary); extend the blocking load by one tick.
        if self._mgv("scene.loading") != 0 and "scene.load_ticks_left" in self.var_defs:
            self.set("scene.load_ticks_left", (self.get("scene.load_ticks_left") + 1) & 0xFF)

    def _op_minigame_tick(self, ins: dict[str, Any]) -> None:
        if not self._v19 or "mg.active" not in self.var_defs or self.get("mg.active") == 0:
            return
        if self._v21:
            st = self._mg21_state()
            # Fixed NMI $D43E-$D491: flush the $DA92 VRAM queue, then if $49
            # is nonzero read the current tile at $59:$58 into $5A (when $49
            # == 2) and write marker tile $4A to that address, leaving $49=1.
            self._mg_pres_flush()
            bank_nmi = self.get("mg.bank") & 0xFF
            use_hidden = bank_nmi != 13
            if use_hidden:
                c49 = int(st.get("cda4_49", 0)) & 0xFF
                addr = (((int(st.get("cda4_59", 0)) & 0xFF) << 8)
                        | (int(st.get("cda4_58", 0)) & 0xFF))
            else:
                c49 = self._mgv("mg.c49", self._cget(0x0049)) & 0xFF
                addr = (((self._mgv("mg.c59", self._cget(0x0059)) & 0xFF) << 8)
                        | (self._mgv("mg.c58", self._cget(0x0058)) & 0xFF))
            if c49 != 0:
                sh = self._mg_pres_shadow(bank_nmi)
                if sh is not None and 0x2000 <= addr < 0x2400:
                    off = addr - 0x2000
                    if c49 == 2:
                        st["pres_5a"] = int(sh["nt"][off]) if sh["mask"][off] else 0
                    tile = self._cget(0x004A) & 0xFF
                    sh["nt"][off] = tile
                    sh["mask"][off] = 1
                st["pres_nmi_marker"] = {"addr": addr, "tile": self._cget(0x004A) & 0xFF}
                if use_hidden:
                    st["cda4_49"] = 1
                else:
                    if "mg.c49" in self.var_defs:
                        self._mgs("mg.c49", 1)
            else:
                st["pres_nmi_marker"] = None
            f = st.get("f004")
            if f is not None and f.get("active"):
                raw = self._mg_raw()
                done = self._mg21_f004_tick(raw)
                if done:
                    self._mg21_f004_on_done()
                else:
                    self._emit({"type": "emit", "event": "f004.tick",
                                "values": {"phase": 0 if f["phase"] == "loop" else 1,
                                           "c60": self._mgv("mg.c60", 0),
                                           "c61": self._mgv("mg.c61", 0)}})
                return
            if st.get("pending") is not None:
                self._mg21_pending_tick()
                return
        ticks = (self.get("mg.ticks") + 1) & 0xFFFF
        self.set("mg.ticks", ticks)
        bank = self.get("mg.bank") & 0xFF
        _mg_prologue = int(self._mg_bank_cfg(bank).get("prologue_ticks", 0))
        _pro_clear_tick = _mg_prologue if (self._v21 and bank == 9) else _mg_prologue - 1
        if _mg_prologue > 0 and ticks == _pro_clear_tick:
            self._mgs("system.script_mode_8e", 0)
        if ticks == 1:
            # $93 carries the special target id while the mini-game body runs
            # (exit handler writes target before JSR stub; stub sets destination
            # on return).  Applied from the first body tick so the triggering
            # tick can finish its remaining room-script steps safely.
            if bank in (9, 10, 11, 13, 14):
                self._mgs("scene.room_id", self.get("mg.entry") & 0xFF)
            # Re-apply bank init on the first body tick so residual steps of the
            # triggering frame cannot perturb the reconstructed initial state.
            init_fn = getattr(self, f"_mg_init_bank{bank}", None)
            if init_fn is not None:
                init_fn(self._mg_bank_cfg(bank))
            if self._v20:
                init20 = getattr(self, f"_mg20_init_bank{bank}", None)
                if init20 is not None:
                    init20(self._mg_bank_cfg(bank))
            if self._v21:
                init21 = getattr(self, f"_mg21_init_bank{bank}", None)
                if init21 is not None:
                    init21(self._mg_bank_cfg(bank))
            if self._v22:
                init22 = getattr(self, f"_mg22_init_bank{bank}", None)
                if init22 is not None:
                    init22(self._mg_bank_cfg(bank))
        if self._v22:
            tick_fn = getattr(self, f"_mg22_tick_bank{bank}", None)
            if tick_fn is None:
                tick_fn = getattr(self, f"_mg21_tick_bank{bank}", None)
            if tick_fn is None:
                tick_fn = getattr(self, f"_mg20_tick_bank{bank}", None)
            if tick_fn is None:
                tick_fn = getattr(self, f"_mg_tick_bank{bank}", None)
        elif self._v21:
            tick_fn = getattr(self, f"_mg21_tick_bank{bank}", None)
            if tick_fn is None:
                tick_fn = getattr(self, f"_mg20_tick_bank{bank}", None)
            if tick_fn is None:
                tick_fn = getattr(self, f"_mg_tick_bank{bank}", None)
        elif self._v20:
            tick_fn = getattr(self, f"_mg20_tick_bank{bank}", None)
            if tick_fn is None:
                tick_fn = getattr(self, f"_mg_tick_bank{bank}", None)
        else:
            tick_fn = getattr(self, f"_mg_tick_bank{bank}", None)
        if tick_fn is None:
            self._mg_finish(0)
            return
        result = tick_fn(self._mg_bank_cfg(bank))
        if result is not None:
            self._mg_finish(int(result) & 0xFF)
        else:
            self._emit({"type": "emit", "event": "minigame.tick",
                        "values": {"bank": bank, "phase": self.get("mg.phase"),
                                   "ticks": self.get("mg.ticks"),
                                   "screen_x": self.get("player.screen_x"),
                                   "screen_y": self.get("player.screen_y"),
                                   "map_col": self.get("scroll.map_col")}})

    # -- bank 9: side-scrolling action (special entry 0x7B, $8001) -------
    def _mg_init_bank9(self, cfg: dict[str, Any]) -> None:
        # $8001-$80E6 entry prologue constants (bank9).
        self._mgs("room.width_blocks", 0x08)  # room width blocks ($4B)
        self._mgs("mg.c4c", 0x30)       # map column wrap/limit ($4C)
        self._mgs("mg.c50", 0x94)       # tilemap stream pointer low ($50)
        self._mgs("mg.c51", 0x96)       # tilemap stream pointer high ($51)
        self._mgs("mg.c5e", 0x6D)       # descriptor aux pointer low ($5E)
        self._mgs("mg.c5f", 0xA9)       # descriptor aux pointer high ($5F)
        self._mgs("scroll.map_col", 0x96)   # $8085 sets $4E=$96
        self._mgs("scroll.ring_col", 0x1B)
        self._mgs("scroll.fine", 0x00)
        self._mgs("scroll.pending", 0xF8)
        self._mgs("mg.c0f", 0x18)
        self._mgs("player.screen_x", 0x32)
        self._mgs("player.screen_y", 0x64)
        self._mgs("player.world_x", 0x0032)
        self._mgs("player.anim_state", 0x01)
        self._mgs("player.anim_desired", 0x01)  # $80BE D0C8(1)
        self._mgs("player.anim_index", 0x01)
        self._mgs("player.vel_y", 0x00)
        self._mgs("player.air_frames", 0x00)
        self._mgs("player.mode", 0x00)
        # $8D33: $9B = meter.value << 1.
        self._mgs("mg.res_9b", (self._mgv("meter.value") << 1) & 0xFF)
        self._mgs("mg.c87", 0x00)       # title/screen-sequence countdown consumed
        self._mgs("mg.phase", 0)
        # Read-only nametable shadow: $CB94 (base $97E4, table $A96D) 24 rows
        # followed by the 3 forward $CDA4 pending-$F8 calls ($9814 rows 24-26).
        self._mg_pres_seed_cb94(9, 0x97E4, 0xA96D, 24)
        for k in range(3):
            self._mg_pres_write(9, 24 + k, 0x9814, 24 + k, 0, 0)

    def _mg_bank9_outcome_check(self) -> int | None:
        # $8347-$835D: goal when map column == $96 and screen_x < $1E.
        if (self.get("scroll.map_col") & 0xFF) == 0x96 and (self.get("player.screen_x") & 0xFF) < 0x1E:
            val = (self._mgv("mg.res_9b") >> 1) & 0x7F
            self._mgs("meter.value", val)
            self._mgs("meter.display", val)
            self._emit({"type": "emit", "event": "minigame.bank9.goal",
                        "values": {"meter": val}})
            return val
        # $83D6-$83DC: lives exhausted returns A=$FF (stub 0x7B ignores it).
        if (self.get("player.life_count") & 0xFF) == 0xFF:
            return 0xFF
        return None

    def _mg_tick_bank9(self, cfg: dict[str, Any]) -> int | None:
        if (self.get("mg.ticks") & 0xFFFF) < int(cfg.get("prologue_ticks", 0)):
            return None
        if self._v20:
            # ROM goal check $8347-$835D runs at the top of the main loop before
            # $835E updates screen_x/scroll for this frame.
            pre = self._mg_bank9_outcome_check()
            if pre is not None:
                return pre
        raw = self._mg_raw()
        left = 1 if raw & 0x02 else 0     # $8C4C -> $B6
        right = 1 if raw & 0x01 else 0    # $8C54 -> $B7
        a_btn = 1 if raw & 0x80 else 0    # $8C5C -> $B8
        mode = self.get("player.mode") & 0xFF
        anim_state = self.get("player.anim_state") & 0xFF
        anim_index = self.get("player.anim_index") & 0xFF
        grounded = self.get("player.grounded") & 0xFF
        # $8C2B-$8C64 input decode (clears B6/B7/B8/B9 each tick; mode 0 only).
        self._mgs("input.left", left if mode == 0 else 0)
        self._mgs("input.right", right if mode == 0 else 0)
        self._mgs("input.a", a_btn if mode == 0 else 0)
        self._mgs("input.a_press", 1 if (mode == 0 and anim_state == 0 and a_btn) else 0)
        # $8C92/$8C65: world_x += right - left; screen_x = world_x low byte.
        if mode == 0:
            wx = (self.get("player.world_x") + right - left) & 0xFFFF
            self.set("player.world_x", wx)
        self._mgs("player.screen_x", self.get("player.world_x") & 0xFF)
        # $8A7D-$8AC4: animation request / jump start.
        if mode == 0 and anim_state < 0x10 and (anim_state < 3 or anim_index == 0) and grounded:
            desired = 1 if self._mgv("input.left") else (2 if self._mgv("input.right") else 0)
            if self._mgv("input.a"):
                self._mgs("player.vel_y", 0xF0)   # $8AB8
                desired += 3
            self._mgs("player.anim_desired", desired & 0xFF)
        # $8AE2-$8B2A / $8BEA: vertical velocity integration when airborne.
        vy = self._mgv("player.vel_y") & 0xFF
        if grounded == 0 or vy != 0:
            self._mgs("player.vel_y", (vy + 1) & 0xFF)  # $8AE2 INC $AB
            vy = self._mgv("player.vel_y") & 0xFF
            signed_vy = s8(vy)
            if vy & 0x80:
                delta = signed_vy >> 2               # two arithmetic RORs
            else:
                delta = vy >> 2
                if anim_state < 3 and (self._mgv("player.air_frames") & 0xFF) < 8:
                    delta >>= 1
            self._mgs("player.screen_y", (self.get("player.screen_y") + delta) & 0xFF)
            ad = self._mgv("player.air_frames") & 0xFF
            if ad < 0x3F:
                self._mgs("player.air_frames", (ad + 1) & 0xFF)
            if 0x10 <= vy < 0x80:
                self._mgs("player.vel_y", 0x0F)      # $8BEA-$8BF0 clamp
        # $8420-$8445: hit/HUD timers.
        if self._mgv("mg.c65") != 0:
            self._mgs("mg.c65", (self._mgv("mg.c65") - 1) & 0xFF)
            self._mgs("player.b5", 6)
            self._mgs("mg.c6f", 0x14)
        else:
            self._mgs("player.b5", 8 if self._mgv("mg.res_9b") >= 0xAA else 0)
        # Goal / exhaustion outcome.
        if self._v20:
            return None
        return self._mg_bank9_outcome_check()

    # -- bank 10: scrolling action (special entry 0x7F, $8001) -----------
    def _mg_init_bank10(self, cfg: dict[str, Any]) -> None:
        # $8001-$80D2 entry prologue constants.
        self._mgs("player.anim_state", 0x00)
        self._mgs("player.anim_desired", 0x00)
        self._mgs("player.anim_index", 0x00)
        self._mgs("mg.c4a", 0x0A)       # $4A
        self._mgs("room.width_blocks", 0x08)       # width blocks
        self._mgs("mg.c4c", 0x34)       # $4C
        self._mgs("mg.c50", 0xBB)
        self._mgs("mg.c51", 0x9B)
        self._mgs("mg.c5e", 0x53)
        self._mgs("mg.c5f", 0x9D)
        self._mgs("mg.c49", 0x01)
        self._mgs("mg.c8b", 0x01)
        self._mgs("mg.c61", 0x00)
        self._mgs("mg.res_9b", 0xC0)    # $9B health = $C0
        self._mgs("player.screen_x", 0x58)
        self._mgs("player.screen_y", 0x50)
        self._mgs("mg.c60", 0x00)
        self._mgs("scroll.map_col", 0x06)
        self._mgs("scroll.ring_col", 0x18)
        self._mgs("scroll.fine", 0x00)
        self._mgs("scroll.pending", 0x00)
        self._mgs("scroll.boundary", 0x00)
        self._mgs("mg.c0f", 0x00)
        self._mgs("mg.c46", 0x00)
        self._mgs("mg.c87", 0x00)
        self._mgs("mg.c2c", 0x00)
        self._mgs("mg.phase", 0)

    def _mg_tick_bank10(self, cfg: dict[str, Any]) -> int | None:
        if (self.get("mg.ticks") & 0xFFFF) < int(cfg.get("prologue_ticks", 0)):
            return None
        frame = self.get("frame") & 0xFF
        raw = self._mg_raw()
        phase = self.get("mg.phase") & 0xFF
        if phase == 0:
            # $839B-$83AB: health drains at frame&$3F in {0,$14,$28}.
            if (frame & 0x3F) in (0x00, 0x14, 0x28):
                self._mgs("mg.res_9b", (self._mgv("mg.res_9b") - 1) & 0xFF)
            # $83AE-$83BF: pending scroll steps toward target every 16 frames.
            if (frame & 0x0F) == 0:
                pend = self._mgv("scroll.pending") & 0xFF
                if pend != (self._mgv("mg.c60") & 0xFF):
                    self._mgs("scroll.pending", (pend - 1) & 0xFF)
            # $83E9-$83F1: no direction -> request idle animation 0.
            if (raw & 0x03) == 0:
                self._mgs("player.anim_desired", 0)
            # $83F4-$8436: right (bit0) -> request anim 2, move per scroll gate.
            if raw & 0x01:
                if (self.get("player.anim_state") & 0xFF) != 2:
                    self._mgs("player.anim_desired", 2)
                mc = self.get("scroll.map_col") & 0xFF
                sx = self.get("player.screen_x") & 0xFF
                if mc >= 0x32:
                    if sx < 0xC0:
                        self._mgs("player.screen_x", (sx + 1) & 0xFF)
                else:
                    # $8414-$8436 tile collision gate is classified unresolved;
                    # the decodable fall-through advances when clear.  The
                    # engine models the unresisted displacement.
                    self._mgs("player.screen_x", (sx + 1) & 0xFF)
            # $8438-$847A: left (bit1) -> request anim 1, move per scroll gate.
            if raw & 0x02:
                if (self.get("player.anim_state") & 0xFF) != 1:
                    self._mgs("player.anim_desired", 1)
                mc = self.get("scroll.map_col") & 0xFF
                sx = self.get("player.screen_x") & 0xFF
                if mc >= 0x32:
                    if sx >= 0x2C:
                        self._mgs("player.screen_x", (sx - 1) & 0xFF)
                else:
                    self._mgs("player.screen_x", (sx - 1) & 0xFF)
            # $847C-$849D: A held accelerates pending scroll at +1 every 16 frames
            # once pending >= $C8, with a one-shot latch $46.
            if raw & 0x80:
                if self._mgv("mg.c46") == 0:
                    if (self._mgv("scroll.pending") & 0xFF) >= 0xC8 and (frame & 0x0F) == 0:
                        self._mgs("scroll.pending", (self._mgv("scroll.pending") + 1) & 0xFF)
                        self._mgs("mg.c46", 1)
                    elif (self._mgv("scroll.pending") & 0xFF) < 0xC8:
                        self._mgs("mg.c46", 0)
            else:
                self._mgs("mg.c46", 0)
            # $84F0/$85CA: score digit increment while pending in [2,$F7].
            pend_s = s8(self._mgv("scroll.pending"))
            if 2 <= (self._mgv("scroll.pending") & 0xFF) <= 0xF7 and (frame & 0x03) == 0:
                self._mg_score_tick(1, 4)
            # $82AA: outcome entry conditions.
            if (self._mgv("mg.res_9b") & 0xFF) == 0:
                self._mgs("mg.phase", 1)
                self._mgs("mg.c87", 0xB4)
                self._mgs("player.anim_desired", 8)
                self._mgs("scroll.pending", 0x02)
                self._mgs("mg.res_9b", 0)
                self._mgs("mg.c2c", 0)
                self._emit({"type": "emit", "event": "minigame.bank10.death_start", "values": {}})
            elif (self.get("scroll.map_col") & 0xFF) == 0x07 and (self.get("player.screen_x") & 0xFF) >= 0xB4:
                self._mgs("mg.phase", 2)
                self._mgs("mg.c87", 0x65)
                self._mgs("player.anim_desired", 2)
                self._mgs("mg.c2c", 0x00)
                self.set("frame", 0)  # $82C3 writes $48=0
                self._emit({"type": "emit", "event": "minigame.bank10.ending_start", "values": {}})
            return None
        if phase == 1:
            # $822A-$8294: death sequence (screen_y -> $8F, timer $B4 -> result 0).
            sy = self.get("player.screen_y") & 0xFF
            if sy != 0x8F:
                self._mgs("player.screen_y", (sy + 1) & 0xFF)
            t = self._mgv("mg.c87") & 0xFF
            if t == 0:
                t = 0xB4
            t = (t - 1) & 0xFF
            self._mgs("mg.c87", t)
            if t == 0:
                # $8289-$8294: F004, D365 (lives-1 via caller stub), A=0.
                lives = (self.get("player.life_count") - 1) & 0xFF
                self._mgs("player.life_count", lives)
                self._emit({"type": "emit", "event": "minigame.bank10.death_end",
                            "values": {"lives": lives}})
                return 0
            return None
        if phase == 2:
            # $82BC-$8380: ending sequence timer $65 -> result 1; decoded
            # movement steps are applied where self-contained.
            a5 = self.get("player.anim_state") & 0xFF
            sx = self.get("player.screen_x") & 0xFF
            sy = self.get("player.screen_y") & 0xFF
            if a5 == 0:
                if sy < 0x6C:
                    self._mgs("player.screen_y", (sy + 1) & 0xFF)
            elif a5 == 2:
                if sx < 0xC4:
                    self._mgs("player.screen_x", (sx + 1) & 0xFF)
                f0 = self._mgv("mg.c0f") & 0xFF
                if f0 < 0x30:
                    self._mgs("scroll.pending", 0x01)
                elif f0 > 0x30:
                    self._mgs("scroll.pending", 0xFF)
                else:
                    self._mgs("scroll.pending", 0x00)
                if sx >= 0xC4:
                    self._mgs("mg.c2c", 0x03)
                    self._mgs("player.anim_desired", 5)
            elif a5 == 5:
                if (self.get("scroll.boundary") & 0xFF) != 0:
                    self._mgs("scroll.pending", (self._mgv("scroll.pending") + self._mgv("mg.c2c")) & 0xFF)
                else:
                    self._mgs("player.screen_y", (sy - self._mgv("mg.c2c")) & 0xFF)
                if (frame & 0x03) == 0:
                    self._mgs("player.screen_x", (sx + 1) & 0xFF)
                if self._mgv("mg.c2c") == 0xFE and sy >= 0x60:
                    self._mgs("mg.c87", 0x64)
                    self._mgs("scroll.pending", 0x00)
                    self._mgs("player.anim_desired", 0)
                    self._mgs("mg.c2c", 0x00)
            t = self._mgv("mg.c87") & 0xFF
            if t == 0x65:
                # first ending tick initializes countdown; state machine
                # transitions through anim states as decoded above.
                pass
            if t != 0:
                t = (t - 1) & 0xFF
            self._mgs("mg.c87", t)
            if t == 0:
                self._emit({"type": "emit", "event": "minigame.bank10.ending_end", "values": {}})
                return 1
            return None
        return 0

    # -- bank 11: underwater/score action (special entry 0x7C, $8001) ----
    def _mg_init_bank11(self, cfg: dict[str, Any]) -> None:
        arg = self.get("mg.arg") & 0xFF
        self._mgs("player.anim_desired", 0xFF)
        self._mgs("mg.c4a", 0x02)
        self._mgs("player.screen_x", 0x98)
        self._mgs("player.screen_y", 0xC4)
        self._mgs("mg.c61", 0x80)
        self._mgs("mg.c62", 0xD8)
        self._mgs("mg.s0537", 0x04)
        self._mgs("player.life_count", self._mgv("player.life_count"))
        for vid in ("mg.c49", "mg.c65", "mg.s0533", "mg.s0534", "mg.c83", "mg.c63", "mg.c64",
                    "mg.c6c", "mg.c6d", "mg.c6e", "mg.c81", "checkpoint.y_0089", "scratch.0517",
                    "scratch.051E", "scratch.0525", "scratch.052C", "mg.s0538", "mg.s0539",
                    "mg.s053D", "mg.s053E"):
            self._mgs(vid, 0)
        self._mgs("mg.s053A", 0x01)
        self._mgs("mg.s053B", 0x02)
        self._mgs("mg.s053C", 0x00)
        self._mgs("mg.s053D", 0x00)
        self._mgs("mg.c60", 0x36)
        self._mgs("mg.c0f", 0xEE)
        self._mgs("mg.c6c", 0)
        if arg == 2:
            # $905B alternate mode: $61=$E1,$62=$82,$60=$FF; ends when $60==$3C.
            self._mgs("mg.c61", 0xE1)
            self._mgs("mg.c62", 0x82)
            self._mgs("mg.c60", 0xFF)
            self._mgs("mg.phase", 5)
        else:
            self._mgs("mg.phase", 0)

    def _mg_tick_bank11(self, cfg: dict[str, Any]) -> int | None:
        if (self.get("mg.ticks") & 0xFFFF) < int(cfg.get("prologue_ticks", 0)):
            return None
        raw = self._mg_raw()
        frame = self.get("frame") & 0xFF
        phase = self.get("mg.phase") & 0xFF
        tables = cfg.get("motion_table")
        if phase == 5:
            # $905B-$90DA alternate mode: $60 decrements from $FF; when it
            # reaches $3C the body disables rendering and returns A=0.
            c60 = self._mgv("mg.c60") & 0xFF
            if c60 == 0x3C:
                self._emit({"type": "emit", "event": "minigame.bank11.alt_end", "values": {}})
                return 0
            self._mgs("mg.c60", (c60 - 1) & 0xFF)
            return None
        if phase == 0:
            # $813D-$81C6 intro countdown $60=$36 with $62 -= 2 and $A2/$A3
            # stepping toward $80.
            c60 = self._mgv("mg.c60") & 0xFF
            if c60 == 0:
                self._mgs("mg.phase", 1)
                return None
            c62 = (self._mgv("mg.c62") - 2) & 0xFF
            self._mgs("mg.c62", c62)
            sx = self.get("player.screen_x") & 0xFF
            sy = self.get("player.screen_y") & 0xFF
            if sx != 0x80:
                self._mgs("player.screen_x", (sx - 1) & 0xFF)
            if sy != 0x80:
                self._mgs("player.screen_y", (sy - 1) & 0xFF)
            self._mgs("mg.c60", (c60 - 1) & 0xFF)
            # $8213-$8223: A during prelude with arg 0 exits with A=0.
            if (self.get("mg.arg") & 0xFF) == 0 and (raw & 0x80):
                return 0
            return None
        if phase != 1:
            return None
        # Main gameplay ($8224-$84B6).  $9227-$93C1 input/velocity/position.
        # Success/failure countdown ($83C6-$84A7): exact phase rule.
        if (self.get("mg.arg") & 0xFF) == 0 and False:
            pass
        # ---- $9227-$9351 vertical/input and velocities -----------------
        sx = self.get("player.screen_x") & 0xFF
        sy = self.get("player.screen_y") & 0xFF
        vx = self._mgv("mg.c63") & 0xFF
        vy = self._mgv("mg.c64") & 0xFF
        px = self._mgv("mg.c61") & 0xFF
        py = self._mgv("mg.c62") & 0xFF
        # B held (bit6): rise by 3 px/tick until $A3 >= $C4; zero velocities.
        if raw & 0x40:
            if sy < 0xC4:
                sy = (sy + 3) & 0xFF
            vx = 0
            vy = 0
            self._mgs("player.screen_y", sy)
            self._mgs("mg.c63", vx)
            self._mgs("mg.c64", vy)
            # still applies smoothing positions below via $9351? ROM returns at
            # $9248 before position integration; emit/continue to result checks.
        else:
            # $9249-$9251: descend toward $AC.
            if sy != 0xAC:
                sy = (sy - 1) & 0xFF
                self._mgs("player.screen_y", sy)
            else:
                # $9252-$9273: at $AC, A button requests rise latch $78.
                if raw & 0x80:
                    if self._mgv("mg.c78") == 0:
                        self._mgs("mg.c78", 1)
                        if not (raw & 0x40):
                            self._emit({"type": "sfx", "sfx": 8})
                            self._mgs("mg.phase", 1)
                    else:
                        self._mgs("mg.c78", 1)
                else:
                    self._mgs("mg.c78", 0)
                # $9275-$92DF: velocity input + friction every 4th frame.
                if (frame & 0x03) != 0:
                    if raw & 0x02 and vx != 0xF4:
                        vx = (vx - 1) & 0xFF
                    if raw & 0x01 and vx != 0x0C:
                        vx = (vx + 1) & 0xFF
                    if raw & 0x08 and vy != 0xF4:
                        vy = (vy - 1) & 0xFF
                    if raw & 0x04 and vy != 0x0C:
                        vy = (vy + 1) & 0xFF
                if (frame & 0x01) == 0:
                    if (raw & 0x03) == 0 and vx != 0:
                        if vx >= 0x80:
                            vx = (vx + 1) & 0xFF
                        else:
                            vx = (vx - 1) & 0xFF
                    if (raw & 0x0C) == 0 and vy != 0:
                        if vy >= 0x80:
                            vy = (vy + 1) & 0xFF
                        else:
                            vy = (vy - 1) & 0xFF
                # $92E1-$93C1 position integration using $93C4 table.
                if tables is None:
                    tables = self._mg_bank11_motion_table()
                if vx != 0:
                    if vx >= 0x80:
                        mag = ((~vx + 1) & 0xFF)  # -signed
                        idx = (mag << 2) + (frame & 0x03)
                        delta = tables[idx] if idx < len(tables) else 0
                        px = (px - delta) & 0xFF
                        if px < 0x0C:
                            px = 0x0C
                            nv = (((~vx + 1) & 0xFF) - 2) & 0xFF
                            if nv >= 0x80:
                                nv = 0
                            vx = nv
                    else:
                        idx = (vx << 2) + (frame & 0x03)
                        delta = tables[idx] if idx < len(tables) else 0
                        px = (px + delta) & 0xFF
                        if px >= 0xF4:
                            px = 0xF4
                            nv = (((~vx + 1) & 0xFF) + 2) & 0xFF
                            if nv < 0x80:
                                nv = 0
                            vx = nv
                if vy != 0:
                    if vy >= 0x80:
                        mag = (~vy + 1) & 0xFF
                        idx = (mag << 2) + (frame & 0x03)
                        delta = tables[idx] if idx < len(tables) else 0
                        py = (py - delta) & 0xFF
                        if py < 0x08:
                            py = 0x08
                            nv = (((~vy + 1) & 0xFF) - 2) & 0xFF
                            if nv >= 0x80:
                                nv = 0
                            vy = nv
                    else:
                        idx = (vy << 2) + (frame & 0x03)
                        delta = tables[idx] if idx < len(tables) else 0
                        py = (py + delta) & 0xFF
                        if py >= 0xAA:
                            py = 0xAA
                            nv = (((~vy + 1) & 0xFF) + 2) & 0xFF
                            if nv < 0x80:
                                nv = 0
                            vy = nv
                self._mgs("mg.c61", px)
                self._mgs("mg.c62", py)
                self._mgs("mg.c63", vx)
                self._mgs("mg.c64", vy)
        # $84E5-$850E: $0539 death countdown (only runs while nonzero).
        s539 = self._mgv("mg.s0539") & 0xFF
        if s539 != 0 and s539 != 0x8C:
            if (self._mgv("mg.c62") & 0xFF) < 0xE0:
                self._mgs("mg.c62", (self._mgv("mg.c62") + 1) & 0xFF)
            s539 = (s539 + 1) & 0xFF
            self._mgs("mg.s0539", s539)
            if s539 >= 0x46 and (frame & 0x01) and (self.get("player.screen_y") & 0xFF) != 0xD0:
                self._mgs("player.screen_y", (self.get("player.screen_y") + 1) & 0xFF)
        # $81DA-$81ED: $0539 starts when $053E != 0 or $0537 == 8.
        if self._mgv("mg.s0539") == 0 and ((self._mgv("mg.s053E") != 0) or (self._mgv("mg.s0537") & 0xFF) == 8):
            self._mgs("mg.s0539", 1)
        if (self._mgv("mg.s0539") & 0xFF) == 0x8C:
            # $837B-$838A: F004, D365, A=0.
            if self._v21:
                self._mgs("mg.phase", 15)
                self._mg21_f004_begin(11, src="bank11_fail")
                return None
            lives = (self.get("player.life_count") - 1) & 0xFF
            self._mgs("player.life_count", lives)
            self._emit({"type": "emit", "event": "minigame.bank11.fail",
                        "values": {"lives": lives}})
            return 0
        # ---- $841F-$84A7: success countdown cycle (result 1) ------------
        # $7C/$79 state:
        #   if $7C==0: if $79==$EC -> $7C=1 (start growth)
        #              else every 4 frames DEC $79 (wrap)
        #   if $7C!=0: INC $7C each tick; when $7C>=$A0: every 4 frames
        #              DEC $79; when $79==$DC -> $7C=$B4, result 1.
        c7c = self._mgv("mg.c7c") & 0xFF
        c79 = self._mgv("mg.c79") & 0xFF
        if c7c != 0:
            c7c = (c7c + 1) & 0xFF
            self._mgs("mg.c7c", c7c)
            if c7c >= 0xA0:
                if (frame & 0x03) == 0:
                    c79 = (c79 - 1) & 0xFF
                    self._mgs("mg.c79", c79)
                    if c79 == 0xDC:
                        self._mgs("mg.c79", (c79 + 1) & 0xFF)
                        self._mgs("mg.c7c", 0xB4)
                        self._emit({"type": "emit", "event": "minigame.bank11.success",
                                    "values": {"tick": self.get("mg.ticks")}})
                        return 1
        else:
            if (frame & 0x03) == 0:
                if c79 == 0xEC:
                    self._mgs("mg.c7c", 0x01)
                else:
                    self._mgs("mg.c79", (c79 - 1) & 0xFF)
        return None

    # -- bank 13: mine-cart ride (special entry 0x7D, $8013) ------------
    def _mg_cda4_scroll(self, pending: int) -> None:
        """Shared $CDA4 $5B scroll-stream state updates (bank 9/10/13/14).

        Reconstructed state effects on $4E (map column), $4F (ring column),
        $0F (fine scroll) and $03B8 (column counter) for both pending signs.
        VRAM column-draw side effects ($CC16/$54-$59/$49) are presentation-only
        and not represented here.
        """
        pend = pending & 0xFF
        if pend == 0:
            return
        max_col = self._mgv("mg.c4c", 0xFF) & 0xFF
        fine = self._mgv("mg.c0f") & 0xFF
        ring = self.get("scroll.ring_col") & 0xFF
        mapc = self.get("scroll.map_col") & 0xFF
        colcnt = self._mgv("mg.c03b8") & 0xFF
        if pend >= 0x80:
            count = (-s8(pend)) & 0xFF
            for _ in range(count):
                if (fine & 7) == 0:
                    if (self._mgv("mg.c3b5", 0) == 0) and ((mapc + 1) & 0xFF) == max_col:
                        self._mgs("scroll.pending", 0)
                        self._mgs("scroll.boundary", 3)
                        break
                if (fine & 7) == 7:
                    colcnt = (colcnt + 1) & 0xFF
                    ring = (ring + 1) & 0xFF
                    if ring == 0x1E:
                        ring = 0
                    if (colcnt & 3) == 0:
                        mapc = (mapc + 1) & 0xFF
                        if mapc == max_col:
                            mapc = 0
                fine = (fine + 1) & 0xFF
                if fine == 0xF0:
                    fine = 0
        else:
            count = pend
            for _ in range(count):
                if (fine & 7) == 0:
                    if fine == 0 and mapc == 6:
                        self._mgs("scroll.pending", 0)
                        self._mgs("scroll.boundary", 4)
                        break
                    colcnt = (colcnt - 1) & 0xFF
                    ring = (ring - 1) & 0xFF
                    if ring == 0xFF:
                        ring = 0x1D
                    if (colcnt & 3) == 3:
                        mapc = (mapc - 1) & 0xFF
                        if mapc == 0xFF:
                            mapc = (max_col - 1) & 0xFF
                fine = (fine - 1) & 0xFF
                if fine == 0xFF:
                    fine = 0xEF
        self._mgs("scroll.ring_col", ring)
        self.set("scroll.map_col", mapc)
        self._mgs("mg.c0f", fine)
        self._mgs("mg.c03b8", colcnt)

    def _mg_init_bank13(self, cfg: dict[str, Any]) -> None:
        # $8013-$80BA prologue and gameplay initial state ($80DC; verified
        # against controlled reference-capture capture at gameplay tick 1: $4E=$FE,
        # $4F=$1B, $0F=$18, $5B=$F8, $A2=$82, $A3=$80, $63=1).
        self._mgs("mg.c4a", 0x98)
        self._mgs("room.width_blocks", 0x08)
        self._mgs("mg.c4c", 0xFE)
        self._mgs("mg.c50", 0xC8)
        self._mgs("mg.c51", 0x96)
        self._mgs("mg.c5e", 0xC0)
        self._mgs("mg.c5f", 0x9E)
        self._mgs("player.anim_desired", 0xFF)
        self._mgs("scroll.map_col", 0xFE)
        self._mgs("scroll.ring_col", 0x1B)
        self._mgs("mg.c0f", 0x18)
        self._mgs("scroll.pending", 0xF8)
        self._mgs("scroll.boundary", 0)
        self._mgs("mg.c03b8", 0x1B)
        self._mgs("player.screen_x", 0x82)
        self._mgs("player.screen_y", 0x80)
        for vid in ("mg.c6e", "mg.c60", "mg.c66", "mg.c6a", "mg.c75", "mg.c77",
                    "mg.c81", "mg.c87", "mg.c7f", "mg.c72", "mg.c68", "mg.c6c",
                    "mg.c74", "mg.c7d"):
            self._mgs(vid, 0x00)
        self._mgs("mg.c63", 0x01)       # cart speed
        self._mgs("mg.phase", 0)

    def _mg_bank13_outcome(self) -> int:
        """$82A3-$8345 exit branch selection -> result id or -1 (crash)."""
        mc = self.get("scroll.map_col") & 0xFF
        sx = self.get("player.screen_x") & 0xFF
        if mc in (0xDC, 0xDD, 0xDE, 0xDF):
            return 1 if sx == 0x82 else -1
        if mc in (0x70, 0x71, 0x72, 0x74):
            return 2 if sx == 0x62 else -1
        if mc in (0x19, 0x1A, 0x1B, 0x1C):
            return 3 if sx == 0x42 else -1
        if mc < 0x08:
            return 4
        return -1

    def _mg_tick_bank13(self, cfg: dict[str, Any]) -> int | None:
        frame = self.get("frame") & 0xFF
        raw = self._mg_raw()
        phase = self.get("mg.phase") & 0xFF
        ticks = self.get("mg.ticks") & 0xFFFF
        if phase == 0:
            prologue = int(cfg.get("prologue_ticks", 0))
            if ticks < prologue:
                return None  # $8013-$80BA load/palette/vblank prologue (not detailed)
            self._mgs("mg.phase", 1)
            # fall through to the first gameplay tick ($80DC main loop)
        if phase == 9:
            # $82BE-$82EA: result-1 four-frame approach animation ($87=4, sy +=2/tick).
            t = (self._mgv("mg.c87") - 1) & 0xFF
            self._mgs("mg.c87", t)
            self._mgs("player.screen_y", (self.get("player.screen_y") + 2) & 0xFF)
            if t == 0:
                self._mgs("mg.c81", 1)
                self._mgs("mg.phase", 10)
                self._mgs("mg.c87", 0x0C)
            return None
        if phase == 10:
            # $8345-$838E: 12-frame exit animation ($87=$0C). Result-1 path
            # advances screen_y +2 per tick in $8350-$838B.
            t = (self._mgv("mg.c87") - 1) & 0xFF
            self._mgs("mg.c87", t)
            if (self._mgv("mg.c81") & 0xFF) == 1:
                self._mgs("player.screen_y", (self.get("player.screen_y") + 2) & 0xFF)
            if t == 0:
                self._mgs("mg.phase", 12)
                self._mgs("mg.c7f", 0x0A)
            return None
        if phase == 12:
            # $838F-$83A5: 10-frame timer ($7F=$0A), then LDA $81; RTS.
            t2 = (self._mgv("mg.c7f") - 1) & 0xFF
            self._mgs("mg.c7f", t2)
            if t2 == 0:
                res = self._mgv("mg.c81") & 0xFF
                self._emit({"type": "emit", "event": "minigame.bank13.exit",
                            "values": {"result": res}})
                if self._v21:
                    # $E142 restore/commit latency is scheduled by _mg_finish.
                    return res
                self._mgs("mg.phase", 14)
                self._mgs("mg.c7f", 15)
            return None
        if phase == 14:
            # Stub $E142/$E158 palette/CHR restore latency (~14 frames observed in
            # controlled reference-capture returns) before the destination commit.
            t2 = (self._mgv("mg.c7f") - 1) & 0xFF
            self._mgs("mg.c7f", t2)
            if t2 == 0:
                res = self._mgv("mg.c81") & 0xFF
                return res
            return None
        if phase == 11:
            t = self._mgv("mg.c7f") & 0xFF
            if t == 0:
                t = 0x64
            t = (t - 1) & 0xFF
            self._mgs("mg.c7f", t)
            if t == 0:
                if self._v21:
                    # $83D7 JSR $F004 enters the shared life-lost screen before
                    # $D365 life decrement and the stub $E142 restore/commit.
                    self._mgs("mg.c81", 0)
                    self._mgs("mg.phase", 15)
                    self._mg21_f004_begin(13, src="bank13_crash")
                    return None
                lives = (self.get("player.life_count") - 1) & 0xFF
                self._mgs("player.life_count", lives)
                self._mgs("mg.c81", 0)
                self._emit({"type": "emit", "event": "minigame.bank13.crash",
                            "values": {"lives": lives}})
                self._mgs("mg.phase", 14)
                self._mgs("mg.c7f", 15)
            return None
        # Main gameplay loop ($80DC-$829E), on-track track alignment modelled
        # (track collision tile map $9E88/$88BC is classified unresolved).
        state = self._mgv("mg.c6e") & 0xFF
        sy = self.get("player.screen_y") & 0xFF
        sx = self.get("player.screen_x") & 0xFF
        if state == 0:
            if sy >= 0xC0:
                self._mgs("mg.c6e", 0x28)
                self._mgs("mg.c6f", sx)
                self._mgs("mg.c70", sy)
                state = 0x28
            else:
                # $885C-$88B9: counters, pending scroll +1, score every 16 frames,
                # $CDA4 scroll stream, boundary clamp.
                self._mgs("mg.c68", (self._mgv("mg.c68") + 1) & 0xFF)
                self._mgs("mg.c6c", (self._mgv("mg.c6c") + 1) & 0xFF)
                self._mgs("mg.c74", (self._mgv("mg.c74") + 1) & 0xFF)
                self._mgs("mg.c7d", (self._mgv("mg.c7d") + 1) & 0xFF)
                self._mgs("scroll.pending", 0x01)
                if (frame & 0x0F) == 0:
                    self._mg_score_tick(self._mgv("scroll.pending") & 0xFF, 4)
                self._mg_cda4_scroll(0x01)
                if (self._mgv("scroll.boundary") & 0xFF) != 0:
                    self._mgs("player.screen_y", (self.get("player.screen_y") - 1) & 0xFF)
                    self._mgs("mg.c72", (self._mgv("mg.c72") - 1) & 0xFF)
                return None
        if 0 < state < 0x28:
            self._mgs("mg.c6e", (state + 1) & 0xFF)
            return None
        if state == 0x28:
            res = self._mg_bank13_outcome()
            if res < 0:
                self._mgs("mg.phase", 11)
                self._mgs("mg.c7f", 0x64)
                return None
            if res == 2:
                self._mgs("mg.c81", 2)
                self._mgs("player.screen_y", (self.get("player.screen_y") - 5) & 0xFF)
                self._mgs("mg.c72", (self._mgv("mg.c72") - 5) & 0xFF)
                self._mgs("mg.phase", 10)
                self._mgs("mg.c87", 0x0C)
                self._mgs("mg.c7f", 0x0A)
            elif res == 1:
                self._mgs("mg.c81", 0)
                self._mgs("mg.phase", 9)
                self._mgs("mg.c87", 0x04)
            else:
                self._mgs("mg.c81", res)
                self._mgs("mg.phase", 10)
                self._mgs("mg.c87", 0x0C)
                self._mgs("mg.c7f", 0x0A)
            return None
        return None

    # -- bank 14: river/exit action (special entry 0x7E, $8001) ---------
    def _mg_init_bank14(self, cfg: dict[str, Any]) -> None:
        # $8001-$8087 entry prologue and gameplay init.
        self._mgs("player.screen_x", 0x10)
        self._mgs("player.screen_y", 0x34)
        self._mgs("mg.c4a", 0x03)
        self._mgs("room.width_blocks", 0x08)
        self._mgs("mg.c4c", 0x8F)
        self._mgs("mg.c50", 0x53)
        self._mgs("mg.c51", 0xAC)
        self._mgs("mg.c5e", 0xB1)
        self._mgs("mg.c5f", 0x99)
        self._mgs("mg.c49", 0x01)
        self._mgs("mg.arg", 0x00)
        self._mgs("mg.res_9b", (self._mgv("meter.value") << 1) & 0xFF)
        self._mgs("mg.c46", 0xFF)
        self._mgs("mg.c63", 0x00)
        self._mgs("mg.c60", 0x00)
        self._mgs("mg.c64", 0x00)
        self._mgs("mg.c45", 0x00)
        self._mgs("checkpoint.y_0089", 0x00)
        self._mgs("mg.c8a", 0x00)
        self._mgs("player.anim_state", 0x02)
        self._mgs("player.anim_desired", 0x02)
        self._mgs("scroll.map_col", 0x06)
        self._mgs("scroll.ring_col", 0x18)
        self._mgs("mg.c03b8", 0x18)
        self._mgs("scroll.fine", 0x00)
        self._mgs("scroll.boundary", 0x00)
        self._mgs("scroll.pending", 0xFE)
        self._mgs("mg.c0f", 0x00)
        self._mgs("mg.phase", 0)

    def _mg_tick_bank14(self, cfg: dict[str, Any]) -> int | None:
        if (self.get("mg.ticks") & 0xFFFF) < int(cfg.get("prologue_ticks", 0)):
            return None
        frame = self.get("frame") & 0xFF
        raw = self._mg_raw()
        phase = self.get("mg.phase") & 0xFF
        sx = self.get("player.screen_x") & 0xFF
        sy = self.get("player.screen_y") & 0xFF
        mc = self.get("scroll.map_col") & 0xFF
        prog = self._mgv("mg.c8a") & 0xFF
        if phase == 3:
            # $82C2-$82DE: post-respawn overlay countdown from $64.
            prog = (prog - 1) & 0xFF
            self._mgs("mg.c8a", prog)
            if prog == 0:
                self._mgs("mg.phase", 0)
            return None
        if phase == 0:
            # $8E84-$8ED0 input direction code $63 (0 idle/down .. 5 left).
            c63 = self._mgv("mg.c63") & 0xFF
            if raw & 0x01:      # right
                c63 = 2 if raw & 0x08 else 1
            elif raw & 0x02:    # left
                c63 = 4 if raw & 0x08 else 5
            elif raw & 0x08:    # up
                c63 = 3
            elif raw & 0x04:    # down
                c63 = 0
            if self._mgv("mg.c63") != c63:
                self._mgs("mg.c63", c63)
                self._mgs("mg.c60", c63)
            # $8109-$8135: full-health transition starts mode $8A.
            if self._mgv("mg.res_9b") == 0xC0 and prog == 0 and self._mgv("mg.c45") == 0:
                self._mgs("mg.c8a", 1)
                self._mgs("player.anim_state", 3)
                self._mgs("player.anim_desired", 3)
                self._emit({"type": "emit", "event": "minigame.bank14.mode_8a_start", "values": {}})
                return None
            if prog != 0:
                self._mgs("mg.phase", 1)
                return None
            # $80AD-$8108 edge exit corridors (every even frame).
            if (frame & 0x01) == 0:
                if sx < 0x10 or sx >= 0xF0:
                    if 0x36 <= mc < 0x3C:
                        sx = (sx + 1) & 0xFF
                        self._mgs("player.screen_x", sx)
                        if sx < 0xF0 and sx >= 0x0C:
                            val = min((self._mgv("mg.res_9b") >> 1) & 0x7F, 0x5A)
                            self._mgs("meter.value", val)
                            self._mgs("meter.display", val)
                            self._emit({"type": "emit", "event": "minigame.bank14.exit2",
                                        "values": {"meter": val}})
                            return 2
                    elif 0x7E <= mc < 0x85:
                        sx = (sx - 2) & 0xFF
                        self._mgs("player.screen_x", sx)
                        if sx in (0xF1, 0xF2):
                            val = min((self._mgv("mg.res_9b") >> 1) & 0x7F, 0x5A)
                            self._mgs("meter.value", val)
                            self._mgs("meter.display", val)
                            self._emit({"type": "emit", "event": "minigame.bank14.exit3",
                                        "values": {"meter": val}})
                            return 3
            # $8149-$8158: invulnerability timer $89 countdown.
            c89 = self._mgv("checkpoint.y_0089") & 0xFF
            if c89 != 0:
                c89 = (c89 - 1) & 0xFF
                self._mgs("checkpoint.y_0089", c89)
            # $8186-$8197 timer $46 (bonus/visibility countdown).
            if (frame & 0x07) == 5 and self._mgv("mg.c46") != 0xFF:
                self._mgs("mg.c46", (self._mgv("mg.c46") - 1) & 0xFF)
            # $81A5-$81BC special completion check.
            if mc == 0x8D and sx == 0xB4 and prog == 0 and (self._mgv("mg.c03b8", 0) & 0x03) == 2:
                self._mgs("mg.phase", 4)
                return None
            return None
        if phase == 1:
            # $8135-$819F / $9528-$95E1: mode $8A progresses one per tick,
            # $9B drains 4 per tick in the $81DC phase.
            prog = (prog + 1) & 0xFF
            self._mgs("mg.c8a", prog)
            self._mgs("mg.c46", 0)
            if prog == 0x6E:
                self._mgs("mg.phase", 2)
                self._emit({"type": "emit", "event": "minigame.bank14.mode_8a_end", "values": {}})
            return None
        if phase == 2:
            # $81DC-$8261: countdown loop, health -4 per tick (checked every
            # other tick in $823D path).
            h = self._mgv("mg.res_9b")
            if (frame & 0x01) == 0:
                h = max(0, h - 4)
            self._mgs("mg.res_9b", h)
            # $81EF-$8235: progress advances/decelerates by bands:
            #   prog<$78: inc every 8 frames; $78-$81: inc when frame&3!=0;
            #   $82-$8B: inc on odd frames; $8C-$95: inc when frame&3==0;
            #   >=$96: no advance.
            adv = False
            if prog < 0x78:
                adv = (frame & 0x07) == 0
            elif prog < 0x82:
                adv = (frame & 0x03) != 0
            elif prog < 0x8C:
                adv = (frame & 0x01) == 1
            elif prog < 0x96:
                adv = (frame & 0x03) == 0
            else:
                adv = True
            if adv:
                prog = (prog + 1) & 0xFF
            else:
                # $8226-$8232 decelerate branch (restores $46 and DEC $8A)
                prog = (prog - 1) & 0xFF
            self._mgs("mg.c8a", prog)
            if prog == 0xC8:
                # $8269-$8285: FC8D, F004, D365 (lives--); $FF -> result 0.
                if self._v21:
                    self._mg21_f004_begin(14, src="bank14_life_lost")
                    return None
                lives = (self.get("player.life_count") - 1) & 0xFF
                self._mgs("player.life_count", lives)
                self._emit({"type": "emit", "event": "minigame.bank14.life_lost",
                            "values": {"lives": lives}})
                if lives == 0xFF:
                    return 0
                self._mgs("mg.c8a", 0x64)
                self._mgs("mg.phase", 3)
            return None
        if phase == 4:
            # $81D6/$9692 completion path: wait then end; result depends on
            # unresolved auxiliary body -> model as result 0 fallback?  The
            # $9692 path is classified unresolved; finish with result 0 only
            # after a documented fixed wait.
            self._mgs("mg.phase", 0)
            return None
        return None

    # ---------------- Phase 44-47 (v0.21.0) additions -------------------
    # Literal ROM-disassembly ports of the shared life-lost screen ($F004 ->
    # bank10 $A5C2), the fixed player animation state machine ($D0C8/$D12E),
    # deferred $E142 restore/commit latency and bank 9 gameplay.  All methods
    # are only reached when Game IR >= 0.21.0 is loaded.
    def _mg21_state(self) -> dict[str, Any]:
        st = getattr(self, "_mg21_hidden", None)
        if st is None:
            st = {"f004": None, "pending": None, "bank9": {}, "bank10": {}, "bank11": {},
                  "bank14": {}, "anim_ptr": 0, "anim_flip": 0, "world_ins": None}
            self._mg21_hidden = st
        return st

    # -- Read-only presentation support: $CC16 scroll nametable shadow ----
    # Engine-derived PPU nametable overlay (tile+attr writes produced by the
    # authoritative $CB94/$CDA4 state machines).  Rendering consumes a copy via
    # presentation_snapshot(); it never mutates simulation state.
    _MG_SCROLL_CFG = {
        9: (0x97E4, 0xA96D, 0x30),
        10: (0x9BBB, 0x9D53, 0x34),
        13: (0x9E88, 0x9EC0, 0xFE),
        14: (0xAC53, 0x99B1, 0x8F),
    }

    def _mg_pres_reset(self, bank: int) -> None:
        st = self._mg21_state()
        pres = st.get("pres")
        if pres is None:
            pres = {}
            st["pres"] = pres
        pres[int(bank) & 0xFF] = {
            "nt": bytearray(0x400),
            "mask": bytearray(0x400),
            "queue": [],
        }

    def _mg_pres_flush(self) -> None:
        """Fixed NMI $DA92 queue flush: apply queued VRAM writes in order."""
        pres = self._mg21_state().get("pres")
        if not isinstance(pres, dict):
            return
        for sh in pres.values():
            if not isinstance(sh, dict):
                continue
            q = sh.get("queue")
            if not q:
                continue
            nt = sh.get("nt")
            mask = sh.get("mask")
            if nt is None or mask is None:
                sh["queue"] = []
                continue
            for item in q:
                kind = item[0]
                if kind == "row":
                    _, ring, tiles, attrs = item
                    apply_row_to_shadow(nt, mask, ring, tiles, attrs)
                elif kind == "byte":
                    _, addr, val = item
                    if 0x2000 <= addr < 0x2400:
                        off = addr - 0x2000
                        nt[off] = val & 0xFF
                        mask[off] = 1
            sh["queue"] = []

    def _mg_pres_shadow(self, bank: int) -> dict[str, Any] | None:
        st = self._mg21_state()
        pres = st.get("pres")
        if not isinstance(pres, dict):
            return None
        return pres.get(int(bank) & 0xFF)

    def _mg_pres_row_bytes(self, bank: int, ptr: int, quad: int, b9: int, ba: int,
                           width: int | None = None, table: int | None = None,
                           ring_for_attr: int | None = None) -> tuple[bytes, bytes] | None:
        cfg_base, cfg_tab, _cfg_max = self._MG_SCROLL_CFG.get(int(bank), (0, 0, 0))
        w = (self._mgv("room.width_blocks", 8) & 0xFF) if width is None else width
        if not w:
            w = 8
        tab = ((self._mgv("mg.c5f", 0) & 0xFF) << 8) | (self._mgv("mg.c5e", 0) & 0xFF)
        if table is not None:
            tab = table
        elif tab == 0:
            tab = cfg_tab
        try:
            return build_scroll_row(
                lambda a: self._mg20_r(int(bank), a),
                table=tab, ptr=ptr & 0xFFFF, ring=(0 if ring_for_attr is None else ring_for_attr) & 0xFF,
                quad=quad & 0xFF, b9=b9, ba=ba, width=w)
        except Exception:
            return None

    def _mg_pres_write(self, bank: int, ring: int, ptr: int, quad: int,
                       b9: int, ba: int) -> None:
        sh = self._mg_pres_shadow(bank)
        if sh is None:
            return
        row = self._mg_pres_row_bytes(bank, ptr, quad, b9, ba, ring_for_attr=ring)
        if row is None:
            return
        sh.setdefault("queue", []).append(("row", ring & 0xFF, row[0], row[1]))

    def _mg_pres_write_direct(self, bank: int, ring: int, ptr: int, quad: int,
                              b9: int, ba: int, *, width: int = 8, table: int | None = None) -> None:
        sh = self._mg_pres_shadow(bank)
        if sh is None:
            return
        row = self._mg_pres_row_bytes(bank, ptr, quad, b9, ba, width=width,
                                      table=table, ring_for_attr=ring)
        if row is None:
            return
        apply_row_to_shadow(sh["nt"], sh["mask"], ring & 0xFF, row[0], row[1])

    def _mg_pres_restore_byte(self, bank: int, addr: int, val: int) -> None:
        sh = self._mg_pres_shadow(bank)
        if sh is None:
            return
        sh.setdefault("queue", []).append(("byte", int(addr) & 0xFFFF, int(val) & 0xFF))

    def _mg_pres_seed_cb94(self, bank: int, base: int | None = None, table: int | None = None,
                           rows: int = 24) -> None:
        b = int(bank) & 0xFF
        self._mg_pres_reset(b)
        cfg_base, cfg_tab, _ = self._MG_SCROLL_CFG.get(b, (0, 0, 0))
        p0 = cfg_base if base is None else base
        tab = cfg_tab if table is None else table
        width = 8
        for i in range(rows):
            ptr = (p0 + (i // 4) * width) & 0xFFFF
            self._mg_pres_write_direct(b, i, ptr, i & 0xFF, 0, 0, width=width, table=tab)

    def presentation_snapshot(self) -> dict[str, Any]:
        """Read-only snapshot of authoritative RAM + engine-derived NT shadow."""
        st = self._mg21_state()
        ram: dict[int, int] = {}
        for addr, vid in self._mg22_ram_map().items():
            ram[addr] = self.get(vid) & 0xFF
        sc = st.get("cell_scratch")
        if isinstance(sc, dict):
            for a, v in sc.items():
                if isinstance(a, int) and 0 <= a < 0x10000:
                    ram[a] = int(v) & 0xFF
        hid20 = self._mg20_hid() if hasattr(self, "_mg20_hid") else {}
        for key, addr in (("03b9", 0x03B9), ("03ba", 0x03BA)):
            if key in hid20:
                ram[addr] = int(hid20.get(key, 0)) & 0xFF
        if isinstance(st.get("cda4_b9"), int):
            ram.setdefault(0x03B9, 0)
        b10 = st.get("bank10") if isinstance(st.get("bank10"), dict) else {}
        if b10 and b10.get("frame") is not None:
            ram[0x0048] = int(b10.get("frame", 0)) & 0xFF
        pres_out: dict[int, dict[str, bytes]] = {}
        pres = st.get("pres")
        if isinstance(pres, dict):
            for bk, sh in pres.items():
                if not isinstance(sh, dict):
                    continue
                pres_out[int(bk)] = {
                    "nt": bytes(sh.get("nt", sh.get("nt_c", b""))),
                    "mask": bytes(sh.get("mask", sh.get("mask_c", b""))),
                }
        phases: dict[int, str] = {}
        for bk, key in ((9, "bank9"), (10, "bank10"), (11, "bank11"), (14, "bank14")):
            d = st.get(key)
            if isinstance(d, dict) and "phase" in d:
                phases[bk] = str(d.get("phase"))
        return {
            "ram": ram,
            "pres_nt": pres_out,
            "bank_phases": phases,
            "cda4_b9": int(st.get("cda4_b9", 0)) if isinstance(st.get("cda4_b9"), int) else None,
            "cda4_ba": int(st.get("cda4_ba", 0)) if isinstance(st.get("cda4_ba"), int) else None,
            "cda4_54": int(st.get("cda4_54", 0)) if isinstance(st.get("cda4_54"), int) else None,
            "cda4_49": int(st.get("cda4_49", 0)) if isinstance(st.get("cda4_49"), int) else None,
            "cda4_58": int(st.get("cda4_58", 0)) if isinstance(st.get("cda4_58"), int) else None,
            "cda4_59": int(st.get("cda4_59", 0)) if isinstance(st.get("cda4_59"), int) else None,
            "nmi_marker": st.get("pres_nmi_marker"),
            "anim_flip": int(st.get("anim_flip", 0)) & 0xFF,
            "b14_anim_flip": int(st.get("bank14_anim_flip", 0)) & 0xFF,
            "cell_keys": len(sc) if isinstance(sc, dict) else 0,
            "rng_state": (
                int(self.get("rng.a") & 0xFF),
                int(self.get("rng.b") & 0xFF),
                int(self.get("rng.c") & 0xFF),
            ),
            "f004_active": bool(isinstance(st.get("f004"), dict) and st["f004"].get("active")),
        }

    # -- fixed $D0C8/$D12E player animation state machine ---------------
    def _mg21_anim_ptr_for(self, state: int) -> int:
        tab = self._mg20_tab("table.player_anim_state_ptrs")
        s = state & 0xFF
        if 2 * s + 1 < len(tab):
            return tab[2 * s] | (tab[2 * s + 1] << 8)
        return 0

    def _mg21_anim_byte(self, addr: int) -> int:
        tab = self._mg20_tab("table.player_anim_scripts")
        idx = (addr & 0xFFFF) - 0xD191
        if 0 <= idx < len(tab):
            return tab[idx]
        return 0x80

    def _mg21_anim_apply(self, a: int) -> None:
        """$D0FA-$D12B: store state/desired, load script pointer, reset index."""
        a &= 0xFF
        self._mgs("player.anim_state", a)
        self._mgs("player.anim_desired", a)
        st = self._mg21_state()
        st["anim_ptr"] = self._mg21_anim_ptr_for(a)
        self._mgs("player.anim_index", 0)

    def _mg21_anim_filter(self, a: int) -> int | None:
        """$D0CD-$D0FA mode/grounded filters; returns filtered state or None (RTS)."""
        a &= 0xFF
        mode = self._mgv("player.mode", 0) & 0xFF  # $AA
        if mode != 0:
            if a in (0x00, 0x0A):
                return None
            if a not in (7, 9):
                ae = self._mgv("player.submode", 0) & 0xFF  # $AE
                if ae != 0:
                    a = 8
                elif (self._mgv("player.grounded", 0) & 0xFF) != 0:  # $AC
                    self._mgs("player.b5", 6)
                    a = 6
        # $D0FA pickup/fall interaction
        if (self._mgv("player.grounded", 0) & 0xFF) != 0:
            if self._mgv("pickup.pending", 0) != 0 and self._mgv("fall.counter", 0) == 0:
                st = self._mg21_state()
                st["c_d0"] = 0
                st["c_cf"] = 0
                self._mgs("pickup.pending", 0)
                self._mgs("input.left", 0)
                self._mgs("input.right", 0)
                a = 0x1C
        return a

    def _mg21_anim_request(self, a: int) -> None:
        """$D0C8: request animation state, then run $D12E."""
        a &= 0xFF
        if a == (self._mgv("player.anim_desired", 0) & 0xFF):
            return
        mode = self._mgv("player.mode", 0) & 0xFF
        if mode != 0 and a in (0x00, 0x0A):
            return
        f = self._mg21_anim_filter(a)
        if f is None:
            return
        self._mg21_anim_apply(f)
        self._mg21_anim_step()

    def _mg21_anim_step(self) -> None:
        """$D12E: advance animation script byte / follow transition markers."""
        st = self._mg21_state()
        for _ in range(16):
            ptr = int(st.get("anim_ptr", 0))
            y = self._mgv("player.anim_index", 0) & 0xFF
            b = self._mg21_anim_byte(ptr + y)
            if b & 0x80:
                nxt = b & 0x7F
                # $D0DA path keeps the mode filters but bypasses $A6 compare
                mode = self._mgv("player.mode", 0) & 0xFF
                if mode != 0 and nxt in (0x00, 0x0A):
                    return
                f = self._mg21_anim_filter(nxt)
                if f is None:
                    return
                self._mg21_anim_apply(f)
                continue
            self._mgs("player.anim_tile", b & 0x3F)
            st["anim_flip"] = ((b & 0x40) << 1) & 0xFF
            if (self.get("frame") & 3) == 0:
                self._mgs("player.anim_index", (y + 1) & 0xFF)
            return

    # -- shared F004 life-lost screen (fixed $F004 -> bank10 $A5C2) -----
    def _mg21_f004_begin(self, caller_bank: int, *, mode: str | None = None,
                         world: bool = False, src: str = "",
                         world_ins: dict[str, Any] | None = None) -> None:
        st = self._mg21_state()
        lives = self._mgv("player.life_count", 0) & 0xFF
        if mode is None:
            mode = "gameover" if lives == 0 else "continue"
        f = {
            "active": True, "mode": mode, "caller": caller_bank & 0xFF,
            "world": bool(world), "phase": "setup" if mode == "continue" else "gsetup",
            "tick": 0, "src": src, "finished": False,
        }
        st["f004"] = f
        if world and world_ins is not None:
            # Preserve the world death_respawn_tick context so the F004
            # completion path ($E129 save / $E142 restore) can perform the
            # real respawn (checkpoint, life decrement, reset vars, room reload).
            st["world_ins"] = world_ins
        if self._v22:
            # $A5CD-$A5D6: copy 36-byte $A59F template to $0517-$053A
            for k in range(36):
                self._cset(0x0517 + k, self._mg20_r(10, (0xA59F + k) & 0xFFFF))
        if world and caller_bank == 0:
            self.set("mg.active", 0xFE)
        if mode == "continue":
            self._mgs("mg.c60", 0)
        else:
            self._mgs("mg.c60", 0x0E)
            self._mgs("audio.current_song", 0x03)
            self._emit({"type": "music", "event": "music.request", "music_id": 3, "resource": None})
        self._emit({"type": "emit", "event": "f004.start",
                    "values": {"mode": 1 if mode == "continue" else 2,
                               "lives": lives, "caller": caller_bank & 0xFF,
                               "src": src}})

    def _mg21_f004_tick(self, raw: int) -> bool:
        st = self._mg21_state()
        f = st.get("f004")
        if f is None or not f.get("active"):
            return False
        f["tick"] += 1
        n = f["tick"]
        if f["phase"] == "setup":
            # lives>0 continue path ($A762-$A7A6): 35 rows A70E + 19 rows A6E5 + fixed waits
            if n == 1:
                self._mgs("mg.c60", 0x23)
                self._mgs("mg.c73", 0x10)
                self._mgs("mg.c74", 0x0A)
                self._mgs("mg.c75", 0xA4)
                self._mgs("mg.c76", 0xAA)
            elif 2 <= n <= 36:
                self._mg21_f004_row_step()
            elif n == 37:
                self._mgs("mg.c60", 0x13)
                self._mgs("mg.c73", 0x00)
                self._mgs("mg.c74", 0x02)
                self._mgs("mg.c75", 0xC4)
                self._mgs("mg.c76", 0xAE)
            elif 38 <= n <= 56:
                self._mg21_f004_row_step()
            if self._v22 and n in (57, 58):
                # bank 7 $BCEB continuation rows staged to $0517 with destinations
                # $84F0 (row 0, n=57) and $8510 (row 1, n=58).
                rows7 = self._mg20_tab("table.mg_f004_bank7_rows")
                off = 0 if n == 57 else 32
                self._cset(0x0517, 0x84 if n == 57 else 0x85)
                self._cset(0x0518, 0xF0 if n == 57 else 0x10)
                self._cset(0x0519, 0x20)
                for k in range(32):
                    self._cset(0x051A + k, rows7[off + k] if off + k < len(rows7) else 0)
            if n >= 59:
                f["phase"] = "loop"
                self._mgs("mg.c60", 0xE8)
                self._mgs("mg.c61", 0xC8)
                self._mgs("audio.current_song", 0x0E)
                self._emit({"type": "music", "event": "music.request", "music_id": 0x0E, "resource": None})
            return False
        if f["phase"] == "loop":
            # $A7A7-$A828 loop body
            c60 = self._mgv("mg.c60", 0) & 0xFF
            if c60 != 0x60:
                self._mgs("mg.c60", (c60 + 4) & 0xFF)
            self._mgs("secret.anim_tick", (self._mgv("secret.anim_tick", 0) + 1) % 0x1C)
            c61 = (self._mgv("mg.c61", 0) - 1) & 0xFF
            self._mgs("mg.c61", c61)
            if c61 == 0:
                self._mgs("audio.desired_song", 0xFF)
                f["active"] = False
                f["finished"] = True
                f["phase"] = "done"
                self._emit({"type": "emit", "event": "f004.exit",
                            "values": {"ticks": f["tick"], "caller": f["caller"] & 0xFF}})
                return True
            return False
        if f["phase"] == "gsetup":
            # $A5E7-$A6E4 game-over path: 14 rows A70E + 19 rows A6E5 + fixed waits
            if n == 1:
                self._mgs("mg.c60", 0x0E)
                self._mgs("mg.c73", 0x30)
                self._mgs("mg.c74", 0x00)
                self._mgs("mg.c75", 0xE4)
                self._mgs("mg.c76", 0xA8)
            elif 2 <= n <= 15:
                self._mg21_f004_row_step()
            elif n == 16:
                self._mgs("mg.c60", 0x13)
                self._mgs("mg.c73", 0x00)
                self._mgs("mg.c74", 0x02)
                self._mgs("mg.c75", 0xC4)
                self._mgs("mg.c76", 0xAE)
            elif 17 <= n <= 35:
                self._mg21_f004_row_step()
            if n >= 38:
                f["phase"] = "gloop"
                self._mgs("mg.c60", 0x08)
            return False
        if f["phase"] == "gloop":
            # $A6B8-$A6D6: redraw loop; exits only when controller input ($0D) is non-zero
            c60 = self._mgv("mg.c60", 0) & 0xFF
            if c60 == 0:
                self._mgs("mg.c60", 0x08)
            else:
                self._mgs("mg.c60", (c60 - 1) & 0xFF)
            if (raw & 0xFF) != 0:
                self._mgs("audio.desired_song", 0xFF)
                f["active"] = False
                f["finished"] = True
                f["phase"] = "done"
                self._emit({"type": "emit", "event": "f004.exit",
                            "values": {"ticks": f["tick"], "caller": f["caller"] & 0xFF}})
                return True
            return False
        return False

    def _mg21_f004_row_step(self) -> None:
        """$A70E row loop update: DEC $60, $73/$74 and $75/$76 += $20 with carry."""
        if self._v22:
            # RAM-visible $A70E staging buffer side effect: $0517=dest hi|0x80,
            # $0518=dest lo, $0519=32, $051A-$0539 = 32-byte source row.
            c73 = self._mgv("mg.c73", 0) & 0xFF
            c74 = self._mgv("mg.c74", 0) & 0xFF
            c75 = self._mgv("mg.c75", 0) & 0xFF
            c76 = self._mgv("mg.c76", 0) & 0xFF
            self._cset(0x0517, (c74 + 0x80) & 0xFF)
            self._cset(0x0518, c73)
            self._cset(0x0519, 0x20)
            src = (c76 << 8) | c75
            b10 = self._bank_reader(10) if hasattr(self, "_bank_reader") else None
            for k in range(32):
                # bank 10 switchable window reader via phase36/40 collision table
                self._cset(0x051A + k, self._mg20_r(10, (src + k) & 0xFFFF))
        c60 = (self._mgv("mg.c60", 0) - 1) & 0xFF
        self._mgs("mg.c60", c60)
        lo = (self._mgv("mg.c73", 0) + 0x20) & 0xFF
        self._mgs("mg.c73", lo)
        if lo < 0x20:
            self._mgs("mg.c74", (self._mgv("mg.c74", 0) + 1) & 0xFF)
        lo2 = (self._mgv("mg.c75", 0) + 0x20) & 0xFF
        self._mgs("mg.c75", lo2)
        if lo2 < 0x20:
            self._mgs("mg.c76", (self._mgv("mg.c76", 0) + 1) & 0xFF)

    def _mg21_f004_on_done(self) -> None:
        st = self._mg21_state()
        f = st.get("f004")
        if f is None:
            return
        caller = f.get("caller", 0) & 0xFF
        world = bool(f.get("world"))
        if world:
            self._mg21_world_f004_complete()
            return
        if caller == 9:
            self._mg21_bank9_f004_return()
            return
        if caller == 10:
            lives = (self._mgv("player.life_count", 0) - 1) & 0xFF
            self._mgs("player.life_count", lives)
            self._emit({"type": "emit", "event": "minigame.bank10.death_end",
                        "values": {"lives": lives}})
            self._mg_finish(0)
            return
        if caller == 11:
            lives = (self._mgv("player.life_count", 0) - 1) & 0xFF
            self._mgs("player.life_count", lives)
            self._emit({"type": "emit", "event": "minigame.bank11.fail",
                        "values": {"lives": lives}})
            self._mg_finish(0)
            return
        if caller == 13:
            lives = (self._mgv("player.life_count", 0) - 1) & 0xFF
            self._mgs("player.life_count", lives)
            self._emit({"type": "emit", "event": "minigame.bank13.crash",
                        "values": {"lives": lives}})
            self._mg_finish(0)
            return
        if caller == 14:
            self._mg21_bank14_f004_return()
            return
        # generic fallback: decrement and finish
        lives = (self._mgv("player.life_count", 0) - 1) & 0xFF
        self._mgs("player.life_count", lives)
        self._mg_finish(0)

    # -- deferred result commit ($E142 restore/load latency) ------------
    def _mg21_timing(self) -> dict[str, Any]:
        ext = self.ir.get("extensions", {}).get("phase44_47") or {}
        t = ext.get("timing") if isinstance(ext, dict) else None
        t = t if isinstance(t, dict) else {}
        if self._v22:
            ext22 = self.ir.get("extensions", {}).get("phase48_51") or {}
            t22 = ext22.get("timing") if isinstance(ext22, dict) else None
            if isinstance(t22, dict):
                merged = dict(t)
                for key in ("destination_commit_delay_ticks", "destination_commit_delay_ending",
                            "destination_commit_delay_by_result"):
                    if isinstance(t22.get(key), dict):
                        d = dict(t.get(key) or {})
                        d.update(t22[key])
                        merged[key] = d
                return merged
        return t

    def _mg21_schedule_result(self, bank: int, entry: int, result: int) -> None:
        st = self._mg21_state()
        timing = self._mg21_timing()
        delays = timing.get("destination_commit_delay_ticks") or {}
        ending = timing.get("destination_commit_delay_ending") or {}
        delay = None
        by_res = timing.get("destination_commit_delay_by_result") or {}
        if isinstance(by_res, dict):
            br = by_res.get(str(bank), by_res.get(bank))
            if isinstance(br, dict):
                rv = br.get(str(int(result) & 0xFF), br.get(int(result) & 0xFF))
                if rv is not None:
                    delay = int(rv)
        if bank == 10 and (result & 0xFF) == 1 and delay is None:
            delay = ending.get("10", ending.get(10))
        if delay is None:
            delay = delays.get(str(bank), delays.get(bank, 15))
        delay = int(delay)
        st["pending"] = {"entry": int(entry), "bank": int(bank), "result": int(result) & 0xFF,
                         "delay": delay, "left": delay}
        self._mgs("mg.phase", 0xFE)
        self._emit({"type": "emit", "event": "minigame.restore_start",
                    "values": {"bank": bank & 0xFF, "result": result & 0xFF, "delay": delay}})

    def _mg21_pending_tick(self) -> None:
        st = self._mg21_state()
        p = st.get("pending")
        if not p:
            return
        p["left"] -= 1
        self._emit({"type": "emit", "event": "minigame.restore_tick",
                    "values": {"left": p["left"], "bank": p["bank"] & 0xFF}})
        if p["left"] <= 0:
            st["pending"] = None
            entry = p["entry"]
            result = p["result"]
            bank = p["bank"]
            self._mgs("mg.active", 0)
            self._mgs("mg.bank", 0)
            self._mgs("mg.phase", 0)
            self._invoke_special_entry(entry, result=result, via_exit=False)
            self._emit({"type": "emit", "event": "minigame.destination_commit",
                        "values": {"bank": bank & 0xFF, "result": result & 0xFF,
                                   "room": self._mgv("scene.room_id", 0)}})

    # -- main-world death through shared F004 ---------------------------
    def _mg21_world_f004_complete(self) -> None:
        st = self._mg21_state()
        f = st.get("f004")
        ins = st.get("world_ins")
        lives = (self._mgv("player.life_count", 0) - 1) & 0xFF
        self._mgs("player.life_count", lives)
        st["f004"] = None
        st["world_ins"] = None
        self._mgs("mg.active", 0)
        if ins is None:
            return
        if lives == 0xFF:
            # $E142 restore + game-over terminal state: clear the death mode /
            # animation state so the engine remains tick-safe after the game
            # over event (the application transitions to its GAME OVER screen).
            for v in ins.get("reset_vars", []):
                if v in self.var_defs:
                    self.set(v, 0)
            rei = ins.get("room_entry_init")
            if isinstance(rei, dict):
                self._apply_room_entry_init(rei)
            if ins.get("emit_game_over_event"):
                self._emit({"type": "emit", "event": ins["emit_game_over_event"], "values": {"lives": 0xFF}})
            return
        self._mg21_world_respawn_body(ins, lives)

    def _mg21_world_respawn_body(self, ins: dict[str, Any], life: int) -> None:
        for v in ins.get("reset_vars", []):
            if v in self.var_defs:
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
                        "values": {"room_id": room,
                                   "checkpoint_x": self.get(ins["checkpoint_world_x_lo_var"]) | (self.get(ins["checkpoint_world_x_hi_var"]) << 8),
                                   "checkpoint_y": self.get(ins["checkpoint_screen_y_var"]),
                                   "lives_after": life}})
        sc = self._require_scene()
        cfg = self._scene_load_cfg(sc)
        self.set(ins["loading_var"], 1)
        self.set(ins["ticks_left_var"], int(cfg["ticks"]) & 0xFF)

    # -- bank 9 v0.21 literal gameplay ($8001-$8D3A) ---------------------
    def _mg21_init_bank9(self, cfg: dict[str, Any]) -> None:
        st = self._mg21_state()
        b9 = {
            "phase": "init", "prelude_left": 60, "post_prelude": 0,
            "ready_done": False, "transition_init": False,
        }
        st["bank9"] = b9
        # v0.19 init already set the post-prologue state; v0.21 delays the
        # visible bank9 init until the 10 loader draw ticks complete (capture
        # room 0x7B entry tick 212 -> settled state tick 222).
        self._mgs("mg.phase", 0)

    def _mg21_bank9_apply_init(self) -> None:
        self._mgs("room.width_blocks", 0x08)
        self._mgs("mg.c4c", 0x30)
        self._mgs("mg.c50", 0x94)
        self._mgs("mg.c51", 0x96)
        self._mgs("mg.c52", 0x14)   # CB94: $97E4 + 6*width -> $9814 map stream pointer
        self._mgs("mg.c53", 0x98)
        self._mgs("mg.c4d", 1)
        self._mgs("mg.c5e", 0x6D)
        self._mgs("mg.c5f", 0xA9)
        st_init = self._mg21_state()
        st_init["cda4_b5"] = 0
        st_init["cda4_ba"] = 0
        st_init["cda4_b9"] = 0
        self._mgs("scroll.map_col", 0x96)
        self._mgs("scroll.ring_col", 0x1B)
        self._mgs("mg.c0f", 0x18)
        self._mgs("scroll.pending", 0xF8)
        self._mgs("mg.c03b8", 0x1B)
        self._mgs("checkbox_dummy", 0) if "checkbox_dummy" in self.var_defs else None
        self._mgs("player.screen_x", 0x32)
        self._mgs("player.screen_y", 0x64)
        self._mgs("player.world_x", 0x0032)
        self._mgs("player.world_x_prev", 0x0032)
        self._mgs("player.screen_y_prev", 0x64)
        self._mgs("player.screen_x_prev", 0x32)
        self._mgs("player.anim_state", 0x01)
        self._mgs("player.anim_desired", 0x01)
        self._mgs("player.anim_index", 0x01)
        self._mgs("player.vel_y", 0x00)
        self._mgs("player.air_frames", 0x00)
        self._mgs("player.mode", 0x00)
        self._mgs("player.grounded", 0x00)
        self._mgs("player.submode", 0x00)
        self._mgs("player.b5", 0x00)
        self._mgs("mg.res_9b", (self._mgv("meter.value") << 1) & 0xFF)
        self._mgs("mg.c87", 0x00)
        for vid in ("mg.c65", "mg.c66", "mg.c67", "mg.c68", "mg.c69", "mg.c6a",
                    "mg.c6b", "mg.c6d", "mg.c6e", "mg.c6f", "mg.c70", "mg.c71",
                    "mg.c72", "mg.c73", "mg.c74", "mg.c75", "mg.c76", "mg.c77",
                    "mg.c78", "mg.c7a", "mg.c7b", "mg.c7c", "mg.c7d", "mg.c7e"):
            self._mgs(vid, 0)
        self._mgs("fall.counter", 0x00)
        self._mgs("frame", 0x00)   # $8060 LDA #0; STA $48
        st = self._mg21_state()
        # $80BE D0C8(1) runs D12E once; frame&3 phase decides $A9 increment
        st["anim_ptr"] = self._mg21_anim_ptr_for(0x01)
        self._mgs("player.anim_state", 0x01)
        self._mgs("player.anim_desired", 0x01)
        self._mgs("player.anim_index", 0x00)
        self._mg21_anim_step()

    def _mg21_b9_tile(self, x: int, y: int) -> int:
        return self._mg20_tile_test_bank9(x & 0xFF, y & 0xFF)

    def _mg21_b9_8cb5(self) -> None:
        # revert world_x to previous, save screen coords
        self._mgs("player.world_x", self.get("player.world_x_prev") & 0xFFFF)
        self._mgs("player.screen_x_prev", self._mgv("player.screen_x", 0))
        self._mgs("player.screen_y_prev", self._mgv("player.screen_y", 0))

    def _mg21_b9_8c65(self) -> None:
        self._mgs("player.screen_x", self._mgv("player.world_x", 0) & 0xFF)

    def _mg21_b9_8c2b(self) -> None:
        # input decode $8C2B-$8C64
        raw = self._mg_raw()
        a = self._mgv("input.a", 0) & 0xFF
        self._mgs("player.b4", 0) if "player.b4" in self.var_defs else None
        self._mgs("mg.cb0", a) if "mg.cb0" in self.var_defs else self._mg21_state().__setitem__("b9_b0", a)
        self._mgs("input.left", 0)
        self._mgs("input.right", 0)
        self._mgs("input.a", 0)
        self._mgs("input.a_press", 0)
        if (self._mgv("player.mode", 0) & 0xFF) != 0:
            return
        if (self._mgv("player.anim_state", 0) & 0xFF) == 0 and (raw & 0x80):
            self._mgs("input.a_press", 1)
        if raw & 0x02:
            self._mgs("input.left", 1)
        if raw & 0x01:
            self._mgs("input.right", 1)
        if raw & 0x80:
            self._mgs("input.a", 1)

    def _mg21_cda4(self) -> None:
        """Literal fixed $CDA4-$CFC2 scroll stream state machine (v0.21)."""
        st = self._mg21_state()
        hid = st
        self._mgs("scroll.boundary", 0)
        pending = self._mgv("scroll.pending", 0) & 0xFF
        width = self._mgv("room.width_blocks", 8) & 0xFF
        max_col = self._mgv("mg.c4c", 0x30) & 0xFF
        p = ((self._mgv("mg.c53", 0) & 0xFF) << 8) | (self._mgv("mg.c52", 0) & 0xFF)
        base = ((self._mgv("mg.c51", 0) & 0xFF) << 8) | (self._mgv("mg.c50", 0) & 0xFF)
        map_col = self._mgv("scroll.map_col", 0) & 0xFF
        ring = self._mgv("scroll.ring_col", 0) & 0xFF
        fine = self._mgv("mg.c0f", 0) & 0xFF
        c03b8 = self._mgv("mg.c03b8", 0) & 0xFF
        if pending == 0:
            return
        if pending >= 0x80:
            steps = (0x100 - pending) & 0xFF
            hid["cda4_b9"] = 0
            while True:
                if (fine & 7) == 0:
                    if hid.get("cda4_b5", 0) == 0 and ((map_col + 1) & 0xFF) == max_col:
                        # Early ROM RTS: variable writes already performed during
                        # earlier iterations of this call persist.
                        self._mgs("mg.c0f", fine)
                        self._mgs("mg.c03b8", c03b8)
                        self._mgs("scroll.ring_col", ring)
                        self._mgs("scroll.map_col", map_col)
                        self._mgs("mg.c52", p & 0xFF)
                        self._mgs("mg.c53", (p >> 8) & 0xFF)
                        self._mgs("scroll.pending", 0)
                        self._mgs("scroll.boundary", 3)
                        return
                    # column draw at current ring col (CC16); state scratch:
                    hid["cda4_54"] = 0x00  # CD68[ring] low
                    hid["cda4_55"] = 0x20 + ring  # high byte 0x20 + row offset (CD68 entries 0x2000+0x20*i)
                    hid["cda4_56"] = ((((ring & 0xFC) << 1) + 0xC0) & 0xFF)
                    hid["cda4_57"] = 0x23
                    self._mg_pres_write(self._mgv("mg.bank", 0) & 0xFF, ring, p,
                                        c03b8, 0, hid.get("cda4_ba", 0) & 1)
                    self._emit({"type": "emit", "event": "scroll.column",
                                "values": {"col": ring & 0xFF, "addr": (0x2000 + 0x20 * ring) & 0xFFFF,
                                           "dir": 1, "map_col": map_col & 0xFF}})
                if (fine & 7) == 7:
                    c03b8 = (c03b8 + 1) & 0xFF
                    ring = (ring + 1) & 0xFF
                    if ring == 0x1E:
                        hid["cda4_ba"] = hid.get("cda4_ba", 0) ^ 1
                        ring = 0
                    if (c03b8 & 3) == 0:
                        p = (p + width) & 0xFFFF
                        map_col = (map_col + 1) & 0xFF
                        if map_col == max_col:
                            p = base
                            map_col = 0
                if (fine & 7) == 0:
                    # Fixed $CB79: queue restoration of the previous marker
                    # address ($59:$58 <- saved tile $5A) before moving the
                    # marker to the row just written.
                    old_addr = (((hid.get("cda4_59", 0) & 0xFF) << 8)
                                | (hid.get("cda4_58", 0) & 0xFF))
                    self._mg_pres_restore_byte(self._mgv("mg.bank", 0) & 0xFF,
                                               old_addr,
                                               self._mg21_state().get("pres_5a", 0))
                    hid["cda4_49"] = 2
                    w = self._mg20_col_word(ring)
                    hid["cda4_58"] = w & 0xFF
                    hid["cda4_59"] = (w >> 8) & 0xFF
                fine = (fine + 1) & 0xFF
                if fine == 0xF0:
                    fine = 0
                steps = (steps - 1) & 0xFF
                if steps == 0:
                    break
        else:
            steps = pending & 0xFF
            hid["cda4_b9"] = 1
            while True:
                if (fine & 7) == 0:
                    if hid.get("cda4_b5", 0) == 0 and fine == 0 and map_col == 6:
                        self._mgs("mg.c0f", fine)
                        self._mgs("mg.c03b8", c03b8)
                        self._mgs("scroll.ring_col", ring)
                        self._mgs("scroll.map_col", map_col)
                        self._mgs("mg.c52", p & 0xFF)
                        self._mgs("mg.c53", (p >> 8) & 0xFF)
                        self._mgs("scroll.pending", 0)
                        self._mgs("scroll.boundary", 4)
                        return
                    # CDE0: $4F = ($4F + 3) mod 0x1E
                    a = ring + 3
                    if a >= 0x1E:
                        a -= 0x1E
                        hid["cda4_ba"] = hid.get("cda4_ba", 0) ^ 1
                    ring = a & 0xFF
                    hid["cda4_54"] = 0x00
                    hid["cda4_55"] = 0x20 + ring
                    hid["cda4_56"] = ((((ring & 0xFC) << 1) + 0xC0) & 0xFF)
                    hid["cda4_57"] = 0x23
                    hid["cda4_b6"] = p & 0xFF
                    hid["cda4_b7"] = (p >> 8) & 0xFF
                    cnt = 6 if (c03b8 & 3) == 3 else 7
                    p = (p - width * cnt) & 0xFFFF
                    if map_col < cnt:
                        p = (p + width * max_col) & 0xFFFF
                    c03b8 = (c03b8 + 1) & 0xFF
                    self._mg_pres_write(self._mgv("mg.bank", 0) & 0xFF, ring, p,
                                        c03b8, 1, hid.get("cda4_ba", 0) & 1)
                    self._emit({"type": "emit", "event": "scroll.column",
                                "values": {"col": ring & 0xFF, "addr": (0x2000 + 0x20 * ring) & 0xFFFF,
                                           "dir": 0, "map_col": map_col & 0xFF}})
                    c03b8 = (c03b8 - 1) & 0xFF
                    # $4F -= 3 wrap
                    a = ring + 0xFD
                    if a <= 0xFF:
                        a = (a + 0x1E) & 0xFF
                        hid["cda4_ba"] = hid.get("cda4_ba", 0) ^ 1
                    ring = a & 0xFF
                    p = ((hid.get("cda4_b7", 0) & 0xFF) << 8) | (hid.get("cda4_b6", 0) & 0xFF)
                    c03b8 = (c03b8 - 1) & 0xFF
                    if ring == 0:
                        hid["cda4_ba"] = hid.get("cda4_ba", 0) ^ 1
                        ring = 0x1D
                    else:
                        ring = (ring - 1) & 0xFF
                    if (c03b8 & 3) == 3:
                        p = (p - width) & 0xFFFF
                        map_col = (map_col - 1) & 0xFF
                        if map_col == 0xFF:
                            p = (p + width * max_col) & 0xFFFF
                            map_col = (max_col - 1) & 0xFF
                if (fine & 7) == 1:
                    a = (ring - 1) & 0xFF
                    if a >= 0xC8:
                        a = (a + 0x1E) & 0xFF
                    hid["cda4_49"] = 2
                    w = self._mg20_col_word(a & 0xFF)
                    hid["cda4_58"] = w & 0xFF
                    hid["cda4_59"] = (w >> 8) & 0xFF
                fine = (fine - 1) & 0xFF
                if fine == 0xFF:
                    fine = 0xEF
                steps = (steps - 1) & 0xFF
                if steps == 0:
                    break
        self._mgs("mg.c0f", fine)
        self._mgs("mg.c03b8", c03b8)
        self._mgs("scroll.ring_col", ring)
        self._mgs("scroll.map_col", map_col)
        self._mgs("mg.c52", p & 0xFF)
        self._mgs("mg.c53", (p >> 8) & 0xFF)

    def _mg21_b9_8b78(self) -> None:
        # vertical delta -> $CDA4 scroll stream; player screen_y resets to $A0
        a0 = self._mgv("player.screen_y_prev", 0) & 0xFF
        a3 = self._mgv("player.screen_y", 0) & 0xFF
        delta = (a0 - a3) & 0xFF
        self._mgs("scroll.pending", delta)
        self._mgs("mg.c67", delta)
        self._mg21_cda4()
        # $8B84-$8B88: ground reference y reset
        self._mgs("player.screen_y_prev", 0xA0)
        self._mgs("player.screen_y", 0xA0)

    def _mg21_b9_8aee(self) -> None:
        vel = self._mgv("player.vel_y", 0) & 0xFF
        if vel & 0x80:
            delta = (((vel >> 1) | 0x80) >> 1 | 0x80) & 0xFF
        else:
            delta = vel >> 2
            if (self._mgv("player.anim_state", 0) & 0xFF) < 3 and (self._mgv("player.air_frames", 0) & 0xFF) < 8:
                delta >>= 1
        self._mgs("player.screen_y", (self._mgv("player.screen_y", 0) + delta) & 0xFF)
        ad = self._mgv("player.air_frames", 0) & 0xFF
        if ad >= 0x3F:
            fc = (self._mgv("fall.counter", 0) + 1) & 0xFF
            if fc < 0x66:
                self._mgs("fall.counter", fc)
            else:
                self._mgs("fall.counter", 0x64)
        else:
            self._mgs("player.air_frames", (ad + 1) & 0xFF)
        self._mg21_b9_8b78()

    def _mg21_b9_8b74(self) -> None:
        self._mgs("player.screen_y", self._mgv("player.screen_y_prev", 0))
        self._mg21_b9_8b78()

    def _mg21_b9_8b2f(self) -> None:
        sy = self._mgv("player.screen_y", 0) & 0xFF
        sx = self._mgv("player.screen_x", 0) & 0xFF
        t1 = self._mg21_b9_tile(sx - 4, sy - 1)
        t2 = self._mg21_b9_tile(sx + 4, sy - 1)
        if (t1 | t2) != 0:
            self._mgs("player.screen_y", (sy - 1) & 0xFF)
        self._mgs("player.grounded", 1)
        self._mgs("player.air_frames", 0)
        if (self._mgv("fall.counter", 0) != 0
                and (self._mgv("player.anim_state", 0) & 0xFF) < 0x15
                and (self._mgv("player.mode", 0) & 0xFF) == 0):
            self._mg21_anim_request(0x15)
            self._mgs("input.left", 0)
            self._mgs("input.right", 0)
        self._mg21_b9_8b78()

    def _mg21_b9_8bb5(self) -> None:
        self._mgs("player.grounded", 0)
        sy = self._mgv("player.screen_y", 0) & 0xFF
        sx = self._mgv("player.screen_x", 0) & 0xFF
        if self._mg21_b9_tile(sx - 4, sy - 0x1A):
            self._mg21_b9_8b74()
            return
        if self._mg21_b9_tile(sx + 4, sy - 0x1A):
            self._mg21_b9_8b74()
            return
        self._mg21_b9_8aee()

    def _mg21_b9_8bea(self, vel: int) -> None:
        if vel >= 0x10:
            self._mgs("player.vel_y", 0x0F)
        if (self._mgv("mg.c66", 0) & 0xFF) != 0:
            self._mgs("mg.c6f", 0x14)
            c66 = (self._mgv("mg.c66", 0) - 1) & 0xFF
            self._mgs("mg.c66", c66)
            if c66 == 0:
                self._mgs("mg.c6f", 0x00)
            self._mg21_b9_8aee()
            return
        sy = self._mgv("player.screen_y", 0) & 0xFF
        sx = self._mgv("player.screen_x", 0) & 0xFF
        if self._mg21_b9_tile(sx - 4, sy) or self._mg21_b9_tile(sx + 4, sy):
            self._mg21_b9_8b2f()
            return
        self._mgs("player.grounded", 0)
        self._mg21_b9_8aee()

    def _mg21_b9_8a7d(self) -> None:
        """$8A7D-$8C28 player input/physics update."""
        self._mg21_anim_step()
        a5 = self._mgv("player.anim_state", 0) & 0xFF
        if a5 < 0x10 and not (a5 >= 3 and (self._mgv("player.anim_index", 0) & 0xFF) != 0):
            if (self._mgv("player.grounded", 0) & 0xFF) != 0:
                self._mg21_b9_8c2b()
                desired = 0
                if self._mgv("input.left", 0):
                    desired = 1
                elif self._mgv("input.right", 0):
                    desired = 2
                if self._mgv("input.a", 0):
                    self._mgs("player.vel_y", 0xF0)
                    desired += 3
                self._mg21_anim_request(desired & 0xFF)
        # $8C92: save prev world_x, add right / subtract left
        wx = self.get("player.world_x") & 0xFFFF
        self._mgs("player.world_x_prev", wx)
        if self._mgv("input.right", 0):
            wx = (wx + 1) & 0xFFFF
        if self._mgv("input.left", 0):
            wx = (wx - 1) & 0xFFFF
        self._mgs("player.world_x", wx)
        self._mg21_b9_8c65()
        prev = self.get("player.world_x_prev") & 0xFFFF
        if prev != wx:
            sx = self._mgv("player.screen_x", 0) & 0xFF
            sy = self._mgv("player.screen_y", 0) & 0xFF
            if prev >= wx:
                # $8B95 left-wall tile at (sx-8, sy-12)
                if self._mg21_b9_tile(sx - 8, sy - 12):
                    self._mg21_b9_8cb5()
                    self._mg21_b9_8c65()
            else:
                # $8BAC right-wall tile at (sx+8, sy-12)
                if self._mg21_b9_tile(sx + 8, sy - 12):
                    self._mg21_b9_8cb5()
                    self._mg21_b9_8c65()
        # $8ADE: remember screen_y, increment vertical velocity
        self._mgs("player.screen_y_prev", self._mgv("player.screen_y", 0))
        vel = (self._mgv("player.vel_y", 0) + 1) & 0xFF
        self._mgs("player.vel_y", vel)
        if vel & 0x80:
            self._mg21_b9_8bb5()
        else:
            self._mg21_b9_8bea(vel)

    def _mg21_b9_damage(self, hit_x: int | None = None, hit_y: int | None = None) -> None:
        """$8732 hazard hit handler."""
        if (self._mgv("fall.counter", 0) & 0xFF) != 0:
            return
        if (self._mgv("mg.c66", 0) & 0xFF) != 0:
            return
        self._mgs("player.anim_desired", 0xFF)
        self._mg21_anim_request(0x03)
        self._mgs("input.left", 0)
        self._mgs("input.right", 0)
        self._mgs("player.vel_y", 0xF8)
        if (self._mgv("scroll.map_col", 0) & 0xFF) == 0x96:
            return
        self._mgs("mg.c66", 0x16)
        self._mgs("mg.c65", 0x32)
        self._mg20_sfx(0x0E)
        val = (self._mgv("mg.res_9b", 0) + 0x10) & 0xFF
        if val >= 0xC0:
            self._mgs("player.mode", 1)
            self._mg20_sfx(0x0E)
            val = 0xC0
        self._mgs("mg.res_9b", val)

    def _mg21_b9_860c(self) -> None:
        """$860C-$86CD projectile/hazard object 1 ($74 state, $75 x, $76 y, $77 done)."""
        if (self._mgv("mg.c77", 0) & 0xFF) != 0:
            return
        fine = self._mgv("mg.c0f", 0) & 0xFF
        if fine < 0x40:
            y = ((0x00 - fine) & 0xFF) + 0x2E
        else:
            y = ((0x00 - fine) & 0xFF) + 0x1E
        self._mgs("mg.c76", y & 0xFF)
        if (y & 0xFF) >= 0xC0:
            self._mgs("mg.c74", 0)
            return
        state = self._mgv("mg.c74", 0) & 0xFF
        sx = self._mgv("player.screen_x", 0) & 0xFF
        sy = self._mgv("player.screen_y", 0) & 0xFF
        x = self._mgv("mg.c75", 0) & 0xFF
        if state != 0:
            dx = (x - sx) & 0xFF
            if dx < 0x10 or dx >= 0xF0:
                dy = (y - sy) & 0xFF
                if dy < 0x04 or dy >= 0xE0:
                    self._mg21_b9_damage()
                    self._mgs("mg.c66", 0x28)
                    self._mgs("mg.c74", 0)
                    state = 0
            # fallthrough 8674 with possibly updated state
        else:
            if (self._mgv("mg.c66", 0) & 0xFF) != 0:
                return
            if (self._mg20_rng() & 0x3F) != 0:
                return
            self._mgs("mg.c74", 1)
            self._mgs("mg.c75", 0x46)
            state = 1
        if state == 1:
            x = (self._mgv("mg.c75", 0) + 2) & 0xFF
            self._mgs("mg.c75", x)
            if x == 0xD2:
                self._mgs("mg.c74", 2)
        else:
            x = (self._mgv("mg.c75", 0) - 2) & 0xFF
            self._mgs("mg.c75", x)
            if x == 0x3C:
                self._mgs("mg.c74", 0)
                self._mgs("mg.c77", 1)

    def _mg21_b9_877b(self) -> None:
        """$877B-$896B enemy spawn / movement / wall bounce / damage collision."""
        if (self._mgv("mg.c69", 0) & 0xFF) == 0:
            if (self._mg20_rng() & 0x1F) != 0:
                return
            if (self._mgv("scroll.map_col", 0) & 0xFF) < 0x73:
                return
            self._mgs("mg.c6b", 0x08)
            self._mgs("mg.c6a", ((self._mg20_rng() & 0x7F) + 0x3F) & 0xFF)
            r = self._mg20_rng() & 0x03
            if r == 0x01:
                r = 0xFF
            self._mgs("mg.c6d", (r - 1) & 0xFF)
            self._mgs("mg.c6e", 0)
            x = self._mgv("mg.c6a", 0) & 0xFF
            y = self._mgv("mg.c6b", 0) & 0xFF
            if (self._mg21_b9_tile(x, y) or self._mg21_b9_tile(x, y + 9)
                    or self._mg21_b9_tile(x, y - 9)):
                return
            self._mgs("mg.c69", 1)
            self._mgs("mg.c6f", 0)
            self._mgs("mg.c70", 5)
        # $87DE active behaviour
        x = self._mgv("mg.c6a", 0) & 0xFF
        y = self._mgv("mg.c6b", 0) & 0xFF
        if x < 4 or (0xDC <= y < 0xF0):
            self._mgs("mg.c69", 0)
            return
        c70 = self._mgv("mg.c70", 0) & 0xFF
        if c70 != 0:
            c71 = (self._mgv("mg.c71", 0) + 1) & 0xFF
            if c71 >= c70:
                self._mgs("mg.c71", 0)
                c6f = self._mgv("mg.c6f", 0) & 0xFF
                if c6f != 0x14:
                    if (self._mg20_rng() & 0x3F) == 0:
                        self._mgs("mg.c70", 0)
                        self._mgs("mg.c6f", 0)
                    else:
                        nxt = c6f + 1
                        if nxt == 5:
                            nxt = 0
                        elif nxt == 0x0A:
                            nxt = 5
                        elif nxt == 0x0F:
                            nxt = 0x0A
                        elif nxt == 0x14:
                            nxt = 0x0F
                        self._mgs("mg.c6f", nxt & 0xFF)
            else:
                self._mgs("mg.c71", c71)
        # $883D move x by $6D
        x = (self._mgv("mg.c6a", 0) + self._mgv("mg.c6d", 0)) & 0xFF
        self._mgs("mg.c6a", x)
        if (self.get("frame") & 0x0F) == 0:
            if (self._mgv("mg.c6e", 0) & 0xFF) == 0:
                if self._mg21_b9_tile(x, (self._mgv("mg.c6b", 0) + 9) & 0xFF) == 0:
                    self._mgs("mg.c6e", (self._mgv("mg.c6e", 0) + 1) & 0xFF)
            else:
                self._mgs("mg.c6e", (self._mgv("mg.c6e", 0) + 1) & 0xFF)
        y = (self._mgv("mg.c6b", 0) + self._mgv("mg.c6e", 0) + self._mgv("mg.c67", 0)) & 0xFF
        self._mgs("mg.c6b", y)
        # wall collision / direction flip
        d = self._mgv("mg.c6d", 0) & 0xFF
        x = self._mgv("mg.c6a", 0) & 0xFF
        y = self._mgv("mg.c6b", 0) & 0xFF
        if d & 0x80:
            # moving left: check x-8 at y-6 / y+6
            if (self._mg21_b9_tile(x - 8, y - 6) or self._mg21_b9_tile(x - 8, y + 6)) == 0:
                # $88E0: vertical movement with $6E negative
                self._mg21_b9_87e0_vertical(x, y, d)
                return
            self._mgs("mg.c6f", 5)
            self._mgs("mg.c70", 5)
            self._mgs("mg.c6d", (-d) & 0xFF)
        else:
            if (self._mg21_b9_tile(x + 8, y - 6) or self._mg21_b9_tile(x + 8, y + 6)) == 0:
                self._mg21_b9_87e0_vertical(x, y, d)
                return
            self._mgs("mg.c6f", 0)
            self._mgs("mg.c70", 5)
            self._mgs("mg.c6d", (-d) & 0xFF)
        self._mg21_b9_87e0_vertical(x, y, self._mgv("mg.c6d", 0))

    def _mg21_b9_87e0_vertical(self, x: int, y: int, d: int) -> None:
        c6e = self._mgv("mg.c6e", 0) & 0xFF
        if not (c6e & 0x80):
            # 8929: moving down: check bottom corners y+8 at x-6/x+6
            if (self._mg21_b9_tile(x - 6, y + 8) or self._mg21_b9_tile(x + 6, y + 8)):
                if (self._mg20_rng() & 0x07) == 0:
                    self._mgs("mg.c6f", 0)
                    self._mgs("mg.c70", 0)
                old_e = c6e
                self._mgs("mg.c6b", (self._mgv("mg.c6b", 0) - old_e) & 0xFF)
                # 895F: LDA $6E; EOR #$FF; CLC; ADC #1; CLC; ADC #1 -> (1 - old) & 0xFF
                self._mgs("mg.c6e", (1 - old_e) & 0xFF)
        else:
            # 88E4: moving up: check top corners y-8 at x-6/x+6
            if (self._mg21_b9_tile(x - 6, y - 8) or self._mg21_b9_tile(x + 6, y - 8)):
                if (self._mg20_rng() & 0x07) == 0:
                    self._mgs("mg.c6f", 0)
                    self._mgs("mg.c70", 0)
                self._mgs("mg.c6b", (self._mgv("mg.c6b", 0) - c6e) & 0xFF)
                self._mgs("mg.c6e", 0)

    def _mg21_b9_8710(self) -> None:
        """$8710 enemy-player overlap check -> $8732 damage."""
        if (self._mgv("mg.c69", 0) & 0xFF) == 0:
            return
        if (self._mgv("player.mode", 0) & 0xFF) != 0:
            return
        sx = self._mgv("player.screen_x", 0) & 0xFF
        sy = self._mgv("player.screen_y", 0) & 0xFF
        x = self._mgv("mg.c6a", 0) & 0xFF
        y = self._mgv("mg.c6b", 0) & 0xFF
        dx = (x - sx) & 0xFF
        if not (dx < 0x08 or dx >= 0xF8):
            return
        dy = (y - sy) & 0xFF
        if not (dy >= 0xEC or dy < 0x08):
            return
        self._mg21_b9_damage()
        # remaining $8732 tail
        if (self._mgv("scroll.map_col", 0) & 0xFF) == 0x96:
            return
        self._mgs("mg.c66", 0x16)
        self._mgs("mg.c65", 0x32)
        self._mg20_sfx(0x0E)
        val = (self._mgv("mg.res_9b", 0) + 0x10) & 0xFF
        if val >= 0xC0:
            self._mgs("player.mode", 1)
            self._mg20_sfx(0x0E)
            val = 0xC0
        self._mgs("mg.res_9b", val)

    def _mg21_b9_8981(self) -> None:
        """$8981 drawing routine RNG/state side effects (visibles skipped)."""
        if (self._mgv("scroll.map_col", 0) & 0xFF) >= 0x72:
            return
        if (self._mgv("mg.c68", 0) & 0xFF) == 0:
            if (self._mg20_rng() & 0x3F) == 0:
                self._mgs("mg.c68", (self._mgv("mg.c68", 0) + 1) & 0x0F)
        else:
            self._mgs("mg.c68", (self._mgv("mg.c68", 0) + 1) & 0x0F)
        # $89BF random draw selector call (state side effect only)
        self._mg20_rng()

    def _mg21_bank9_f004_return(self) -> None:
        """$83B8-$841D: D365 life decrement, respawn or lives=$FF return."""
        st = self._mg21_state()
        b9 = st.get("bank9", {})
        lives = (self._mgv("player.life_count", 0) - 1) & 0xFF
        self._mgs("player.life_count", lives)
        # restore $60-$87 snapshot saved before F004 ($83AA copy to $04E5)
        snap = b9.get("f004_snap") or {}
        for vid, val in snap.items():
            self._mgs(vid, val)
        if lives == 0xFF:
            self._mgs("mg.active", 0)
            self._mgs("mg.bank", 0)
            self._mgs("mg.phase", 0)
            self._emit({"type": "emit", "event": "minigame.result",
                        "values": {"bank": 9, "entry": self._mgv("mg.entry", 0),
                                   "result": 0xFF, "ticks": self.get("mg.ticks")}})
            self._mg21_schedule_result(9, self._mgv("mg.entry", 0), 0xFF)
            st["f004"] = None
            return
        # restore saved $0F (scroll fine) and respawn state
        self._mgs("mg.c0f", b9.get("f004_fine", self._mgv("mg.c0f", 0)))
        for vid, val in (("mg.c69", 0), ("mg.res_9b", 0), ("player.b5", 0),
                         ("player.mode", 0), ("fall.counter", 0)):
            self._mgs(vid, val)
        self._mgs("player.anim_state", 0)
        self._mgs("player.anim_desired", 0)
        self._mgs("player.anim_index", 0)
        self._mg21_anim_apply(0)
        self._mg20_sfx(0x08)
        st["f004"] = None
        b9["phase"] = "play"
        self._emit({"type": "emit", "event": "minigame.bank9.respawn",
                    "values": {"lives": lives, "screen_x": self._mgv("player.screen_x", 0),
                               "screen_y": self._mgv("player.screen_y", 0)}})

    def _mg21_tick_bank9(self, cfg: dict[str, Any]) -> int | None:
        st = self._mg21_state()
        b9 = st.setdefault("bank9", {})
        phase = b9.get("phase", "init")
        ticks = self.get("mg.ticks") & 0xFFFF
        if phase == "init":
            if ticks >= 10:
                self._mg21_bank9_apply_init()
                b9["phase"] = "post_init"
                b9["prelude_left"] = 60
            return None
        if phase == "post_init":
            b9["prelude_budget"] = 29000
            b9["prelude_started"] = False
            b9["phase"] = "prelude"
            return None
        if phase == "prelude":
            # $80DB unsynchronized 60-iteration loop; ~6.8 calls per 60 Hz
            # frame.  CPU_TIMING_APPROX: 4254 cycles/iteration, 29780 cycles/frame
            # with a 29000-cycle first-frame budget (NMI entry overhead).
            if not b9.get("prelude_started"):
                b9["prelude_started"] = True
                b9["prelude_budget"] = 29000
                self._mgs("mg.c87", 0x3C)
            else:
                b9["prelude_budget"] = b9.get("prelude_budget", 29000) + 29780
            n_iter = min(int(b9.get("prelude_budget", 29000)) // 4254, int(b9.get("prelude_left", 0)))
            b9["prelude_budget"] = int(b9.get("prelude_budget", 29000)) - n_iter * 4254
            for _ in range(n_iter):
                self._mgs("input_raw", 0)
                self._mg21_b9_8a7d()
                c87 = (self._mgv("mg.c87", 0) - 1) & 0xFF
                self._mgs("mg.c87", c87)
                b9["prelude_left"] -= 1
            if b9["prelude_left"] <= 0:
                self._mgs("mg.c87", 0)
                self._mg20_sfx(0x08)
                b9["phase"] = "post_prelude"
                b9["post_left"] = 2
            return None
        if phase == "post_prelude":
            b9["post_left"] = b9.get("post_left", 2) - 1
            if b9["post_left"] <= 0:
                self._mg21_anim_request(0x02)
                self._mgs("mg.c3d6", 1)
                b9["phase"] = "title_walk"
            return None
        if phase == "title_walk":
            # $811C-$816F: walk right until screen_x=$9E, then anim $10 -> $11
            a2 = self._mgv("player.screen_x", 0) & 0xFF
            if a2 != 0x9E:
                self._mgs("player.screen_x", (a2 + 1) & 0xFF)
            else:
                if (self._mgv("player.anim_state", 0) & 0xFF) == 0x02:
                    self._mg21_anim_request(0x10)
            self._mg21_anim_step()
            if (self._mgv("player.anim_state", 0) & 0xFF) == 0x11:
                self._mgs("mg.c72", 0x08)
                self._mgs("mg.c73", 0x9E)
                self._mgs("frame", 0x01)
                b9["phase"] = "title_transition"
            return None
        if phase == "title_transition":
            # $817D-$81EC
            sy = self._mgv("player.screen_y", 0) & 0xFF
            if sy < 0xD8:
                self._mgs("player.screen_y", (sy + 0x08) & 0xFF)
            if (self.get("frame") & 0x03) == 0:
                self._mgs("mg.c73", (self._mgv("mg.c73", 0) + 1) & 0xFF)
            c72 = self._mgv("mg.c72", 0) & 0xFF
            if c72 != 0xFC:
                self._mgs("scroll.pending", c72)
                self._mg21_cda4()
                if ((self._mgv("scroll.map_col", 0) & 0xFF) < 0x73
                        and (self.get("frame") & 0x07) == 0):
                    self._mgs("mg.c72", (c72 - 1) & 0xFF)
                    c72 = self._mgv("mg.c72", 0) & 0xFF
            self._mg21_anim_step()
            self._mg21_b9_8981()   # $81DF JSR $8981 in the title transition loop
            if c72 == 0xFC:
                # $81EE-$81F1: burst setup tick; scroll burst/enemy init next tick
                self._mgs("mg.c72", 0x98)
                b9["phase"] = "transition_burst"
            return None
        if phase == "transition_burst":
            # $81F2-$822F: $5B=$FA scroll burst + enemy/ready init
            self._mgs("scroll.pending", 0xFA)
            self._mg21_cda4()
            self._mg21_anim_step()   # $8210 JSR $8D0E -> D12E
            self._mg21_b9_8981()     # $8D0E tail -> $8981
            self._mgs("mg.c6a", 0x32)
            self._mgs("mg.c6b", 0x96)
            self._mgs("mg.c6f", 0)
            self._mgs("mg.c70", 0)
            self._mgs("mg.c6e", 0)
            self._mgs("mg.c6d", 0)
            self._mgs("mg.c69", 1)
            self._mgs("mg.c87", 0xFF)
            b9["phase"] = "ready"
            return None
        if phase == "ready":
            # $8230-$8293: 255-frame ready overlay; enemy approaches
            c87 = self._mgv("mg.c87", 0) & 0xFF
            self._mg21_b9_8981()    # $824B JSR $8D1C tail-calls $8981 (no D12E in ready loop)
            if (self._mgv("mg.c6a", 0) & 0xFF) != 0x46:
                self._mgs("mg.c6d", 1)
            elif c87 >= 0x46:
                self._mgs("mg.c6d", 0)
            else:
                self._mgs("mg.c6d", 1)
            self._mg21_b9_877b()
            c87 = (c87 - 1) & 0xFF
            self._mgs("mg.c87", c87)
            if c87 == 0:
                b9["phase"] = "pre_play"
            return None
        if phase == "pre_play":
            # $82A3-$831A final scroll/transition until map_col=$96 and fine=$10
            if (self._mgv("mg.c69", 0) & 0xFF) != 0:
                self._mgs("mg.c6b", (self._mgv("mg.c6b", 0) - 4) & 0xFF)
                self._mg21_b9_877b()
            mc = self._mgv("scroll.map_col", 0) & 0xFF
            fine = self._mgv("mg.c0f", 0) & 0xFF
            dec_pending = False
            if mc == 0x94:
                if fine < 0xC6:
                    self._mgs("scroll.pending", 0xFC)
                    dec_pending = True
                else:
                    dec_pending = False
            elif mc == 0x95:
                dec_pending = False
            elif mc == 0x96:
                dec_pending = False
            else:
                self._mgs("scroll.pending", 0xFC)
                dec_pending = True
            if mc in (0x94, 0x95, 0x96) and not dec_pending:
                if fine == 0x10:
                    if mc == 0x96:
                        b9["phase"] = "play"
                        return None
                else:
                    self._mgs("player.screen_y", (self._mgv("player.screen_y", 0) - 1) & 0xFF)
                    self._mgs("scroll.pending", 0xFF)
                    dec_pending = True
            if dec_pending:
                c72 = self._mgv("mg.c72", 0) & 0xFF
                if c72 >= 0xE6 or c72 < 0xDC:
                    self._mgs("mg.c72", (c72 - 4) & 0xFF)
                self._mg21_cda4()
            # $8304: JSR $8D0E draws player/HUD (D12E + $8981 tail) each tick.
            self._mg21_anim_step()
            self._mg21_b9_8981()
            # $830A-$831A: if map_col==$96, sync world_x from screen_x or enter
            # the gameplay main loop when fine scroll reaches $10.
            if (self._mgv("scroll.map_col", 0) & 0xFF) == 0x96:
                if (self._mgv("mg.c0f", 0) & 0xFF) == 0x10:
                    self._mgs("player.world_x", self._mgv("player.screen_x", 0))
                    self._mgs("player.world_x_prev", self._mgv("player.screen_x", 0))
                    b9["phase"] = "play"
                else:
                    self._mgs("player.world_x", self._mgv("player.screen_x", 0))
            return None
        # ---------------- main gameplay loop ($831D-$85D8) ------------
        frame = self.get("frame") & 0xFF
        # $8334: scroll delta spawn cadence
        c67 = self._mgv("mg.c67", 0) & 0xFF
        if c67 != 0 and (c67 & 0x80) == 0 and (frame & 0x07) == 0:
            pass  # D3F4 score/sprite draw (presentation side effect)
        # $8347 goal check
        if ((self._mgv("scroll.map_col", 0) & 0xFF) == 0x96
                and (self._mgv("player.screen_x", 0) & 0xFF) < 0x1E):
            val = (self._mgv("mg.res_9b", 0) >> 1) & 0x7F
            self._mgs("meter.value", val)
            self._mgs("meter.display", val)
            self._emit({"type": "emit", "event": "minigame.bank9.goal",
                        "values": {"meter": val}})
            return val
        # $835E: player update + hazards ($860C only on object/alternate maps)
        self._mg21_b9_8a7d()
        if ((self._mgv("mg.c74", 0) & 0xFF) != 0
                or (self._mgv("scroll.map_col", 0) & 0xFF) in (0x6C, 0x6D)):
            if (frame & 1) == 0:
                self._mg21_b9_860c()
                self._mg21_b9_8981()
            else:
                self._mg21_b9_8981()
                self._mg21_b9_860c()
        else:
            self._mg21_b9_8981()
        self._mg21_b9_877b()
        self._mg21_b9_8710()
        # $8390-$83A6: death counter when anim_state==7
        if (self._mgv("player.mode", 0) & 0xFF) != 0 and (self._mgv("player.anim_state", 0) & 0xFF) == 7:
            mode = (self._mgv("player.mode", 0) + 1) & 0xFF
            self._mgs("player.mode", mode)
            if mode == 0x80:
                # $83AA snapshot $60-$87 -> $04E5, then shared F004
                snap = {f"mg.c{a:02x}": self._mgv(f"mg.c{a:02x}", 0) for a in range(0x60, 0x88)
                        if f"mg.c{a:02x}" in self.var_defs}
                b9["f004_snap"] = snap
                b9["f004_fine"] = self._mgv("mg.c0f", 0)
                self._mgs("player.mode", 0)
                self._mg21_f004_begin(9, src="bank9_death")
                return None
        # $8420 HUD/hit timers
        if (self._mgv("scroll.map_col", 0) & 0xFF) == 0x96:
            self._mgs("mg.c66", 0)
        c65 = self._mgv("mg.c65", 0) & 0xFF
        if c65 != 0:
            self._mgs("mg.c65", (c65 - 1) & 0xFF)
            self._mgs("player.b5", 6)
            self._mgs("mg.c6f", 0x14)
        else:
            self._mgs("player.b5", 8 if (self._mgv("mg.res_9b", 0) & 0xFF) >= 0xAA else 0)
        # sprite palette animation at frame&$0F==0 skipped (presentation)
        mc = self._mgv("scroll.map_col", 0) & 0xFF
        if mc < 0x6E and (self._mgv("mg.c77", 0) & 0xFF) == 0 and (self._mgv("player.screen_x", 0) & 0xFF) < 0x46:
            self._mg21_b9_damage()
        if (mc == 0x6B and (self._mgv("player.grounded", 0) & 0xFF) != 0
                and (self._mgv("player.screen_x", 0) & 0xFF) < 0x40):
            # $849A-$85D3 exit/ending transition (scripted); begin leaving loop
            b9["phase"] = "ending"
            b9["ending_left"] = 0x50
            return None
        return None

    # -- bank 10 v0.21 literal death/ending + shared F004 ($822A-$8398) ---
    def _mg21_init_bank10(self, cfg: dict[str, Any]) -> None:
        st = self._mg21_state()
        b10 = {"phase": "main"}
        st["bank10"] = b10
        self._mgs("mg.phase", 0)

    def _mg21_tick_bank10(self, cfg: dict[str, Any]) -> int | None:
        st = self._mg21_state()
        b10 = st.setdefault("bank10", {"phase": "main"})
        phase = b10.get("phase", "main")
        frame = self.get("frame") & 0xFF
        if phase == "death":
            # $822A-$82A7 death sequence loop
            sy = self._mgv("player.screen_y", 0) & 0xFF
            if sy != 0x8F:
                sy = (sy + 1) & 0xFF
            # A = -(($48 & $1F) >> 4) added to A3
            if (frame & 0x1F) >= 0x10:
                sy = (sy - 1) & 0xFF
            self._mgs("player.screen_y", sy)
            if (frame & 1) == 0:
                a2 = self._mgv("player.screen_x", 0) & 0xFF
                if a2 != 0x84:
                    if a2 > 0x84:
                        a2 = (a2 - 1) & 0xFF
                    else:
                        a2 = (a2 + 1) & 0xFF
                self._mgs("player.screen_x", a2)
            self._mgs("scroll.pending", 0x02)
            self._mg21_cda4()
            self._mg21_anim_step()
            c87 = self._mgv("mg.c87", 0) & 0xFF
            if c87 == 0:
                c87 = 0xB4
            c87 = (c87 - 1) & 0xFF
            self._mgs("mg.c87", c87)
            if c87 == 0:
                b10["phase"] = "f004"
                self._mg21_f004_begin(10, src="bank10_death")
            return None
        if phase == "ending":
            # $82C9-$8398 ending state machine
            a5 = self._mgv("player.anim_state", 0) & 0xFF
            sx = self._mgv("player.screen_x", 0) & 0xFF
            sy = self._mgv("player.screen_y", 0) & 0xFF
            if a5 == 0:
                if sy < 0x6C:
                    self._mgs("player.screen_y", (sy + 1) & 0xFF)
            elif a5 == 5:
                c2c = self._mgv("mg.c2c", 0) & 0xFF
                if (self._mgv("scroll.boundary", 0) & 0xFF) == 0:
                    self._mgs("player.screen_y", (sy - c2c) & 0xFF)
                else:
                    self._mgs("scroll.pending", ((self._mgv("scroll.pending", 0) & 0xFF) + c2c) & 0xFF)
                if (frame & 3) != 0:
                    self._mgs("player.screen_x", (sx + 1) & 0xFF)
                if (frame & 7) == 0:
                    c2c = self._mgv("mg.c2c", 0) & 0xFF
                    if c2c == 0xFE and (self._mgv("player.screen_y", 0) & 0xFF) >= 0x60:
                        self._mgs("mg.c87", 0x64)
                        self._mgs("scroll.pending", 0)
                        self._mgs("player.b5", 0)
                        self._mg21_anim_request(0)
                    self._mgs("mg.c2c", (c2c - 1) & 0xFF)
            elif a5 == 2:
                if sx != 0xC4:
                    sx = (sx + 1) & 0xFF
                    self._mgs("player.screen_x", sx)
                self._mgs("scroll.pending", 0)
                fine = self._mgv("mg.c0f", 0) & 0xFF
                if fine != 0x30:
                    self._mgs("scroll.pending", 1 if fine > 0x30 else 0xFF)
                if (self._mgv("scroll.pending", 0) & 0xFF) == 0 and sx == 0xC4:
                    self._mg21_anim_request(5)
                    self._mgs("mg.c2c", 0x03)
            # $8357 fallthrough for a5==5 after state change (handled next tick if D0C8(5))
            if (self._mgv("player.anim_state", 0) & 0xFF) == 5 and a5 == 2:
                c2c = self._mgv("mg.c2c", 0) & 0xFF
                sy2 = self._mgv("player.screen_y", 0) & 0xFF
                if (self._mgv("scroll.boundary", 0) & 0xFF) == 0:
                    self._mgs("player.screen_y", (sy2 - c2c) & 0xFF)
                else:
                    self._mgs("scroll.pending", ((self._mgv("scroll.pending", 0) & 0xFF) + c2c) & 0xFF)
                if (frame & 3) != 0:
                    self._mgs("player.screen_x", ((self._mgv("player.screen_x", 0) & 0xFF) + 1) & 0xFF)
                if (frame & 7) == 0:
                    if c2c == 0xFE and (self._mgv("player.screen_y", 0) & 0xFF) >= 0x60:
                        self._mgs("mg.c87", 0x64)
                        self._mgs("scroll.pending", 0)
                        self._mgs("player.b5", 0)
                        self._mg21_anim_request(0)
                    self._mgs("mg.c2c", (c2c - 1) & 0xFF)
            self._mg21_cda4()
            self._mg21_anim_step()
            c87 = self._mgv("mg.c87", 0) & 0xFF
            if c87 != 0x65:
                c87 = (c87 - 1) & 0xFF
                self._mgs("mg.c87", c87)
                if c87 == 0:
                    self._emit({"type": "emit", "event": "minigame.bank10.ending_end", "values": {}})
                    self._mgs("mg.phase", 0)
                    return 1
            return None
        # main gameplay loop periodic checks ($8219 / $82AA / $839B)
        if (self._mgv("mg.res_9b", 0) & 0xFF) == 0:
            # $8220 death start
            self._mg21_anim_request(8)
            self._mgs("audio.current_song", 0x0E)
            self._emit({"type": "music", "event": "music.request", "music_id": 0x0E, "resource": None})
            self._mgs("scroll.pending", 0x02)
            self._mgs("mg.res_9b", 0)
            self._mgs("mg.c87", 0)
            b10["phase"] = "death"
            self._emit({"type": "emit", "event": "minigame.bank10.death_start", "values": {}})
            return self._mg21_tick_bank10(cfg)
        if ((self._mgv("scroll.map_col", 0) & 0xFF) == 0x07
                and (self._mgv("player.screen_x", 0) & 0xFF) >= 0xB4):
            # $82BC-$82C8 ending start
            self._mg21_anim_request(2)
            self._mgs("frame", 0x00)
            self._mgs("mg.c87", 0x65)
            self._mgs("mg.c2c", 0x00)
            b10["phase"] = "ending"
            self._emit({"type": "emit", "event": "minigame.bank10.ending_start", "values": {}})
            return self._mg21_tick_bank10(cfg)
        # $839B-$8502 gameplay body (stateful subset literal)
        frame = self.get("frame") & 0xFF
        if (frame & 0x3F) in (0x00, 0x14, 0x28):
            self._mgs("mg.res_9b", (self._mgv("mg.res_9b", 0) - 1) & 0xFF)
            self._mg20_sfx(0x0E)
        if (frame & 0x0F) == 0:
            if (self._mgv("scroll.pending", 0) & 0xFF) != (self._mgv("mg.c60", 0) & 0xFF):
                self._mgs("scroll.pending", (self._mgv("scroll.pending", 0) - 1) & 0xFF)
        raw = self._mg_raw()
        if (raw & 0x03) == 0:
            self._mgs("player.anim_desired", 0)
        if raw & 0x01:
            if (self._mgv("player.anim_state", 0) & 0xFF) != 2:
                self._mg21_anim_request(2)
            sx = self._mgv("player.screen_x", 0) & 0xFF
            mc = self._mgv("scroll.map_col", 0) & 0xFF
            if not (mc >= 0x32 and sx >= 0xC0):
                self._mgs("player.screen_x", (sx + 1) & 0xFF)
        if raw & 0x02:
            if (self._mgv("player.anim_state", 0) & 0xFF) != 1:
                self._mg21_anim_request(1)
            sx = self._mgv("player.screen_x", 0) & 0xFF
            mc = self._mgv("scroll.map_col", 0) & 0xFF
            if not (mc >= 0x32 and sx < 0x2C):
                self._mgs("player.screen_x", (sx - 1) & 0xFF)
        if raw & 0x80:
            if (self._mgv("mg.c46", 0) & 0xFF) == 0:
                if (self._mgv("scroll.pending", 0) & 0xFF) >= 0xC8 and (frame & 0x0F) == 0:
                    self._mgs("scroll.pending", (self._mgv("scroll.pending", 0) + 1) & 0xFF)
                    self._mgs("mg.c46", 1)
                elif (self._mgv("scroll.pending", 0) & 0xFF) < 0xC8:
                    self._mgs("mg.c46", 0)
        else:
            self._mgs("mg.c46", 0)
        if 2 <= (self._mgv("scroll.pending", 0) & 0xFF) <= 0xF7 and (frame & 0x03) == 0:
            self._mg_score_tick(1, 4)
        self._mg21_anim_step()
        return None

    def _mg21_bank14_f004_return(self) -> None:
        """$826F-$8285: $D365 life decrement after F004; $FF -> result 0, else respawn."""
        st = self._mg21_state()
        b14 = st.setdefault("bank14", {})
        lives = (self._mgv("player.life_count", 0) - 1) & 0xFF
        self._mgs("player.life_count", lives)
        st["f004"] = None
        if lives == 0xFF:
            self._emit({"type": "emit", "event": "minigame.bank14.life_lost",
                        "values": {"lives": lives}})
            self._mg_finish(0)
            return
        self._emit({"type": "emit", "event": "minigame.bank14.respawn",
                    "values": {"lives": lives}})
        self._mgs("mg.c8a", 0x64)
        self._mgs("mg.phase", 3)
        self._mgs("player.screen_x", 0x90)
        b14["phase"] = "phase0"

    # ---------------- Phase 48-51 (v0.22.0) additions -------------------
    # Literal ROM ports for bank 11 (archery) target/projectile/AI subsystems,
    # plus shared RAM-cell accessors used by the v0.22 mini-game ports.
    def _mg22_ram_map(self) -> dict[int, str]:
        m = getattr(self, "_mg22_ramcache", None)
        if m is None:
            m = {}
            for vid, vd in self.var_defs.items():
                r = vd.get("ram_address")
                if isinstance(r, str) and r.startswith("$"):
                    try:
                        a = int(r[1:], 16)
                    except ValueError:
                        continue
                    if a < 0x800 and a not in m:
                        m[a] = vid
            self._mg22_ramcache = m
        return m

    def _cget(self, addr: int) -> int:
        addr &= 0xFFFF
        vid = self._mg22_ram_map().get(addr)
        if vid is not None:
            return self.get(vid) & 0xFF
        st = self._mg21_state()
        return int((st.get("cell_scratch") or {}).get(addr, 0)) & 0xFF

    def _cset(self, addr: int, value: int) -> None:
        addr &= 0xFFFF
        value &= 0xFF
        vid = self._mg22_ram_map().get(addr)
        if vid is not None:
            self.set(vid, value)
            return
        st = self._mg21_state()
        sc = st.get("cell_scratch")
        if sc is None:
            sc = {}
            st["cell_scratch"] = sc
        sc[addr] = value

    def _mg22_b11_rom(self, addr: int) -> int:
        tab = self._mg20_tab("table.mg_bank11_romdata")
        off = (addr & 0xFFFF) - 0x8000
        return tab[off] if 0 <= off < len(tab) else 0

    def _mg22_b11_ptr(self, idx: int) -> int:
        idx &= 0xFF
        lo = self._mg22_b11_rom(0x8AB9 + 2 * idx)
        hi = self._mg22_b11_rom(0x8ABA + 2 * idx)
        return lo | (hi << 8)

    def _mg22_b11_rand(self) -> int:
        return self._mg20_rng() & 0xFF

    def _mg22_init_bank11(self, cfg: dict[str, Any]) -> None:
        st = self._mg21_state()
        st["cell_scratch"] = {}
        b11 = {"phase": "intro"}
        st["bank11"] = b11
        # $8001-$8119 entry state (after loader and $8782 room scratch clear).
        for a in (0x0517, 0x051E, 0x0525, 0x052C, 0x0533, 0x0534, 0x0538,
                  0x0539, 0x053D, 0x053E):
            self._cset(a, 0)
        for a, v in (
            (0x0011, 0), (0x000F, 0xEE), (0x0049, 0), (0x0065, 0),
            (0x0083, 0), (0x0063, 0), (0x0064, 0), (0x006C, 0), (0x006D, 0),
            (0x006E, 0), (0x0081, 0), (0x0089, 0), (0x008A, 0),
            (0x053A, 0x01), (0x053B, 0x02), (0x053C, 0x00),
            (0x00A2, 0x98), (0x00A3, 0xC4), (0x0061, 0x80), (0x0062, 0xD8),
            (0x0537, 0x04), (0x0060, 0x36),
        ):
            self._cset(a, v)
        # $053F already holds the stub argument (mg.arg).  Alternate mode ($053F==2)
        # jumps directly to $905B before the intro loop.
        if (self._cget(0x053F) & 0xFF) == 2:
            self._cset(0x0061, 0xE1)
            self._cset(0x0062, 0x82)
            self._cset(0x0060, 0xFF)
            b11["phase"] = "alt"

    # -- bank 11: $9227-$93C3 player input / velocity / integration -----
    def _mg22_b11_9227(self) -> None:
        if self._cget(0x053E) != 0 or self._cget(0x0539) != 0:
            return
        raw = self._cget(0x000D)
        if raw & 0x40:  # B held: rise/duck, zero velocities
            sy = self._cget(0x00A3)
            if sy < 0xC4:
                self._cset(0x00A3, (sy + 3) & 0xFF)
            self._cset(0x0063, 0)
            self._cset(0x0064, 0)
            return
        sy = self._cget(0x00A3)
        if sy != 0xAC:
            self._cset(0x00A3, (sy - 1) & 0xFF)
            return
        if raw & 0x80:  # A held: fire once on the $AC surface
            if self._cget(0x0078) == 0:
                self._cset(0x0078, 1)
                if raw & 0x40:
                    self._cset(0x0078, 0)
                else:
                    self._mg20_sfx(8)
                    self._mg22_b11_9189()
            # else: latch stays set, no auto-repeat
        else:
            self._cset(0x0078, 0)
        frame = self._cget(0x0048)
        raw = self._cget(0x000D)
        vx = self._cget(0x0063)
        vy = self._cget(0x0064)
        if (frame & 0x03) != 0:
            if raw & 0x02 and vx != 0xF4:
                vx = (vx - 1) & 0xFF
            if raw & 0x01 and vx != 0x0C:
                vx = (vx + 1) & 0xFF
            if raw & 0x08 and vy != 0xF4:
                vy = (vy - 1) & 0xFF
            if raw & 0x04 and vy != 0x0C:
                vy = (vy + 1) & 0xFF
        if (frame & 0x01) == 0:
            if (raw & 0x03) == 0 and vx != 0:
                vx = (vx + 1) & 0xFF if vx >= 0x80 else (vx - 1) & 0xFF
            if (raw & 0x0C) == 0 and vy != 0:
                vy = (vy + 1) & 0xFF if vy >= 0x80 else (vy - 1) & 0xFF
        table = self._mg_bank11_motion_table()
        if vx != 0:
            if vx >= 0x80:
                mag = (~vx + 1) & 0xFF
                idx = ((mag << 2) + (frame & 3)) & 0xFF
                delta = table[idx] if idx < len(table) else 0
                px = (self._cget(0x0061) - delta) & 0xFF
                self._cset(0x0061, px)
                if px < 0x0C:
                    self._cset(0x0061, 0x0C)
                    nv = (((~vx + 1) & 0xFF) - 2) & 0xFF
                    vx = nv if nv < 0x80 else 0
            else:
                idx = ((vx << 2) + (frame & 3)) & 0xFF
                delta = table[idx] if idx < len(table) else 0
                px = (self._cget(0x0061) + delta) & 0xFF
                self._cset(0x0061, px)
                if px >= 0xF4:
                    self._cset(0x0061, 0xF4)
                    nv = (((~vx + 1) & 0xFF) + 2) & 0xFF
                    vx = nv if nv >= 0x80 else 0
        if vy != 0:
            if vy >= 0x80:
                mag = (~vy + 1) & 0xFF
                idx = ((mag << 2) + (frame & 3)) & 0xFF
                delta = table[idx] if idx < len(table) else 0
                py = (self._cget(0x0062) - delta) & 0xFF
                self._cset(0x0062, py)
                if py < 0x08:
                    self._cset(0x0062, 0x08)
                    nv = (((~vy + 1) & 0xFF) - 2) & 0xFF
                    vy = nv if nv < 0x80 else 0
            else:
                idx = ((vy << 2) + (frame & 3)) & 0xFF
                delta = table[idx] if idx < len(table) else 0
                py = (self._cget(0x0062) + delta) & 0xFF
                self._cset(0x0062, py)
                if py >= 0xAA:
                    self._cset(0x0062, 0xAA)
                    nv = (((~vy + 1) & 0xFF) + 2) & 0xFF
                    vy = nv if nv >= 0x80 else 0
        self._cset(0x0063, vx)
        self._cset(0x0064, vy)

    # -- bank 11 projectile entity slots ($9189/$91E9/$8DE9/$8E65/$8F26)
    def _mg22_b11_91e9(self) -> None:
        self._cset(0x0079, self._cget(0x00A2))
        a = (self._cget(0x00A3) - self._cget(0x0062)) & 0xFF
        a = (a >> 3) & 0xFF
        a = (a + self._cget(0x00A3) + 8) & 0xFF
        self._cset(0x007A, a)
        x = self._cget(0x0061)
        if 0x60 <= x < 0xA0:
            tile = 0x09
        elif x < 0x60:
            if x >= 0x30:
                tile = 0x0E
            else:
                tile = 0x0E if self._cget(0x0062) < 0x50 else 0x13
        else:  # x >= 0xA0
            if x >= 0xD0:
                tile = 0x0E if self._cget(0x0062) < 0x50 else 0x13
            else:
                tile = 0x0E
        self._cset(0x007B, tile)

    def _mg22_b11_9189(self) -> None:
        if self._cget(0x006C) != 0:
            return
        self._cset(0x006C, 0x19)
        self._cset(0x006F, self._cget(0x0061))
        self._cset(0x0070, self._cget(0x0062))
        self._mg22_b11_91e9()
        self._cset(0x0066, self._cget(0x0079))
        self._cset(0x0067, self._cget(0x007A))
        self._cset(0x0075, self._cget(0x007B))
        self._emit({"type": "emit", "event": "minigame.bank11.projectile_spawn",
                    "values": {"x": self._cget(0x0066), "y": self._cget(0x0067),
                               "tile": self._cget(0x0075)}})

    def _mg22_b11_8d30(self) -> None:
        self._cset(0x0089, 0x32)
        v = ((self._mg22_b11_rand() & 1) + (self._mg22_b11_rand() & 1)) & 0xFF
        if self._cget(0x0087) >= 0x80:
            v = (~v + 1) & 0xFF
        self._cset(0x008A, v)

    def _mg22_b11_8f26(self) -> None:
        # (active, direction mirror, x, y) in ROM check order.
        slots = ((0x0517, 0x051D, 0x0518, 0x0519),
                 (0x051E, 0x0524, 0x051F, 0x0520),
                 (0x0525, 0x052B, 0x0526, 0x0527),
                 (0x052C, 0x0532, 0x052D, 0x052E))
        px = self._cget(0x007C)
        py = self._cget(0x007D)
        for act, dirm, sx_a, sy_a in slots:
            act_v = self._cget(act)
            if act_v == 0 or act_v >= 0xC8 or self._cget(dirm) != 0x09:
                continue
            dx = (px - self._cget(sx_a)) & 0xFF
            dy = (py - self._cget(sy_a)) & 0xFF
            if not (dx < 0x0A or dx >= 0xF6):
                continue
            if not (dy < 0x0E or dy >= 0xF2):
                continue
            self._cset(act, 0xC8)
            # $9011: D3F4(A=2,Y=3) decimal score +2 then $8F5A
            self._mg22_b11_9011()
            if self._cget(0x0537) != 0:
                self._cset(0x0537, (self._cget(0x0537) - 1) & 0xFF)
                self._mg20_sfx(4)
            self._emit({"type": "emit", "event": "minigame.bank11.target_hit",
                        "values": {"slot": act, "x": self._cget(sx_a), "y": self._cget(sy_a),
                                   "remaining": self._cget(0x0537)}})
            return

    def _mg22_b11_9011(self) -> None:
        # D3F4(A=2,Y=3): +2 points (units digit is Y=3).
        self._mg_score_tick(2, 4)

    def _mg22_b11_8e65(self) -> None:
        b = self._cget(0x007B)
        if b >= 0x64:
            a = (b - 1) & 0xFF
            if a == 0x64:
                self._cset(0x007B, 0)
                return
            self._cset(0x007B, a)
            self._cset(0x007D, (self._cget(0x007D) + 2) & 0xFF)
            x = 0x0E if (self._mg22_b11_rand() & 1) else 0x09
            self._cset(0x007E, x)
            return
        # homing movement toward ($79,$7A) at 1/$7B per axis
        tx = self._cget(0x0079)
        cx = self._cget(0x007C)
        d35 = 0
        if tx >= 0x80:
            d32 = (tx - cx) & 0xFF
            while d32 >= b:
                d32 = (d32 - b) & 0xFF
                d35 = (d35 + 1) & 0xFF
        else:
            d32 = (cx - tx) & 0xFF
            while d32 >= b:
                d32 = (d32 - b) & 0xFF
                d35 = (d35 - 1) & 0xFF
        cx = (cx + d35) & 0xFF
        self._cset(0x007C, cx)
        cy = self._cget(0x007D)
        ty = self._cget(0x007A)
        d35 = 0
        d32 = (cy - ty) & 0xFF
        while d32 >= b:
            d32 = (d32 - b) & 0xFF
            d35 = (d35 - 1) & 0xFF
        cy = (cy + d35) & 0xFF
        self._cset(0x007D, cy)
        b = (b - 1) & 0xFF
        self._cset(0x007B, b)
        if b == 0:
            self._mg22_b11_8f26()
            cy = self._cget(0x007D)
            if cy >= 0x90 or cy < 0x38:
                return
            # $8EFF -> $8E6B with A=$73: dec to $72, y+=2, random tile, draw
            self._cset(0x007B, 0x72)
            self._cset(0x007D, (cy + 2) & 0xFF)
            x = 0x0E if (self._mg22_b11_rand() & 1) else 0x09
            self._cset(0x007E, x)

    def _mg22_b11_8de9(self) -> None:
        slots = ((0x006C, 0x006F, 0x0070, 0x0066, 0x0067, 0x0075),
                 (0x006D, 0x0071, 0x0072, 0x0068, 0x0069, 0x0076),
                 (0x006E, 0x0073, 0x0074, 0x006A, 0x006B, 0x0077))
        for tmr, tx, ty, cx, cy, tile in slots:
            if self._cget(tmr) == 0:
                continue
            self._cset(0x007B, self._cget(tmr))
            self._cset(0x0079, self._cget(tx))
            self._cset(0x007A, self._cget(ty))
            self._cset(0x007C, self._cget(cx))
            self._cset(0x007D, self._cget(cy))
            self._cset(0x007E, self._cget(tile))
            self._mg22_b11_8e65()
            self._cset(cx, self._cget(0x007C))
            self._cset(cy, self._cget(0x007D))
            self._cset(tmr, self._cget(0x007B))

    # -- bank 11 hazard spawners/motion ($8CE0/$8D59/$8D1A/$8BCC/$8C58)
    def _mg22_b11_8d59(self) -> None:
        if self._cget(0x0081) != 0:
            return
        if (self._mg22_b11_rand() & 1) == 0:
            return
        c32 = self._mg22_b11_rand()
        s = self._cget(0x0537)
        if s < 3:
            if (c32 & 0x3F) != 0:
                return
        elif s == 4:
            if (c32 & 0x7F) != 0:
                return
        elif s == 5 or s == 6:
            if c32 != 0:
                return
        else:
            return
        if self._cget(0x0537) == 0:
            return
        self._cset(0x0081, 0x32)
        idx = self._mg22_b11_rand() & 7
        self._cset(0x007F, self._mg22_b11_rom(0x8DD9 + 2 * idx))
        self._cset(0x0080, self._mg22_b11_rom(0x8DDA + 2 * idx))
        v = ((self._mg22_b11_rand() & 1) + (self._mg22_b11_rand() & 1)) & 0xFF
        if self._cget(0x007F) >= 0x80:
            v = (~v + 1) & 0xFF
        self._cset(0x0082, v)

    def _mg22_b11_8ce0(self) -> None:
        if self._cget(0x0539) != 0:
            return
        if self._cget(0x0537) == 0:
            return
        self._mg22_b11_8d59()
        if self._cget(0x0089) != 0:
            return
        if (self._mg22_b11_rand() & 1) == 0:
            return
        c32 = self._mg22_b11_rand()
        s = self._cget(0x0537)
        if s == 2:
            self._mg22_b11_rand()
            return
        if s != 1:
            return
        if c32 != 0:
            return
        if self._cget(0x0537) == 0:
            return
        idx = self._mg22_b11_rand() & 7
        self._cset(0x0087, self._mg22_b11_rom(0x8DD9 + 2 * idx))
        self._cset(0x0088, self._mg22_b11_rom(0x8DDA + 2 * idx))
        self._cset(0x0089, 0x32)
        v = ((self._mg22_b11_rand() & 1) + (self._mg22_b11_rand() & 1)) & 0xFF
        if self._cget(0x0087) >= 0x80:
            v = (~v + 1) & 0xFF
        self._cset(0x008A, v)

    def _mg22_b11_8c58(self) -> None:
        t = self._cget(0x0081)
        if t == 0:
            return
        if t >= 0x28:
            y = (0x37 - t) & 0xFF
            delta = self._mg22_b11_rom(0x8BBB + y)
            delta = (~delta + 1) & 0xFF
            self._cset(0x0080, (self._cget(0x0080) + delta) & 0xFF)
        elif t >= 0x18:
            y = (t - 0x18) & 0xFF
            self._cset(0x0080, (self._cget(0x0080) + self._mg22_b11_rom(0x8BBB + y)) & 0xFF)
        else:
            self._cset(0x0080, (self._cget(0x0080) + 5) & 0xFF)
        self._cset(0x007F, (self._cget(0x007F) + self._cget(0x0082)) & 0xFF)
        t = (t - 1) & 0xFF
        self._cset(0x0081, t)
        if self._cget(0x0080) >= 0xC8:
            dx = (self._cget(0x007F) - self._cget(0x00A2)) & 0xFF
            if dx < 0x14 or dx >= 0xEC:
                if self._cget(0x00A3) < 0xC0 and self._cget(0x0537) != 8:
                    self._mg22_b11_hurt_player()
            self._cset(0x0081, 0)
            return
        if self._cget(0x0081) == 0:
            self._cset(0x0081, 1)

    def _mg22_b11_8bcc(self) -> None:
        self._mg22_b11_8c58()
        t = self._cget(0x0089)
        if t == 0:
            return
        if t >= 0x28:
            y = (0x37 - t) & 0xFF
            delta = self._mg22_b11_rom(0x8BBB + y)
            delta = (~delta + 1) & 0xFF
            self._cset(0x0088, (self._cget(0x0088) + delta) & 0xFF)
        elif t >= 0x18:
            y = (t - 0x18) & 0xFF
            self._cset(0x0088, (self._cget(0x0088) + self._mg22_b11_rom(0x8BBB + y)) & 0xFF)
        else:
            self._cset(0x0088, (self._cget(0x0088) + 5) & 0xFF)
        self._cset(0x0087, (self._cget(0x0087) + self._cget(0x008A)) & 0xFF)
        t = (t - 1) & 0xFF
        self._cset(0x0089, t)
        if self._cget(0x0088) >= 0xC8:
            dx = (self._cget(0x0087) - self._cget(0x00A2)) & 0xFF
            if dx < 0x14 or dx >= 0xEC:
                if self._cget(0x00A3) < 0xC0 and self._cget(0x0537) != 8:
                    self._mg22_b11_hurt_player()
            self._cset(0x0089, 0)
            return
        if self._cget(0x0089) == 0:
            self._cset(0x0089, 1)

    def _mg22_b11_hurt_player(self) -> None:
        self._mg20_sfx(0x0E)
        self._cset(0x0537, (self._cget(0x0537) + 1) & 0xFF)
        self._cset(0x0083, 0x0A)
        self._emit({"type": "emit", "event": "minigame.bank11.player_hit",
                    "values": {"hits": self._cget(0x0537)}})

    # -- bank 11 target slots ($8667/$8729/$87EF/$88B3/$8977/$8A51) -----
    def _mg22_b11_target_common(self) -> None:
        self._cset(0x0090, self._cget(0x0084))
        b = self._cget(0x007B)
        if b >= 0xC8:
            self._mg22_b11_8a51()
            return
        typ = self._cget(0x007E)
        rec = self._mg22_b11_ptr(typ)
        y = 3
        acc = 0
        direction = 0
        while True:
            d = self._mg22_b11_rom(rec + y)
            if d == 0xFF:
                self._cset(0x007B, 0)
                return
            acc = (acc + d) & 0xFF
            if acc >= b:
                y += 1
                direction = self._mg22_b11_rom(rec + y)
                self._cset(0x007E, direction)
                break
            y += 2
        if direction == 0x14:
            if (self._mg22_b11_rand() & 1) and self._cget(0x0089) == 0:
                self._cset(0x0087, self._cget(0x0079))
                self._cset(0x0088, self._cget(0x007A))
                self._mg22_b11_8d30()
        elif direction != 0x09:
            if self._cget(0x0048) & 1:
                x = self._cget(0x0079)
                yy = self._cget(0x007A)
                if direction == 0:
                    yy = (yy - 1) & 0xFF
                elif direction == 1:
                    yy = (yy - 1) & 0xFF; x = (x + 1) & 0xFF
                elif direction == 2:
                    x = (x + 1) & 0xFF
                elif direction == 3:
                    yy = (yy + 1) & 0xFF; x = (x + 1) & 0xFF
                elif direction == 4:
                    yy = (yy + 1) & 0xFF
                elif direction == 5:
                    yy = (yy + 1) & 0xFF; x = (x - 1) & 0xFF
                elif direction == 6:
                    x = (x - 1) & 0xFF
                elif direction == 7:
                    yy = (yy - 1) & 0xFF; x = (x - 1) & 0xFF
                self._cset(0x0079, x)
                self._cset(0x007A, yy)
        self._cset(0x0086, self._cget(0x0015))
        self._cset(0x007B, (self._cget(0x007B) + 1) & 0xFF)

    def _mg22_b11_8a51(self) -> None:
        b = self._cget(0x007B)
        if b >= 0xF4:
            a = ((b - 0xF4) >> 2) & 0xFF
            a = (a + 0x24) & 0xFF
            self._cset(0x0538, 1)
            self._cset(0x007B, (b + 1) & 0xFF)
            return
        if b < 0xD4:
            idx = (b - 0xC4) & 0xFF
            delta = self._mg22_b11_rom(0x8BBB + idx)
            y = self._cget(0x007A)
            ny = (y - delta) & 0xFF
            if ny < 0xA4:
                self._cset(0x007A, ny)
                self._cset(0x007B, (b + 1) & 0xFF)
            else:
                self._cset(0x007A, (y + 8) & 0xFF)
                self._cset(0x007B, 0xF5)
                self._cset(0x0538, 1)
            return
        if b >= 0xE4:
            self._cset(0x007B, 0xE5)
            self._cset(0x007A, (self._cget(0x007A) + 5) & 0xFF)
            added = 5
        else:  # $D4-$E3
            idx = (b - 0xD4) & 0xFF
            y = (0x0F - idx) & 0xFF
            added = self._mg22_b11_rom(0x8BBB + y)
            self._cset(0x007A, (self._cget(0x007A) + added) & 0xFF)
        if self._cget(0x007A) < 0xA4:
            if b < 0xE4:
                self._cset(0x007B, (b + 1) & 0xFF)
            else:
                self._cset(0x007B, (self._cget(0x007B) + 1) & 0xFF)
        else:
            self._cset(0x007A, (self._cget(0x007A) + 8) & 0xFF)
            self._cset(0x007B, 0xF5)
            self._cset(0x0538, 1)

    def _mg22_b11_slot_step(self, slot: int) -> None:
        # slot 1..4 table of (active, type, attr, tile, dir, x, y)
        meta = {
            1: (0x0517, 0x051A, 0x051B, 0x051C, 0x051D, 0x0518, 0x0519),
            2: (0x051E, 0x0521, 0x0522, 0x0523, 0x0524, 0x051F, 0x0520),
            3: (0x0525, 0x0528, 0x0529, 0x052A, 0x052B, 0x0526, 0x0527),
            4: (0x052C, 0x052F, 0x0530, 0x0531, 0x0532, 0x052D, 0x052E),
        }
        act, typ_a, attr_a, tile_a, dir_a, x_a, y_a = meta[slot]
        if self._cget(act) != 0:
            self._cset(0x007B, self._cget(act))
            self._cset(0x007E, self._cget(typ_a))
            self._cset(0x0084, self._cget(attr_a))
            self._cset(0x0085, self._cget(tile_a))
            self._cset(0x0079, self._cget(x_a))
            self._cset(0x007A, self._cget(y_a))
            self._mg22_b11_target_common()
            self._cset(act, self._cget(0x007B))
            self._cset(dir_a, self._cget(0x007E))
            self._cset(x_a, self._cget(0x0079))
            self._cset(y_a, self._cget(0x007A))
            return
        s = self._cget(0x0537)
        if s == 0:
            return
        if slot == 2 and s == 1:
            return
        if slot == 3 and s < 3:
            return
        if slot == 4 and s < 5:
            return
        # type = (rand&$0F) + (wasted rand) + (rand&1)  ($8674-$868B)
        t = self._mg22_b11_rand() & 0x0F
        self._mg22_b11_rand()
        t = (t + (self._mg22_b11_rand() & 1)) & 0xFF
        others = [sl for sl in (1, 2, 3, 4) if sl != slot]
        for o in others:
            om = meta[o]
            if self._cget(om[0]) != 0 and self._cget(om[1]) == t:
                return
        self._cset(act, 1)
        self._cset(typ_a, t)
        av = self._mg22_b11_rand() & 0x03
        if av == 0:
            av = 1
        self._cset(attr_a, av)
        rec = self._mg22_b11_ptr(t)
        self._cset(y_a, self._mg22_b11_rom(rec))
        self._cset(x_a, self._mg22_b11_rom(rec + 1))
        tv = self._mg22_b11_rand() & 0x03
        tv = (tv + (tv & 0x01) + 0x1F) & 0xFF
        self._cset(tile_a, tv)
        self._emit({"type": "emit", "event": "minigame.bank11.target_spawn",
                    "values": {"slot": slot, "type": t, "x": self._cget(x_a),
                               "y": self._cget(y_a), "attr": av, "tile": tv}})
        # same-tick common update
        self._cset(0x007B, self._cget(act))
        self._cset(0x007E, self._cget(typ_a))
        self._cset(0x0084, self._cget(attr_a))
        self._cset(0x0085, self._cget(tile_a))
        self._cset(0x0079, self._cget(x_a))
        self._cset(0x007A, self._cget(y_a))
        self._mg22_b11_target_common()
        self._cset(act, self._cget(0x007B))
        self._cset(dir_a, self._cget(0x007E))
        self._cset(x_a, self._cget(0x0079))
        self._cset(y_a, self._cget(0x007A))

    def _mg22_b11_865a(self) -> None:
        for slot in (1, 2, 3, 4):
            self._mg22_b11_slot_step(slot)

    # -- bank 11 $0533 projectile timer/state ($8597-$8657) -------------
    def _mg22_b11_8597(self) -> None:
        if self._cget(0x0533) == 0:
            if self._cget(0x0537) == 0:
                return
            if self._cget(0x0538) == 0:
                return
            if self._cget(0x0537) == 0:
                return
            self._cset(0x0533, 1)
            self._cset(0x0536, 0xA0)
            d = (self._cget(0x0534) + 1) & 0x01
            self._cset(0x0534, d)
            r = self._mg22_b11_rand()
            if d != 0:
                self._cset(0x0535, ((r & 0x7F) + 0x0A) & 0xFF)
            else:
                self._cset(0x0535, ((r & 0x7F) + 0x64) & 0xFF)
        self._cset(0x0538, 0)
        frame = self._cget(0x0048)
        if (frame & 0x07) == 0:
            nxt = (self._cget(0x0533) + 1) & 0xFF
            if nxt == 0x1E:
                self._cset(0x0533, 0)
                return
            if nxt == 0x15:
                r = self._mg22_b11_rand() & 0x03
                if r == 0:
                    self._cset(0x0533, 0x16)
                else:
                    d = self._cget(0x0534)
                    x = self._cget(0x0535)
                    if d != 0:
                        if x < 0xB4:
                            self._cset(0x0535, (x + 0x20) & 0xFF)
                            self._cset(0x0533, 0x0C)
                        else:
                            self._cset(0x0533, 0x16)
                    else:
                        if x >= 0x5A:
                            self._cset(0x0535, (x - 0x20) & 0xFF)
                            self._cset(0x0533, 0x0C)
                        else:
                            self._cset(0x0533, 0x16)
            else:
                self._cset(0x0533, nxt)

    # -- bank 11 $84C4 player sprite/failure timer side effects ---------
    def _mg22_b11_84c4(self) -> None:
        s539 = self._cget(0x0539)
        if s539 == 0 or s539 == 0x8C:
            return
        if self._cget(0x0062) < 0xE0:
            self._cset(0x0062, (self._cget(0x0062) + 1) & 0xFF)
        s539 = (s539 + 1) & 0xFF
        self._cset(0x0539, s539)
        if s539 >= 0x46 and (self._cget(0x0048) & 1):
            sy = self._cget(0x00A3)
            if sy != 0xD0:
                self._cset(0x00A3, (sy + 1) & 0xFF)

    def _mg22_b11_update_a2(self) -> None:
        c61 = self._cget(0x0061)
        clamped = c61
        if clamped < 0x18:
            clamped = 0x18
        elif clamped >= 0xE8:
            clamped = 0xE8
        a = (0x80 - clamped) & 0xFF
        if a < 0x80:
            a = (a >> 2) & 0xFF
            a = ((~a + 1) + 0x80) & 0xFF
        else:
            a = ((~a + 1) >> 2) & 0xFF
            a = (a + 0x80) & 0xFF
        self._cset(0x00A2, a)

    # -- bank 11 main tick (v0.22 literal $8001-$84B9 + $905B alt) ------
    def _mg22_tick_bank11(self, cfg: dict[str, Any]) -> int | None:
        st = self._mg21_state()
        b11 = st.setdefault("bank11", {"phase": "intro"})
        phase = b11.get("phase", "intro")
        ticks = self.get("mg.ticks") & 0xFFFF
        if phase == "alt":
            return self._mg22_tick_bank11_alt(cfg, b11)
        if ticks < int(cfg.get("prologue_ticks", 0)):
            return None
        if phase == "intro":
            c60 = self._cget(0x0060)
            c62 = (self._cget(0x0062) - 2) & 0xFF
            self._cset(0x0062, c62)
            sx = self._cget(0x00A2)
            sy = self._cget(0x00A3)
            if sx != 0x80:
                self._cset(0x00A2, (sx - 1) & 0xFF)
                self._cset(0x00A3, (sy - 1) & 0xFF)
            self._cset(0x0060, (c60 - 1) & 0xFF)
            if c60 <= 1:
                self._cset(0x0060, 0)
                b11["phase"] = "play"
            return None
        if phase == "play":
            if (self._cget(0x053F) & 0xFF) == 0:
                # $8218: abort only on entry arg 0
                if self._cget(0x000D) & 0x80:
                    return 0
            # $81DA failure countdown launch condition
            if self._cget(0x0539) == 0 and (self._cget(0x053E) != 0 or self._cget(0x0537) == 8):
                self._cset(0x0539, 1)
            self._mg22_b11_9227()
            self._mg22_b11_8ce0()
            self._mg22_b11_update_a2()
            self._mg22_b11_84c4()
            if self._cget(0x0083) != 0:
                self._cset(0x0083, (self._cget(0x0083) - 1) & 0xFF)
                a = (self._cget(0x0062) + 4) & 0xFF
                if a >= 0xAA:
                    a = 0xAA
                self._cset(0x0062, a)
            self._mg22_b11_8de9()
            self._mg22_b11_8bcc()
            self._mg22_b11_865a()
            self._mg22_b11_8597()
            if (self._cget(0x053A) == 0 and self._cget(0x053B) == 0
                    and self._cget(0x053C) == 0):
                self._cset(0x053E, 1)
            if self._cget(0x053E) == 0:
                a = (self._cget(0x053D) + 1) & 0xFF
                if a == 0x3C:
                    if self._cget(0x053C) != 0:
                        self._cset(0x053C, (self._cget(0x053C) - 1) & 0xFF)
                    else:
                        self._cset(0x053C, 0x09)
                        if self._cget(0x053B) != 0:
                            self._cset(0x053B, (self._cget(0x053B) - 1) & 0xFF)
                        else:
                            self._cset(0x053B, 0x09)
                            self._cset(0x053A, (self._cget(0x053A) - 1) & 0xFF)
                    self._cset(0x053D, 0)
                else:
                    self._cset(0x053D, a)
            if self._cget(0x0539) == 0x8C:
                b11["phase"] = "f004"
                self._mg21_f004_begin(11, src="bank11_fail")
                if self._v22:
                    # Bank 11 reaches $F004 inside the same main-loop frame and its
                    # first $A5C2 setup tick (c60=0x23 row initialisation) runs before
                    # the next captured frame boundary; schedule tick 1 here so the
                    # shared F004 state machine is not shifted by one frame.
                    self._mg21_f004_tick(self._mg_raw())
                return None
            if self._cget(0x0537) != 0:
                return None
            # $8396 literal checks (ROM repeats $051E three times for $0525/$052C)
            if (self._cget(0x0517) != 0 or self._cget(0x051E) != 0
                    or self._cget(0x051E) != 0 or self._cget(0x051E) != 0
                    or self._cget(0x0081) != 0 or self._cget(0x0089) != 0
                    or self._cget(0x0533) != 0):
                return None
            # $83B7 success initialisation
            self._cset(0x007C, 0)
            self._cset(0x007D, 0)
            self._cset(0x0083, 0)
            self._cset(0x0539, 0)
            self._cset(0x007E, 0x64)
            self._cset(0x007B, 0x64)
            self._cset(0x0079, 0x03)
            self._cset(0x007A, 0x88)
            self._emit({"type": "emit", "event": "minigame.bank11.success_start", "values": {}})
            b11["phase"] = "success"
            return None
        if phase == "success":
            return self._mg22_tick_bank11_success(cfg, b11)
        if phase == "f004":
            return None
        return None

    def _mg22_tick_bank11_alt(self, cfg: dict[str, Any], b11: dict[str, Any]) -> int | None:
        # $905B-$90DA alternate mode (arg $053F==2): render-off draw loop.
        c60 = self._cget(0x0060)
        if c60 >= 0xD2:
            if (self._cget(0x0048) & 0x03) == 0:
                self._cset(0x0061, (self._cget(0x0061) + 1) & 0xFF)
        elif c60 >= 0x96:
            if (self._cget(0x0048) & 0x07) == 0:
                self._cset(0x0062, (self._cget(0x0062) + 1) & 0xFF)
        else:
            if (self._cget(0x0048) & 0x03) == 0:
                self._cset(0x0061, (self._cget(0x0061) + 1) & 0xFF)
        self._cset(0x0060, (c60 - 1) & 0xFF)
        if c60 == 0x3C:
            return 0
        return None

    def _mg22_tick_bank11_success(self, cfg: dict[str, Any], b11: dict[str, Any]) -> int | None:
        # $83D0-$84A7: one iteration per frame after the entry wait.
        c7b = self._cget(0x007B)
        if c7b != 0:
            self._cset(0x007B, (c7b - 1) & 0xFF)
            return None
        c62 = self._cget(0x0062)
        if c62 < 0xD0:
            self._cset(0x0062, (c62 + 2) & 0xFF)
        if (self._cget(0x0048) & 1) and self._cget(0x00A3) != 0xC8:
            self._cset(0x00A3, (self._cget(0x00A3) + 1) & 0xFF)
            self._cset(0x00A2, (self._cget(0x00A2) + 1) & 0xFF)
        if self._cget(0x007B) == 0 and self._cget(0x00A3) == 0xC8:
            if self._cget(0x007E) != 0:
                self._cset(0x007E, (self._cget(0x007E) - 1) & 0xFF)
                return None
        else:
            return None
        # $841F foreground walk-in
        c7c = self._cget(0x007C)
        if c7c != 0:
            c7c = (c7c + 1) & 0xFF
            self._cset(0x007C, c7c)
            if c7c >= 0x68 and c7c < 0x70:
                pass
            elif c7c >= 0xA0:
                pass
            elif c7c >= 0x70:
                if (self._cget(0x0048) & 7) == 0:
                    self._cset(0x007A, (self._cget(0x007A) - 1) & 0xFF)
        if (self._cget(0x0048) & 3) == 0:
            c7c = self._cget(0x007C)
            if c7c < 0xA0:
                if c7c != 0:
                    return None
                if self._cget(0x0079) == 0xEC:
                    self._cset(0x007C, 1)
                    return None
            # $8497
            x = (self._cget(0x0079) - 1) & 0xFF
            self._cset(0x0079, x)
            if x == 0xDC:
                self._cset(0x0079, (x + 1) & 0xFF)
                self._cset(0x007C, 0xB4)
                self._emit({"type": "emit", "event": "minigame.bank11.success", "values": {}})
                return 1
        return None

    # -- Phase 48-51 (v0.22.0): bank 14 river rapids reconstruction ------
    def _mg22_b14_low(self, addr: int) -> int:
        tab = self._mg20_tab("table.mg_bank14_low_romdata")
        off = (addr & 0xFFFF) - 0x8000
        return tab[off] if 0 <= off < len(tab) else 0

    def _mg22_b14_dfe0(self, x: int, y: int) -> int:
        # fixed $DFE0 -> $E08A collision record reader for bank 14
        if ((y & 0xFF) >= 0xC0):
            return 0
        return self._mg20_e08a(14, x & 0xFF, y & 0xFF)

    def _mg22_init_bank14(self, cfg: dict[str, Any]) -> None:
        st = self._mg21_state()
        st["cell_scratch"] = {}
        b14 = {"phase": "intro"}
        st["bank14"] = b14
        # $8001-$8087 init (including $CB94 map pointer state).
        for a, v in (
            (0x004A, 0x03), (0x004B, 0x08), (0x004C, 0x8F), (0x0049, 0x01),
            (0x004D, 0x01), (0x0050, 0x53), (0x0051, 0xAC),
            (0x0052, 0x83), (0x0053, 0xAC), (0x005E, 0xB1), (0x005F, 0x99),
            (0x0011, 0x00), (0x000F, 0x00),
            (0x00A2, 0x10), (0x00A3, 0x34),
            (0x00A5, 0x00), (0x00A6, 0xFF), (0x00A9, 0x00), (0x00A1, 0x00),
            (0x004E, 0x06), (0x004F, 0x18), (0x03B8, 0x18),
            (0x005B, 0xFE), (0x0045, 0x00), (0x0046, 0xFF),
            (0x0063, 0x00), (0x0060, 0x00), (0x007B, 0x00), (0x00B5, 0x00),
            (0x0076, 0x00), (0x0081, 0x00), (0x0086, 0x00), (0x006C, 0x00),
            (0x0089, 0x00), (0x008A, 0x00),
            (0x076F, 0x00), (0x0771, 0x00),
        ):
            self._cset(a, v)
        # $9B = meter.value << 1
        self._cset(0x009B, (self._cget(0x00F3) << 1) & 0xFF)
        # $9846 intro D0C8(2) is issued after the loader completes
        # (last prologue tick, global tick 109 in the controlled capture).
        st["bank14_anim_ptr"] = 0
        st["bank14_anim_flip"] = 0
        # Read-only nametable shadow from $CB94 (base $AC53, table $99B1).
        self._mg_pres_seed_cb94(14, 0xAC53, 0x99B1, 24)

    def _mg22_b14_960b(self) -> None:
        # $960B rain/ripple VRAM queue setup consumes 3 LFSR steps per call.
        self._mg22_b11_rand()
        self._mg22_b11_rand()
        self._mg22_b11_rand()

    def _mg22_b14_9912(self) -> None:
        # $9846 intro cutscene animation step
        a2 = self._cget(0x00A2)
        if a2 != 0x60:
            self._cset(0x00A2, (a2 + 1) & 0xFF)
            return
        b = self._cget(0x007B)
        if b >= 0x96:
            self._cset(0x007B, (b + 1) & 0xFF)
            return
        if b < 0x3C:
            nb = (b + 1) & 0xFF
            self._cset(0x007B, nb)
            if nb == 0x3C:
                self._cset(0x00B5, 0)
                self._mg22_b14_anim_apply(3)
            elif self._cget(0x00A5) != 0:
                self._cset(0x00B5, 6)
                self._cset(0x00A5, 0)
                self._mg22_b14_anim_apply(0)
            return
        if b < 0x4C:
            self._cset(0x007B, (b + 1) & 0xFF)
            y = (b - 0x3C) & 0xFF
            delta = (self._mg22_b14_low(0x8DF6 + y) >> 1) & 0xFF
            self._cset(0x00A3, (self._cget(0x00A3) - delta) & 0xFF)
            return
        # $4C-$95: rise/accleration arc
        if self._cget(0x00A1) < 2 and self._cget(0x00A5) != 0:
            self._cset(0x00A5, 0)
            self._mg22_b14_anim_apply(0)
        self._cset(0x007B, (b + 1) & 0xFF)
        # $994E-$996C: A holds A1/A5 (<=0x3F) or 0; SBC #$4C always yields
        # carry-set value >= $10, so delta is 3 for the whole arc.
        delta = 3
        a3 = (self._cget(0x00A3) + delta) & 0xFF
        self._cset(0x00A3, a3)
        if a3 >= 0x74:
            self._mg20_sfx(1)
            self._cset(0x007B, 0x96)

    def _mg22_b14_anim_apply(self, a: int, *, force: bool = False) -> None:
        """$D0C8: store state, load script pointer, reset index and step $D12E."""
        a &= 0xFF
        if not force and a == self._cget(0x00A6):
            return
        st = self._mg21_state()
        self._cset(0x00A5, a)
        self._cset(0x00A6, a)
        self._cset(0x00A9, 0)
        st["bank14_anim_ptr"] = self._mg21_anim_ptr_for(a)
        st["bank14_anim_flip"] = 0
        self._mg22_b14_anim_step()

    def _mg22_b14_anim_step(self) -> None:
        # $D12E over the ROM animation script tables
        st = self._mg21_state()
        for _ in range(16):
            ptr = int(st.get("bank14_anim_ptr", 0))
            y = self._cget(0x00A9)
            b = self._mg21_anim_byte(ptr + y)
            if b & 0x80:
                nxt = b & 0x7F
                self._mg22_b14_anim_apply(nxt, force=True)
                continue
            self._cset(0x00A1, b & 0x3F)
            st["bank14_anim_flip"] = ((b & 0x40) << 1) & 0xFF
            if (self._cget(0x0048) & 3) == 0:
                self._cset(0x00A9, (y + 1) & 0xFF)
            return

    def _mg22_b14_916f(self) -> None:
        # $916F-$925F hidden-secret scan / popup pickup
        at = (self._cget(0x0773) + 1) & 0xFF
        if at == 0x1C:
            at = 0
        self._cset(0x0773, at)
        mc = self._cget(0x004E)
        v = (mc << 2) & 0xFFFF
        lo = v & 0xFF
        hi = (v >> 8) & 0xFF
        b3 = self._cget(0x03B8) & 0x03
        v = (v + b3) & 0xFFFF
        lo = v & 0xFF
        hi = (v >> 8) & 0xFF
        v = (v << 3) & 0xFFFF
        v = (v + (self._cget(0x000F) & 0x07)) & 0xFFFF
        lo = v & 0xFF
        hi = (v >> 8) & 0xFF
        # $058C/$058D coordinate
        self._cset(0x058C, lo)
        self._cset(0x058D, hi)
        # 10 records at $9260, stride 3
        for i in range(10):
            self._cset(0x058E, i)
            self._cset(0x0771, (0xF0 + i) & 0xFF)
            idx = 0xF0 + i
            grp = self._mg22_fixed_byte(0xC200 + idx) & 0xFF
            bit = self._mg22_fixed_byte(0xF918 + (idx & 7)) & 0xFF
            flag_vid = f"secret.flag_byte{grp}" if grp < 32 else None
            if flag_vid is None or flag_vid not in self.var_defs:
                continue
            if (self.get(flag_vid) & bit) == 0:
                continue
            rec = 0x9260 + 3 * i
            tlo = self._mg22_b14_low(rec)
            thi = self._mg22_b14_low(rec + 1)
            # SBC table(hi:lo) - computed(hi:lo); high byte must be zero.
            diff16 = ((thi << 8) | tlo) - ((hi << 8) | lo)
            if diff16 < 0 or diff16 > 0xFF:
                continue
            yoff = diff16 & 0xFF
            sx = self._mg22_b14_low(rec + 2)
            dx = (sx - self._cget(0x00A2)) & 0xFF
            if not (dx < 0x14 or dx >= 0xEC):
                continue
            dy = (yoff - self._cget(0x00A3)) & 0xFF
            if not (dy < 0x14 or dy >= 0xEC):
                continue
            # FC74 clear availability bit and DEC $0770
            self.set(flag_vid, self.get(flag_vid) ^ bit)
            self._cset(0x0770, (self._cget(0x0770) - 1) & 0xFF)
            self._cset(0x058B, 0x4F)
            self._cset(0x00F0, self._cget(0x00A3))
            self._cset(0x00EF, self._cget(0x00A2))
            self._cset(0x076F, 0x01)
            self._cset(0x00F1, 0xFF if self._cget(0x00A3) < 0x50 else 0x01)
            self._emit({"type": "emit", "event": "minigame.bank14.hidden_secret",
                        "values": {"index": i, "x": sx, "y": yoff}})

    def _mg22_fixed_byte(self, addr: int) -> int:
        tab = self._mg20_tab("table.fixed_bank_romdata")
        off = (addr & 0xFFFF) - 0xC000
        return tab[off] if 0 <= off < len(tab) else 0

    # -- bank 14 barrel physics / collision routines --------------------
    def _mg22_b14_929a(self) -> None:
        a = (self._cget(0x00A3) - 1) & 0xFF
        if a >= 0x30:
            self._cset(0x00A3, a)
        else:
            self._cset(0x005B, (self._cget(0x005B) + 1) & 0xFF)

    def _mg22_b14_92ba(self) -> int:
        x = (self._cget(0x0077) - 8) & 0xFF
        y = (self._cget(0x0078) - 0x0E) & 0xFF
        a = self._mg22_b14_dfe0(x, y)
        if a < 0x90:
            return 1
        if a < 0xA2:
            pass
        elif a < 0xC3:
            return 1
        elif a >= 0xC9:
            return 1
        x = (self._cget(0x0077) + 8) & 0xFF
        y = (self._cget(0x0078) - 0x0E) & 0xFF
        a = self._mg22_b14_dfe0(x, y)
        if a < 0x90:
            return 1
        if a < 0xA2:
            return 0
        if a < 0xC3:
            return 1
        if a >= 0xC9:
            return 1
        return 0

    def _mg22_b14_8faf(self) -> int:
        # right-side collision check ($8FAF)
        self._cset(0x007C, 0xFF)
        self._cset(0x007D, 0xFF)
        x = (self._cget(0x0077) + 9) & 0xFF
        y = (self._cget(0x0078) - 1) & 0xFF
        a = self._mg22_b14_dfe0(x, y)
        if not (a < 0x90 or (0xA2 <= a < 0xC3) or a >= 0xC9):
            pass
        if 0x90 <= a < 0xA2 or 0xC3 <= a < 0xC9:
            x = (self._cget(0x0077) + 9) & 0xFF
            y = (self._cget(0x0078) - 0x0E) & 0xFF
            a2 = self._mg22_b14_dfe0(x, y)
            if not (0x90 <= a2 < 0xA2 or 0xC3 <= a2 < 0xC9):
                pass
            else:
                return 0
        raw = self._cget(0x008C)
        if raw in (0x14, 0x16):
            self._cset(0x007C, 0x01)
            self._cset(0x007B, 0x01)
            self._cset(0x007D, 0x0A)
            return 1
        if raw in (0x40, 0x41, 0x46, 0x49, 0x4A):
            self._cset(0x007C, 0x04)
            self._cset(0x007B, 0x05)
            self._cset(0x007D, 0x0A)
            return 1
        b = 0x04 if self._cget(0x007B) == 2 else 0x05
        self._cset(0x007B, b)
        self._cset(0x007C, b)
        self._cset(0x007D, 0x0A)
        return 1

    def _mg22_b14_9075(self) -> int:
        self._cset(0x007C, 0xFF)
        self._cset(0x007D, 0xFF)
        x = (self._cget(0x0077) - 9) & 0xFF
        y = (self._cget(0x0078) - 1) & 0xFF
        a = self._mg22_b14_dfe0(x, y)
        if 0x90 <= a < 0xA2 or 0xC3 <= a < 0xC9:
            x = (self._cget(0x0077) - 9) & 0xFF
            y = (self._cget(0x0078) - 0x0E) & 0xFF
            a2 = self._mg22_b14_dfe0(x, y)
            if 0x90 <= a2 < 0xA2 or 0xC3 <= a2 < 0xC9:
                return 0
        raw = self._cget(0x008C)
        if raw in (0x15, 0x17):
            self._cset(0x007C, 0x05)
            self._cset(0x007B, 0x05)
            self._cset(0x007D, 0x0A)
            return 1
        if raw in (0x30, 0x31, 0x33, 0x37, 0x38):
            self._cset(0x007C, 0x02)
            self._cset(0x007B, 0x01)
            self._cset(0x007D, 0x0A)
            return 1
        b = 0x03 if self._cget(0x007B) == 0x04 else 0x03
        # $90EE: if $7B==4 keep 4? Actually LDA $7B; CMP #4; BEQ keep; else A=3; SBC #2 -> 1 or 2
        if self._cget(0x007B) == 4:
            v = 2
        else:
            v = 1
        self._cset(0x007B, v)
        self._cset(0x007C, v)
        self._cset(0x007D, 0x0A)
        return 1

    def _mg22_b14_8f7b(self) -> None:
        self._cset(0x0077, self._cget(0x00A2))
        self._cset(0x0078, self._cget(0x00A3))
        self._cset(0x007B, self._cget(0x0063))
        if self._mg22_b14_8faf() == 0:
            if self._cget(0x00A2) < 0xF0:
                self._cset(0x00A2, (self._cget(0x00A2) + 1) & 0xFF)
            return
        self._mg20_sfx(5)
        self._cset(0x0063, self._cget(0x007B))
        if self._cget(0x007C) != 0xFF:
            self._cset(0x0062, self._cget(0x007C))
        if self._cget(0x007D) != 0xFF:
            self._cset(0x0064, self._cget(0x007D))

    def _mg22_b14_9041(self) -> None:
        self._cset(0x0077, self._cget(0x00A2))
        self._cset(0x0078, self._cget(0x00A3))
        self._cset(0x007B, self._cget(0x0063))
        if self._mg22_b14_9075() == 0:
            if self._cget(0x00A2) >= 0x10:
                self._cset(0x00A2, (self._cget(0x00A2) - 1) & 0xFF)
            return
        self._mg20_sfx(5)
        self._cset(0x0063, self._cget(0x007B))
        if self._cget(0x007D) != 0xFF:
            self._cset(0x0064, self._cget(0x007D))
        if self._cget(0x007C) != 0xFF:
            self._cset(0x0062, self._cget(0x007C))

    def _mg22_b14_927e(self) -> None:
        self._cset(0x0077, self._cget(0x00A2))
        self._cset(0x0078, self._cget(0x00A3))
        if self._mg22_b14_92ba():
            self._cset(0x0062, 0)
            self._cset(0x0063, 0)
            self._cset(0x005B, 0)
            self._cset(0x0064, 0x0A)
            self._mg20_sfx(5)
            return
        self._mg22_b14_929a()
        if (self._cget(0x0048) & 2) == 0:
            self._mg22_b14_929a()
        self._mg21_cda4()

    def _mg22_b14_92fe(self) -> None:
        if self._cget(0x00A3) >= 0x78:
            self._cset(0x005B, (self._cget(0x005B) - 1) & 0xFF)
            self._mg22_b14_931e()
            self._mg21_cda4()
            return
        self._cset(0x005B, 0)
        self._cset(0x00A3, (self._cget(0x00A3) + 1) & 0xFF)
        self._mg22_b14_931e()
        if self._cget(0x0046) == 1:
            self._cset(0x00A3, (self._cget(0x00A3) - 1) & 0xFF)

    def _mg22_b14_940d(self) -> int:
        for a in (0x79, 0x7A, 0x7B, 0x7C, 0x7D):
            self._cset(a, 0xFF)
        x = (self._cget(0x0077) - 8) & 0xFF
        y = self._cget(0x0078)
        a = self._mg22_b14_dfe0(x, y)
        if a == 0xD0:
            return 2
        if 0x90 <= a < 0xA2 or 0xC3 <= a < 0xC9:
            x = (self._cget(0x0077) + 8) & 0xFF
            y = self._cget(0x0078)
            a2 = self._mg22_b14_dfe0(x, y)
            if 0x90 <= a2 < 0xA2 or 0xC3 <= a2 < 0xC9:
                return 0
        raw = self._cget(0x008C)
        if raw in (0x10, 0x12, 0x06, 0x02, 0x04, 0x1F, 0x0E,
                   0x40, 0x41, 0x46, 0x49, 0x4A):
            self._cset(0x007B, 0x05)
            self._cset(0x007C, 0x04)
            self._cset(0x007D, 0x0A)
            return 1
        if raw in (0x11, 0x19, 0x0D, 0x09, 0x0B, 0x20, 0x0F,
                   0x30, 0x31, 0x33, 0x37, 0x38):
            self._cset(0x007B, 0x01)
            self._cset(0x007C, 0x02)
            self._cset(0x007D, 0x0A)
            return 1
        self._cset(0x007A, 0x01)
        self._cset(0x0079, 0x00)
        if self._cget(0x0077) >= 0x78:
            self._cset(0x007C, 0x04)
            self._cset(0x007B, 0x05)
        else:
            self._cset(0x007C, 0x02)
            self._cset(0x007B, 0x01)
        self._cset(0x007D, 0x0A)
        return 1

    def _mg22_b14_9504(self) -> None:
        if self._cget(0x0089) != 0:
            return
        self._mg20_sfx(5)
        h = (self._cget(0x009B) + 0x20) & 0xFF
        if h >= 0xC0:
            h = 0xC0
        self._cset(0x009B, h)
        self._cset(0x0089, 0x28)

    def _mg22_b14_931e(self) -> None:
        if self._cget(0x0045) != 0:
            return
        self._cset(0x0077, self._cget(0x00A2))
        self._cset(0x0078, self._cget(0x00A3))
        a = self._mg22_b14_940d()
        if a == 0:
            return
        if a == 2:
            self._cset(0x0045, 0x01)
            self._cset(0x0063, 0x00)
            return
        self._mg20_sfx(5)
        if self._cget(0x007C) != 0xFF:
            self._cset(0x0062, self._cget(0x007C))
        if self._cget(0x007B) != 0xFF:
            self._cset(0x0063, self._cget(0x007B))
        if self._cget(0x007D) != 0xFF:
            self._cset(0x0064, self._cget(0x007D))
        if self._cget(0x007A) != 0xFF:
            self._cset(0x0046, self._cget(0x007A))
        if self._cget(0x0079) != 0xFF:
            self._cset(0x005B, self._cget(0x0079))

    def _mg22_b14_936f(self) -> None:
        if self._cget(0x0076) != 0:
            dx = (self._cget(0x0065) - self._cget(0x00A2)) & 0xFF
            dy = (self._cget(0x0066) - self._cget(0x00A3)) & 0xFF
            if dx < 0x0E or dx >= 0xF2:
                if dy < 0x08 or dy >= 0xF8:
                    self._cset(0x007F, ((self._cget(0x0074) + 3) % 6) & 0xFF)
                    self._cset(0x0061, 0x14)
                    if self._cget(0x0074) != self._cget(0x0060):
                        self._cset(0x0062, ((self._cget(0x0060) + 3) % 6) & 0xFF)
                        self._cset(0x0064, 0x14)
                    self._mg22_b14_9504()
                    return
        if self._cget(0x0081) != 0:
            dx = (self._cget(0x0067) - self._cget(0x00A2)) & 0xFF
            dy = (self._cget(0x0068) - self._cget(0x00A3)) & 0xFF
            if (dx < 0x14 or dx >= 0xEC) and dy >= 0xF0 and self._cget(0x0089) == 0:
                self._cset(0x0080, (-self._cget(0x0080)) & 0xFF)
                self._mg22_b14_9504()
                return
        if self._cget(0x0086) != 0:
            dx = (self._cget(0x0083) - self._cget(0x00A2)) & 0xFF
            dy = (self._cget(0x0084) - self._cget(0x00A3)) & 0xFF
            if (dx < 0x14 or dx >= 0xEC) and dy >= 0xF0 and self._cget(0x0089) == 0:
                self._cset(0x0085, (-self._cget(0x0085)) & 0xFF)
                self._mg22_b14_9504()
                return

    def _mg22_b14_8e0c(self) -> None:
        # direction code approach ($60 toward $63) every 8th frame
        if (self._cget(0x0048) & 7) == 0:
            if self._cget(0x0063) != self._cget(0x0060):
                d32 = 0
                d34 = self._cget(0x0060)
                while True:
                    d32 = (d32 + 1) & 0xFF
                    d34 = (d34 + 1) & 0xFF
                    if d34 == 6:
                        d34 = 0
                    if d34 == self._cget(0x0063):
                        break
                if d32 < 3:
                    self._cset(0x0060, (self._cget(0x0060) + 1) & 0xFF)
                    if self._cget(0x0060) == 6:
                        self._cset(0x0060, 0)
                else:
                    self._cset(0x0060, (self._cget(0x0060) - 1) & 0xFF)
                    if self._cget(0x0060) == 0xFF:
                        self._cset(0x0060, 5)
        if self._cget(0x0045) >= 0x28 or self._cget(0x0045) == 0:
            if self._cget(0x0048) & 1:
                self._cset(0x005B, 0)
            else:
                self._cset(0x005B, self._cget(0x0046))
        else:
            self._cset(0x005B, self._cget(0x0046))
        self._mg22_b14_931e()
        c45 = self._cget(0x0045)
        if c45 != 0:
            c45 = (c45 + 1) & 0xFF
            if c45 == 0x46:
                self._cset(0x0045, 0)
                # $8E80-$8E84: timer reset falls through to input/physics
            else:
                self._cset(0x0045, c45)
                self._mg21_cda4()
                return
        if self._cget(0x0064) != 0:
            self._cset(0x0064, (self._cget(0x0064) - 1) & 0xFF)
        else:
            raw = self._cget(0x000D)
            if raw & 1:
                self._cset(0x0063, 2 if raw & 8 else 1)
            elif raw & 2:
                self._cset(0x0063, 4 if raw & 8 else 5)
            elif raw & 8:
                self._cset(0x0063, 3)
            elif raw & 4:
                self._cset(0x0063, 0)
        if self._cget(0x004E) >= 0x8B:
            if self._cget(0x0048) & 1:
                self._cset(0x0063, 1)
                if not (self._cget(0x004E) == 0x8D and (self._cget(0x03B8) & 3) == 2):
                    self._cset(0x005B, 0xFF)
                    self._mg21_cda4()
                a3 = self._cget(0x00A3)
                if a3 != 0x48:
                    self._cset(0x00A3, (a3 - 1) & 0xFF if a3 > 0x48 else (a3 + 1) & 0xFF)
                if self._cget(0x00A2) != 0xB4:
                    self._cset(0x00A2, (self._cget(0x00A2) + 1) & 0xFF)
            return
        a = self._cget(0x0062) if self._cget(0x0064) != 0 else self._cget(0x0063)
        odd = bool(self._cget(0x0048) & 1)
        if a == 0:
            if odd:
                self._mg22_b14_92fe()
            else:
                self._mg22_b14_8eec()
        elif a == 1:
            if odd:
                self._mg22_b14_8f7b()
                self._mg22_b14_92fe()
            else:
                self._mg22_b14_8eec()
        elif a == 2:
            if odd:
                self._mg22_b14_8eec()
            else:
                self._mg22_b14_8f7b()
                self._mg22_b14_927e()
        elif a == 3:
            if odd:
                self._mg22_b14_8eec()
            else:
                self._mg22_b14_927e()
        elif a == 4:
            if odd:
                self._mg22_b14_8eec()
            else:
                self._mg22_b14_9041()
                self._mg22_b14_927e()
        else:
            if odd:
                self._mg22_b14_9041()
                self._mg22_b14_92fe()
            else:
                self._mg22_b14_8eec()

    def _mg22_b14_8eec(self) -> None:
        if (self._cget(0x0048) & 0x0F) == 0:
            self._mg_score_tick(1, 4)
        self._mg21_cda4()

    def _mg22_b14_83b1(self) -> None:
        if self._cget(0x0076) != 0 or (self._cget(0x03B8) & 3) != 0:
            return
        mc = self._cget(0x004E)
        if mc not in (0x11, 0x19, 0x24, 0x2A, 0x42, 0x45, 0x48, 0x56, 0x5B, 0x70, 0x7C, 0x83):
            return
        if self._cget(0x006C) != 0:
            return
        self._cset(0x0071, ((self._mg22_b11_rand() & 3) + 5) & 0xFF)
        self._cset(0x006C, 1)
        self._cset(0x0069, 0x27)
        self._cset(0x006A, 0x96)
        self._cset(0x006D, 0xE0)
        self._cset(0x006E, 0xA8)

    def _mg22_b14_8411(self) -> None:
        if (self._cget(0x03B8) & 3) != 0:
            return
        mc = self._cget(0x004E)
        if mc in (0x11, 0x2A, 0x40, 0x4C, 0x54, 0x6D):
            if self._cget(0x0076) == 0 or self._cget(0x0086) == 0:
                self._cset(0x0067, 0x80)
                self._cset(0x0068, 0xC0)
                self._cset(0x0082, 0)
                self._cset(0x0080, 1)
                self._cset(0x0081, 1)
        elif mc in (0x14, 0x33, 0x3E, 0x4B, 0x52, 0x78, 0x84):
            if self._cget(0x0076) == 0 or self._cget(0x0081) == 0:
                self._cset(0x0083, 0x80)
                self._cset(0x0084, 0xC0)
                self._cset(0x0087, 0)
                self._cset(0x0085, 1)
                self._cset(0x0086, 1)

    def _mg22_b14_8485(self) -> None:
        mc = self._cget(0x004E)
        if mc >= 0x3C:
            if 0x6A <= mc < 0x6E:
                pass
            else:
                return
        if self._cget(0x0076) != 0 or self._cget(0x006C) != 0:
            return
        if self._cget(0x00A3) < 0x64:
            return
        self._cset(0x0065, 0x94)
        self._cset(0x0066, 0x0A)
        self._mg22_b14_dfe0(0x94, 0x0A)
        if self._cget(0x008C) == 0:
            self._cset(0x0074, 0)
            self._cset(0x0075, 0)
            self._cset(0x0061, 0)
            self._cset(0x0076, 1)
            self._cset(0x0072, self._cget(0x00A2))
            self._cset(0x0073, self._cget(0x00A3))

    def _mg22_b14_84c6(self) -> None:
        # $84C6-$8531 entity/current interaction and $8520 tail
        self._cset(0x0088, 0)
        self._cset(0x006B, 0)
        skip_checks = False
        if self._cget(0x0076) != 0:
            if self._cget(0x0066) >= self._cget(0x00A3):
                self._mg22_b14_86d6()
                self._cset(0x0088, 1)
            if ((self._cget(0x00A3) - self._cget(0x0066)) & 0xFF) >= 0xE0:
                skip_checks = True
        if not skip_checks and self._cget(0x0081) != 0:
            if (((self._cget(0x00A3) + 4) - self._cget(0x0068)) & 0xFF) < 0x18:
                skip_checks = True
        if not skip_checks and self._cget(0x0086) != 0:
            if (((self._cget(0x00A3) + 4) - self._cget(0x0084)) & 0xFF) < 0x18:
                skip_checks = True
        if not skip_checks and self._cget(0x006C) != 0:
            if (((self._cget(0x00A3) + 4) - self._cget(0x006A)) & 0xFF) < 0x24:
                skip_checks = True
        if not skip_checks:
            self._mg22_b14_8664()
        # $851D: JSR $8534 (draw only) then falls into $8520
        self._mg22_b14_8520()

    def _mg22_b14_86d6(self) -> None:
        if self._cget(0x0076) == 0:
            return
        if (self._cget(0x0048) & 7) == 0:
            if self._cget(0x0075) != self._cget(0x0074):
                d32 = 0
                d34 = self._cget(0x0074)
                while True:
                    d32 = (d32 + 1) & 0xFF
                    d34 = (d34 + 1) & 0xFF
                    if d34 == 6:
                        d34 = 0
                    if d34 == self._cget(0x0075):
                        break
                if d32 < 3:
                    self._cset(0x0074, (self._cget(0x0074) + 1) & 0xFF)
                    if self._cget(0x0074) == 6:
                        self._cset(0x0074, 0)
                else:
                    self._cset(0x0074, (self._cget(0x0074) - 1) & 0xFF)
                    if self._cget(0x0074) == 0xFF:
                        self._cset(0x0074, 5)
        if self._cget(0x0066) >= 0xD8:
            self._cset(0x0076, 0)
            return
        # movement along map/current omitted in this partial port
        self._cset(0x0066, (self._cget(0x0066) + self._cget(0x005B) + 1) & 0xFF)

    def _mg22_b14_8664(self) -> None:
        # $8664 tile contact side effects (player hit/tile flags)
        a2 = self._cget(0x00A2)
        if a2 >= 0xF0 or a2 < 0x16:
            return
        if self._cget(0x006B) != 0:
            return
        self._cset(0x006B, 1)
        # collision probe at (A2, A3+8) controls half-submersion flag;
        # tile-at-player collision record is read at (A2, A3+8).
        self._mg22_b14_dfe0(a2, (self._cget(0x00A3) + 8) & 0xFF)

    def _mg22_b14_exit_check(self) -> int | None:
        sx = self._cget(0x00A2)
        lo = self._cget(0x004F)
        mc = self._cget(0x004E)
        if sx < 0x10 or sx >= 0xF0:
            if 0x36 <= mc < 0x3C:
                sx = (sx + 1) & 0xFF
                self._cset(0x00A2, sx)
                if 0x0C <= sx < 0xF0:
                    val = min((self._cget(0x009B) >> 1) & 0x7F, 0x5A)
                    self._cset(0x00F3, val); self._cset(0x00F4, val)
                    self._emit({"type": "emit", "event": "minigame.bank14.exit2", "values": {"meter": val}})
                    return 2
            elif 0x7E <= mc < 0x85:
                sx = (sx - 2) & 0xFF
                self._cset(0x00A2, sx)
                if sx in (0xF1, 0xF2):
                    val = min((self._cget(0x009B) >> 1) & 0x7F, 0x5A)
                    self._cset(0x00F3, val); self._cset(0x00F4, val)
                    self._emit({"type": "emit", "event": "minigame.bank14.exit3", "values": {"meter": val}})
                    return 3
        return None

    def _mg22_tick_bank14(self, cfg: dict[str, Any]) -> int | None:
        st = self._mg21_state()
        b14 = st.setdefault("bank14", {"phase": "intro"})
        phase = b14.get("phase", "intro")
        ticks = self.get("mg.ticks") & 0xFFFF
        prologue = int(cfg.get("prologue_ticks", 0))
        if phase == "intro" and ticks < prologue:
            if ticks == prologue - 1:
                # $9846 entry executes JSR $D0C8(2) after the loader wait.
                self._mg22_b14_anim_apply(2)
            return None
        if phase == "intro":
            self._mg22_b14_960b()
            self._mg22_b14_9912()
            # $9846 draws the sprite at temporary ($60,$70) through $8664
            a2_s = self._cget(0x00A2)
            a3_s = self._cget(0x00A3)
            self._cset(0x00A2, 0x60)
            self._cset(0x00A3, 0x70)
            self._cset(0x006B, 0)
            self._mg22_b14_8664()
            self._cset(0x00A2, a2_s)
            self._cset(0x00A3, a3_s)
            # $9876-$98CD: temporary draw coordinates stored in $77/$78
            fa = (self._cget(0x0048) & 0x1F) >> 2
            if fa >= 4:
                fa = (7 - fa) & 0xFF
            self._cset(0x0077, 0x60)
            self._cset(0x0078, (0x70 + fa) & 0xFF)
            if self._cget(0x007B) < 0x96:
                self._mg22_b14_anim_step()
            if self._cget(0x007B) == 0xDC:
                self._cset(0x00A3, 0x70)
                self._cset(0x0063, 0)
                self._cset(0x0060, 2)
                b14["phase"] = "play"
                self._emit({"type": "emit", "event": "minigame.bank14.intro_end", "values": {"tick": ticks}})
            return None
        if phase == "f004_wait":
            return None
        if phase == "phase0" or (self._cget(0x008A) != 0 and self._cget(0x008A) < 0x64 and self._cget(0x008A) != 0 and b14.get("post_f004")):
            # $82C2-$82DE post-respawn countdown from $64
            prog = (self._cget(0x008A) - 1) & 0xFF
            self._cset(0x008A, prog)
            if prog == 0:
                b14["phase"] = "play"
                b14["post_f004"] = False
            return None
        if phase == "mode_done":
            # $81DC-$8261 mode $8A == $6E completion / drain loop
            prog = self._cget(0x008A)
            self._cset(0x0060, 3)
            if prog < 0x78:
                cond = ((self._cget(0x0048) & 7) != 0)
            elif prog < 0x82:
                cond = ((self._cget(0x0048) & 3) != 0)
            elif prog < 0x8C:
                cond = (self._cget(0x0048) & 1) == 1
            elif prog < 0x96:
                cond = (self._cget(0x0048) & 3) == 0
            else:
                cond = False
            if cond:
                self._cset(0x0046, 0xFF)
                self._mg22_b14_8e0c()
                self._mg22_b14_9528()
                prog = (prog - 1) & 0xFF
            self._cset(0x008A, (prog + 1) & 0xFF)
            self._mg22_b14_960b()
            h = (self._cget(0x009B) - 4) & 0xFF
            if (self._cget(0x009B) - 4) < 0:
                h = 0
            self._cset(0x009B, h)
            if self._cget(0x008A) == 0xC8:
                if self._v21:
                    self._mg21_f004_begin(14, src="bank14_life_lost")
                else:
                    lives = (self._cget(0x0094) - 1) & 0xFF
                    self._cset(0x0094, lives)
                    self._emit({"type": "emit", "event": "minigame.bank14.life_lost",
                                "values": {"lives": lives}})
                    if lives == 0xFF:
                        return 0
                b14["phase"] = "f004_wait"
                return None
            return None
        if phase == "completion":
            return self._mg22_b14_completion_tick(b14)
        # ---- main play loop ($8087-$81A5) ----
        frame = self._cget(0x0048)
        if (frame & 1) == 0:
            self._mg22_b14_916f()
            if (frame & 1) == 0:
                res = self._mg22_b14_exit_check()
                if res is not None:
                    return res
        # full-health mode $8A start
        if (self._cget(0x009B) == 0xC0 and self._cget(0x008A) == 0
                and self._cget(0x0045) == 0):
            self._cset(0x008A, 1)
            self._cset(0x00B5, 8)
            self._cset(0x00A5, 3)
            self._mg22_b14_anim_apply(3)
            self._emit({"type": "emit", "event": "minigame.bank14.mode_8a_start", "values": {}})
        if self._cget(0x008A) != 0:
            self._cset(0x0046, 0)
            self._mg22_b14_8e0c()
            self._mg22_b14_9528()
            # $8520 tail
            self._mg22_b14_8520()
        else:
            c89 = self._cget(0x0089)
            if c89 != 0:
                c89 = (c89 - 1) & 0xFF
                self._cset(0x0089, c89)
            self._mg22_b14_83b1()
            self._mg22_b14_8411()
            self._mg22_b14_8485()
            self._mg22_b14_936f()
            if (frame & 7) == 5 and self._cget(0x0046) != 0xFF:
                self._cset(0x0046, (self._cget(0x0046) - 1) & 0xFF)
            self._mg22_b14_8e0c()
            self._mg22_b14_84c6()
        self._mg22_b14_960b()
        # special completion check ($81A5)
        if (self._cget(0x004E) == 0x8D and self._cget(0x00A2) == 0xB4
                and self._cget(0x008A) == 0 and (self._cget(0x03B8) & 3) == 2):
            self._emit({"type": "emit", "event": "minigame.bank14.special_completion_start", "values": {}})
            # $9692: queue $983D VRAM record, B5=0, 7B=0, D0C8(5)
            hi = self._mg22_b14_low(0x983D)
            lo_v = self._mg22_b14_low(0x983E)
            cnt = self._mg22_b14_low(0x983F)
            data = [self._mg22_b14_low(0x9840 + i) for i in range(cnt & 0x3F)]
            self._emit({"type": "emit", "event": "ppu.vram_write",
                        "values": {"addr": ((hi & 0x3F) << 8) | lo_v, "data": data,
                                   "source": "bank14", "ptr": 0x983D}})
            self._cset(0x00B5, 0)
            self._cset(0x007B, 0)
            self._mg22_b14_anim_apply(5)
            b14["phase"] = "completion"
            b14["comp_sub"] = "phase1"
            b14["done_left"] = 0
            return None
        if (frame & 1) == 1:
            self._mg22_b14_916f()
        if self._cget(0x008A) == 0x6E:
            b14["phase"] = "mode_done"
        return None

    def _mg22_b14_97ed(self) -> None:
        """$97ED-$983A special completion countdown/animation step."""
        v = (self._cget(0x007B) + 1) & 0xFF
        self._cset(0x007B, v)
        if v < 0x1F:
            idx = v if v < 0x10 else (0x1F - v)
            delta = (self._mg22_b14_low(0x8DF6 + idx) >> 1) & 0xFF
            a3 = (self._cget(0x00A3) + ((-delta) & 0xFF)) & 0xFF
            if (self._cget(0x0048) & 3) == 0:
                a3 = (a3 - 1) & 0xFF
            self._cset(0x00A3, a3)
        else:
            if v >= 0x1F and (self._cget(0x00A5) & 0xFF) == 0x05:
                self._mg22_b14_anim_apply(2)
                return
        if (self._cget(0x00A2) & 0xFF) == 0xF0:
            self._cset(0x007B, 0x64)
            self._mg22_b14_anim_apply(0)
            return
        self._cset(0x00A2, (self._cget(0x00A2) + 1) & 0xFF)

    def _mg22_b14_completion_tick(self, b14: dict[str, Any]) -> int | None:
        """$9692-$97EC special completion cutscene."""
        frame = self._cget(0x0048) & 0xFF
        sub = b14.get("comp_sub", "phase1")
        # $960B: three LFSR steps; $835E presentation ripple queue (no logic state)
        self._mg22_b14_960b()
        self._mg22_b14_97ed()
        # temporary draw at (B4,48) through $8664
        a2_s = self._cget(0x00A2)
        a3_s = self._cget(0x00A3)
        self._cset(0x00A2, 0xB4)
        self._cset(0x00A3, 0x48)
        self._cset(0x006B, 0)
        self._mg22_b14_8664()
        self._cset(0x00A2, a2_s)
        self._cset(0x00A3, a3_s)
        c7b = self._cget(0x007B) & 0xFF
        if c7b < 0x96:
            self._mg22_b14_anim_step()
            if (self._cget(0x00A3) & 0xFF) >= 4:
                x8 = 8
                if (self._cget(0x03CC) & 0xFF) != 0 and (self._cget(0x00A5) & 0xFF) >= 0x15:
                    if (frame & 7) == 0:
                        self._cset(0x00D0, 0)
                        self._cset(0x00CF, 0)
                        v = (self._cget(0x03CC) - 1) & 0xFF
                        self._cset(0x03CC, v)
                        if v == 0:
                            self._mg22_b14_anim_apply(0)
                            x8 = 0
                    self._cset(0x00B5, x8)
        if sub == "phase1":
            if (self._cget(0x00A5) & 0xFF) != 0:
                if c7b == 0xDC:
                    return 0xDC
                return None
            b14["comp_sub"] = "phase2"
            b14["done_left"] = 0x96
            return None
        # phase2 ($9745-$97EC)
        left = (int(b14.get("done_left", 0x96)) - 1) & 0xFF
        b14["done_left"] = left
        if left == 0:
            val = (self._cget(0x009B) >> 1) & 0x7F
            self._cset(0x00F3, val)
            self._cset(0x00F4, val)
            return 1
        return None

    def _mg22_b14_9528(self) -> None:
        # $9528-$95E2 mode $8A animation/motion state (core trajectory)
        self._cset(0x0072, 0x80)
        self._cset(0x0073, 0)
        self._cset(0x006B, 0)
        self._mg22_b14_8664()
        self._cset(0x0079, self._cget(0x00A2))
        self._cset(0x007A, self._cget(0x00A3))
        prog = (self._cget(0x008A) + 1) & 0xFF
        self._cset(0x008A, prog)
        if prog >= 0x28:
            pass
        elif prog >= 0x1E:
            a3 = (self._cget(0x00A3) + 6) & 0xFF
            self._cset(0x00A3, a3)
        else:
            if prog < 0x0A:
                a3 = (self._cget(0x00A3) - prog) & 0xFF
            else:
                a3 = (self._cget(0x00A3) + prog - 0x14) & 0xFF
            self._cset(0x00A3, a3)
        self._cset(0x00A2, self._cget(0x0079))
        self._cset(0x00A3, self._cget(0x007A))
        self._cset(0x0077, self._cget(0x00A2))
        self._cset(0x0078, self._cget(0x00A3))

    def _mg22_b14_8520(self) -> None:
        if self._cget(0x0076) != 0 and self._cget(0x0088) == 0:
            self._mg22_b14_86d6()
        if self._cget(0x0081) != 0:
            self._mg22_b14_89ed()
        if self._cget(0x0086) != 0:
            self._mg22_b14_8bbe()
        self._mg22_b14_8664()

    def _mg22_b14_89ed(self) -> None:
        # $89ED crocodile entity 1 state: descent and current handling
        if self._cget(0x0081) == 0:
            return
        self._cset(0x0079, self._cget(0x0081))
        if self._cget(0x0068) >= 0xC8:
            if self._cget(0x0068) < 0xF0:
                self._cset(0x0081, 0)
                return
        # vertical advancement by scroll pending; horizontal by $80 velocity
        self._cset(0x0068, (self._cget(0x0068) + self._cget(0x005B)) & 0xFF)
        self._cset(0x0067, (self._cget(0x0067) + self._cget(0x0080)) & 0xFF)

    def _mg22_b14_8bbe(self) -> None:
        if self._cget(0x0086) == 0:
            return
        if self._cget(0x0084) >= 0xC8:
            if self._cget(0x0084) < 0xF0:
                self._cset(0x0086, 0)
                return
        self._cset(0x0084, (self._cget(0x0084) + self._cget(0x005B)) & 0xFF)
        self._cset(0x0083, (self._cget(0x0083) + self._cget(0x0085)) & 0xFF)

    # -- Phase 40-43 mini-game subsystem (v0.20.0) ----------------------
    # Reconstructed from the bank disassembly (banks 9/10/11/13/14) and the
    # shared fixed-bank helpers $CB94-$CC13, $CDA4-$CFC2 and $DFE0-$E11E.
    # Literal ports of the ROM state machines using the RAM-mapped variables.
    def _mg20_ext(self) -> dict[str, Any]:
        p = self.ir.get("extensions", {}).get("phase40_43")
        if not isinstance(p, dict):
            return {}
        mg = p.get("minigames")
        return mg if isinstance(mg, dict) else {}

    def _mg20_cfg(self, bank: int) -> dict[str, Any]:
        c = self._mg20_ext().get(str(bank))
        return c if isinstance(c, dict) else {}

    def _mg20_hid(self) -> dict[str, int]:
        h = getattr(self, "_mg20_hid_state", None)
        if h is None:
            h = {}
            self._mg20_hid_state = h
        return h

    def _mg20_rom(self, bank: int) -> tuple[int, bytes]:
        cache = getattr(self, "_mg20_romcache", None)
        if cache is None:
            cache = {}
            self._mg20_romcache = cache
        if bank not in cache:
            cfg = self._mg20_cfg(bank)
            cm = cfg.get("collision_map") or {}
            tid = cm.get("romdata_table")
            base = int(str(cm.get("romdata_base", "$0000"))[1:], 16) if cm.get("romdata_base") else 0
            vals = list(self.res.table_values(tid)) if tid else []
            cache[bank] = (base, bytes(vals))
        return cache[bank]

    def _mg20_r(self, bank: int, addr: int) -> int:
        base, data = self._mg20_rom(bank)
        off = (addr & 0xFFFF) - base
        if 0 <= off < len(data):
            return data[off]
        return 0

    def _mg20_tab(self, tid: str) -> list[int]:
        cache = getattr(self, "_mg20_tabcache", None)
        if cache is None:
            cache = {}
            self._mg20_tabcache = cache
        if tid not in cache:
            cache[tid] = list(self.res.table_values(tid))
        return cache[tid]

    def _mg20_rng(self) -> int:
        return self._rng_step(["rng.a", "rng.b", "rng.c"], "tmp.rng")

    def _mg20_sfx(self, n: int) -> None:
        self._emit({"type": "sfx", "sfx": n})

    def _mg20_read16_bank(self, bank: int, addr: int) -> int:
        return self._mg20_r(bank, addr) | (self._mg20_r(bank, (addr + 0xFFFF) & 0x10000 if False else addr + 1) << 8)

    def _mg20_e08a(self, bank: int, x: int, y: int) -> int:
        """Literal $E08A metatile collision reader ($4D=1 path).

        Sets $8C = raw map cell byte (as the ROM does at $E0DD) and returns the
        16-byte collision record byte at the tile addressed by (x, y).
        """
        x &= 0xFF
        y &= 0xFF
        p = ((self._mgv("mg.c53") & 0xFF) << 8) | (self._mgv("mg.c52") & 0xFF)
        addr = (p - 0x30 + (x >> 5)) & 0xFFFF
        c03b8 = self._mgv("mg.c03b8") & 0xFF
        rowgroups = (((y >> 3) + (c03b8 & 3)) >> 2) & 0xFF
        addr = (addr + rowgroups * 8) & 0xFFFF
        mapbyte = self._mg20_r(bank, addr)
        self._mgs("mg.c8c", mapbyte)
        table = ((self._mgv("mg.c5f") & 0xFF) << 8) | (self._mgv("mg.c5e") & 0xFF)
        taddr = (table + 2 * mapbyte) & 0xFFFF
        rec = self._mg20_r(bank, taddr) | (self._mg20_r(bank, (taddr + 1) & 0xFFFF) << 8)
        yprime = (((c03b8 & 3) << 3) + y) & 0x1F
        off = (((yprime >> 1) & 0xFC) | ((x & 0x1F) >> 3)) & 0xFF
        return self._mg20_r(bank, (rec + off) & 0xFFFF)

    def _mg20_dfe0(self, bank: int, x: int, y: int) -> int:
        """Literal $DFE0 (Y >= $C0 returns 0 without touching $8C)."""
        if (y & 0xFF) >= 0xC0:
            return 0
        return self._mg20_e08a(bank, x, y)

    def _mg20_tile_test_bank9(self, x: int, y: int) -> int:
        """Bank 9 $8CE0 solidity test: (table[mask>>3] >> (mask&7)) & 1."""
        y2 = ((y & 0xFF) + (self._mgv("mg.c0f") & 7)) & 0xFF
        mask = self._mg20_e08a(9, x & 0xFF, y2)
        tab = self._mg20_tab("table.mg_bank9_collision_bits")
        idx = mask >> 3
        if idx >= len(tab):
            return 0
        # $8CE0 executes ASL A exactly (mask & 7) + 1 times; the carry after
        # those shifts is bit (7 - (mask & 7)) of table[mask >> 3].
        return (tab[idx] >> (7 - (mask & 7))) & 1

    def _mg20_store_scroll(self, p: int) -> None:
        self._mgs("mg.c52", p & 0xFF)
        self._mgs("mg.c53", (p >> 8) & 0xFF)

    def _mg20_col_word(self, ring: int) -> int:
        tab = self._mg20_tab("table.mg_scroll_columns")
        i = (ring * 2) & 0xFF
        if i + 1 < len(tab):
            return tab[i] | (tab[i + 1] << 8)
        return 0

    def _mg20_col_scratch(self, ring: int, *, dst: bool) -> None:
        hid = self._mg20_hid()
        ring &= 0xFF
        if dst:
            w = self._mg20_col_word(ring)
            self._mgs("mg.c54", w & 0xFF)
            self._mgs("mg.c55", (w >> 8) & 0xFF)
            self._mgs("mg.c56", (((ring & 0xFC) << 1) + 0xC0) & 0xFF)
            self._mgs("mg.c57", 0x23)
        else:
            a = ring
            if a >= 0xC8:
                a = (a + 0x1E) & 0xFF
            w = self._mg20_col_word(a)
            self._mgs("mg.c58", w & 0xFF)
            self._mgs("mg.c59", (w >> 8) & 0xFF)
            self._mgs("mg.c49", 0x02)

    def _mg20_cda4(self) -> None:
        """Literal fixed $CDA4-$CFC2 scroll-stream state updates."""
        hid = self._mg20_hid()
        self.set("scroll.boundary", 0)
        pending = self.get("scroll.pending") & 0xFF
        if pending >= 0x80:
            steps = (0x100 - pending) & 0xFF
            hid["03b9"] = 0
            width = self._mgv("room.width_blocks") & 0xFF
            max_col = self._mgv("mg.c4c") & 0xFF
            map_col = self.get("scroll.map_col") & 0xFF
            ring_col = self.get("scroll.ring_col") & 0xFF
            fine = self._mgv("mg.c0f") & 0xFF
            c03b8 = self._mgv("mg.c03b8") & 0xFF
            p = ((self._mgv("mg.c53") & 0xFF) << 8) | (self._mgv("mg.c52") & 0xFF)
            q50 = ((self._mgv("mg.c51") & 0xFF) << 8) | (self._mgv("mg.c50") & 0xFF)
            while True:
                if (fine & 7) == 0:
                    if (hid.get("03b5", 0) == 0) and (((map_col + 1) & 0xFF) == max_col):
                        self.set("scroll.pending", 0)
                        self.set("scroll.boundary", 3)
                        break
                    self._mg20_col_scratch(ring_col, dst=True)
                    self._mg_pres_write(self._mgv("mg.bank", 0) & 0xFF, ring_col, p,
                                        c03b8, 0, hid.get("03ba", 0) & 1)
                    c03b8 = (c03b8 + 1) & 0xFF
                    ring_col = (ring_col + 1) & 0xFF
                    if ring_col == 0x1E:
                        hid["03ba"] = hid.get("03ba", 0) ^ 1
                        ring_col = 0
                    if (c03b8 & 3) == 0:
                        p = (p + width) & 0xFFFF
                        map_col = (map_col + 1) & 0xFF
                        if map_col == max_col:
                            p = q50
                            map_col = 0
                if (fine & 7) == 0:
                    hid["position"] = 1
                    self._mg20_col_scratch(ring_col, dst=False)
                fine = (fine + 1) & 0xFF
                if fine == 0xF0:
                    fine = 0
                steps = (steps - 1) & 0xFF
                if steps == 0:
                    break
            self._mgs("mg.c0f", fine)
            self._mgs("mg.c03b8", c03b8)
            self._mgs("scroll.ring_col", ring_col)
            self.set("scroll.map_col", map_col)
            self._mg20_store_scroll(p)
            return
        if pending == 0:
            return
        steps = pending
        hid["03b9"] = 1
        width = self._mgv("room.width_blocks") & 0xFF
        max_col = self._mgv("mg.c4c") & 0xFF
        map_col = self.get("scroll.map_col") & 0xFF
        ring_col = self.get("scroll.ring_col") & 0xFF
        fine = self._mgv("mg.c0f") & 0xFF
        c03b8 = self._mgv("mg.c03b8") & 0xFF
        p = ((self._mgv("mg.c53") & 0xFF) << 8) | (self._mgv("mg.c52") & 0xFF)
        while True:
            if (fine & 7) == 0:
                if hid.get("03b5", 0) == 0 and fine == 0 and map_col == 6:
                    self.set("scroll.pending", 0)
                    self.set("scroll.boundary", 4)
                    break
                a = (ring_col + 3) & 0xFF
                if a >= 0x1E:
                    a = (a - 0x1E) & 0xFF
                    hid["03ba"] = hid.get("03ba", 0) ^ 1
                ring_col = a
                self._mg20_col_scratch(ring_col, dst=True)
                oldp = p
                cnt = 6 if (c03b8 & 3) == 3 else 7
                p = (p - width * cnt) & 0xFFFF
                if map_col < cnt:
                    p = (p + width * max_col) & 0xFFFF
                c03b8 = (c03b8 + 1) & 0xFF
                c03b8 = (c03b8 - 1) & 0xFF
                c03b8 = (c03b8 - 1) & 0xFF
                # $CE50 INC $03B8; $CE53 JSR $CC16; $CE56 DEC; $CE79 DEC
                self._mg_pres_write(self._mgv("mg.bank", 0) & 0xFF, ring_col, p,
                                    (c03b8 + 2) & 0xFF, 1, hid.get("03ba", 0) & 1)
                p = oldp
                a = (ring_col + 0xFD) & 0xFF
                if (ring_col + 0xFD) <= 0xFF:
                    a = (a + 0x1E) & 0xFF
                    hid["03ba"] = hid.get("03ba", 0) ^ 1
                ring_col = a
                if ring_col == 0:
                    hid["03ba"] = hid.get("03ba", 0) ^ 1
                    ring_col = 0x1D
                else:
                    ring_col = (ring_col - 1) & 0xFF
                if (c03b8 & 3) == 3:
                    p = (p - width) & 0xFFFF
                    map_col = (map_col - 1) & 0xFF
                    if map_col == 0xFF:
                        p = (p + width * max_col) & 0xFFFF
                        map_col = (max_col - 1) & 0xFF
            if (fine & 7) == 1:
                a = (ring_col - 1) & 0xFF
                if a >= 0xC8:
                    a = (a + 0x1E) & 0xFF
                self._mg20_col_scratch(a, dst=False)
            fine = (fine - 1) & 0xFF
            if fine == 0xFF:
                fine = 0xEF
            steps = (steps - 1) & 0xFF
            if steps == 0:
                break
        self._mgs("mg.c0f", fine)
        self._mgs("mg.c03b8", c03b8)
        self._mgs("scroll.ring_col", ring_col)
        self.set("scroll.map_col", map_col)
        self._mg20_store_scroll(p)

    # ---------------- bank 13: Mine Cart Ride ---------------------------
    def _mg20_init_bank13(self, cfg: dict[str, Any]) -> None:
        # Read-only nametable shadow: CB94 base $9E88 table $9EC0 rows 0-23;
        # the three following forward CDA4 calls write rows 24-26 via hooks.
        self._mg_pres_seed_cb94(13, 0x9E88, 0x9EC0, 24)
        hid = self._mg20_hid()
        for k in ("03b5", "03b6", "03b7", "03b9", "03ba", "03ea"):
            hid.setdefault(k, 0)
        self._mgs("mg.c4d", 1)
        # JSR $CB94 with $50=$88,$51=$9E processes 24 columns: $52/$53 end at
        # $9E88 + 6*8 = $9EB8, $03B8 = $18; bank13 then reloads $50/$51=$96C8
        # and sets $4E=$FE, $4F=$1B, $0F=$18, $5B=$F8 and runs 3 $CDA4 calls.
        self._mgs("mg.c52", (0x9E88 + 0x30) & 0xFF)
        self._mgs("mg.c53", ((0x9E88 + 0x30) >> 8) & 0xFF)
        self._mgs("mg.c03b8", 0x18)
        self._mgs("mg.c0f", 0x00)
        self._mgs("scroll.ring_col", 0x18)
        self._mgs("scroll.map_col", 0xFE)
        self.set("scroll.pending", 0xF8)
        for _ in range(3):
            self._mg20_cda4()
        # Playback of the three prologue CDA4 calls (pending -8) lands at
        # $0F=0x18, $4F=0x1B, $03B8=0x1B, $52/$53=$9EB8 in the ROM capture.

    def _mg20_b13_88bc(self) -> int:
        """Literal bank13 $88BC-$8BC9 track collision/lateral control."""
        self._mgs("mg.c62", 0)
        x = (self.get("player.screen_x") + 6) & 0xFF
        y = (self.get("player.screen_y") + 0x1A) & 0xFF
        y = (y + (self._mgv("mg.c0f") & 7)) & 0xFF
        self._mg20_dfe0(13, x, y)
        map_byte = self._mgv("mg.c8c") & 0xFF
        c03b8 = self._mgv("mg.c03b8") & 0xFF
        idx = ((self.get("player.screen_y") & 0xFF) + 0x1A +
               (((c03b8 & 3) << 3) + (self._mgv("mg.c0f") & 7))) & 0x1F
        self._mgs("mg.c61", idx)
        a2 = self.get("player.screen_x") & 0xFF
        inp = self._mg_raw()

        def end0() -> int:
            self._mgs("player.screen_y", (self.get("player.screen_y") - 1) & 0xFF)
            return 0

        def blk_inc(a: int) -> None:
            nonlocal a2
            if a >= 0x0C:
                self._mgs("mg.c62", 1)
            if a in (0x1B, 0x17, 0x15, 0x14, 0x13, 0x12, 0x11, 0x10, 0x0E, 0x0D,
                     0x0C, 0x0A, 0x0B, 0x09, 0x07):
                a2 = (a2 + 1) & 0xFF
                self._mgs("player.screen_x", a2)
            elif a == 0x04:
                self._mgs("mg.c60", 0)
                a2 = (a2 + 1) & 0xFF
                self._mgs("player.screen_x", a2)

        def blk_dec(a: int) -> None:
            nonlocal a2
            if a >= 0x0C:
                self._mgs("mg.c62", 2)
            if a in (0x1B, 0x17, 0x15, 0x14, 0x13, 0x12, 0x11, 0x10, 0x0F, 0x0E,
                     0x0D, 0x0C, 0x0B, 0x0A, 0x06):
                a2 = (a2 - 1) & 0xFF
                self._mgs("player.screen_x", a2)
            elif a == 0x02:
                self._mgs("mg.c60", 0)
                a2 = (a2 - 1) & 0xFF
                self._mgs("player.screen_x", a2)

        c61 = lambda: self._mgv("mg.c61") & 0xFF

        if map_byte in (0x01, 0x06, 0x35, 0x39, 0x3F, 0x46):
            self._mgs("mg.c60", 0)
            a2 = (a2 & 0xF8) | 2
            self._mgs("player.screen_x", a2)
            return end0()
        if map_byte in (0x08, 0x04, 0x05):
            blk_inc(c61())
            return end0()
        if map_byte in (0x02, 0x0A, 0x0B):
            blk_dec(c61())
            return end0()
        if map_byte == 0x0C:
            if c61() < 0x10:
                return end0()
            blk_dec((c61() - 0x10) & 0xFF)
            return end0()
        if map_byte in (0x0D, 0x0E):
            self._mgs("mg.c62", 2)
            a2 = (a2 - 1) & 0xFF
            self._mgs("player.screen_x", a2)
            return end0()
        if map_byte == 0x0F:
            if c61() >= 0x10:
                return end0()
            blk_dec((c61() + 0x10) & 0xFF)
            return end0()
        if map_byte == 0x11:
            if c61() < 0x10:
                return end0()
            blk_inc((c61() - 0x10) & 0xFF)
            return end0()
        if map_byte in (0x13, 0x14, 0x45):
            self._mgs("mg.c60", 1)
            self._mgs("mg.c62", 1)
            a2 = (a2 + 1) & 0xFF
            self._mgs("player.screen_x", a2)
            return end0()
        if map_byte == 0x16:
            if c61() >= 0x10:
                return end0()
            blk_inc((c61() + 0x10) & 0xFF)
            return end0()
        if map_byte == 0x43:
            blk_dec(c61())
            return end0()
        if map_byte == 0x44:
            blk_inc(c61())
            return end0()
        if map_byte == 0x1F:
            self._mg20_b13_8b6d()
            if self._mgv("mg.c60") != 0:
                self._mg20_b13_8bcc(2)
                if c61() >= 0x10:
                    return end0()
                blk_inc((c61() + 0x10) & 0xFF)
            return end0()
        if map_byte in (0x1E, 0x22):
            if self._mgv("mg.c60") != 0:
                self._mg20_b13_8bcc(2)
                self._mgs("mg.c60", 1)
                self._mgs("mg.c62", 1)
                a2 = (a2 + 1) & 0xFF
                self._mgs("player.screen_x", a2)
            return end0()
        if map_byte == 0x1B:
            self._mg20_b13_8b83()
            if self._mgv("mg.c60") != 0:
                self._mg20_b13_8bcc(1)
                blk_dec(c61())
            return end0()
        if map_byte == 0x18:
            if self._mgv("mg.c60") != 0:
                self._mgs("mg.c60", 1)
                self._mgs("mg.c62", 1)
                a2 = (a2 + 1) & 0xFF
                self._mgs("player.screen_x", a2)
            else:
                self._mg20_b13_8bcc(2)
                if c61() < 0x10:
                    blk_inc((c61() + 0x10) & 0xFF)
            return end0()
        if map_byte == 0x20:
            if (((a2 + 3) & 0x1F) == 5) or c61() < 0x10:
                return end0()
            self._mg20_b13_8bcc(1)
            blk_dec((c61() - 0x10) & 0xFF)
            return end0()
        if map_byte in (0x1D, 0x21):
            if ((a2 + 3) & 0x1F) == 5:
                return end0()
            self._mg20_b13_8bcc(1)
            self._mgs("mg.c62", 2)
            a2 = (a2 - 1) & 0xFF
            self._mgs("player.screen_x", a2)
            return end0()
        if map_byte == 0x19:
            self._mg20_b13_8b94()
            if self._mgv("mg.c60") == 2:
                self._mgs("mg.c62", 2)
                a2 = (a2 - 1) & 0xFF
                self._mgs("player.screen_x", a2)
            else:
                self._mg20_b13_8bcc(0)
                if c61() < 0x10:
                    return end0()
                blk_dec((c61() - 0x10) & 0xFF)
            return end0()
        if map_byte == 0x1C:
            if (((a2 + 3) & 0x1F) >= 6) or c61() < 0x18:
                self._mgs("mg.c62", 2)
                a2 = (a2 - 1) & 0xFF
                self._mgs("player.screen_x", a2)
                return end0()
            self._mg20_b13_8bcc(0)
            blk_dec(c61())
            return end0()
        if map_byte == 0x1A:
            if (a2 & 0x1F) in (3, 2):
                return end0()
            self._mg20_b13_8bcc(2)
            blk_inc(c61())
            return end0()
        if map_byte == 0x23:
            self._mg20_b13_8bb0()
            c60 = self._mgv("mg.c60")
            if c60 in (0, 2):
                self._mg20_b13_8bcc(2)
                blk_inc(c61())
            else:
                self._mgs("mg.c60", 1)
                self._mgs("mg.c62", 1)
                a2 = (a2 + 1) & 0xFF
                self._mgs("player.screen_x", a2)
            return end0()
        if map_byte == 0x37:
            return 1
        return end0()

    def _mg20_b13_8b6d(self) -> None:
        if (self._mgv("mg.c61") & 0xFF) == 0x10:
            self._mgs("mg.c60", 1 if (self._mg_raw() & 0x01) else 0)

    def _mg20_b13_8b83(self) -> None:
        if (self._mgv("mg.c61") & 0xFF) == 0x1E:
            self._mgs("mg.c60", 2 if (self._mg_raw() & 0x02) else 0)

    def _mg20_b13_8b94(self) -> None:
        if (self._mgv("mg.c61") & 0xFF) != 0x1E:
            return
        inp = self._mg_raw()
        if inp & 0x02:
            self._mgs("mg.c60", 2)
        elif inp & 0x01:
            self._mgs("mg.c60", 1)
        else:
            self._mgs("mg.c60", 2)

    def _mg20_b13_8bb0(self) -> None:
        if (self._mgv("mg.c61") & 0xFF) != 0x0F:
            return
        inp = self._mg_raw()
        if inp & 0x01:
            self._mgs("mg.c60", 1)
        elif inp & 0x02:
            self._mgs("mg.c60", 2)
        else:
            self._mgs("mg.c60", 1)

    def _mg20_b13_8bcc(self, a: int) -> None:
        """Literal bank13 $8BCC particle/hazard spawner."""
        a &= 0xFF
        self._mg20_sfx(1)
        if (self._mg20_rng() & 7) != 0:
            return
        if (self._mgv("mg.c66") & 0xFF) != 0:
            if (self._mgv("mg.c6a") & 0xFF) != 0:
                return
            self._mgs("mg.c6a", 0x0A)
            self._mgs("mg.c69", a)
            self._mgs("mg.c6b", (self.get("player.screen_x") + (self._mg20_rng() & 7) + 5) & 0xFF)
            self._mgs("mg.c6c", (self.get("player.screen_y") + 0x14) & 0xFF)
        else:
            self._mgs("mg.c66", 0x0A)
            self._mgs("mg.c65", a)
            self._mgs("mg.c67", (self.get("player.screen_x") + (self._mg20_rng() & 7) - 3) & 0xFF)
            self._mgs("mg.c68", (self.get("player.screen_y") + 0x14) & 0xFF)

    def _mg20_b13_881c(self) -> None:
        """Literal bank13 $881C: $88BC + state transition + $885C/$8894 advance."""
        res = self._mg20_b13_88bc()
        if (self._mgv("mg.c6e") & 0xFF) == 0:
            if res != 0:
                self._mgs("mg.c6e", 1)
                self._mg20_sfx(0x0E)
                self._mgs("mg.c6f", self.get("player.screen_x") & 0xFF)
                self._mgs("mg.c70", self.get("player.screen_y") & 0xFF)
                self._mgs("mg.c71", self.get("player.screen_x") & 0xFF)
                self._mgs("mg.c72", self.get("player.screen_y") & 0xFF)
        else:
            if (self._mgv("mg.c70") & 0xFF) < 0xB4:
                self._mgs("mg.c70", (self._mgv("mg.c70") + 1) & 0xFF)
                self._mgs("player.screen_y", (self._mgv("mg.c72") - 0x10) & 0xFF)
        self._mg20_b13_885c()

    def _mg20_b13_885c(self) -> None:
        hid = self._mg20_hid()
        if (self._mgv("mg.c75") & 0xFF) != 0:
            if (((self._mgv("mg.c73") - 3) & 0xFF) == (self.get("player.screen_x") & 0xFF)):
                diff = (self._mgv("mg.c74") - (self.get("player.screen_y") & 0xFF)) & 0xFF
                if diff < 0x08 or diff >= 0xFC:
                    self._mgs("mg.c6e", 1)
                    self._mg20_sfx(0x0E)
                    self._mgs("mg.c6f", self.get("player.screen_x") & 0xFF)
                    self._mgs("mg.c70", self.get("player.screen_y") & 0xFF)
                    self._mgs("mg.c71", self.get("player.screen_x") & 0xFF)
                    self._mgs("mg.c72", self.get("player.screen_y") & 0xFF)
        self._mgs("player.screen_y", (self.get("player.screen_y") + 1) & 0xFF)
        self.set("scroll.pending", 1)
        self._mgs("mg.c68", (self._mgv("mg.c68") + 1) & 0xFF)
        self._mgs("mg.c6c", (self._mgv("mg.c6c") + 1) & 0xFF)
        self._mgs("mg.c74", (self._mgv("mg.c74") + 1) & 0xFF)
        self._mgs("mg.c7d", (self._mgv("mg.c7d") + 1) & 0xFF)
        if (self.get("frame") & 0x0F) == 0:
            self._mg_score_tick(self._mgv("scroll.pending") & 0xFF, 4)
        self._mg20_cda4()
        if (self._mgv("scroll.boundary") & 0xFF) != 0:
            self._mgs("player.screen_y", (self.get("player.screen_y") - 1) & 0xFF)
            self._mgs("mg.c72", (self._mgv("mg.c72") - 1) & 0xFF)

    def _mg20_b13_85f4(self) -> None:
        """Literal bank13 $85F4 falling-obstacle update."""
        if (self._mgv("mg.c75") & 0xFF) == 0:
            tab = self._mg20_tab("table.mg_bank13_obstacles")
            found = False
            i = 0
            while i + 1 < len(tab):
                col = tab[i]
                if col == 0:
                    break
                if col == (self.get("scroll.map_col") & 0xFF):
                    v = tab[i + 1]
                    if v == 0:
                        v = ((self.get("player.screen_x") & 0xE0) + 5) & 0xFF
                    self._mgs("mg.c73", v)
                    self._mgs("mg.c75", 1)
                    r = self._mg20_rng() & 3
                    if r == 1:
                        r = (self._mg20_rng() & 1) + 2
                    self._mgs("mg.c76", r)
                    self._mgs("mg.c74", 0xF0)
                    found = True
                    break
                i += 2
            if not found:
                pass
        # $8632: draw skipped; state check
        if (self._mgv("mg.c6e") & 0xFF) != 0:
            return
        if (self._mgv("mg.c75") & 0xFF) != 0:
            if (((self._mgv("mg.c73") - 3) & 0xFF) == (self.get("player.screen_x") & 0xFF)):
                diff = (self._mgv("mg.c74") - (self.get("player.screen_y") & 0xFF)) & 0xFF
                if diff >= 0xFB:
                    self._mg20_b13_8682()
                    self._mg20_b13_8682()
                    return
        if (self.get("frame") & 3) != 0:
            return
        self._mg20_b13_8682()

    def _mg20_b13_8682(self) -> None:
        self._mgs("mg.c74", (self._mgv("mg.c74") + 1) & 0xFF)
        v = self._mgv("mg.c74") & 0xFF
        if 0xC0 <= v < 0xE0:
            self._mgs("mg.c75", 0)

    def _mg20_b13_8512(self) -> None:
        tab = self._mg20_tab("table.mg_bank13_objects")
        col = self.get("scroll.map_col") & 0xFF
        i = 0
        while i + 6 < len(tab):
            if tab[i] == 0:
                return
            if tab[i] == col:
                self._mgs("mg.c79", tab[i + 1])
                self._mgs("mg.c7a", tab[i + 2])
                self._mgs("mg.c78", tab[i + 3])
                self._mgs("mg.c7b", tab[i + 4])
                self._mgs("mg.c7c", tab[i + 5])
                self._mgs("mg.c7d", tab[i + 6])
                self._mgs("mg.c77", 1)
                self._mg20_b13_854c()
                return
            i += 7

    def _mg20_b13_854c(self) -> None:
        """Record-object animation advance ($854C-$85D8; drawing skipped)."""
        if (self.get("frame") & (self._mgv("mg.c7c") & 0xFF)) != 0:
            return
        if (self._mgv("mg.c78") & 0xFF) == 0:
            self._mgs("mg.c7a", (self._mgv("mg.c7a") - 1) & 0xFF)
        else:
            self._mgs("mg.c7a", (self._mgv("mg.c7a") + 1) & 0xFF)
        self._mgs("mg.c77", (self._mgv("mg.c77") + 1) & 0xFF)
        if (self._mgv("mg.c77") & 0xFF) == (self._mgv("mg.c7b") & 0xFF):
            self._mgs("mg.c77", 0)

    def _mg20_b13_8419(self) -> None:
        if (self._mgv("mg.c77") & 0xFF) == 0:
            self._mg20_b13_8512()
            return
        if (self._mgv("mg.c6e") & 0xFF) == 0:
            # $8427-$84B6 decorative rock cluster: 11 RNG draws, $11 = r&3
            r = self._mg20_rng()
            self._mgs("scroll.fine", r & 3) if False else None
            # ROM stores r&3 in zero-page $11 (temp), not $0F; model scratch only.
            self._mg20_sfx(4)
            self._mgs("mg.c7f", ((self._mgv("mg.c7a") & 0x1F) << 3) & 0xFF)
            self._mgs("mg.c80", (self._mgv("mg.c7d") + 0x10) & 0xFF)
            for _ in range(10):
                self._mg20_rng()
            # $84B9 collision test
            diff = (self._mgv("mg.c7d") - (self.get("player.screen_y") & 0xFF)) & 0xFF
            if diff < 0x0A or diff >= 0xF6:
                lane = ((self.get("player.screen_x") + 0x0C) & 0xFF) >> 3
                xloc = self._mgv("mg.c7a") & 0x1F
                if (self._mgv("mg.c78") & 0xFF) == 0:
                    hit = ((xloc - 1) & 0xFF) < lane
                else:
                    hit = xloc >= lane
                if hit:
                    self._mgs("mg.c6e", 1)
                    self._mg20_sfx(0x0E)
                    self._mg20_sfx(4)
                    self._mgs("mg.c6f", self.get("player.screen_x") & 0xFF)
                    self._mgs("mg.c70", self.get("player.screen_y") & 0xFF)
                    self._mgs("mg.c71", self.get("player.screen_x") & 0xFF)
                    self._mgs("mg.c72", self.get("player.screen_y") & 0xFF)
        self._mg20_b13_854c()

    def _mg20_b13_8693(self) -> None:
        st = self._mgv("mg.c6e") & 0xFF
        if st != 0:
            if st != 0x28:
                self._mgs("mg.c6e", (st + 1) & 0xFF)
            return
        if (self._mgv("mg.c62") & 0xFF) == 0:
            self._mgs("mg.c84", self.get("player.screen_x") & 0xFF)
            self._mgs("mg.c85", self.get("player.screen_y") & 0xFF)

    def _mg20_bank13_outcome(self, cfg: dict[str, Any]) -> None:
        """$82A3-$8345 outcome branch selection (sets mg.phase and timers)."""
        map_col = self.get("scroll.map_col") & 0xFF
        sx = self.get("player.screen_x") & 0xFF
        sy = self.get("player.screen_y") & 0xFF

        def start_common(result: int) -> None:
            self._mgs("mg.c81", result & 0xFF)
            self._mgs("mg.c6d", (self._mgv("mg.c72") + 0x13) & 0xFF)
            self._mgs("mg.c87", 0x0C)
            self._mgs("mg.phase", 10)

        def crash() -> None:
            self._mgs("mg.c7f", 0x64)
            self._mg20_sfx(4)
            self._mgs("mg.phase", 11)

        if map_col in (0xDC, 0xDD, 0xDE, 0xDF):
            if sx != 0x82:
                crash()
                return
            self._mgs("mg.c87", 0x04)
            self._mgs("mg.phase", 9)
            return
        if map_col in (0x70, 0x71, 0x72, 0x74):
            if sx != 0x62:
                crash()
                return
            self._mgs("player.screen_y", (sy - 5) & 0xFF)
            self._mgs("mg.c72", (self._mgv("mg.c72") - 5) & 0xFF)
            start_common(2)
            return
        if map_col in (0x19, 0x1A, 0x1B, 0x1C):
            if sx != 0x42:
                crash()
                return
            start_common(3)
            return
        if map_col < 0x08:
            start_common(4)
            return
        crash()

    def _mg20_tick_bank13(self, cfg: dict[str, Any]) -> int | None:
        ticks = self.get("mg.ticks") & 0xFFFF
        prologue = int(cfg.get("prologue_ticks", 0))
        if ticks < prologue:
            return None
        phase = self.get("mg.phase") & 0xFF
        frame = self.get("frame") & 0xFF
        if phase == 0:
            # --- main loop $80DC-$829E --------------------------------
            # $8C3F hidden-secret scan + animation tick (runs once per frame);
            # ROM runs it at top on even frames and at $828B on odd frames.
            self._mgs("secret.anim_tick", (self._mgv("secret.anim_tick", 0) + 1) & 0xFF)
            if (self._mgv("secret.anim_tick") & 0xFF) == 0x1C:
                self._mgs("secret.anim_tick", 0)
            # $80FC obstacle input suppression
            if (self._mgv("mg.c75") & 0xFF) != 0:
                if (((self._mgv("mg.c73") - 3) & 0xFF) == (self.get("player.screen_x") & 0xFF)):
                    if (((self._mgv("mg.c74") - (self.get("player.screen_y") & 0xFF)) & 0xFF) >= 0xFC):
                        self.set("input_raw", 0)
            st = self._mgv("mg.c6e") & 0xFF
            if st != 0x28:
                if (self.get("player.screen_y") & 0xFF) >= 0xC0:
                    self._mgs("mg.c6e", 0x28)
                    self._mgs("mg.c6f", self.get("player.screen_x") & 0xFF)
                    self._mgs("mg.c70", self.get("player.screen_y") & 0xFF)
                else:
                    # $8806
                    sy = self.get("player.screen_y") & 0xFF
                    do_bc = True
                    if sy != 0x8C and (frame & 3) != 0 and (self._mgv("mg.c6e") & 0xFF) == 0:
                        if self._mg_raw() & 0x04:
                            self._mg20_b13_885c()
                            do_bc = False
                    if do_bc:
                        self._mg20_b13_881c()
                    # speed block $8131-$816C (only reached while A3 < C0)
                    st2 = self._mgv("mg.c6e") & 0xFF
                    speed = (self._mgv("mg.c63") & 0xFF) if st2 != 0 else ((self._mgv("mg.c63") & 0xFF) >> 1)
                    if speed != 0:
                        if speed == 1:
                            pass
                        elif speed in (2, 3):
                            if (frame & 1) == 0:
                                self._mg20_b13_881c()
                        elif speed == 4:
                            self._mg20_b13_881c()
                        elif speed in (5, 6):
                            self._mg20_b13_881c()
                            if (frame & 1) == 0:
                                self._mg20_b13_881c()
                        else:
                            self._mg20_b13_881c()
                            self._mg20_b13_881c()
            # $816C Up trigger
            if (self._mgv("mg.c6e") & 0xFF) == 0 and (self._mg_raw() & 0x08) != 0:
                skip_up = False
                if (self._mgv("mg.c75") & 0xFF) != 0:
                    if (((self._mgv("mg.c73") - 3) & 0xFF) == (self.get("player.screen_x") & 0xFF)):
                        if (((self._mgv("mg.c74") - (self.get("player.screen_y") & 0xFF)) & 0xFF) >= 0xFC):
                            skip_up = True
                if not skip_up and (self.get("player.screen_y") & 0xFF) != 0x28:
                    self._mg20_b13_88bc()
            # $8195-$8230 tile checks + speed boost + $8693
            sy = self.get("player.screen_y") & 0xFF
            sx = self.get("player.screen_x") & 0xFF
            self._mg20_dfe0(13, sx, (((self._mgv("mg.c0f") & 7) + sy + 0x14) & 0xFF))
            if (self._mgv("mg.c8c") & 0xFF) == 0x39:
                idx = (((self._mgv("mg.c03b8") & 3) << 3) + (self._mgv("mg.c0f") & 7) +
                       sy + 0x1A) & 0x1F
                if idx >= 6:
                    idx = (idx - 0x21) & 0xFF
                self._mgs("mg.c6d", ((sy + 0x14) - idx - 0x1B) & 0xFF)
            self._mg20_dfe0(13, sx, (((self._mgv("mg.c0f") & 7) + sy + 0x1A) & 0xFF))
            self._mg20_dfe0(13, sx, (((self._mgv("mg.c0f") & 7) + sy + 0x1A) & 0xFF))
            if (self._mgv("mg.c8c") & 0xFF) == 0x3F and (self._mgv("mg.c64") & 0xFF) == 0:
                self._mgs("mg.c63", (self._mgv("mg.c63") + 1) & 0xFF)
                self._mgs("mg.c64", 0x64)
            if (self._mgv("mg.c64") & 0xFF) != 0:
                self._mgs("mg.c64", (self._mgv("mg.c64") - 1) & 0xFF)
            self._mg20_b13_8693()
            self._mg20_b13_85f4()
            self._mg20_b13_8419()
            # $829A outcome check
            if (self._mgv("mg.c6e") & 0xFF) == 0x28:
                self._mg20_bank13_outcome(cfg)
            return None
        if phase == 9:
            # $82BE result-1 four-frame approach: +2 y / +2 $72 per tick
            self._mg20_b13_8693()
            self._mgs("player.screen_y", (self.get("player.screen_y") + 2) & 0xFF)
            self._mgs("mg.c72", (self._mgv("mg.c72") + 2) & 0xFF)
            t = (self._mgv("mg.c87") - 1) & 0xFF
            self._mgs("mg.c87", t)
            if t == 0:
                self._mgs("mg.c81", 1)
                self._mgs("mg.c6d", (self._mgv("mg.c72") + 0x13) & 0xFF)
                self._mgs("mg.c87", 0x0C)
                self._mgs("mg.phase", 10)
            return None
        if phase == 10:
            # $8345-$838E 12-frame exit animation: +2 y / +2 $72 per tick
            self._mg20_b13_8693()
            self._mgs("player.screen_y", (self.get("player.screen_y") + 2) & 0xFF)
            self._mgs("mg.c72", (self._mgv("mg.c72") + 2) & 0xFF)
            t = (self._mgv("mg.c87") - 1) & 0xFF
            self._mgs("mg.c87", t)
            if t == 0:
                self._mgs("mg.c7f", 0x0A)
                self._mgs("mg.phase", 12)
            return None
        if phase == 12:
            # $838F-$83A5 ten-frame timer then LDA $81; RTS
            t = (self._mgv("mg.c7f") - 1) & 0xFF
            self._mgs("mg.c7f", t)
            if t == 0:
                res = self._mgv("mg.c81") & 0xFF
                self._emit({"type": "emit", "event": "minigame.bank13.exit",
                            "values": {"result": res}})
                if self._v21:
                    return res
                self._mgs("mg.phase", 14)
                self._mgs("mg.c7f", 15)
            return None
        if phase == 14:
            t = (self._mgv("mg.c7f") - 1) & 0xFF
            self._mgs("mg.c7f", t)
            if t == 0:
                return self._mgv("mg.c81") & 0xFF
            return None
        if phase == 11:
            # $83AA-$83DF crash animation ($7F=100 frames), then F004/life--/result 0
            self._mg20_b13_8693()
            self._mg20_b13_85f4()
            t = (self._mgv("mg.c7f") - 1) & 0xFF
            self._mgs("mg.c7f", t)
            if t == 0:
                if self._v21:
                    self._mgs("mg.c81", 0)
                    self._mgs("mg.phase", 15)
                    self._mg21_f004_begin(13, src="bank13_crash")
                    return None
                lives = (self.get("player.life_count") - 1) & 0xFF
                self._mgs("player.life_count", lives)
                self._mgs("mg.c81", 0)
                self._emit({"type": "emit", "event": "minigame.bank13.crash",
                            "values": {"lives": lives}})
                self._mgs("mg.phase", 14)
                self._mgs("mg.c7f", 15)
            return None
        return None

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
                x_t = (a2 + 2 * stride) & 0xFF
                x_u = (a2 + 4 * stride) & 0xFF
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
        if self._v21:
            st = self._mg21_state()
            f = st.get("f004")
            if f is not None and f.get("active") and f.get("world"):
                # $F004 blocks the main loop until the life-lost screen returns.
                raw = self._mg_raw()
                if self._mg21_f004_tick(raw):
                    self._mg21_world_f004_complete(ins)
                return
            wf = st.get("world_f004_resume")
            if isinstance(wf, dict):
                st["world_f004_resume"] = None
                self._mg21_world_respawn_body(ins, wf["life"])
                return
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
        if self._v21 and not ins.get("_mg21_resume"):
            st = self._mg21_state()
            # bank0 $8162-$8175: restore checkpoint position, $F3=0, then $F004.
            if ins.get("checkpoint_world_x_lo_var") in self.var_defs and ins.get("checkpoint_world_x_hi_var") in self.var_defs:
                wx = self.get(ins["checkpoint_world_x_lo_var"]) | (self.get(ins["checkpoint_world_x_hi_var"]) << 8)
                self.set(ins["world_x_var"], wx)
                self.set(ins["screen_y_var"], self.get(ins["checkpoint_screen_y_var"]))
            if "mg.cf3" in self.var_defs:
                self.set("mg.cf3", 0)
            self._mg21_f004_begin(0, mode=None, world=True, src="bank0_death",
                                  world_ins=ins)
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
        if self._v23 and self.get("dialog.mode") != 0:
            self._dialogue_modal_tick()
        else:
            try:
                self.run_steps(self.tick_steps)
            except _ReturnProc:
                pass
        # ephemeral scratch reset is intentionally not automatic; behavior initializes before use.
        new_events = self.events[before_events:]
        snap = dict(self.vars)
        h = self.state_hash()
        # Long-session stability: retain a bounded recent trace window for
        # snapshots/hashes while events remain absolute-cursor bounded logs.
        self.trace.snapshots.append(snap)
        if len(self.trace.snapshots) > _TRACE_SNAPSHOT_LIMIT:
            del self.trace.snapshots[:len(self.trace.snapshots) - _TRACE_SNAPSHOT_LIMIT]
        self.trace.state_hashes.append(h)
        if len(self.trace.state_hashes) > _TRACE_HASH_LIMIT:
            del self.trace.state_hashes[:len(self.trace.state_hashes) - _TRACE_HASH_LIMIT]
        self.trace.final_state = dict(snap)
        return TickTrace(self.tick, sorted(self._current_actions), self.vars.get("input_raw", 0), snap, list(new_events), h)

    def complete_ending(self) -> None:
        """Called by the presentation layer after the credits presentation ends."""
        if not self._v23:
            return
        if "ending.ready" in self.var_defs:
            self.set("ending.ready", 0)
        if "ending.completed" in self.var_defs:
            self.set("ending.completed", 1)
        self._emit({"type": "emit", "event": "ending.completed",
                    "values": {"completed": 1, "popup_value": self.get("secret.popup_value") if "secret.popup_value" in self.var_defs else -1}})

    def begin_ending(self) -> None:
        """Start the ending presentation: request the ROM cast/credits song (1)."""
        if not self._v23:
            return
        song = self.ending_music_request()
        if "audio.desired_song" in self.var_defs:
            self.set("audio.desired_song", song)
        if "audio.song_countdown" in self.var_defs:
            # Apply on the first ending_tick via the existing deferred-song path.
            self.set("audio.song_countdown", 1)
        self._ending_music_started = True

    def ending_tick(self) -> TickTrace:
        """Advance only audio/frame state while the ending presentation plays."""
        self._current_actions = set()
        self.tick += 1
        before_events = len(self.events)
        if not getattr(self, "_ending_music_started", False):
            self.begin_ending()
        if "nmi_tick" in self.procedures:
            self._invoke_proc("nmi_tick")
        else:
            if "frame" in self.var_defs and self.get("scene.loading") == 0:
                self.set("frame", (self.get("frame") + 1) & 0xFF)
            if getattr(self, "_audio_deferred_ins", None) is not None:
                self._op_audio_deferred_song_tick(self._audio_deferred_ins)
            if self._audio_driver_ins is not None:
                self._op_audio_driver_tick(self._audio_driver_ins)
        new_events = self.events[before_events:]
        snap = dict(self.vars)
        h = self.state_hash()
        self.trace.final_state = dict(snap)
        return TickTrace(self.tick, [], self.vars.get("input_raw", 0), snap, list(new_events), h)

    def ending_pages(self) -> list[str]:
        ending = self._phase60.get("ending", {}) if isinstance(self._phase60, dict) else {}
        pres = ending.get("presentation", {}) if isinstance(ending, dict) else {}
        pages = pres.get("pages")
        return list(pages) if isinstance(pages, list) else []

    def ending_music_request(self) -> int:
        ending = self._phase60.get("ending", {}) if isinstance(self._phase60, dict) else {}
        pres = ending.get("presentation", {}) if isinstance(ending, dict) else {}
        return int(pres.get("music_request", 1)) & 0xFF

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
