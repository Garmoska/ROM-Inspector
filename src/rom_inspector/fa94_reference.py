"""Independent 6502 execution reference for the fixed-bank ``$FA94-$FBDB`` decoder.

This module is additive and independent of ``chr_ram_timeline.FA94Decoder``:
it executes the actual ROM instructions at fixed-bank ``$FA94`` with a small
instruction-level 6502 interpreter (only the legal opcodes used by the routine
are implemented) and records the byte values written to PPU register ``$2007``
in write order.

It is used by Phase 7 only as a cross-check of decoder behavior for all T11
streams and the single nametable stream.  It is not used to build
reconstructions.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

try:  # package import
    from rom_inspector import chr_ram_verifier as cv
    from rom_inspector import cpu6502
except ImportError:  # direct script execution fallback
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from rom_inspector import chr_ram_verifier as cv
    from rom_inspector import cpu6502

MODULE_IDENTITY = "rom_inspector.fa94_reference"
MODULE_VERSION = "1.0.0"

FA94_ENTRY_CPU = 0xFA94
FA94_CODE_MIN = 0xFA94
FA94_CODE_MAX = 0xFBDB
FIXED_BANK = cv.FIXED_BANK
PPU_DATA_REGISTER = 0x2007


class Reference6502Error(Exception):
    """Independent reference execution failure."""


class _CPU:
    def __init__(
        self,
        fixed_bank_data: bytes,
        source_bank_data: bytes,
        source_window_base: int,
        *,
        zero_page: bytes | None,
        source_cpu: int,
    ) -> None:
        self.fixed = fixed_bank_data
        self.source = source_bank_data
        self.source_base = source_window_base
        self.ram = bytearray(0x10000)
        if zero_page is not None:
            if len(zero_page) != 256:
                raise Reference6502Error("zero_page must be 256 bytes")
            self.ram[0x00:0x100] = bytes(zero_page)
        # Caller sets the stream pointer exactly as $FA45/$F9EE would.
        self.ram[0xF6] = source_cpu & 0xFF
        self.ram[0xF7] = (source_cpu >> 8) & 0xFF
        self.a = 0
        self.x = 0
        self.y = 0
        self.sp = 0xFD
        self.pc = FA94_ENTRY_CPU
        self.flag_c = 0
        self.flag_z = 0
        self.flag_n = 0
        self.call_depth = 0
        self.ppu_writes: list[int] = []
        self.instruction_count = 0
        self.zero_page_wrap_events = 0
        self.stream_bytes_read = 0
        self.halted_reason: str | None = None

    # -- memory -------------------------------------------------------------
    def read(self, address: int) -> int:
        address &= 0xFFFF
        if address >= 0xC000:
            return self.fixed[address - 0xC000]
        if address >= 0x8000:
            offset = address - self.source_base
            if 0 <= offset < len(self.source):
                self.stream_bytes_read += 1
                return self.source[offset]
            return 0
        return self.ram[address]

    def write(self, address: int, value: int) -> None:
        address &= 0xFFFF
        value &= 0xFF
        if address == PPU_DATA_REGISTER:
            self.ppu_writes.append(value)
            return
        if address < 0x2000:
            self.ram[address] = value
        # Writes to $2000-$7FFF registers/mapper are not used by $FA94.

    def _zp_read(self, base: int, index: int, *, wrap_tracking: bool = True) -> int:
        raw = base + index
        if raw > 0xFF:
            self.zero_page_wrap_events += 1
        return self.ram[raw & 0xFF]

    def _zp_write(self, base: int, index: int, value: int) -> None:
        raw = base + index
        if raw > 0xFF:
            self.zero_page_wrap_events += 1
        self.ram[raw & 0xFF] = value & 0xFF

    # -- flags --------------------------------------------------------------
    def _nz(self, value: int) -> int:
        value &= 0xFF
        self.flag_z = 1 if value == 0 else 0
        self.flag_n = 1 if value & 0x80 else 0
        return value

    def _push(self, value: int) -> None:
        self.ram[0x100 + self.sp] = value & 0xFF
        self.sp = (self.sp - 1) & 0xFF

    def _pop(self) -> int:
        self.sp = (self.sp + 1) & 0xFF
        return self.ram[0x100 + self.sp]

    # -- addressing ---------------------------------------------------------
    def _effective_address(self, ins: cpu6502.DecodedInstruction) -> int:
        mode = ins.mode
        value = ins.value if ins.value is not None else 0
        if mode == cpu6502.ZP:
            return value
        if mode == cpu6502.ZPX:
            return (value + self.x) & 0xFF
        if mode == cpu6502.ZPY:
            return (value + self.y) & 0xFF
        if mode == cpu6502.ABS:
            return value
        if mode == cpu6502.ABSX:
            return (value + self.x) & 0xFFFF
        if mode == cpu6502.ABSY:
            return (value + self.y) & 0xFFFF
        if mode == cpu6502.IZX:
            pointer = (value + self.x) & 0xFF
            lo = self.ram[pointer]
            hi = self.ram[(pointer + 1) & 0xFF]
            return lo | (hi << 8)
        if mode == cpu6502.IZY:
            lo = self.ram[value]
            hi = self.ram[(value + 1) & 0xFF]
            return ((lo | (hi << 8)) + self.y) & 0xFFFF
        raise Reference6502Error(f"unhandled addressing mode {mode}")

    def _operand_value(self, ins: cpu6502.DecodedInstruction) -> int:
        if ins.mode == cpu6502.IMM:
            return ins.value if ins.value is not None else 0
        address = self._effective_address(ins)
        if address < 0x100 and ins.mode in (cpu6502.ZPX, cpu6502.ZPY):
            raw = (ins.value if ins.value is not None else 0) + (
                self.x if ins.mode == cpu6502.ZPX else self.y
            )
            if raw > 0xFF:
                self.zero_page_wrap_events += 1
        return self.read(address)

    # -- single step --------------------------------------------------------
    def step(self) -> bool:
        if self.pc < 0xC000:
            raise Reference6502Error(f"PC {self.pc:#06x} left fixed bank")
        ins = cpu6502.decode(self.fixed, self.pc - 0xC000, self.pc)
        self.instruction_count += 1
        mnemonic = ins.mnemonic
        mode = ins.mode
        length = ins.length
        next_pc = (self.pc + length) & 0xFFFF
        target = ins.target

        if mnemonic == "LDA":
            self.a = self._nz(self._operand_value(ins))
        elif mnemonic == "LDX":
            self.x = self._nz(self._operand_value(ins))
        elif mnemonic == "LDY":
            self.y = self._nz(self._operand_value(ins))
        elif mnemonic == "STA":
            address = self._effective_address(ins)
            self.write(address, self.a)
        elif mnemonic == "STX":
            self.write(self._effective_address(ins), self.x)
        elif mnemonic == "STY":
            self.write(self._effective_address(ins), self.y)
        elif mnemonic == "TAX":
            self.x = self._nz(self.a)
        elif mnemonic == "TXA":
            self.a = self._nz(self.x)
        elif mnemonic == "TAY":
            self.y = self._nz(self.a)
        elif mnemonic == "TYA":
            self.a = self._nz(self.y)
        elif mnemonic == "PHA":
            self._push(self.a)
        elif mnemonic == "PLA":
            self.a = self._nz(self._pop())
        elif mnemonic == "AND":
            self.a = self._nz(self.a & self._operand_value(ins))
        elif mnemonic == "ORA":
            self.a = self._nz(self.a | self._operand_value(ins))
        elif mnemonic == "EOR":
            self.a = self._nz(self.a ^ self._operand_value(ins))
        elif mnemonic == "CMP":
            value = self._operand_value(ins)
            result = self.a - value
            self.flag_c = 1 if self.a >= value else 0
            self._nz(result & 0xFF)
        elif mnemonic == "CPX":
            value = self._operand_value(ins)
            self.flag_c = 1 if self.x >= value else 0
            self._nz((self.x - value) & 0xFF)
        elif mnemonic == "CPY":
            value = self._operand_value(ins)
            self.flag_c = 1 if self.y >= value else 0
            self._nz((self.y - value) & 0xFF)
        elif mnemonic in ("ASL", "LSR", "ROL", "ROR"):
            if mode == cpu6502.ACC:
                value = self.a
                new_value, carry = self._shift(mnemonic, value, self.flag_c)
                self.a = self._nz(new_value)
                self.flag_c = carry
            else:
                address = self._effective_address(ins)
                value = self.read(address)
                new_value, carry = self._shift(mnemonic, value, self.flag_c)
                self.write(address, new_value)
                self._nz(new_value)
                self.flag_c = carry
        elif mnemonic == "INC":
            address = self._effective_address(ins)
            new_value = (self.read(address) + 1) & 0xFF
            self.write(address, new_value)
            self._nz(new_value)
        elif mnemonic == "DEC":
            address = self._effective_address(ins)
            new_value = (self.read(address) - 1) & 0xFF
            self.write(address, new_value)
            self._nz(new_value)
        elif mnemonic == "INX":
            self.x = self._nz((self.x + 1) & 0xFF)
        elif mnemonic == "INY":
            self.y = self._nz((self.y + 1) & 0xFF)
        elif mnemonic == "DEX":
            self.x = self._nz((self.x - 1) & 0xFF)
        elif mnemonic == "DEY":
            self.y = self._nz((self.y - 1) & 0xFF)
        elif mnemonic == "CLC":
            self.flag_c = 0
        elif mnemonic == "SEC":
            self.flag_c = 1
        elif mnemonic == "CLD":
            pass
        elif mnemonic == "SEI":
            pass
        elif mnemonic == "NOP":
            pass
        elif mnemonic in ("BCC", "BCS", "BEQ", "BNE", "BPL", "BMI"):
            taken = {
                "BCC": self.flag_c == 0,
                "BCS": self.flag_c == 1,
                "BEQ": self.flag_z == 1,
                "BNE": self.flag_z == 0,
                "BPL": self.flag_n == 0,
                "BMI": self.flag_n == 1,
            }[mnemonic]
            if taken:
                if target is None:
                    raise Reference6502Error(f"branch at {self.pc:#06x} has no target")
                next_pc = target & 0xFFFF
        elif mnemonic == "JMP":
            if mode == cpu6502.IND:
                pointer = ins.value if ins.value is not None else 0
                lo = self.read(pointer)
                hi = self.read((pointer & 0xFF00) | ((pointer + 1) & 0xFF))
                next_pc = lo | (hi << 8)
            else:
                if target is None:
                    raise Reference6502Error(f"JMP at {self.pc:#06x} has no target")
                next_pc = target & 0xFFFF
        elif mnemonic == "JSR":
            if target is None:
                raise Reference6502Error(f"JSR at {self.pc:#06x} has no target")
            return_address = (next_pc - 1) & 0xFFFF
            self._push((return_address >> 8) & 0xFF)
            self._push(return_address & 0xFF)
            self.call_depth += 1
            next_pc = target & 0xFFFF
        elif mnemonic == "RTS":
            if self.call_depth == 0:
                self.halted_reason = "returned_from_entry"
                return False
            lo = self._pop()
            hi = self._pop()
            next_pc = ((lo | (hi << 8)) + 1) & 0xFFFF
            self.call_depth -= 1
        elif mnemonic == "RTI":
            raise Reference6502Error("RTI not expected in $FA94")
        else:
            raise Reference6502Error(
                f"unsupported opcode {mnemonic} at {self.pc:#06x} ({ins.raw.hex()})"
            )
        self.pc = next_pc
        return True

    @staticmethod
    def _shift(mnemonic: str, value: int, carry_in: int) -> tuple[int, int]:
        value &= 0xFF
        if mnemonic == "ASL":
            return (value << 1) & 0xFF, (value >> 7) & 1
        if mnemonic == "LSR":
            return (value >> 1) & 0xFF, value & 1
        if mnemonic == "ROL":
            return ((value << 1) | (carry_in & 1)) & 0xFF, (value >> 7) & 1
        if mnemonic == "ROR":
            return ((value >> 1) | ((carry_in & 1) << 7)) & 0xFF, value & 1
        raise Reference6502Error(f"unknown shift {mnemonic}")


def execute_fa94_reference(
    prg: cv.BankedPrg,
    source_bank: int,
    source_cpu: int,
    *,
    zero_page: bytes | None = None,
    max_instructions: int = 5_000_000,
) -> dict[str, Any]:
    """Execute the fixed-bank ``$FA94`` routine on one stream independently."""

    if not 0 <= source_bank < cv.PRG_BANK_COUNT:
        raise Reference6502Error(f"invalid source bank {source_bank}")
    base = prg.bank_base(source_bank)
    if not base <= source_cpu < base + prg.bank_size:
        raise Reference6502Error(
            f"source CPU {source_cpu:#06x} outside bank {source_bank} window {base:#06x}-{base + prg.bank_size - 1:#06x}"
        )
    fixed = prg.bank_data(FIXED_BANK)
    source = prg.bank_data(source_bank)
    cpu = _CPU(
        fixed,
        source,
        base,
        zero_page=zero_page,
        source_cpu=source_cpu,
    )
    halted = False
    while cpu.instruction_count < max_instructions:
        if not cpu.step():
            halted = True
            break
    if not halted:
        raise Reference6502Error(
            f"reference execution exceeded {max_instructions} instructions at PC {cpu.pc:#06x}"
        )
    return {
        "decoded": bytes(cpu.ppu_writes),
        "decoded_size": len(cpu.ppu_writes),
        "instruction_count": cpu.instruction_count,
        "zero_page_after": bytes(cpu.ram[0x00:0x100]),
        "zero_page_wrap_events": cpu.zero_page_wrap_events,
        "halted_reason": cpu.halted_reason,
        "source_bank": source_bank,
        "source_cpu_start": source_cpu,
        "pointer_advanced_to": cpu.ram[0xF6] | (cpu.ram[0xF7] << 8),
        "pointer_page_advances": (cpu.ram[0xF6] | (cpu.ram[0xF7] << 8)) - source_cpu,
        "consumed_bytes": cpu.stream_bytes_read,
    }


__all__ = [
    "MODULE_IDENTITY",
    "MODULE_VERSION",
    "FA94_ENTRY_CPU",
    "Reference6502Error",
    "execute_fa94_reference",
]
