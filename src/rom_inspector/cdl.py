"""FCEUX Code/Data Logger (.cdl) parsing and canonical evidence mapping (Phase 3A).

A FCEUX ``.cdl`` file is one flag byte per physical PRG-ROM byte followed by one
flag byte per CHR-ROM byte when CHR-ROM is present.  For CHR-RAM games the file
contains only the PRG part.  The byte index is the physical PRG-ROM offset
(FCEUX ``GetPRGAddress``), not a CPU address or a bank number, so it maps
directly onto the canonical five-field :class:`AddressRecord` model via
:meth:`AddressTranslator.prg_offset_to_record`.

This module is read-only analysis code: it never modifies ROMs, existing run
directories, the ROM Inspector hardware profile, or emulator configuration.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator

from .address_model import AddressRecord, AddressTranslator

CDL_SCHEMA = "rom-inspector-cdl/1"
CDL_ANALYSIS_SCHEMA = "rom-inspector-cdl-analysis/1"
CDL_JOIN_SCHEMA = "rom-inspector-cdl-join/1"

# FCEUX PRG flag bits (src/debug.cpp LogCDData / LogCDVectors, v2.8.1).
CDL_PRG_CODE = 0x01
CDL_PRG_DATA = 0x02
CDL_PRG_AREA_MASK = 0x0C
CDL_PRG_INDIRECT_CODE = 0x10
CDL_PRG_INDIRECT_DATA = 0x20
CDL_PRG_UNUSED = 0x40
CDL_PRG_BELOW_8000 = 0x80

# FCEUX CHR flag bits (src/ppu.cpp, v2.8.1).
CDL_CHR_DRAWN = 0x01
CDL_CHR_READ_2007 = 0x02

CPU_AREA_LABELS = {
    0x00: "$8000-$9FFF",
    0x04: "$A000-$BFFF",
    0x08: "$C000-$DFFF",
    0x0C: "$E000-$FFFF",
}

PRG_FLAG_SEMANTICS = {
    "0x01": "executed as code",
    "0x02": "read as data",
    "0x0C": "8 KiB CPU area at first logged access (0x00=$8000, 0x04=$A000, 0x08=$C000, 0x0C=$E000)",
    "0x10": "code reached through an indirect JMP ($nnnn)",
    "0x20": "data read through an indirect pointer (($nn,X) / ($nn),Y)",
    "0x40": "unused by FCEUX",
    "0x80": "accessed while mapped below $8000 (e.g. $6000-$7FFF)",
}

CDL_LIMITATIONS = (
    "CDL is cumulative (flags are only ever added): it carries no event order, cycle, frame, "
    "register, mapper-write or bank-transition evidence.",
    "FCEUX sets flag bits (including the 0x0C 8 KiB CPU-area bits and the indirect bits) only on the "
    "first logged access per physical byte (LogCDData skips bytes already marked code/data); those "
    "bits can therefore be stale if a byte is later reached from another CPU area.",
    "The CDL byte index is the physical PRG-ROM offset (GetPRGAddress subtracts the PRG base pointer "
    "from the mapped page pointer), not a CPU address or bank number. The file has no header, version "
    "or ROM hash; association is by filename and must be validated externally.",
    "CHR-RAM coverage is not persisted in the .cdl file (FCEUX sets cdloggerVideoDataSize to 0 for "
    "CHR-RAM); the file for this ROM contains PRG bytes only.",
    "Emulator-model limitation (not a change to the ROM Inspector hardware profile): FCEUX 2.8.1 "
    "mapper 71 write decoding (src/boards/71.cpp M71Write) treats writes to $8000-$BFFF other than "
    "$9000-$9FFF as bank-register writes, whereas the ROM Inspector mapper 71 submapper 0 profile "
    "treats $8000-$BFFF as monitored non-bank windows. The captured v2 trace observed zero writes to "
    "that window, so this difference was not exercised by this ROM.",
    "Emulator-model limitation (not a change to the ROM Inspector hardware profile): FCEUX 2.8.1 does "
    "not model the $E000-$FFFF CIC stun latch; writes there still set the mapper 71 bank register in "
    "FCEUX. The ROM Inspector profile records the CIC region separately.",
)


class CdlError(ValueError):
    """Invalid CDL file, size or flag query."""


@dataclass(frozen=True)
class CdlImage:
    """Parsed CDL mask with one flag byte per physical PRG (and optional CHR) byte."""

    prg: bytes
    chr: bytes = b""
    source: str | None = None
    sources: tuple[str, ...] = ()
    file_sha256: str | None = None

    @property
    def prg_size(self) -> int:
        return len(self.prg)

    @property
    def chr_size(self) -> int:
        return len(self.chr)

    def _check_prg_offset(self, offset: int) -> int:
        if not isinstance(offset, int) or isinstance(offset, bool) or not (0 <= offset < len(self.prg)):
            raise CdlError(f"PRG offset {offset!r} outside 0..{len(self.prg) - 1}")
        return offset

    def prg_byte(self, offset: int) -> int:
        return self.prg[self._check_prg_offset(offset)]

    def is_code(self, offset: int) -> bool:
        return bool(self.prg_byte(offset) & CDL_PRG_CODE)

    def is_data(self, offset: int) -> bool:
        return bool(self.prg_byte(offset) & CDL_PRG_DATA)

    def is_indirect_code(self, offset: int) -> bool:
        return bool(self.prg_byte(offset) & CDL_PRG_INDIRECT_CODE)

    def is_indirect_data(self, offset: int) -> bool:
        return bool(self.prg_byte(offset) & CDL_PRG_INDIRECT_DATA)

    def cpu_area_bits(self, offset: int) -> int:
        return self.prg_byte(offset) & CDL_PRG_AREA_MASK

    def accessed_below_8000(self, offset: int) -> bool:
        return bool(self.prg_byte(offset) & CDL_PRG_BELOW_8000)

    def classification(self, offset: int) -> str:
        flag = self.prg_byte(offset)
        code = bool(flag & CDL_PRG_CODE)
        data = bool(flag & CDL_PRG_DATA)
        if code and data:
            return "code_and_data"
        if code:
            return "code"
        if data:
            return "data"
        return "unlogged"

    def prg_flag_counts(self) -> dict[str, int]:
        code = data = both = indirect_code = indirect_data = below = 0
        for flag in self.prg:
            c = bool(flag & CDL_PRG_CODE)
            d = bool(flag & CDL_PRG_DATA)
            code += int(c)
            data += int(d)
            both += int(c and d)
            indirect_code += int(bool(flag & CDL_PRG_INDIRECT_CODE))
            indirect_data += int(bool(flag & CDL_PRG_INDIRECT_DATA))
            below += int(bool(flag & CDL_PRG_BELOW_8000))
        return {
            "code_bytes": code,
            "data_bytes": data,
            "both_bytes": both,
            "unlogged_bytes": len(self.prg) - sum(1 for flag in self.prg if flag & (CDL_PRG_CODE | CDL_PRG_DATA)),
            "indirect_code_bytes": indirect_code,
            "indirect_data_bytes": indirect_data,
            "below_8000_bytes": below,
        }

    def chr_flag_counts(self) -> dict[str, int]:
        drawn = sum(1 for flag in self.chr if flag & CDL_CHR_DRAWN)
        read_2007 = sum(1 for flag in self.chr if flag & CDL_CHR_READ_2007)
        return {
            "chr_size": len(self.chr),
            "drawn_bytes": drawn,
            "read_2007_bytes": read_2007,
            "unlogged_bytes": len(self.chr) - sum(1 for flag in self.chr if flag & (CDL_CHR_DRAWN | CDL_CHR_READ_2007)),
        }

    def record_for_prg_offset(self, translator: AddressTranslator, prg_offset: int) -> AddressRecord:
        """Map a CDL PRG byte index to the canonical five-field address record."""

        self._check_prg_offset(prg_offset)
        return translator.prg_offset_to_record(prg_offset)

    def merged_with(self, other: "CdlImage") -> "CdlImage":
        if self.prg_size != other.prg_size or self.chr_size != other.chr_size:
            raise CdlError(
                "CDL merge requires identical PRG/CHR sizes: "
                f"({self.prg_size}, {self.chr_size}) vs ({other.prg_size}, {other.chr_size})"
            )
        prg = bytes(a | b for a, b in zip(self.prg, other.prg))
        chr_bytes = bytes(a | b for a, b in zip(self.chr, other.chr))
        sources = tuple(dict.fromkeys((*self.sources, *other.sources)))
        if not sources:
            sources = tuple(s for s in (self.source, other.source) if s)
        sha = hashlib.sha256(prg + chr_bytes).hexdigest()
        return CdlImage(prg=prg, chr=chr_bytes, source=None, sources=sources, file_sha256=sha)


def parse_cdl(
    data: bytes | bytearray,
    *,
    prg_size: int,
    chr_size: int = 0,
    source: str | None = None,
) -> CdlImage:
    """Parse raw CDL bytes, validating the exact expected PRG+CHR length."""

    if not isinstance(data, (bytes, bytearray)):
        raise CdlError("CDL data must be bytes")
    if not isinstance(prg_size, int) or isinstance(prg_size, bool) or prg_size <= 0:
        raise CdlError(f"prg_size must be a positive integer; got {prg_size!r}")
    if not isinstance(chr_size, int) or isinstance(chr_size, bool) or chr_size < 0:
        raise CdlError(f"chr_size must be a non-negative integer; got {chr_size!r}")
    raw = bytes(data)
    expected = prg_size + chr_size
    if len(raw) != expected:
        raise CdlError(
            f"CDL size {len(raw)} does not match expected {expected} ({prg_size} PRG + {chr_size} CHR)"
        )
    return CdlImage(
        prg=raw[:prg_size],
        chr=raw[prg_size:],
        source=source,
        sources=(source,) if source else (),
        file_sha256=hashlib.sha256(raw).hexdigest(),
    )


def load_cdl(
    path: str | Path,
    *,
    prg_size: int,
    chr_size: int = 0,
) -> CdlImage:
    """Load and validate a `.cdl` file from disk."""

    cdl_path = Path(path)
    try:
        data = cdl_path.read_bytes()
    except OSError as exc:
        raise CdlError(f"cannot read CDL file {cdl_path}: {exc}") from exc
    return parse_cdl(data, prg_size=prg_size, chr_size=chr_size, source=str(cdl_path))


def summarize_prg(image: CdlImage, translator: AddressTranslator) -> dict[str, Any]:
    """Summarize PRG coverage per physical bank using the canonical address model."""

    profile = translator.profile
    bank_size = profile.prg_bank_size
    expected_prg = bank_size * profile.prg_bank_count
    if image.prg_size != expected_prg:
        raise CdlError(
            f"CDL PRG size {image.prg_size} does not match mapper profile PRG size {expected_prg}"
        )
    banks: list[dict[str, Any]] = []
    totals = {
        "prg_size": image.prg_size,
        "chr_size": image.chr_size,
        "code_bytes": 0,
        "data_bytes": 0,
        "both_bytes": 0,
        "unlogged_bytes": 0,
        "indirect_code_bytes": 0,
        "indirect_data_bytes": 0,
        "below_8000_bytes": 0,
    }
    for bank in range(profile.prg_bank_count):
        chunk = image.prg[bank * bank_size : (bank + 1) * bank_size]
        base = translator.bank_offset_to_record(bank, 0)
        start_cpu, end_cpu, window = profile.bank_window(bank)
        area_counts: Counter[str] = Counter()
        code = data = both = indirect_code = indirect_data = below = 0
        for flag in chunk:
            c = bool(flag & CDL_PRG_CODE)
            d = bool(flag & CDL_PRG_DATA)
            code += int(c)
            data += int(d)
            both += int(c and d)
            indirect_code += int(bool(flag & CDL_PRG_INDIRECT_CODE))
            indirect_data += int(bool(flag & CDL_PRG_INDIRECT_DATA))
            below += int(bool(flag & CDL_PRG_BELOW_8000))
            if flag & (CDL_PRG_CODE | CDL_PRG_DATA):
                area_counts[CPU_AREA_LABELS[flag & CDL_PRG_AREA_MASK]] += 1
        unlogged = len(chunk) - sum(1 for flag in chunk if flag & (CDL_PRG_CODE | CDL_PRG_DATA))
        data_dict = {
            "physical_bank": bank,
            "role": "fixed" if bank == profile.fixed_bank else "switchable",
            "window": window,
            "cpu_window": [f"0x{start_cpu:04X}", f"0x{end_cpu:04X}"],
            "prg_offset_base": f"0x{base.prg_offset:05X}",
            "file_offset_base": f"0x{base.file_offset:06X}",
            "code_bytes": code,
            "data_bytes": data,
            "both_bytes": both,
            "unlogged_bytes": unlogged,
            "indirect_code_bytes": indirect_code,
            "indirect_data_bytes": indirect_data,
            "below_8000_bytes": below,
            "first_access_cpu_area_counts": dict(sorted(area_counts.items())),
        }
        banks.append(data_dict)
        for key in ("code_bytes", "data_bytes", "both_bytes", "unlogged_bytes", "indirect_code_bytes", "indirect_data_bytes", "below_8000_bytes"):
            totals[key] += data_dict[key]
    return {
        "schema": CDL_SCHEMA,
        "source": image.source,
        "sources": list(image.sources),
        "file_sha256": image.file_sha256,
        "prg_size": image.prg_size,
        "chr_size": image.chr_size,
        "prg_file_offset": f"0x{translator.prg_file_offset:02X}",
        "flag_semantics": PRG_FLAG_SEMANTICS,
        "chr_flag_counts": image.chr_flag_counts(),
        "totals": totals,
        "banks": banks,
        "limitations": list(CDL_LIMITATIONS),
    }


def _parse_prg_offset(value: Any) -> int:
    if isinstance(value, bool):
        raise CdlError(f"invalid PRG offset: {value!r}")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        return int(value.strip(), 0)
    raise CdlError(f"invalid PRG offset: {value!r}")


def iter_trace_events(path: str | Path) -> Iterator[dict[str, Any]]:
    """Yield event dictionaries from a bank-trace NDJSON file."""

    trace_path = Path(path)
    try:
        with trace_path.open("r", encoding="utf-8") as handle:
            for line_no, line in enumerate(handle, 1):
                text = line.strip()
                if not text:
                    continue
                try:
                    event = json.loads(text)
                except json.JSONDecodeError as exc:
                    raise CdlError(f"invalid JSON in trace {trace_path}:{line_no}: {exc}") from exc
                if isinstance(event, dict):
                    yield event
    except OSError as exc:
        raise CdlError(f"cannot read trace file {trace_path}: {exc}") from exc


def join_with_trace(
    image: CdlImage,
    translator: AddressTranslator,
    events: Iterable[dict[str, Any]],
    *,
    max_samples: int = 20,
) -> dict[str, Any]:
    """Join CDL code flags against bank-aware EXEC events by physical PRG offset.

    The join answers one narrow question: was every PRG offset executed in the
    trace windows also marked as code by the CDL?  It also quantifies CDL code
    bytes outside the bounded trace windows (CDL is cumulative for the whole
    logging session).
    """

    if translator.prg_size != image.prg_size:
        raise CdlError(
            f"CDL PRG size {image.prg_size} does not match translator PRG size {translator.prg_size}"
        )
    trace_total = 0
    exec_total = 0
    invalid = 0
    offsets: Counter[int] = Counter()
    bank_events: Counter[int] = Counter()
    bank_offsets: dict[int, set[int]] = defaultdict(set)
    for event in events:
        trace_total += 1
        if event.get("event") != "exec":
            continue
        address = event.get("address") or {}
        if not isinstance(address, dict) or "prg_offset" not in address:
            invalid += 1
            continue
        try:
            offset = _parse_prg_offset(address.get("prg_offset"))
        except (CdlError, ValueError):
            invalid += 1
            continue
        if not (0 <= offset < image.prg_size):
            invalid += 1
            continue
        exec_total += 1
        offsets[offset] += 1
        bank = address.get("physical_bank")
        if isinstance(bank, int) and not isinstance(bank, bool):
            bank_events[bank] += 1
            bank_offsets[bank].add(offset)

    mismatches: list[int] = [offset for offset in sorted(offsets) if not image.is_code(offset)]
    code_offsets_observed = sum(1 for offset in offsets if image.is_code(offset))
    cdl_code_bytes = sum(1 for flag in image.prg if flag & CDL_PRG_CODE)
    trace_by_bank = []
    for bank in sorted(set(bank_events) | set(bank_offsets)):
        unique = bank_offsets.get(bank, set())
        marked = sum(1 for offset in unique if image.is_code(offset))
        trace_by_bank.append({
            "physical_bank": bank,
            "exec_events": bank_events.get(bank, 0),
            "unique_prg_offsets": len(unique),
            "marked_code_in_cdl": marked,
            "not_marked_code_in_cdl": len(unique) - marked,
        })
    mismatch_samples = []
    for offset in mismatches[:max_samples]:
        record = translator.prg_offset_to_record(offset)
        mismatch_samples.append({
            "prg_offset": f"0x{record.prg_offset:05X}",
            "file_offset": f"0x{record.file_offset:06X}",
            "physical_bank": record.physical_bank,
            "cpu_address": f"0x{record.cpu_address:04X}",
            "window": record.window,
            "cdl_byte": f"0x{image.prg[offset]:02X}",
            "cdl_classification": image.classification(offset),
        })
    return {
        "schema": CDL_JOIN_SCHEMA,
        "trace_events_total": trace_total,
        "trace_exec_events": exec_total,
        "trace_invalid_exec_events": invalid,
        "trace_unique_prg_offsets": len(offsets),
        "trace_offsets_marked_code": code_offsets_observed,
        "trace_offsets_not_marked_code": len(mismatches),
        "agreement_ratio": (code_offsets_observed / len(offsets)) if offsets else None,
        "cdl_code_bytes": cdl_code_bytes,
        "cdl_code_offsets_observed_in_trace_windows": code_offsets_observed,
        "cdl_code_bytes_not_observed_in_trace_windows": cdl_code_bytes - code_offsets_observed,
        "mismatch_total": len(mismatches),
        "mismatch_samples": mismatch_samples,
        "trace_by_bank": trace_by_bank,
        "notes": [
            "Trace EXEC windows are bounded dense windows; CDL logging covered the whole session, so CDL code "
            "bytes outside the trace windows are expected and are not disagreements.",
            "A mismatch means the trace executed a physical PRG offset that CDL did not mark as code; with matching "
            "sessions this should be zero and is the primary physical-attribution consistency check.",
        ],
    }


def analyze_cdl(
    image: CdlImage,
    translator: AddressTranslator,
    *,
    trace_events: Iterable[dict[str, Any]] | None = None,
    trace_file: str | None = None,
    max_samples: int = 20,
    source_path: str | None = None,
) -> dict[str, Any]:
    """Build the machine-readable CDL analysis document."""

    summary = summarize_prg(image, translator)
    trace_join = None
    if trace_events is not None:
        trace_join = join_with_trace(image, translator, trace_events, max_samples=max_samples)
        if trace_file:
            trace_join["trace_file"] = trace_file
    return {
        "schema": CDL_ANALYSIS_SCHEMA,
        "status": "ok",
        "source": source_path or image.source,
        "summary": summary,
        "trace_join": trace_join,
        "notes": list(CDL_LIMITATIONS),
    }
