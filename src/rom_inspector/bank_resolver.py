"""Static bank-state propagation and cross-bank call resolution (Phase 2, T3).

This module recognises mapper-71 bank-register writes in decoded 6502 code,
propagates abstract bank state through basic blocks/CFG, and emits a
deterministic ``cross_bank_resolution.json`` document in which every candidate
or resolved target carries the canonical five-field address mapping, status
(CONFIRMED / INFERRED / AMBIGUOUS / UNRESOLVED), evidence and assumptions.

Limitations are explicit: indirect stores (``STA (zp),Y`` etc.) are not modelled
as bank writes in v1; callee bank effects are summarised conservatively; sites
with insufficient evidence remain AMBIGUOUS or UNRESOLVED rather than being
guessed.
"""

from __future__ import annotations

import json
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any

from .address_model import AddressModelError, AddressRecord, AddressTranslator
from .code_analyzer import recursive_descent
from .cpu6502 import DecodedInstruction
from .mapper_profile import MapperProfile
from .rom_parser import ParsedRom

STATUS_CONFIRMED = "CONFIRMED"
STATUS_INFERRED = "INFERRED"
STATUS_AMBIGUOUS = "AMBIGUOUS"
STATUS_UNRESOLVED = "UNRESOLVED"
ALL_STATUSES = (STATUS_CONFIRMED, STATUS_INFERRED, STATUS_AMBIGUOUS, STATUS_UNRESOLVED)

RESOLUTION_SCHEMA = "rom-inspector-cross-bank-resolution/1"

RESET_ASSUMPTION = (
    "initial bank assumed 0 at reset (MAME reset convention; hardware power-on state is not specified by NESdev)"
)

_STORE_REGISTER = {"STA": "A", "STX": "X", "STY": "Y"}
_REG_LOAD_IMM = {"LDA": "A", "LDX": "X", "LDY": "Y"}
_REG_DESTINATIONS: dict[str, tuple[str, ...]] = {
    "LDA": ("A",), "PLA": ("A",), "TXA": ("A",), "TYA": ("A",), "ADC": ("A",), "SBC": ("A",),
    "AND": ("A",), "ORA": ("A",), "EOR": ("A",), "ASL": ("A",), "LSR": ("A",), "ROL": ("A",),
    "ROR": ("A",), "LAX": ("A", "X"), "LDX": ("X",), "TAX": ("X",), "TSX": ("X",), "INX": ("X",),
    "DEX": ("X",), "LDY": ("Y",), "TAY": ("Y",), "INY": ("Y",), "DEY": ("Y",),
}
_TRANSFERS = {"TAX": ("X", "A"), "TXA": ("A", "X"), "TAY": ("Y", "A"), "TYA": ("A", "Y")}


def _hex(value: int, width: int) -> str:
    return f"0x{value:0{width}X}"


@dataclass(frozen=True)
class BankWriteEvidence:
    instruction: AddressRecord
    text: str
    raw_bytes: str
    stored_value: int | None
    selected_bank: int | None
    source: str  # static_immediate | static_computed | static_table | unknown_write | reset_assumption
    write_address: int | None = None
    region: str = ""
    flags: tuple[str, ...] = ()
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["instruction"] = self.instruction.to_dict()
        data["write_address"] = f"0x{self.write_address:04X}" if self.write_address is not None else None
        data["flags"] = list(self.flags)
        return data


@dataclass(frozen=True)
class _BankState:
    banks: frozenset[int] = frozenset()
    unknown: bool = False
    evidence: tuple[BankWriteEvidence, ...] = ()
    assumptions: frozenset[str] = frozenset()
    quality: str = "unknown"  # direct | assumed | mixed | unknown

    @staticmethod
    def unknown_state() -> "_BankState":
        return _BankState(banks=frozenset(), unknown=True, quality="unknown")

    @staticmethod
    def reset_state(bank: int) -> "_BankState":
        return _BankState(
            banks=frozenset({bank}), unknown=False,
            evidence=(), assumptions=frozenset({RESET_ASSUMPTION}), quality="assumed",
        )

    @staticmethod
    def direct_state(bank: int, evidence: BankWriteEvidence, assumptions: frozenset[str] | None = None) -> "_BankState":
        return _BankState(
            banks=frozenset({bank}), unknown=False, evidence=(evidence,),
            assumptions=assumptions or frozenset(), quality="direct",
        )

    @staticmethod
    def unknown_after(evidence: BankWriteEvidence | None, prior: "_BankState", extra_assumption: str | None = None) -> "_BankState":
        ev = prior.evidence
        if evidence is not None:
            ev = _dedupe_evidence(ev + (evidence,))
        assumptions = set(prior.assumptions)
        if extra_assumption:
            assumptions.add(extra_assumption)
        return _BankState(
            banks=frozenset(), unknown=True, evidence=ev[:12],
            assumptions=frozenset(assumptions), quality="unknown",
        )

    def merged_with(self, other: "_BankState") -> "_BankState":
        banks = self.banks | other.banks
        unknown = self.unknown or other.unknown
        evidence = _dedupe_evidence(self.evidence + other.evidence)[:12]
        assumptions = self.assumptions | other.assumptions
        if not unknown and len(banks) == 1 and self.quality == other.quality == "direct" and not assumptions:
            quality = "direct"
        elif not unknown and len(banks) == 1 and (self.quality in ("direct", "assumed") and other.quality in ("direct", "assumed")):
            quality = "assumed"
        else:
            quality = "mixed"
        return _BankState(banks=banks, unknown=unknown, evidence=evidence, assumptions=assumptions, quality=quality)


def _dedupe_evidence(items: tuple[BankWriteEvidence, ...]) -> tuple[BankWriteEvidence, ...]:
    seen: set[tuple[int, str, int | None, str]] = set()
    out: list[BankWriteEvidence] = []
    for item in sorted(items, key=lambda e: (e.instruction.file_offset, e.source, e.text)):
        key = (item.instruction.file_offset, item.source, item.selected_bank, item.text)
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return tuple(out)


@dataclass
class CandidateTarget:
    bank: int
    target: AddressRecord
    status: str
    rationale: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "bank": self.bank,
            "target": self.target.to_dict(),
            "status": self.status,
            "rationale": self.rationale,
        }


class _ContextFailure(Exception):
    pass


class BankResolver:
    """Resolve cross-bank calls for the fixed bank (and optional extra maps)."""

    def __init__(
        self,
        rom: ParsedRom,
        binary_analysis: dict[str, Any],
        code_analysis: dict[str, Any],
        profile: MapperProfile,
        translator: AddressTranslator,
    ) -> None:
        self.rom = rom
        self.binary = binary_analysis
        self.code_analysis = code_analysis
        self.profile = profile
        self.translator = translator
        self.prg = rom.prg_rom
        self.notes: list[str] = []

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------
    def resolve(self, extra_instruction_maps: dict[int, dict[int, DecodedInstruction]] | None = None) -> dict[str, Any]:
        contexts: list[tuple[str, int, int, dict[int, DecodedInstruction], dict[int, _BankState]]] = []

        fixed_instructions, entries = self._fixed_bank_instructions()
        fixed_states = self._propagate(
            instructions=fixed_instructions,
            base=0xC000,
            context_bank=self.profile.fixed_bank,
            vector_entries=entries,
        )
        contexts.append(("fixed", self.profile.fixed_bank, 0xC000, fixed_instructions, fixed_states))

        if extra_instruction_maps:
            for bank, instr_map in sorted(extra_instruction_maps.items()):
                if bank == self.profile.fixed_bank:
                    continue
                states = self._propagate(
                    instructions=instr_map, base=0x8000, context_bank=bank, vector_entries=[]
                )
                contexts.append((f"bank{bank:02d}", bank, 0x8000, instr_map, states))

        sites: list[dict[str, Any]] = []
        site_counter = 0
        for context_name, bank, base, instructions, states in contexts:
            for addr in sorted(instructions):
                ins = instructions[addr]
                if ins.length <= 0:
                    continue
                state = states.get(addr)
                is_window_jump = (
                    ins.mnemonic in ("JSR", "JMP") and ins.mode == "abs"
                    and ins.value is not None and 0x8000 <= ins.value <= 0xBFFF
                )
                is_indirect_jump = ins.mnemonic == "JMP" and ins.mode == "ind"
                if not is_window_jump and not is_indirect_jump:
                    continue
                site_counter += 1
                sites.append(self._build_site(site_counter, context_name, bank, addr, ins, state, is_indirect_jump))

        summary = {status: 0 for status in ALL_STATUSES}
        for site in sites:
            summary[site["status"]] = summary.get(site["status"], 0) + 1

        doc = {
            "schema": RESOLUTION_SCHEMA,
            "rom": {
                "file_name": self.rom.file_name,
                "file_sha256": self.rom.file_sha256,
                "prg_sha256": self.rom.prg_sha256,
            },
            "mapper_profile": self.profile.to_dict(),
            "status_vocabulary": {
                "CONFIRMED": "statically proven bank value on all reaching paths from direct decoded writes; no unverified assumptions",
                "INFERRED": "derived using a documented modelling assumption or derived constant",
                "AMBIGUOUS": "multiple concrete candidate banks reach the site; no single target selected",
                "UNRESOLVED": "unknown bank state, indirect target, or insufficient evidence; no speculative target",
            },
            "contexts": [c[0] for c in contexts],
            "summary": {"total_sites": len(sites), "by_status": summary},
            "sites": sites,
            "assumptions": sorted({a for site in sites for a in site["assumptions"]} | {RESET_ASSUMPTION}),
            "notes": [
                "Static bank-state propagation only; runtime trace corroboration is a separate artifact (cross_bank_runtime_evidence.json).",
                "Indirect stores such as STA (zp),Y are not modelled as bank-register writes in Phase 2 v1.",
                "Callee bank effects are summarised conservatively: JSR into the $8000-$BFFF window leaves caller bank state unknown unless a decoded callee map with a preserving summary is supplied.",
                "Mapper 71 bank value is taken from the stored register value (A/X/Y) masked with 0x0F; the write address index does not select the bank (no bus conflicts).",
                "Stores to $E000-$FFFF are flagged cic_region; writes to $8000-$BFFF are not bank-changing for the mapper 71 submapper 0 profile.",
            ],
        }
        doc["notes"].extend(self.notes)
        return doc

    # ------------------------------------------------------------------
    # assembling fixed-bank instruction map
    # ------------------------------------------------------------------
    def _fixed_bank_instructions(self) -> tuple[dict[int, DecodedInstruction], list[int]]:
        plan = self.binary["bank_plan"]
        bank_size = int(plan["bank_size"])
        fixed_bank = self.profile.fixed_bank
        fixed_bytes = self.prg[fixed_bank * bank_size : (fixed_bank + 1) * bank_size]
        vectors = self.binary.get("vectors", {})
        entries: list[int] = []
        if vectors.get("available"):
            for key in ("reset", "nmi", "irq_brk"):
                addr = int(vectors[key]["address"])
                if 0xC000 <= addr <= 0xFFFF and addr not in entries:
                    entries.append(addr)
        descent = recursive_descent(fixed_bytes, 0xC000, entries)
        return dict(descent["instructions"]), entries

    # ------------------------------------------------------------------
    # dataflow
    # ------------------------------------------------------------------
    def _block_leaders(self, instructions: dict[int, DecodedInstruction], entries: list[int], base: int) -> set[int]:
        leaders: set[int] = set(entries)
        addresses = sorted(instructions)
        if addresses:
            leaders.add(addresses[0])
        for addr in addresses:
            ins = instructions[addr]
            nxt = addr + ins.length
            if ins.mnemonic in ("JSR", "JMP") and ins.mode == "abs" and ins.value is not None:
                if ins.value in instructions:
                    leaders.add(ins.value)
                if ins.mnemonic == "JSR" and nxt in instructions:
                    leaders.add(nxt)
            if ins.is_branch and ins.target is not None and ins.target in instructions:
                leaders.add(ins.target)
            if ins.is_branch or ins.mnemonic in ("JMP", "RTS", "RTI", "BRK", "JAM") or (
                ins.mnemonic == "JMP" and ins.mode == "ind"
            ):
                if nxt in instructions:
                    leaders.add(nxt)
        return leaders

    def _propagate(
        self,
        instructions: dict[int, DecodedInstruction],
        base: int,
        context_bank: int,
        vector_entries: list[int],
    ) -> dict[int, _BankState]:
        if not instructions:
            return {}
        leaders = self._block_leaders(instructions, vector_entries, base)
        state_in: dict[int, _BankState] = {}
        worklist: deque[int] = deque()
        queued: set[int] = set()

        def merge_at(addr: int, state: _BankState) -> None:
            if addr not in instructions:
                return
            current = state_in.get(addr)
            new_state = state if current is None else current.merged_with(state)
            if current is None or new_state != current:
                state_in[addr] = new_state
                if addr not in queued:
                    worklist.append(addr)
                    queued.add(addr)

        # Entry states: RESET starts with the modelled reset-bank assumption;
        # other vector entries start unknown. Bank-context maps start unknown.
        if context_bank == self.profile.fixed_bank and vector_entries:
            vectors = self.binary.get("vectors", {})
            reset_target = int(vectors["reset"]["address"]) if vectors.get("available") else None
            for entry in vector_entries:
                if entry == reset_target:
                    merge_at(entry, _BankState.reset_state(self.profile.initial_bank))
                else:
                    merge_at(entry, _BankState.unknown_state())
        else:
            for entry in vector_entries:
                merge_at(entry, _BankState.unknown_state())
            if not vector_entries:
                # Analyse any extra context from its first decoded instruction
                first = min(instructions)
                merge_at(first, _BankState.unknown_state())

        summary_cache: dict[int, bool] = {}
        steps = 0
        max_steps = 250_000

        while worklist and steps < max_steps:
            addr = worklist.popleft()
            queued.discard(addr)
            steps += 1
            ins = instructions.get(addr)
            if ins is None:
                continue
            state = state_in.get(addr, _BankState.unknown_state())
            next_addr = addr + ins.length

            write = self._bank_write_state(ins, addr, instructions, leaders, context_bank)
            if write is not None:
                state_after = write
            elif ins.mnemonic == "JSR":
                state_after = state
                target = ins.value if ins.mode == "abs" else None
                if target is not None:
                    if target in instructions:
                        # Interprocedural: propagate caller bank state into a
                        # same-context callee entry so its internal calls can resolve.
                        merge_at(target, state)
                        if self._callee_may_modify_bank(target, instructions, summary_cache):
                            state_after = _BankState.unknown_after(
                                None, state,
                                f"callee ${target:04X} may modify bank register (conservative summary)",
                            )
                    else:
                        state_after = _BankState.unknown_after(
                            None, state,
                            f"callee ${target:04X} outside analysed context may modify bank register",
                        )
            else:
                state_after = state

            if ins.mnemonic == "JSR":
                if next_addr in instructions:
                    merge_at(next_addr, state_after)
            elif ins.mnemonic == "JMP":
                if ins.mode == "abs" and ins.value is not None and ins.value in instructions:
                    merge_at(ins.value, state_after)
                # indirect/outside jumps have no successor in this context
            elif ins.is_branch:
                if ins.target is not None and ins.target in instructions:
                    merge_at(ins.target, state_after)
                if next_addr in instructions:
                    merge_at(next_addr, state_after)
            elif ins.mnemonic in ("RTS", "RTI", "BRK", "JAM") or ins.mnemonic == "???":
                continue
            else:
                if next_addr in instructions:
                    merge_at(next_addr, state_after)

        if steps >= max_steps:
            self.notes.append("Bank-state propagation reached iteration limit; remaining states are conservative.")
        return state_in

    # ------------------------------------------------------------------
    # bank-write recognition
    # ------------------------------------------------------------------
    def _bank_write_state(
        self,
        ins: DecodedInstruction,
        addr: int,
        instructions: dict[int, DecodedInstruction],
        leaders: set[int],
        context_bank: int,
    ) -> _BankState | None:
        reg = _STORE_REGISTER.get(ins.mnemonic)
        if reg is None:
            return None
        if ins.mode not in ("abs", "absx", "absy"):
            return None  # indirect stores not modelled in v1
        if ins.value is None:
            return None
        base_addr = ins.value
        index_reg = "X" if ins.mode == "absx" else ("Y" if ins.mode == "absy" else None)

        regs = self._simulate_register_constants(instructions, leaders, addr, context_bank)

        if index_reg is not None:
            index_value = regs.get(index_reg, (None, None))[0]
            if index_value is None:
                low = self.profile.bank_register_range[0]
                high = self.profile.bank_register_range[1]
                if base_addr <= high and base_addr + 0xFF >= low:
                    evidence = self._evidence(
                        addr, ins, None, None, "unknown_write", None, "",
                        context_bank=context_bank,
                        notes=f"indexed store with unknown {index_reg} index could target bank register range",
                    )
                    return _BankState.unknown_after(evidence, _BankState.unknown_state())
                return None
            effective = (base_addr + index_value) & 0xFFFF
        else:
            effective = base_addr

        lo, hi = self.profile.bank_register_range
        if not (lo <= effective <= hi):
            return None  # writes to $8000-$BFFF etc. are not bank-changing for this profile

        stored_value, value_source = regs.get(reg, (None, None))
        region = "C000-DFFF" if effective < 0xE000 else "E000-FFFF"
        flags = (
            ("cic_region",)
            if (self.profile.cic_region and self.profile.cic_region[0] <= effective <= self.profile.cic_region[1])
            else ()
        )

        if stored_value is None:
            evidence = self._evidence(
                addr, ins, None, None, "unknown_write", effective, region, flags=flags,
                context_bank=context_bank,
                notes=f"value stored to bank register from {reg} is not statically known",
            )
            return _BankState.unknown_after(evidence, _BankState.unknown_state())

        raw_bank = stored_value & self.profile.bank_value_mask
        bank = raw_bank % self.profile.prg_bank_count
        evidence = self._evidence(
            addr, ins, stored_value, bank, value_source or "static_computed", effective, region, flags=flags,
            context_bank=context_bank,
            notes=(
                f"bank {bank} selected from {reg}=${stored_value:02X} (mask 0x{self.profile.bank_value_mask:02X})"
                + (f"; indexed by {index_reg}=${regs[index_reg][0]:02X}" if index_reg else "")
                + ("; CIC stun region alias" if "cic_region" in flags else "")
            ),
        )
        assumptions = (
            frozenset()
            if value_source == "static_immediate"
            else frozenset({f"stored value derived via {value_source}"})
        )
        return _BankState.direct_state(bank, evidence, assumptions=assumptions)

    def _evidence(
        self,
        addr: int,
        ins: DecodedInstruction,
        stored_value: int | None,
        bank: int | None,
        source: str,
        write_address: int | None,
        region: str,
        flags: tuple[str, ...] = (),
        notes: str = "",
        context_bank: int | None = None,
    ) -> BankWriteEvidence:
        caller_bank = self.profile.fixed_bank if context_bank is None else context_bank
        try:
            record = self.translator.cpu_to_record(caller_bank, addr)
        except AddressModelError:
            record = self.translator.cpu_to_record(self.profile.fixed_bank, 0xFFF9)
        text = f"{ins.mnemonic} {ins.text}".strip()
        return BankWriteEvidence(
            instruction=record,
            text=text,
            raw_bytes=ins.raw.hex().upper(),
            stored_value=stored_value,
            selected_bank=bank,
            source=source,
            write_address=write_address,
            region=region,
            flags=flags,
            notes=notes,
        )

    # ------------------------------------------------------------------
    # register constant simulation inside a basic block
    # ------------------------------------------------------------------
    def _simulate_register_constants(
        self,
        instructions: dict[int, DecodedInstruction],
        leaders: set[int],
        target_addr: int,
        context_bank: int,
    ) -> dict[str, tuple[int | None, str | None]]:
        # Find the latest block leader <= target_addr that is reachable along
        # contiguous decoded addresses (leaders split blocks).
        addresses = sorted(a for a in instructions if a <= target_addr)
        if not addresses:
            return {"A": (None, None), "X": (None, None), "Y": (None, None)}
        start_index = 0
        for idx, a in enumerate(addresses):
            if a in leaders:
                start_index = idx
        if addresses[start_index] > target_addr:
            start_index = 0
        regs: dict[str, tuple[int | None, str | None]] = {"A": (None, None), "X": (None, None), "Y": (None, None)}

        prev_end: int | None = None
        for a in addresses[start_index:]:
            if prev_end is not None and a != prev_end:
                # Non-contiguous gap inside block: reset constants conservatively.
                regs = {"A": (None, None), "X": (None, None), "Y": (None, None)}
            ins = instructions[a]
            if a == target_addr:
                break
            prev_end = a + ins.length
            if ins.mnemonic in _REG_LOAD_IMM and ins.mode == "imm" and ins.value is not None:
                regs[_REG_LOAD_IMM[ins.mnemonic]] = (ins.value, "static_immediate")
                continue
            if ins.mnemonic in _TRANSFERS:
                dst, src = _TRANSFERS[ins.mnemonic]
                regs[dst] = regs[src]
                continue
            if ins.mnemonic in ("INX", "DEX", "INY", "DEY") and ins.mnemonic in _REG_DESTINATIONS:
                dest = _REG_DESTINATIONS[ins.mnemonic][0]
                val, src = regs[dest]
                if val is not None:
                    delta = 1 if ins.mnemonic.startswith("IN") else -1
                    regs[dest] = ((val + delta) & 0xFF, "static_computed")
                continue
            # Fixed-bank table reads: LDA abs,X / LDA abs,Y / LDA abs with known address
            if ins.mnemonic in ("LDA", "LDX", "LDY") and ins.mode in ("abs", "absx", "absy"):
                dest = _REG_LOAD_IMM[ins.mnemonic]
                if ins.value is None:
                    regs[dest] = (None, None)
                    continue
                addr_read: int | None = None
                if ins.mode == "abs":
                    addr_read = ins.value
                else:
                    idx_reg = "X" if ins.mode == "absx" else "Y"
                    idx_val = regs[idx_reg][0]
                    if idx_val is not None:
                        addr_read = (ins.value + idx_val) & 0xFFFF
                if addr_read is not None and 0xC000 <= addr_read <= 0xFFFF:
                    try:
                        rec = self.translator.cpu_to_record(self.profile.fixed_bank, addr_read)
                        byte = self.prg[rec.prg_offset]
                        regs[dest] = (byte, "static_table")
                        continue
                    except AddressModelError:
                        pass
                regs[dest] = (None, None)
                continue
            # Instructions that write registers/memory: invalidate affected registers.
            if ins.mnemonic in _REG_DESTINATIONS:
                dests = _REG_DESTINATIONS[ins.mnemonic]
                if ins.mnemonic in ("ASL", "LSR", "ROL", "ROR") and ins.mode != "acc":
                    # memory RMW: does not alter A register
                    continue
                if ins.mnemonic == "LAX":
                    dests = ("A", "X")
                for dest in dests:
                    regs[dest] = (None, None)
                continue
            if ins.mnemonic in ("PLA", "TXS", "TSX", "PLP", "RTI", "RTS", "JSR"):
                if ins.mnemonic == "PLA":
                    regs["A"] = (None, None)
                elif ins.mnemonic == "TSX":
                    regs["X"] = (None, None)
                elif ins.mnemonic == "JSR":
                    regs = {"A": (None, None), "X": (None, None), "Y": (None, None)}
                continue
            # Unknown/illegal/non-register instruction: leave registers unchanged.
        return regs

    # ------------------------------------------------------------------
    # conservative callee summary
    # ------------------------------------------------------------------
    def _callee_may_modify_bank(
        self,
        target: int,
        instructions: dict[int, DecodedInstruction],
        cache: dict[int, bool],
    ) -> bool:
        if target in cache:
            return cache[target]
        visiting: set[int] = set()
        stack = [target]
        result = False
        while stack:
            addr = stack.pop()
            if addr in visiting:
                continue
            visiting.add(addr)
            ins = instructions.get(addr)
            if ins is None:
                result = True
                break
            if self._instruction_potentially_writes_bank_register(ins):
                result = True
                break
            nxt = addr + ins.length
            if ins.mnemonic == "JSR":
                if ins.mode == "abs" and ins.value is not None and ins.value in instructions:
                    stack.append(ins.value)
                    if nxt in instructions:
                        stack.append(nxt)
                else:
                    result = True
                    break
            elif ins.mnemonic == "JMP":
                if ins.mode == "abs" and ins.value is not None and ins.value in instructions:
                    stack.append(ins.value)
                else:
                    result = True
                    break
            elif ins.is_branch:
                if ins.target is not None:
                    if ins.target in instructions:
                        stack.append(ins.target)
                    else:
                        result = True
                        break
                if nxt in instructions:
                    stack.append(nxt)
            elif ins.mnemonic in ("RTS", "RTI", "BRK", "JAM", "???"):
                continue
            else:
                if nxt in instructions:
                    stack.append(nxt)
        cache[target] = result
        return result

    def _instruction_potentially_writes_bank_register(self, ins: DecodedInstruction) -> bool:
        if ins.mnemonic not in _STORE_REGISTER:
            return False
        lo, hi = self.profile.bank_register_range
        if ins.value is None:
            return False
        if ins.mode == "abs":
            return lo <= ins.value <= hi
        if ins.mode in ("absx", "absy"):
            return ins.value <= hi and ins.value + 0xFF >= lo
        return False

    # ------------------------------------------------------------------
    # site construction
    # ------------------------------------------------------------------
    def _build_site(
        self,
        index: int,
        context_name: str,
        context_bank: int,
        addr: int,
        ins: DecodedInstruction,
        state: _BankState | None,
        is_indirect: bool,
    ) -> dict[str, Any]:
        site_id = f"S{index:03d}_{addr:04X}"
        try:
            caller = self.translator.cpu_to_record(context_bank, addr)
        except AddressModelError:
            caller = self.translator.cpu_to_record(self.profile.fixed_bank, addr)
        target_cpu = None if is_indirect else int(ins.value)  # type: ignore[arg-type]
        call_kind = "JMP_INDIRECT" if is_indirect else ins.mnemonic
        assumptions = sorted(state.assumptions) if state is not None else []
        evidence = [e.to_dict() for e in state.evidence] if state is not None else []
        evidence_sources = sorted({e.source for e in state.evidence}) if state is not None else []
        if "unknown_write" in evidence_sources:
            evidence_sources.append("unknown_write")

        selected_bank: int | None = None
        target_record: AddressRecord | None = None
        candidates: list[CandidateTarget] = []
        status = STATUS_UNRESOLVED
        notes = ""

        if is_indirect:
            ptr = ins.value
            if ptr is None:
                loc = "unknown pointer"
            elif 0x0000 <= ptr < 0x2000:
                loc = "CPU RAM / zero page pointer (runtime-dependent)"
            elif 0x2000 <= ptr <= 0x401F:
                loc = "hardware register pointer"
            else:
                loc = "outside fixed bank (runtime-dependent or other region)"
            notes = f"indirect jump target unresolved ({loc} at ${ptr:04X})" if ptr is not None else "indirect jump target unresolved"
            status = STATUS_UNRESOLVED
        elif state is None:
            status = STATUS_UNRESOLVED
            notes = "call instruction not reached by static bank-state propagation"
        elif not state.unknown and len(state.banks) == 1:
            bank = next(iter(state.banks))
            try:
                target_record = self.translator.cpu_to_record(bank, target_cpu)  # type: ignore[arg-type]
                selected_bank = bank
                if state.quality == "direct" and not state.assumptions:
                    status = STATUS_CONFIRMED
                else:
                    status = STATUS_INFERRED
            except AddressModelError as exc:
                status = STATUS_UNRESOLVED
                notes = f"bank/address mapping invalid: {exc}"
        elif state.banks:
            status = STATUS_AMBIGUOUS
            for bank in sorted(state.banks):
                try:
                    rec = self.translator.cpu_to_record(bank, target_cpu)  # type: ignore[arg-type]
                    candidates.append(
                        CandidateTarget(
                            bank=bank, target=rec, status=STATUS_AMBIGUOUS,
                            rationale="candidate bank from merged/unknown static bank state",
                        )
                    )
                except AddressModelError:
                    continue
            if not candidates:
                status = STATUS_UNRESOLVED
            notes = f"multiple candidate banks reach this site: {sorted(state.banks)}"
        else:
            status = STATUS_UNRESOLVED
            notes = "bank state unknown (TOP) at call site: " + ("; ".join(assumptions) if assumptions else "no concrete bank evidence")

        return {
            "site_id": site_id,
            "context": context_name,
            "caller": caller.to_dict(),
            "instruction": {
                "cpu_address": f"0x{addr:04X}",
                "mnemonic": ins.mnemonic,
                "mode": ins.mode,
                "raw_bytes": ins.raw.hex().upper(),
                "text": f"{ins.mnemonic} {ins.text}".strip(),
            },
            "call_kind": call_kind,
            "target_cpu_address": f"0x{target_cpu:04X}" if target_cpu is not None else None,
            "selected_bank": selected_bank,
            "target": target_record.to_dict() if target_record is not None else None,
            "status": status,
            "candidates": [c.to_dict() for c in candidates],
            "evidence": evidence,
            "evidence_sources": evidence_sources,
            "assumptions": assumptions,
            "notes": notes,
        }


def resolve_cross_bank_calls(
    rom: ParsedRom,
    binary_analysis: dict[str, Any],
    code_analysis: dict[str, Any],
    profile: MapperProfile,
    translator: AddressTranslator,
    extra_instruction_maps: dict[int, dict[int, DecodedInstruction]] | None = None,
) -> dict[str, Any]:
    """Convenience wrapper around :class:`BankResolver`."""

    return BankResolver(rom, binary_analysis, code_analysis, profile, translator).resolve(extra_instruction_maps)


def write_resolution_json(document: dict[str, Any], path) -> None:
    path.write_text(json.dumps(document, indent=2, sort_keys=False), encoding="utf-8")
