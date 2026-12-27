"""Phase 7 scenario-driven multi-room CHR-RAM reconstruction orchestration.

This module is additive to Phase 5/6.  It combines:

* ``room_architecture`` (ROM-derived room inventory), and
* ``chr_operation_discovery`` (generic ROM-derived ``ChrWriteOperation`` sets)

with the unchanged Phase 6 temporal engine ``ChrRamTimeline``.

Responsibilities
----------------
* Scenario representation (initial state, ordered room visits, steps, input
  windows, transition reasons, execution intervals, snapshot targets, capture
  references, reconstruction targets, repeated visits, prior-state carryover,
  explicit unknown memory).
* Deterministic scenario planning: discover operations per step from ROM and
  namespace operation IDs by scenario step (``OP-<step_id>-<kind>-<nnn>``).
* Scenario execution over the frozen Phase 6 engine with explicit unknown
  initial state, optional chained prior-state carryover, and in-progress
  reporting for frame targets strictly inside multi-frame operations.
* Generic runtime correlation adapter that reuses Phase 6 primitives
  (CPU/PPU pairing, address filtering, CHR address classification, writer PC
  classification) without depending on the fixed room-0 schedule.

Runtime traces/snapshots are treated only as independent validation inputs;
no capture byte is ever used to construct reconstruction state.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Mapping, Sequence

try:  # package import
    from rom_inspector import chr_ram_verifier as cv
    from rom_inspector import chr_ram_timeline as tl
    from rom_inspector import chr_operation_discovery as od
    from rom_inspector import room_architecture as ra
except ImportError:  # direct script execution fallback
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from rom_inspector import chr_ram_verifier as cv
    from rom_inspector import chr_ram_timeline as tl
    from rom_inspector import chr_operation_discovery as od
    from rom_inspector import room_architecture as ra

ChrWriteOperation = tl.ChrWriteOperation
ChrRamTimeline = tl.ChrRamTimeline

MODULE_IDENTITY = "rom_inspector.chr_ram_scenarios"
MODULE_VERSION = "1.0.0"
MODULE_OPERATION = "phase7_scenario_reconstruction"

SCENARIO_SCHEMA = "rom-inspector-phase7-scenario/1"
CORRELATION_SCHEMA = "rom-inspector-phase7-runtime-correlation/1"

INITIAL_STATE_KINDS = ("power_on_unknown", "prior_scenario_state", "external_anchor")
VALID_BUTTONS = ("a", "b", "start", "select", "up", "down", "left", "right")
TRANSITION_FRAME_POLICIES = ("report_in_progress", "operation_boundary_only")


class ScenarioError(tl.TimelineError):
    """Base scenario error."""


class ScenarioValidationError(ScenarioError):
    """Invalid scenario definition, reference or target."""


class ScenarioExecutionError(ScenarioError):
    """Scenario could not be executed under its declared policy."""


class ScenarioCorrelationError(ScenarioError):
    """Runtime correlation could not be performed or failed."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hex_u16(value: int) -> str:
    return f"${value & 0xFFFF:04X}"


def range_hex(start: int, end: int) -> str:
    return f"{hex_u16(start)}-{hex_u16(end)}"


# ---------------------------------------------------------------------------
# Scenario representation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class InputWindow:
    start: int
    end: int
    buttons: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"start": self.start, "end": self.end, "buttons": list(self.buttons)}


@dataclass(frozen=True)
class ScenarioStep:
    step_id: str
    room_id: int
    path: str
    transition_reason: str
    visit_index: int | None = None
    include_intro_prelude: bool = False
    operation_frames: tuple[dict[str, Any] | None, ...] | None = None
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_id": self.step_id,
            "visit_index": self.visit_index,
            "room_id": self.room_id,
            "room_id_hex": f"0x{self.room_id:02X}",
            "path": self.path,
            "transition_reason": self.transition_reason,
            "include_intro_prelude": self.include_intro_prelude,
            "operation_frames": (
                [dict(item) if item is not None else None for item in self.operation_frames]
                if self.operation_frames is not None else None
            ),
            "notes": self.notes,
        }


@dataclass(frozen=True)
class SnapshotTarget:
    frame: int
    capture_ref_id: str
    snapshot_file: str
    expected_status: str = "unknown"
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "frame": self.frame,
            "capture_ref_id": self.capture_ref_id,
            "snapshot_file": self.snapshot_file,
            "expected_status": self.expected_status,
            "description": self.description,
        }


@dataclass(frozen=True)
class ReconstructionTarget:
    target_id: str
    description: str
    frame: int | None = None
    operation_index: int | None = None
    step_id: str | None = None
    capture_ref_id: str | None = None
    snapshot_file: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "description": self.description,
            "frame": self.frame,
            "operation_index": self.operation_index,
            "step_id": self.step_id,
            "capture_ref_id": self.capture_ref_id,
            "snapshot_file": self.snapshot_file,
        }


@dataclass(frozen=True)
class CaptureRef:
    capture_ref_id: str
    kind: str  # mesence_capture | fceux_capture | state_injected_harness | natural_gameplay
    experiment_id: str
    experiment_relpath: str
    run_id: str
    description: str = ""
    reachability_class: str = "unknown"
    evidence_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "capture_ref_id": self.capture_ref_id,
            "kind": self.kind,
            "experiment_id": self.experiment_id,
            "experiment_relpath": self.experiment_relpath,
            "run_id": self.run_id,
            "description": self.description,
            "reachability_class": self.reachability_class,
            "evidence_id": self.evidence_id,
        }


@dataclass(frozen=True)
class InitialState:
    kind: str
    description: str = ""
    prior_scenario_id: str | None = None
    anchor_note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "description": self.description,
            "prior_scenario_id": self.prior_scenario_id,
            "anchor_note": self.anchor_note,
        }


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    description: str
    initial_state: InitialState
    initial_room: int
    input_windows: tuple[InputWindow, ...]
    steps: tuple[ScenarioStep, ...]
    snapshot_targets: tuple[SnapshotTarget, ...] = ()
    reconstruction_targets: tuple[ReconstructionTarget, ...] = ()
    capture_refs: tuple[CaptureRef, ...] = ()
    frame_policy: dict[str, Any] = field(
        default_factory=lambda: {
            "multi_frame_operation_policy": "report_in_progress",
            "frame_targets_require_complete_schedule": True,
        }
    )
    input_script_sha256: str | None = None

    def to_dict(self, *, include_input_script_hash: bool = True) -> dict[str, Any]:
        windows = [window.to_dict() for window in self.input_windows]
        script_payload = json.dumps(windows, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return {
            "schema": SCENARIO_SCHEMA,
            "scenario_id": self.scenario_id,
            "description": self.description,
            "initial_state": self.initial_state.to_dict(),
            "initial_room": self.initial_room,
            "initial_room_hex": f"0x{self.initial_room:02X}",
            "input_script": {
                "windows": windows,
                "sha256": (
                    self.input_script_sha256
                    if self.input_script_sha256 is not None and include_input_script_hash
                    else sha256_bytes(script_payload)
                ),
            },
            "frame_policy": dict(self.frame_policy),
            "steps": [step.to_dict() for step in self.steps],
            "snapshot_targets": [target.to_dict() for target in self.snapshot_targets],
            "reconstruction_targets": [target.to_dict() for target in self.reconstruction_targets],
            "capture_refs": [ref.to_dict() for ref in self.capture_refs],
        }


def input_script_sha256(windows: Sequence[InputWindow]) -> str:
    payload = json.dumps(
        [window.to_dict() for window in windows], sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return sha256_bytes(payload)


def scenario_from_dict(payload: Mapping[str, Any]) -> Scenario:
    if not isinstance(payload, Mapping):
        raise ScenarioValidationError("scenario payload must be a mapping")
    if payload.get("schema") not in (None, SCENARIO_SCHEMA):
        raise ScenarioValidationError(f"unsupported scenario schema {payload.get('schema')!r}")
    initial_raw = payload.get("initial_state") or {}
    initial = InitialState(
        kind=initial_raw.get("kind", ""),
        description=initial_raw.get("description", ""),
        prior_scenario_id=initial_raw.get("prior_scenario_id"),
        anchor_note=initial_raw.get("anchor_note"),
    )
    script = payload.get("input_script") or {}
    windows = tuple(
        InputWindow(
            start=item["start"],
            end=item["end"],
            buttons=tuple(item["buttons"]),
        )
        for item in script.get("windows", [])
    )
    steps: list[ScenarioStep] = []
    for item in payload.get("steps", []):
        frames_raw = item.get("operation_frames")
        frames = (
            tuple(dict(frame) if frame is not None else None for frame in frames_raw)
            if frames_raw is not None else None
        )
        steps.append(ScenarioStep(
            step_id=item["step_id"],
            room_id=item["room_id"],
            path=item["path"],
            transition_reason=item.get("transition_reason", ""),
            visit_index=item.get("visit_index"),
            include_intro_prelude=bool(item.get("include_intro_prelude", False)),
            operation_frames=frames,
            notes=item.get("notes", ""),
        ))
    snapshots = tuple(
        SnapshotTarget(
            frame=item["frame"],
            capture_ref_id=item["capture_ref_id"],
            snapshot_file=item["snapshot_file"],
            expected_status=item.get("expected_status", "unknown"),
            description=item.get("description", ""),
        )
        for item in payload.get("snapshot_targets", [])
    )
    targets = tuple(
        ReconstructionTarget(
            target_id=item["target_id"],
            description=item.get("description", ""),
            frame=item.get("frame"),
            operation_index=item.get("operation_index"),
            step_id=item.get("step_id"),
            capture_ref_id=item.get("capture_ref_id"),
            snapshot_file=item.get("snapshot_file"),
        )
        for item in payload.get("reconstruction_targets", [])
    )
    captures = tuple(
        CaptureRef(
            capture_ref_id=item["capture_ref_id"],
            kind=item.get("kind", "unknown"),
            experiment_id=item.get("experiment_id", ""),
            experiment_relpath=item.get("experiment_relpath", ""),
            run_id=item.get("run_id", ""),
            description=item.get("description", ""),
            reachability_class=item.get("reachability_class", "unknown"),
            evidence_id=item.get("evidence_id"),
        )
        for item in payload.get("capture_refs", [])
    )
    frame_policy = dict(payload.get("frame_policy") or {})
    frame_policy.setdefault("multi_frame_operation_policy", "report_in_progress")
    frame_policy.setdefault("frame_targets_require_complete_schedule", True)
    return Scenario(
        scenario_id=payload["scenario_id"],
        description=payload.get("description", ""),
        initial_state=initial,
        initial_room=payload["initial_room"],
        input_windows=windows,
        steps=tuple(steps),
        snapshot_targets=snapshots,
        reconstruction_targets=targets,
        capture_refs=captures,
        frame_policy=frame_policy,
        input_script_sha256=script.get("sha256"),
    )


def load_scenario(path: Path | str) -> Scenario:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    scenario = scenario_from_dict(payload)
    validate_scenario(scenario)
    return scenario


def save_scenario(scenario: Scenario, path: Path | str) -> str:
    text = json.dumps(scenario.to_dict(), indent=2, ensure_ascii=False) + "\n"
    Path(path).write_text(text, encoding="utf-8")
    return sha256_bytes(text.encode("utf-8"))


# ---------------------------------------------------------------------------
# Validation and planning
# ---------------------------------------------------------------------------

def validate_scenario(scenario: Scenario, *, prg: cv.BankedPrg | None = None) -> list[str]:
    """Validate structural and reference integrity; return warning notes.

    Raises ``ScenarioValidationError`` on any invalid reference.
    """

    errors: list[str] = []
    if not scenario.scenario_id or not isinstance(scenario.scenario_id, str):
        errors.append("scenario_id must be a non-empty string")
    if scenario.initial_state.kind not in INITIAL_STATE_KINDS:
        errors.append(
            f"initial_state.kind {scenario.initial_state.kind!r} not in {INITIAL_STATE_KINDS}"
        )
    if scenario.initial_state.kind == "prior_scenario_state" and not scenario.initial_state.prior_scenario_id:
        errors.append("prior_scenario_state requires prior_scenario_id")
    if scenario.initial_state.kind == "external_anchor" and not scenario.initial_state.anchor_note:
        errors.append("external_anchor requires anchor_note")
    if not 0 <= scenario.initial_room < od.NORMAL_ROOM_COUNT:
        errors.append(f"initial_room {scenario.initial_room!r} is not a normal room 0x00-0x31")
    policy = scenario.frame_policy.get("multi_frame_operation_policy")
    if policy not in TRANSITION_FRAME_POLICIES:
        errors.append(
            f"frame_policy.multi_frame_operation_policy {policy!r} not in {TRANSITION_FRAME_POLICIES}"
        )
    # Input windows.
    for index, window in enumerate(scenario.input_windows):
        if not isinstance(window.start, int) or not isinstance(window.end, int):
            errors.append(f"input window {index} start/end must be integers")
            continue
        if window.start < 0 or window.end < window.start:
            errors.append(f"input window {index} has invalid range {window.start}-{window.end}")
        for button in window.buttons:
            if button not in VALID_BUTTONS:
                errors.append(f"input window {index} has unknown button {button!r}")
    # Steps.
    if not scenario.steps:
        errors.append("scenario must contain at least one step")
    seen_steps: set[str] = set()
    previous_visit: int | None = None
    for step in scenario.steps:
        if not step.step_id or step.step_id in seen_steps:
            errors.append(f"step_id {step.step_id!r} must be non-empty and unique")
        seen_steps.add(step.step_id)
        if not 0 <= step.room_id < od.NORMAL_ROOM_COUNT:
            errors.append(
                f"step {step.step_id}: room {step.room_id!r} is not a normal room 0x00-0x31"
            )
        if step.path not in od.SUPPORTED_PATHS:
            errors.append(
                f"step {step.step_id}: unsupported path {step.path!r}"
            )
        if step.path == od.PATH_INTRO_PRELUDE and step.room_id != 0:
            errors.append(f"step {step.step_id}: intro_prelude is only defined for room 0")
        if step.include_intro_prelude and step.path != od.PATH_NEW_GAME_TRANSITION:
            errors.append(
                f"step {step.step_id}: include_intro_prelude is only valid for new_game_transition"
            )
        if step.visit_index is not None:
            if not isinstance(step.visit_index, int) or step.visit_index < 1:
                errors.append(f"step {step.step_id}: visit_index must be an integer >= 1")
            elif previous_visit is not None and step.visit_index < previous_visit:
                errors.append(
                    f"step {step.step_id}: visit_index {step.visit_index} decreases after {previous_visit}"
                )
            else:
                previous_visit = step.visit_index
    # Snapshot targets.
    capture_ids = {ref.capture_ref_id for ref in scenario.capture_refs}
    if len(capture_ids) != len(scenario.capture_refs):
        errors.append("capture_refs capture_ref_id values must be unique")
    for ref in scenario.capture_refs:
        if not ref.capture_ref_id or not ref.experiment_id or not ref.run_id:
            errors.append(f"capture_ref {ref.capture_ref_id!r} requires id, experiment_id and run_id")
    for target in scenario.snapshot_targets:
        if not isinstance(target.frame, int) or target.frame < 0:
            errors.append(f"snapshot target frame {target.frame!r} must be a non-negative integer")
        if target.capture_ref_id not in capture_ids:
            errors.append(
                f"snapshot target frame {target.frame} references unknown capture_ref_id "
                f"{target.capture_ref_id!r}"
            )
        if not target.snapshot_file:
            errors.append(f"snapshot target frame {target.frame} requires snapshot_file")
    # Reconstruction targets.
    target_ids: set[str] = set()
    for target in scenario.reconstruction_targets:
        if not target.target_id or target.target_id in target_ids:
            errors.append(f"reconstruction target id {target.target_id!r} must be unique")
        target_ids.add(target.target_id)
        selectors = [
            target.frame is not None,
            target.operation_index is not None,
            target.step_id is not None,
        ]
        if sum(selectors) != 1:
            errors.append(
                f"reconstruction target {target.target_id}: specify exactly one of frame, "
                "operation_index or step_id"
            )
        if target.frame is not None and (not isinstance(target.frame, int) or target.frame < 0):
            errors.append(
                f"reconstruction target {target.target_id}: invalid frame {target.frame!r}"
            )
        if target.operation_index is not None and (
            not isinstance(target.operation_index, int) or target.operation_index < 0
        ):
            errors.append(
                f"reconstruction target {target.target_id}: invalid operation_index "
                f"{target.operation_index!r}"
            )
        if target.step_id is not None and target.step_id not in seen_steps:
            errors.append(
                f"reconstruction target {target.target_id}: unknown step_id {target.step_id!r}"
            )
        if target.capture_ref_id is not None and target.capture_ref_id not in capture_ids:
            errors.append(
                f"reconstruction target {target.target_id}: unknown capture_ref_id "
                f"{target.capture_ref_id!r}"
            )
        if target.capture_ref_id is not None and not target.snapshot_file:
            errors.append(
                f"reconstruction target {target.target_id}: capture_ref_id requires snapshot_file"
            )

    if errors:
        raise ScenarioValidationError("; ".join(errors))

    notes: list[str] = []
    if prg is not None:
        discovered = discover_scenario_steps(prg, scenario)
        total_ops = sum(len(step_ops) for _, step_ops in discovered)
        step_counts = {step.step_id: len(ops) for step, ops in discovered}
        for step, ops in discovered:
            if step.operation_frames is not None:
                if len(step.operation_frames) != len(ops):
                    raise ScenarioValidationError(
                        f"step {step.step_id}: operation_frames has {len(step.operation_frames)} entries "
                        f"but discovered {len(ops)} operations"
                    )
                for index, frame_spec in enumerate(step.operation_frames):
                    if frame_spec is None:
                        continue
                    if not isinstance(frame_spec, Mapping):
                        raise ScenarioValidationError(
                            f"step {step.step_id}: operation_frames[{index}] must be an object or null"
                        )
                    start = frame_spec.get("frame_start")
                    end = frame_spec.get("frame_end", start)
                    call = frame_spec.get("call_frame", start)
                    for label, value in (("frame_start", start), ("frame_end", end), ("call_frame", call)):
                        if not isinstance(value, int) or value < 0:
                            raise ScenarioValidationError(
                                f"step {step.step_id}: operation_frames[{index}].{label} invalid {value!r}"
                            )
                    if end < start:
                        raise ScenarioValidationError(
                            f"step {step.step_id}: operation_frames[{index}] frame_end < frame_start"
                        )
        for target in scenario.reconstruction_targets:
            if target.operation_index is not None and target.operation_index > total_ops:
                raise ScenarioValidationError(
                    f"reconstruction target {target.target_id}: operation_index "
                    f"{target.operation_index} exceeds discovered operation count {total_ops}"
                )
            if target.step_id is not None:
                step = next(step for step in scenario.steps if step.step_id == target.step_id)
                if step.operation_frames is None:
                    notes.append(
                        f"target {target.target_id}: step {target.step_id} has no operation frames; "
                        "reconstruction is at operation boundary"
                    )
        notes.append(f"validated {len(scenario.steps)} steps, {total_ops} discovered operations")
        notes.append(f"step operation counts: {json.dumps(step_counts, sort_keys=True)}")
    return notes


def discover_scenario_steps(
    prg: cv.BankedPrg,
    scenario: Scenario,
) -> list[tuple[ScenarioStep, list[ChrWriteOperation]]]:
    discovered: list[tuple[ScenarioStep, list[ChrWriteOperation]]] = []
    for step in scenario.steps:
        ops = od.discover_path_ops(
            prg,
            step.path,
            step.room_id,
            prefix=step.step_id,
            include_intro_prelude=step.include_intro_prelude,
        )
        discovered.append((step, ops))
    return discovered


@dataclass(frozen=True)
class PlannedStep:
    step: ScenarioStep
    operations: tuple[ChrWriteOperation, ...]


@dataclass(frozen=True)
class ScenarioPlan:
    scenario: Scenario
    prg_sha256: str
    steps: tuple[PlannedStep, ...]
    operation_count: int
    static_catalog: tuple[dict[str, Any], ...]


def plan_scenario(
    prg: cv.BankedPrg,
    scenario: Scenario,
    *,
    inventory: ra.RoomInventory | None = None,
) -> ScenarioPlan:
    notes = validate_scenario(scenario, prg=prg)
    _ = notes
    discovered = discover_scenario_steps(prg, scenario)
    planned_steps: list[PlannedStep] = []
    catalog: list[dict[str, Any]] = []
    for step, ops in discovered:
        planned_steps.append(PlannedStep(step=step, operations=tuple(ops)))
        for index, op in enumerate(ops, start=1):
            catalog.append({
                "step_id": step.step_id,
                "visit_index": step.visit_index,
                "room_id": step.room_id,
                "room_id_hex": f"0x{step.room_id:02X}",
                "path": step.path,
                "transition_reason": step.transition_reason,
                "scenario_step_operation_index": index,
                "discovery_operation_id": op.operation_id,
                "operation_type": op.operation_type,
                "label": op.label,
                "loader": op.loader,
                "source_kind": op.source_kind,
                "source_function": op.source_function,
                "destination_start": op.destination_start,
                "destination_end": op.destination_end,
                "destination_range": range_hex(op.destination_start, op.destination_end),
                "decoded_size": op.decoded_size,
                "decoder": op.decoder,
                "table_reference": op.table_reference,
                "table_index": op.table_index,
                "physical_prg_bank": op.physical_prg_bank,
                "source_cpu_range_hex": (
                    range_hex(*op.source_cpu_range) if op.source_cpu_range else None
                ),
                "decoded_sha256": op.decoded_sha256(),
                "derivation_class": op.derivation_class,
                "runtime_observation": op.runtime_observation,
                "confidence": op.confidence,
                "limitations": list(op.limitations),
                "provenance": op.provenance,
            })
    return ScenarioPlan(
        scenario=scenario,
        prg_sha256=sha256_bytes(prg.prg),
        steps=tuple(planned_steps),
        operation_count=sum(len(step.operations) for step in planned_steps),
        static_catalog=tuple(catalog),
    )


# ---------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ExecutionStepResult:
    step_id: str
    visit_index: int | None
    room_id: int
    path: str
    transition_reason: str
    scenario_operation_index_start: int  # 1-based within scenario
    scenario_operation_index_end: int
    combined_operation_index_start: int  # 1-based in combined timeline
    combined_operation_index_end: int
    operation_ids: tuple[str, ...]
    frame_start: int | None
    frame_end: int | None
    timing_source: str  # scenario_operation_frames | capture_correlation | none
    runtime_observation: str
    input_windows_overlapped: tuple[dict[str, Any], ...]
    notes: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_id": self.step_id,
            "visit_index": self.visit_index,
            "room_id": self.room_id,
            "room_id_hex": f"0x{self.room_id:02X}",
            "path": self.path,
            "transition_reason": self.transition_reason,
            "scenario_operation_index_start": self.scenario_operation_index_start,
            "scenario_operation_index_end": self.scenario_operation_index_end,
            "combined_operation_index_start": self.combined_operation_index_start,
            "combined_operation_index_end": self.combined_operation_index_end,
            "operation_ids": list(self.operation_ids),
            "frame_start": self.frame_start,
            "frame_end": self.frame_end,
            "timing_source": self.timing_source,
            "runtime_observation": self.runtime_observation,
            "input_windows_overlapped": list(self.input_windows_overlapped),
            "notes": self.notes,
        }


@dataclass
class ScenarioResult:
    plan: ScenarioPlan
    timeline: ChrRamTimeline
    combined_operations: tuple[ChrWriteOperation, ...]
    scenario_operations: tuple[ChrWriteOperation, ...]
    prior_operations_count: int
    step_results: tuple[ExecutionStepResult, ...]
    provenance_records: tuple[dict[str, Any], ...]
    carryover: dict[str, Any]

    @property
    def scenario(self) -> Scenario:
        return self.plan.scenario

    def coverage(self) -> dict[str, Any]:
        return self.timeline.coverage()

    def _operations_at_scenario_index(self, count: int) -> int:
        return self.prior_operations_count + count

    def _find_target(self, target_id: str) -> ReconstructionTarget:
        for target in self.scenario.reconstruction_targets:
            if target.target_id == target_id:
                return target
        raise ScenarioValidationError(f"unknown reconstruction target {target_id!r}")

    def reconstruct_target(self, target: str | ReconstructionTarget) -> dict[str, Any]:
        """Reconstruct state for a scenario target, preserving engine semantics.

        ``operation_index`` / ``step_id`` targets are complete at operation
        boundaries.  ``frame`` targets report an explicit ``in_progress`` state
        when the frame lies strictly inside a multi-frame operation.
        """

        target_obj = self._find_target(target) if isinstance(target, str) else target
        scenario_op_count = len(self.scenario_operations)
        prior = self.prior_operations_count

        if target_obj.step_id is not None:
            end = 0
            for step in self.plan.steps:
                end += len(step.operations)
                if step.step.step_id == target_obj.step_id:
                    break
            scenario_index = end
            combined_index = prior + scenario_index
            state = self.timeline.reconstruct_at(operation_index=combined_index)
            return self._reconstruction_payload(
                target_obj,
                state=state,
                status="complete_at_operation_boundary",
                combined_index=combined_index,
                scenario_index=scenario_index,
                in_progress_operations=[],
                frame_info=None,
            )

        if target_obj.operation_index is not None:
            if target_obj.operation_index > scenario_op_count:
                raise ScenarioValidationError(
                    f"target {target_obj.target_id}: operation_index {target_obj.operation_index} "
                    f"exceeds scenario operation count {scenario_op_count}"
                )
            combined_index = prior + target_obj.operation_index
            state = self.timeline.reconstruct_at(operation_index=combined_index)
            return self._reconstruction_payload(
                target_obj,
                state=state,
                status="complete_at_operation_boundary",
                combined_index=combined_index,
                scenario_index=target_obj.operation_index,
                in_progress_operations=[],
                frame_info=None,
            )

        assert target_obj.frame is not None
        frame = target_obj.frame
        policy = self.scenario.frame_policy["multi_frame_operation_policy"]
        ops = self.combined_operations
        if self.scenario.frame_policy.get("frame_targets_require_complete_schedule", True):
            missing = [
                op.operation_id for op in ops
                if op.runtime_frame_start is None or op.runtime_frame_end is None
            ]
            if missing:
                raise ScenarioExecutionError(
                    f"target {target_obj.target_id}: frame-based reconstruction requires a complete "
                    f"runtime frame schedule; {len(missing)} operations have no frames "
                    f"(first {missing[0]}). Use an operation_index or step_id target."
                )
        complete_prefix = 0
        for op in ops:
            completion = op.runtime_frame_end if op.runtime_frame_end is not None else op.runtime_frame_start
            if completion is not None and completion <= frame:
                complete_prefix += 1
            else:
                break
        in_progress: list[dict[str, Any]] = []
        for op in ops[complete_prefix:]:
            if op.runtime_frame_start is not None and op.runtime_frame_start <= frame:
                in_progress.append({
                    "operation_id": op.operation_id,
                    "label": op.label,
                    "runtime_frame_start": op.runtime_frame_start,
                    "runtime_frame_end": op.runtime_frame_end,
                    "destination_range": range_hex(op.destination_start, op.destination_end),
                    "decoded_size": op.decoded_size,
                })
        next_pending = ops[complete_prefix] if complete_prefix < len(ops) else None
        if not in_progress:
            # Frame equals an operation boundary (between completed and next pending).
            if next_pending is not None and next_pending.runtime_frame_start is not None and next_pending.runtime_frame_start <= frame:
                # Defensive: should have been captured as in_progress above.
                raise ScenarioExecutionError(
                    f"target {target_obj.target_id}: overlapping operation schedule is not supported"
                )
            state = self.timeline.reconstruct_at(operation_index=complete_prefix)
            return self._reconstruction_payload(
                target_obj,
                state=state,
                status="complete_at_frame_boundary",
                combined_index=complete_prefix,
                scenario_index=max(0, complete_prefix - prior),
                in_progress_operations=[],
                frame_info={
                    "frame": frame,
                    "completed_operations": complete_prefix,
                    "next_pending_operation_id": next_pending.operation_id if next_pending else None,
                },
            )
        if policy == "operation_boundary_only":
            raise ScenarioExecutionError(
                f"target {target_obj.target_id}: frame {frame} lies inside multi-frame operation(s) "
                f"{[item['operation_id'] for item in in_progress]}; policy is operation_boundary_only"
            )
        # report_in_progress: state contains completed operations only; Phase 6
        # atomic operation semantics are preserved (in-progress op not applied).
        state = self.timeline.reconstruct_at(operation_index=complete_prefix)
        return self._reconstruction_payload(
            target_obj,
            state=state,
            status="in_progress",
            combined_index=complete_prefix,
            scenario_index=max(0, complete_prefix - prior),
            in_progress_operations=in_progress,
            frame_info={
                "frame": frame,
                "completed_operations": complete_prefix,
                "state_represents": (
                    "operations completed at or before the target frame; the in-progress "
                    "operation is NOT applied (Phase 6 atomic operation semantics preserved)"
                ),
            },
        )

    def _reconstruction_payload(
        self,
        target: ReconstructionTarget,
        *,
        state: ChrRamTimeline,
        status: str,
        combined_index: int,
        scenario_index: int,
        in_progress_operations: Sequence[Mapping[str, Any]],
        frame_info: Mapping[str, Any] | None,
    ) -> dict[str, Any]:
        coverage = state.coverage()
        known_bytes = coverage["known_bytes"]
        unknown_bytes = coverage["unknown_bytes"]
        payload: dict[str, Any] = {
            "target_id": target.target_id,
            "description": target.description,
            "status": status,
            "selectors": {
                "frame": target.frame,
                "operation_index": target.operation_index,
                "step_id": target.step_id,
            },
            "combined_operations_applied": combined_index,
            "scenario_operations_applied": scenario_index,
            "prior_operations_carried": self.prior_operations_count,
            "known_bytes": known_bytes,
            "unknown_bytes": unknown_bytes,
            "unknown_ranges": coverage["uncovered_ranges"],
            "covered_ranges": coverage["covered_ranges"],
            "reconstruction_emitted": unknown_bytes == 0,
            "in_progress_operations": [dict(item) for item in in_progress_operations],
            "frame_info": dict(frame_info) if frame_info is not None else None,
            "frame_policy": dict(self.scenario.frame_policy),
            "validated_by_independent_evidence": False,
        }
        if unknown_bytes == 0:
            payload["reconstruction_bytes"] = state.reconstructed_bytes()
            payload["reconstruction_sha256"] = sha256_bytes(payload["reconstruction_bytes"])
            payload["known_values_masked"] = payload["reconstruction_bytes"]
        else:
            masked = bytearray(state.size)
            for offset in range(state.size):
                value = state.value_at(offset)
                if value is not None:
                    masked[offset] = value
            payload["known_values_masked"] = bytes(masked)
        payload["known_values_masked_note"] = (
            "Only offsets with known_mask_bytes[offset] == 1 are defined; unknown offsets are "
            "placeholder bytes that must never be interpreted as zero or observed values."
        )
        payload["known_mask_bytes"] = state.known_mask_bytes()
        payload["known_mask_sha256"] = sha256_bytes(payload["known_mask_bytes"])
        return payload

    def scenario_provenance(self) -> dict[str, Any]:
        return {
            "schema": "rom-inspector-phase7-scenario-provenance/1",
            "module": MODULE_IDENTITY,
            "module_version": MODULE_VERSION,
            "scenario_id": self.scenario.scenario_id,
            "prg_sha256": self.plan.prg_sha256,
            "initial_state": self.scenario.initial_state.to_dict(),
            "input_script": {
                "windows": [window.to_dict() for window in self.scenario.input_windows],
                "sha256": input_script_sha256(self.scenario.input_windows),
            },
            "frame_policy": dict(self.scenario.frame_policy),
            "carryover": self.carryover,
            "steps": [result.to_dict() for result in self.step_results],
            "operations": list(self.provenance_records),
            "coverage": self.coverage(),
            "capture_refs": [ref.to_dict() for ref in self.scenario.capture_refs],
        }


def execute_scenario(
    plan: ScenarioPlan,
    *,
    prior_timeline: ChrRamTimeline | None = None,
    prior_scenario_id: str | None = None,
) -> ScenarioResult:
    """Execute a scenario plan with explicit initial-state and carryover policy."""

    scenario = plan.scenario
    kind = scenario.initial_state.kind
    timeline = ChrRamTimeline()
    carried: list[ChrWriteOperation] = []
    carryover: dict[str, Any] = {
        "initial_state_kind": kind,
        "prior_scenario_id": prior_scenario_id or scenario.initial_state.prior_scenario_id,
        "prior_operations_carried": 0,
        "prior_known_bytes": 0,
        "prior_total_writes": 0,
        "prior_operation_ids_sample": [],
        "carryover_policy": "none (unknown initial state)",
    }
    if kind == "power_on_unknown":
        if prior_timeline is not None:
            raise ScenarioExecutionError(
                "initial_state.kind is power_on_unknown but a prior_timeline was supplied"
            )
    elif kind in ("prior_scenario_state", "external_anchor"):
        if prior_timeline is None:
            raise ScenarioExecutionError(
                f"initial_state.kind {kind!r} requires a prior_timeline with documented provenance"
            )
        prior_ops = list(prior_timeline.operations)
        if not prior_ops:
            raise ScenarioExecutionError("prior_timeline has no operations to carry over")
        for index, op in enumerate(prior_ops, start=1):
            if op.sequence_number is None:
                op = replace(op, sequence_number=index)
            elif op.sequence_number != index:
                raise ScenarioExecutionError(
                    f"prior operation {op.operation_id} sequence_number {op.sequence_number} "
                    f"does not match carryover order {index}"
                )
            timeline.apply(op)
            carried.append(op)
        coverage = prior_timeline.coverage()
        carryover = {
            "initial_state_kind": kind,
            "prior_scenario_id": prior_scenario_id or scenario.initial_state.prior_scenario_id,
            "prior_operations_carried": len(carried),
            "prior_known_bytes": coverage["known_bytes"],
            "prior_unknown_bytes": coverage["unknown_bytes"],
            "prior_total_writes": prior_timeline.total_writes,
            "prior_operation_ids_sample": [op.operation_id for op in carried[:5]],
            "carryover_policy": (
                "prior scenario operations re-applied through the unchanged Phase 6 engine; "
                "bytes not written by the new scenario remain prior-state final writers or unknown"
            ),
            "anchor_note": scenario.initial_state.anchor_note,
        }
    else:
        raise ScenarioValidationError(f"unsupported initial_state.kind {kind!r}")

    prior_ids = {op.operation_id for op in carried}
    scenario_ops: list[ChrWriteOperation] = []
    provenance_records: list[dict[str, Any]] = []
    step_results: list[ExecutionStepResult] = []
    seen_ids: set[str] = set()
    scenario_index = 0
    for planned in plan.steps:
        step = planned.step
        op_ids: list[str] = []
        step_frames: list[tuple[int | None, int | None]] = []
        timing_source = "none"
        for local_index, discovery_op in enumerate(planned.operations):
            scenario_index += 1
            combined_index = len(timeline.operations) + 1
            namespaced_id = f"OP-{discovery_op.operation_id}"
            if namespaced_id in prior_ids:
                raise ScenarioExecutionError(
                    f"operation ID collision with carried prior state: {namespaced_id}"
                )
            if namespaced_id in seen_ids:
                raise ScenarioExecutionError(f"duplicate operation ID in scenario: {namespaced_id}")
            seen_ids.add(namespaced_id)
            frame_spec: dict[str, Any] | None = None
            if step.operation_frames is not None:
                frame_spec = dict(step.operation_frames[local_index]) if step.operation_frames[local_index] is not None else None
            updates: dict[str, Any] = {
                "operation_id": namespaced_id,
                "sequence_number": combined_index,
            }
            runtime_observation = "not_recorded"
            evidence_refs = discovery_op.evidence_refs
            if frame_spec is not None:
                timing_source = "scenario_operation_frames"
                frame_start = frame_spec["frame_start"]
                frame_end = frame_spec.get("frame_end", frame_start)
                call_frame = frame_spec.get("call_frame", frame_start)
                updates["runtime_frame_start"] = frame_start
                updates["runtime_frame_end"] = frame_end
                updates["runtime_call_frame"] = call_frame
                runtime_observation = frame_spec.get("runtime_observation", "directly_observed")
                updates["runtime_observation"] = runtime_observation
                if frame_spec.get("evidence_refs"):
                    evidence_refs = tuple(frame_spec["evidence_refs"])
                    updates["evidence_refs"] = evidence_refs
                step_frames.append((frame_start, frame_end))
            else:
                step_frames.append((None, None))
            op = replace(discovery_op, **updates)
            summary = timeline.apply(op)
            scenario_ops.append(op)
            op_ids.append(namespaced_id)
            provenance_records.append(_scenario_provenance_record(
                op=op,
                step=step,
                scenario_index=scenario_index,
                combined_index=summary["sequence_number"],
                timing_source=timing_source if frame_spec is not None else "none",
                frame_spec=frame_spec,
            ))
        frame_starts = [start for start, _ in step_frames if start is not None]
        frame_ends = [end for _, end in step_frames if end is not None]
        step_start_index = scenario_index - len(planned.operations) + 1
        combined_start = len(timeline.operations) - len(planned.operations) + 1
        overlapped_windows = []
        if frame_starts:
            lo, hi = min(frame_starts), max(frame_ends)
            overlapped_windows = [
                window.to_dict() for window in scenario.input_windows
                if not (window.end < lo or window.start > hi)
            ]
        step_results.append(ExecutionStepResult(
            step_id=step.step_id,
            visit_index=step.visit_index,
            room_id=step.room_id,
            path=step.path,
            transition_reason=step.transition_reason,
            scenario_operation_index_start=step_start_index,
            scenario_operation_index_end=scenario_index,
            combined_operation_index_start=combined_start,
            combined_operation_index_end=len(timeline.operations),
            operation_ids=tuple(op_ids),
            frame_start=min(frame_starts) if frame_starts else None,
            frame_end=max(frame_ends) if frame_ends else None,
            timing_source=timing_source,
            runtime_observation=(
                "directly_observed" if timing_source == "scenario_operation_frames" else "not_recorded"
            ),
            input_windows_overlapped=tuple(overlapped_windows),
            notes=step.notes,
        ))

    return ScenarioResult(
        plan=plan,
        timeline=timeline,
        combined_operations=tuple(timeline.operations),
        scenario_operations=tuple(scenario_ops),
        prior_operations_count=len(carried),
        step_results=tuple(step_results),
        provenance_records=tuple(provenance_records),
        carryover=carryover,
    )


def _scenario_provenance_record(
    *,
    op: ChrWriteOperation,
    step: ScenarioStep,
    scenario_index: int,
    combined_index: int,
    timing_source: str,
    frame_spec: Mapping[str, Any] | None,
) -> dict[str, Any]:
    record = op.to_provenance_record()
    record.update({
        "scenario_step_id": step.step_id,
        "room_id": step.room_id,
        "room_id_hex": f"0x{step.room_id:02X}",
        "visit_index": step.visit_index,
        "path": step.path,
        "transition_reason": step.transition_reason,
        "scenario_operation_index": scenario_index,
        "combined_operation_index": combined_index,
        "timing_source": timing_source,
        "scenario_operation_frames": dict(frame_spec) if frame_spec is not None else None,
    })
    return record


# ---------------------------------------------------------------------------
# Generic runtime correlation adapter (validation only)
# ---------------------------------------------------------------------------

def _load_ndjson(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped:
                records.append(json.loads(stripped))
    return records


def _allowed_writer_pcs(op: ChrWriteOperation) -> set[int]:
    return set(tl.ALLOWED_WRITER_PCS.get(op.operation_type, ()))


def _match_operation_in_events(
    events: Sequence[Mapping[str, Any]],
    cursor: int,
    operation: ChrWriteOperation,
    *,
    max_scan: int | None = None,
) -> dict[str, Any]:
    """Locate the next trace CHR events matching an operation's address stream.

    Matching uses destination address sequence and allowed writer PCs (never
    capture values as construction input).  Events skipped before the match are
    reported as unattributed; they are not silently discarded.
    """

    size = operation.decoded_size
    allowed = _allowed_writer_pcs(operation)
    limit = len(events) - size
    if max_scan is not None:
        limit = min(limit, cursor + max_scan)
    start_found: int | None = None
    for candidate in range(cursor, limit + 1):
        ok = True
        for offset in range(size):
            event = events[candidate + offset]
            if event["ppu_address"] != operation.destination_start + offset:
                ok = False
                break
            if allowed and event["writer_pc"] not in allowed:
                ok = False
                break
        if ok:
            start_found = candidate
            break
    if start_found is None:
        return {"matched": False, "start_index": None, "end_index": None}
    return {"matched": True, "start_index": start_found, "end_index": start_found + size - 1}


def _session_record(
    operation: ChrWriteOperation,
    chunk: Sequence[Mapping[str, Any]],
    *,
    skipped: Sequence[Mapping[str, Any]],
    operation_index: int,
) -> dict[str, Any]:
    payload = operation.resolved_bytes()
    allowed = _allowed_writer_pcs(operation)
    address_mismatches = 0
    value_mismatches = 0
    writer_pc_mismatches = 0
    address_samples: list[dict[str, Any]] = []
    value_samples: list[dict[str, Any]] = []
    writer_samples: list[dict[str, Any]] = []
    writer_counts: dict[str, int] = {}
    cpu_frames: list[int] = []
    cpu_cycles: list[int] = []
    frame_write_counts: dict[int, int] = {}
    for offset, event in enumerate(chunk):
        expected_address = operation.destination_start + offset
        expected_value = payload[offset]
        pc_hex = event["writer_pc_hex"]
        writer_counts[pc_hex] = writer_counts.get(pc_hex, 0) + 1
        cpu_frames.append(event["cpu_frame"])
        cpu_cycles.append(event["cpu_cycle"])
        frame_write_counts[event["cpu_frame"]] = frame_write_counts.get(event["cpu_frame"], 0) + 1
        if event["ppu_address"] != expected_address:
            address_mismatches += 1
            if len(address_samples) < 4:
                address_samples.append({
                    "offset": offset,
                    "expected_hex": hex_u16(expected_address),
                    "observed_hex": event["ppu_address_hex"],
                })
        if event["value"] != expected_value:
            value_mismatches += 1
            if len(value_samples) < 4:
                value_samples.append({
                    "offset_in_operation": offset,
                    "address_hex": hex_u16(expected_address),
                    "expected_hex": f"{expected_value:02X}",
                    "observed_hex": f"{event['value']:02X}",
                })
        if allowed and event["writer_pc"] not in allowed:
            writer_pc_mismatches += 1
            if len(writer_samples) < 4:
                writer_samples.append({
                    "offset_in_operation": offset,
                    "observed_pc_hex": pc_hex,
                    "allowed_pc_hex": [hex_u16(pc) for pc in sorted(allowed)],
                })
    status = (
        "matched"
        if len(chunk) == operation.decoded_size
        and address_mismatches == 0
        and value_mismatches == 0
        and writer_pc_mismatches == 0
        else "mismatch"
    )
    return {
        "operation_index": operation_index,
        "operation_id": operation.operation_id,
        "operation_type": operation.operation_type,
        "label": operation.label,
        "destination_start": operation.destination_start,
        "destination_end": operation.destination_end,
        "destination_range": range_hex(operation.destination_start, operation.destination_end),
        "decoded_size": operation.decoded_size,
        "decoded_sha256": sha256_bytes(payload),
        "observed_write_count": len(chunk),
        "address_matches": len(chunk) - address_mismatches,
        "address_mismatches": address_mismatches,
        "address_mismatch_samples": address_samples,
        "value_matches": len(chunk) - value_mismatches,
        "value_mismatches": value_mismatches,
        "value_mismatch_samples": value_samples,
        "writer_pc_mismatches": writer_pc_mismatches,
        "writer_pc_mismatch_samples": writer_samples,
        "writer_pc_counts": dict(sorted(writer_counts.items())),
        "allowed_writer_pc_hex": [hex_u16(pc) for pc in sorted(allowed)],
        "cpu_frame_start": min(cpu_frames) if cpu_frames else None,
        "cpu_frame_end": max(cpu_frames) if cpu_frames else None,
        "cpu_frame_write_counts": {str(k): v for k, v in sorted(frame_write_counts.items())},
        "cpu_cycle_start": min(cpu_cycles) if cpu_cycles else None,
        "cpu_cycle_end": max(cpu_cycles) if cpu_cycles else None,
        "skipped_before_count": len(skipped),
        "skipped_before_summary": _summarize_events(skipped),
        "status": status,
    }


def _summarize_events(events: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if not events:
        return {"count": 0, "frames": [], "writer_pc_counts": {}, "address_pages": {}}
    frames = [event["cpu_frame"] for event in events]
    writer_counts: dict[str, int] = {}
    pages: dict[str, int] = {}
    for event in events:
        writer_counts[event["writer_pc_hex"]] = writer_counts.get(event["writer_pc_hex"], 0) + 1
        page = f"${event['ppu_address'] >> 8:02X}"
        pages[page] = pages.get(page, 0) + 1
    return {
        "count": len(events),
        "frame_min": min(frames),
        "frame_max": max(frames),
        "writer_pc_counts": dict(sorted(writer_counts.items())),
        "address_pages": dict(sorted(pages.items())),
        "first_events": [
            {
                "cpu_frame": event["cpu_frame"],
                "cpu_cycle": event["cpu_cycle"],
                "writer_pc_hex": event["writer_pc_hex"],
                "ppu_address_hex": event["ppu_address_hex"],
                "value_hex": f"{event['value']:02X}",
            }
            for event in list(events)[:5]
        ],
    }


def correlate_scenario_trace(
    operations: Sequence[ChrWriteOperation],
    trace_dir: Path | str,
    *,
    allow_unattributed: bool = True,
    require_no_trailing: bool = True,
) -> dict[str, Any]:
    """Correlate a scenario operation sequence with a MesenCE trace directory.

    The trace is strictly read-only validation.  Ordering follows CPU cycles
    and stream order; frames are recorded for reporting only.
    """

    trace_dir = Path(trace_dir)
    cpu_path = trace_dir / "cpu_ppu_reg_writes.ndjson"
    ppu_path = trace_dir / "ppu_bus_writes.ndjson"
    meta_path = trace_dir / "run_meta.json"
    for required in (cpu_path, ppu_path):
        if not required.is_file():
            raise ScenarioCorrelationError(f"required trace file missing: {required}")
    cpu_records = _load_ndjson(cpu_path)
    ppu_records = _load_ndjson(ppu_path)
    paired = tl.pair_ppu_writes(cpu_records, ppu_records)
    filtered = tl.filter_ppu_writes_by_address(paired)
    chr_events: list[dict[str, Any]] = []
    for event in filtered["chr_events"]:
        enriched = dict(event)
        enriched["writer_pc_hex"] = hex_u16(event["writer_pc"])
        enriched["ppu_address_hex"] = hex_u16(event["ppu_address"])
        chr_events.append(enriched)
    non_chr_events = filtered["non_chr_events"]

    sessions: list[dict[str, Any]] = []
    cursor = 0
    unattributed_ranges: list[dict[str, Any]] = []
    for op_index, operation in enumerate(operations, start=1):
        match = _match_operation_in_events(chr_events, cursor, operation)
        if not match["matched"]:
            sessions.append({
                "operation_index": op_index,
                "operation_id": operation.operation_id,
                "operation_type": operation.operation_type,
                "label": operation.label,
                "destination_range": range_hex(operation.destination_start, operation.destination_end),
                "decoded_size": operation.decoded_size,
                "status": "unmatched",
                "reason": (
                    f"no contiguous address/writer-PC match at or after CHR stream index {cursor} "
                    f"({len(chr_events)} total CHR events)"
                ),
            })
            continue
        start = match["start_index"]
        end = match["end_index"]
        skipped = chr_events[cursor:start]
        if skipped:
            unattributed_ranges.append({
                "chr_stream_index_start": cursor,
                "chr_stream_index_end": start - 1,
                "before_operation_id": operation.operation_id,
                "summary": _summarize_events(skipped),
            })
            if not allow_unattributed:
                raise ScenarioCorrelationError(
                    f"{len(skipped)} unattributed CHR writes before {operation.operation_id}"
                )
        chunk = chr_events[start:end + 1]
        record = _session_record(
            operation, chunk, skipped=skipped, operation_index=op_index
        )
        record["chr_stream_index_start"] = start
        record["chr_stream_index_end"] = end
        sessions.append(record)
        cursor = end + 1
    trailing = chr_events[cursor:]
    if trailing:
        unattributed_ranges.append({
            "chr_stream_index_start": cursor,
            "chr_stream_index_end": len(chr_events) - 1,
            "before_operation_id": None,
            "summary": _summarize_events(trailing),
        })
        if require_no_trailing and not allow_unattributed:
            raise ScenarioCorrelationError(f"{len(trailing)} trailing CHR writes unattributed")

    chr_writer_counts: dict[str, int] = {}
    for event in chr_events:
        chr_writer_counts[event["writer_pc_hex"]] = chr_writer_counts.get(event["writer_pc_hex"], 0) + 1
    matched_sessions = [s for s in sessions if s.get("status") == "matched"]
    mismatched_sessions = [s for s in sessions if s.get("status") == "mismatch"]
    unmatched_sessions = [s for s in sessions if s.get("status") == "unmatched"]
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else None
    truncated = meta.get("truncated") if isinstance(meta, dict) else None
    trace_complete = bool(meta and isinstance(truncated, dict) and not any(truncated.values()))
    expected_writes = sum(op.decoded_size for op in operations)
    all_matched = len(matched_sessions) == len(operations) and not unmatched_sessions and not mismatched_sessions
    total_address_mismatches = sum(s.get("address_mismatches", 0) for s in sessions)
    total_value_mismatches = sum(s.get("value_mismatches", 0) for s in sessions)
    total_writer_mismatches = sum(s.get("writer_pc_mismatches", 0) for s in sessions)
    status = (
        "passed"
        if (
            paired["value_mismatches"] == 0
            and paired["cycle_delta_mismatches"] == 0
            and all_matched
            and total_address_mismatches == 0
            and total_value_mismatches == 0
            and total_writer_mismatches == 0
            and trace_complete
            and (allow_unattributed or (not unattributed_ranges))
        )
        else "failed"
    )
    return {
        "schema": CORRELATION_SCHEMA,
        "module": MODULE_IDENTITY,
        "module_version": MODULE_VERSION,
        "trace_files": {
            "cpu_ppu_reg_writes": {
                "path": "cpu_ppu_reg_writes.ndjson",
                "sha256": tl.sha256_file(cpu_path),
                "size_bytes": cpu_path.stat().st_size,
            },
            "ppu_bus_writes": {
                "path": "ppu_bus_writes.ndjson",
                "sha256": tl.sha256_file(ppu_path),
                "size_bytes": ppu_path.stat().st_size,
            },
            "run_meta": (
                {
                    "path": "run_meta.json",
                    "sha256": tl.sha256_file(meta_path),
                    "size_bytes": meta_path.stat().st_size,
                }
                if meta_path.is_file() else None
            ),
        },
        "trace_completeness": {
            "run_meta_present": meta is not None,
            "truncated": truncated,
            "complete": trace_complete,
            "frames_captured": meta.get("frames_captured") if isinstance(meta, dict) else None,
            "counts": meta.get("counts") if isinstance(meta, dict) else None,
        },
        "pairing_checks": {
            "cpu_record_count": paired["cpu_record_count"],
            "cpu_2007_write_count": paired["cpu_2007_write_count"],
            "ppu_bus_write_count": paired["ppu_bus_write_count"],
            "paired_1_to_1": paired["cpu_2007_write_count"] == paired["ppu_bus_write_count"],
            "cycle_delta": 1,
            "cycle_delta_mismatches": paired["cycle_delta_mismatches"],
            "value_mismatches": paired["value_mismatches"],
            "frame_crossing_pair_count": paired["frame_crossing_pair_count"],
            "frame_crossing_pairs": paired["frame_crossing_pairs"],
            "cpu_cycles_non_decreasing": paired["cpu_cycles_non_decreasing"],
            "ppu_cycles_non_decreasing": paired["ppu_cycles_non_decreasing"],
        },
        "address_filter": {
            "chr_ram_range": "$0000-$1FFF",
            "rule": "A paired write is CHR-RAM only when the PPU-bus address is $0000-$1FFF.",
            "chr_write_count": len(chr_events),
            "non_chr_write_count": len(non_chr_events),
            "non_chr_writer_pc_counts": _count_by(non_chr_events, "writer_pc_hex"),
            "non_chr_address_pages": _count_pages(non_chr_events),
            "excluded_from_chr_timeline": True,
        },
        "chr_writes": {
            "observed_total": len(chr_events),
            "expected_total": expected_writes,
            "unique_addresses": len({event["ppu_address"] for event in chr_events}),
            "writer_pc_counts": dict(sorted(chr_writer_counts.items())),
            "writer_pc_classification": {
                hex_u16(pc): tl.classify_writer_pc(pc)
                for pc in sorted({event["writer_pc"] for event in chr_events})
            },
        },
        "sessions_expected": len(operations),
        "sessions_observed": len(sessions),
        "sessions": sessions,
        "unattributed_chr_writes": unattributed_ranges,
        "trailing_chr_write_count": len(trailing),
        "totals": {
            "observed_chr_writes": len(chr_events),
            "expected_chr_writes": expected_writes,
            "matched_sessions": len(matched_sessions),
            "mismatched_sessions": len(mismatched_sessions),
            "unmatched_sessions": len(unmatched_sessions),
            "address_mismatches": total_address_mismatches,
            "value_mismatches": total_value_mismatches,
            "writer_pc_mismatches": total_writer_mismatches,
            "all_sessions_matched": all_matched,
        },
        "ordering_basis": "CPU cycles and trace stream order; frame labels are reporting only.",
        "status": status,
    }


def _count_by(events: Sequence[Mapping[str, Any]], key: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for event in events:
        value = event[key]
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))


def _count_pages(events: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for event in events:
        page = f"${event['ppu_address'] >> 8:02X}"
        counts[page] = counts.get(page, 0) + 1
    return dict(sorted(counts.items()))


def extract_operation_timings(correlation: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return per-operation runtime frame/cycle timing from a correlation result."""

    timings: list[dict[str, Any]] = []
    for session in correlation.get("sessions", []):
        if session.get("status") != "matched":
            continue
        timings.append({
            "operation_id": session["operation_id"],
            "operation_index": session["operation_index"],
            "cpu_frame_start": session["cpu_frame_start"],
            "cpu_frame_end": session["cpu_frame_end"],
            "cpu_cycle_start": session["cpu_cycle_start"],
            "cpu_cycle_end": session["cpu_cycle_end"],
            "chr_stream_index_start": session["chr_stream_index_start"],
            "chr_stream_index_end": session["chr_stream_index_end"],
        })
    return timings


def reconstruct_in_progress_with_trace_prefix(
    result: ScenarioResult,
    target: str | ReconstructionTarget,
    correlation: Mapping[str, Any],
) -> dict[str, Any]:
    """Build an evidence-only state inside one multi-frame operation.

    The static operation payload supplies every byte; the independent runtime
    trace contributes only the timing count of writes completed by the target
    frame so that a prefix of the static decoded payload can be applied for
    snapshot comparison.  This is a validation artifact only and never feeds
    back into static reconstruction.
    """

    base = result.reconstruct_target(target)
    if base["status"] != "in_progress":
        base["partial_validation"] = None
        return base
    in_progress = base["in_progress_operations"]
    if len(in_progress) != 1:
        raise ScenarioExecutionError(
            "trace-prefix validation supports exactly one in-progress operation"
        )
    op_id = in_progress[0]["operation_id"]
    frame = base["selectors"]["frame"]
    session = next(
        (item for item in correlation.get("sessions", []) if item.get("operation_id") == op_id),
        None,
    )
    if session is None or session.get("status") != "matched":
        raise ScenarioCorrelationError(
            f"operation {op_id} has no matched runtime correlation session for trace-prefix validation"
        )
    counts = {int(key): value for key, value in session.get("cpu_frame_write_counts", {}).items()}
    writes_within = sum(value for key, value in counts.items() if key <= frame)
    operation = next(op for op in result.combined_operations if op.operation_id == op_id)
    if writes_within > operation.decoded_size:
        raise ScenarioCorrelationError(
            f"trace frame write count {writes_within} exceeds operation size {operation.decoded_size}"
        )
    complete_prefix = base["combined_operations_applied"]
    state = result.timeline.reconstruct_at(operation_index=complete_prefix)
    if writes_within > 0:
        payload = operation.resolved_bytes()
        prefix = payload[:writes_within]
        partial_op = replace(
            operation,
            operation_id=f"{operation.operation_id}-TRACE-PREFIX-F{frame}",
            sequence_number=complete_prefix + 1,
            decoded_size=writes_within,
            data=prefix,
            runtime_frame_start=frame,
            runtime_frame_end=frame,
            limitations=tuple(operation.limitations) + (
                "Evidence-only partial-prefix operation: static payload prefix selected by "
                "independent trace frame-write count; not part of the static reconstruction timeline.",
            ),
        )
        state.apply(partial_op)
    coverage = state.coverage()
    unknown_bytes = coverage["unknown_bytes"]
    evidence_payload: dict[str, Any] = {
        "target_id": base["target_id"],
        "description": base["description"],
        "status": "in_progress_trace_prefix_state",
        "selectors": base["selectors"],
        "combined_operations_applied": complete_prefix,
        "scenario_operations_applied": base["scenario_operations_applied"],
        "prior_operations_carried": result.prior_operations_count,
        "known_bytes": coverage["known_bytes"],
        "unknown_bytes": unknown_bytes,
        "unknown_ranges": coverage["uncovered_ranges"],
        "covered_ranges": coverage["covered_ranges"],
        "in_progress_operations": list(in_progress),
        "partial_validation": {
            "operation_id": op_id,
            "frame": frame,
            "trace_write_count_within_frame": writes_within,
            "operation_write_count": operation.decoded_size,
            "remaining_bytes_not_applied": operation.decoded_size - writes_within,
            "byte_source": "static decoded operation payload prefix",
            "timing_source": "independent runtime capture cpu_frame_write_counts",
            "evidence_only": True,
        },
        "validated_by_independent_evidence": False,
    }
    if unknown_bytes == 0:
        evidence_payload["reconstruction_bytes"] = state.reconstructed_bytes()
        evidence_payload["reconstruction_sha256"] = sha256_bytes(evidence_payload["reconstruction_bytes"])
        evidence_payload["known_values_masked"] = evidence_payload["reconstruction_bytes"]
    else:
        masked = bytearray(state.size)
        for offset in range(state.size):
            value = state.value_at(offset)
            if value is not None:
                masked[offset] = value
        evidence_payload["known_values_masked"] = bytes(masked)
    evidence_payload["known_mask_bytes"] = state.known_mask_bytes()
    evidence_payload["known_mask_sha256"] = sha256_bytes(evidence_payload["known_mask_bytes"])
    return evidence_payload


def compare_snapshot_to_reconstruction(
    reconstruction: Mapping[str, Any],
    snapshot_bytes: bytes,
    *,
    snapshot_sha256: str | None = None,
    snapshot_label: str = "",
) -> dict[str, Any]:
    """Separate known-byte comparison of a reconstruction payload to a snapshot.

    Unknown bytes are always skipped and reported explicitly, never filled.
    ``in_progress`` targets are reported as unvalidated for the in-progress
    operation; final snapshot matches never prove intermediate correctness.
    """

    snapshot = bytes(snapshot_bytes)
    if len(snapshot) != tl.CHR_RAM_SIZE:
        raise ScenarioValidationError(
            f"snapshot size {len(snapshot)} != CHR-RAM size {tl.CHR_RAM_SIZE}"
        )
    mask = reconstruction["known_mask_bytes"]
    if len(mask) != tl.CHR_RAM_SIZE:
        raise ScenarioValidationError("known mask size mismatch")
    matches = 0
    mismatches: list[dict[str, Any]] = []
    unknown_offsets: list[int] = []
    values = reconstruction.get("reconstruction_bytes")
    if values is None:
        values = reconstruction.get("known_values_masked")
    if values is None:
        raise ScenarioValidationError(
            "cannot compare unknown-masked reconstruction without known_values_masked"
        )
    for offset in range(tl.CHR_RAM_SIZE):
        if not mask[offset]:
            unknown_offsets.append(offset)
            continue
        reconstructed = values[offset]
        actual = snapshot[offset]
        if reconstructed == actual:
            matches += 1
        else:
            mismatches.append({
                "offset": offset,
                "offset_hex": hex_u16(offset),
                "reconstructed_hex": f"{reconstructed:02X}",
                "capture_hex": f"{actual:02X}",
            })
    compared = matches + len(mismatches)
    status = reconstruction["status"]
    in_progress = str(status).startswith("in_progress")
    if mismatches:
        outcome = "mismatch"
    elif unknown_offsets and in_progress:
        outcome = "in_progress_partial"
    elif unknown_offsets:
        outcome = "partial_unknown"
    elif in_progress:
        outcome = "in_progress_known_bytes_match"
    else:
        outcome = "matched"
    return {
        "target_id": reconstruction["target_id"],
        "snapshot_label": snapshot_label,
        "snapshot_sha256": snapshot_sha256 or sha256_bytes(snapshot),
        "reconstruction_status": status,
        "compared_known_bytes": compared,
        "unknown_skipped_bytes": len(unknown_offsets),
        "unknown_skipped_ranges": tl.ranges_from_mask(bytes(mask), known=False),
        "matches": matches,
        "mismatches": len(mismatches),
        "mismatch_entries": mismatches[:32],
        "known_bytes_all_match": len(mismatches) == 0,
        "complete_and_matching": len(mismatches) == 0 and not unknown_offsets,
        "in_progress_operations": list(reconstruction.get("in_progress_operations", [])),
        "outcome": outcome,
    }


def snapshot_compare_needs_values(reconstruction: Mapping[str, Any]) -> bool:
    return reconstruction.get("reconstruction_bytes") is None


def _masked_values_from_timeline_state(state: ChrRamTimeline) -> bytes:
    if state.size != tl.CHR_RAM_SIZE:
        raise ScenarioValidationError("unexpected timeline size")
    values = bytearray(state.size)
    for offset in range(state.size):
        value = state.value_at(offset)
        if value is not None:
            values[offset] = value
    return bytes(values)


__all__ = [
    "MODULE_IDENTITY",
    "MODULE_VERSION",
    "MODULE_OPERATION",
    "SCENARIO_SCHEMA",
    "CORRELATION_SCHEMA",
    "ScenarioError",
    "ScenarioValidationError",
    "ScenarioExecutionError",
    "ScenarioCorrelationError",
    "InputWindow",
    "ScenarioStep",
    "SnapshotTarget",
    "ReconstructionTarget",
    "CaptureRef",
    "InitialState",
    "Scenario",
    "ScenarioPlan",
    "PlannedStep",
    "ScenarioResult",
    "ExecutionStepResult",
    "scenario_from_dict",
    "load_scenario",
    "save_scenario",
    "input_script_sha256",
    "validate_scenario",
    "discover_scenario_steps",
    "plan_scenario",
    "execute_scenario",
    "correlate_scenario_trace",
    "extract_operation_timings",
    "reconstruct_in_progress_with_trace_prefix",
    "compare_snapshot_to_reconstruction",
    "snapshot_compare_needs_values",
    "sha256_bytes",
]
