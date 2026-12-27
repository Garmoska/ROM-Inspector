"""Minimal, dependency-free 6502 (Ricoh 2A03 subset) opcode table and disassembler.

The table covers the full NMOS 6502 opcode matrix, including the undocumented
opcodes (flagged ``legal=False``).  The NES CPU (Ricoh 2A03) is a 6502 without
decimal mode; none of the instructions are affected at the decoding level.
"""

from __future__ import annotations

from dataclasses import dataclass

# Addressing modes
IMP = "imp"
ACC = "acc"
IMM = "imm"
ZP = "zp"
ZPX = "zpx"
ZPY = "zpy"
ABS = "abs"
ABSX = "absx"
ABSY = "absy"
IND = "ind"
IZX = "izx"
IZY = "izy"
REL = "rel"

MODE_LENGTH: dict[str, int] = {
    IMP: 1,
    ACC: 1,
    IMM: 2,
    ZP: 2,
    ZPX: 2,
    ZPY: 2,
    ABS: 3,
    ABSX: 3,
    ABSY: 3,
    IND: 3,
    IZX: 2,
    IZY: 2,
    REL: 2,
}

#: Modes whose operand is an address in the 16-bit CPU address space.
ADDRESS_MODES = {ZP, ZPX, ZPY, ABS, ABSX, ABSY, IND, IZX, IZY}

_WRITE_MNEMONICS = {
    "STA", "STX", "STY", "SAX", "SHA", "SHX", "SHY", "TAS", "AHX",
    "SLO", "RLA", "SRE", "RRA", "DCP", "ISC",
}
_READ_WRITE_MNEMONICS = {
    "INC", "DEC", "ASL", "LSR", "ROL", "ROR",
}
_CONTROL_FLOW_MNEMONICS = {
    "JMP", "JSR", "RTS", "RTI", "BRK", "JAM",
    "BPL", "BMI", "BVC", "BVS", "BCC", "BCS", "BNE", "BEQ",
}
_BRANCH_MNEMONICS = {"BPL", "BMI", "BVC", "BVS", "BCC", "BCS", "BNE", "BEQ"}


def _parse_rows() -> list["Opcode | None"]:
    """Build the 256-entry opcode table from the standard NMOS 6502 matrix."""

    rows: list[list[str]] = [
        # 0x00-0x0F
        ["BRK imp", "ORA izx", "JAM imp", "SLO izx", "NOP zp", "ORA zp", "ASL zp", "SLO zp",
         "PHP imp", "ORA imm", "ASL acc", "ANC imm", "NOP abs", "ORA abs", "ASL abs", "SLO abs"],
        # 0x10-0x1F
        ["BPL rel", "ORA izy", "JAM imp", "SLO izy", "NOP zpx", "ORA zpx", "ASL zpx", "SLO zpx",
         "CLC imp", "ORA absy", "NOP imp", "SLO absy", "NOP absx", "ORA absx", "ASL absx", "SLO absx"],
        # 0x20-0x2F
        ["JSR abs", "AND izx", "JAM imp", "RLA izx", "BIT zp", "AND zp", "ROL zp", "RLA zp",
         "PLP imp", "AND imm", "ROL acc", "ANC imm", "BIT abs", "AND abs", "ROL abs", "RLA abs"],
        # 0x30-0x3F
        ["BMI rel", "AND izy", "JAM imp", "RLA izy", "NOP zpx", "AND zpx", "ROL zpx", "RLA zpx",
         "SEC imp", "AND absy", "NOP imp", "RLA absy", "NOP absx", "AND absx", "ROL absx", "RLA absx"],
        # 0x40-0x4F
        ["RTI imp", "EOR izx", "JAM imp", "SRE izx", "NOP zp", "EOR zp", "LSR zp", "SRE zp",
         "PHA imp", "EOR imm", "LSR acc", "ALR imm", "JMP abs", "EOR abs", "LSR abs", "SRE abs"],
        # 0x50-0x5F
        ["BVC rel", "EOR izy", "JAM imp", "SRE izy", "NOP zpx", "EOR zpx", "LSR zpx", "SRE zpx",
         "CLI imp", "EOR absy", "NOP imp", "SRE absy", "NOP absx", "EOR absx", "LSR absx", "SRE absx"],
        # 0x60-0x6F
        ["RTS imp", "ADC izx", "JAM imp", "RRA izx", "NOP zp", "ADC zp", "ROR zp", "RRA zp",
         "PLA imp", "ADC imm", "ROR acc", "ARR imm", "JMP ind", "ADC abs", "ROR abs", "RRA abs"],
        # 0x70-0x7F
        ["BVS rel", "ADC izy", "JAM imp", "RRA izy", "NOP zpx", "ADC zpx", "ROR zpx", "RRA zpx",
         "SEI imp", "ADC absy", "NOP imp", "RRA absy", "NOP absx", "ADC absx", "ROR absx", "RRA absx"],
        # 0x80-0x8F
        ["NOP imm", "STA izx", "NOP imm", "SAX izx", "STY zp", "STA zp", "STX zp", "SAX zp",
         "DEY imp", "NOP imm", "TXA imp", "XAA imm", "STY abs", "STA abs", "STX abs", "SAX abs"],
        # 0x90-0x9F
        ["BCC rel", "STA izy", "JAM imp", "AHX izy", "STY zpx", "STA zpx", "STX zpy", "SAX zpy",
         "TYA imp", "STA absy", "TXS imp", "TAS absy", "SHY absx", "STA absx", "SHX absy", "AHX absy"],
        # 0xA0-0xAF
        ["LDY imm", "LDA izx", "LDX imm", "LAX izx", "LDY zp", "LDA zp", "LDX zp", "LAX zp",
         "TAY imp", "LDA imm", "TAX imp", "LAX imm", "LDY abs", "LDA abs", "LDX abs", "LAX abs"],
        # 0xB0-0xBF
        ["BCS rel", "LDA izy", "JAM imp", "LAX izy", "LDY zpx", "LDA zpx", "LDX zpy", "LAX zpy",
         "CLV imp", "LDA absy", "TSX imp", "LAS absy", "LDY absx", "LDA absx", "LDX absy", "LAX absy"],
        # 0xC0-0xCF
        ["CPY imm", "CMP izx", "NOP imm", "DCP izx", "CPY zp", "CMP zp", "DEC zp", "DCP zp",
         "INY imp", "CMP imm", "DEX imp", "AXS imm", "CPY abs", "CMP abs", "DEC abs", "DCP abs"],
        # 0xD0-0xDF
        ["BNE rel", "CMP izy", "JAM imp", "DCP izy", "NOP zpx", "CMP zpx", "DEC zpx", "DCP zpx",
         "CLD imp", "CMP absy", "NOP imp", "DCP absy", "NOP absx", "CMP absx", "DEC absx", "DCP absx"],
        # 0xE0-0xEF
        ["CPX imm", "SBC izx", "NOP imm", "ISC izx", "CPX zp", "SBC zp", "INC zp", "ISC zp",
         "INX imp", "SBC imm", "NOP imp", "SBC imm", "CPX abs", "SBC abs", "INC abs", "ISC abs"],
        # 0xF0-0xFF
        ["BEQ rel", "SBC izy", "JAM imp", "ISC izy", "NOP zpx", "SBC zpx", "INC zpx", "ISC zpx",
         "SED imp", "SBC absy", "NOP imp", "ISC absy", "NOP absx", "SBC absx", "INC absx", "ISC absx"],
    ]

    legal_mnemonics = {
        "ADC", "AND", "ASL", "BCC", "BCS", "BEQ", "BIT", "BMI", "BNE", "BPL", "BRK", "BVC",
        "BVS", "CLC", "CLD", "CLI", "CLV", "CMP", "CPX", "CPY", "DEC", "DEX", "DEY", "EOR",
        "INC", "INX", "INY", "JMP", "JSR", "LDA", "LDX", "LDY", "LSR", "NOP", "ORA", "PHA",
        "PHP", "PLA", "PLP", "ROL", "ROR", "RTI", "RTS", "SBC", "SEC", "SED", "SEI", "STA",
        "STX", "STY", "TAX", "TAY", "TSX", "TXA", "TXS", "TYA",
    }
    # All 105 undocumented opcode slots (NMOS 6502). Several are "NOP" variants
    # that share a mnemonic with legal instructions, so legality is decided by
    # opcode number, not by mnemonic.
    undocumented = {
        0x02, 0x03, 0x04, 0x07, 0x0B, 0x0C, 0x0F,
        0x12, 0x13, 0x14, 0x17, 0x1A, 0x1B, 0x1C, 0x1F,
        0x22, 0x23, 0x27, 0x2B, 0x2F,
        0x32, 0x33, 0x34, 0x37, 0x3A, 0x3B, 0x3C, 0x3F,
        0x42, 0x43, 0x44, 0x47, 0x4B, 0x4F,
        0x52, 0x53, 0x54, 0x57, 0x5A, 0x5B, 0x5C, 0x5F,
        0x62, 0x63, 0x64, 0x67, 0x6B, 0x6F,
        0x72, 0x73, 0x74, 0x77, 0x7A, 0x7B, 0x7C, 0x7F,
        0x80, 0x82, 0x83, 0x87, 0x89, 0x8B, 0x8F,
        0x92, 0x93, 0x97, 0x9B, 0x9C, 0x9E, 0x9F,
        0xA3, 0xA7, 0xAB, 0xAF,
        0xB2, 0xB3, 0xB7, 0xBB, 0xBF,
        0xC2, 0xC3, 0xC7, 0xCB, 0xCF,
        0xD2, 0xD3, 0xD4, 0xD7, 0xDA, 0xDB, 0xDC, 0xDF,
        0xE2, 0xE3, 0xE7, 0xEB, 0xEF,
        0xF2, 0xF3, 0xF4, 0xF7, 0xFA, 0xFB, 0xFC, 0xFF,
    }
    if len(undocumented) != 105:
        raise AssertionError("undocumented opcode table must contain 105 entries")

    table: list[Opcode | None] = [None] * 256
    for row_index, row in enumerate(rows):
        if len(row) != 16:
            raise AssertionError(f"opcode row {row_index} has {len(row)} entries")
        for column, entry in enumerate(row):
            mnemonic, mode = entry.split()
            opcode = row_index * 16 + column
            if mode not in MODE_LENGTH:
                raise AssertionError(f"unknown addressing mode {mode} at opcode ${opcode:02X}")
            legal = mnemonic in legal_mnemonics and opcode not in undocumented
            if mnemonic in _READ_WRITE_MNEMONICS:
                access = "none" if mode == ACC else "read-write"
            elif mnemonic in _WRITE_MNEMONICS:
                access = "write"
            elif mnemonic == "JAM" or mode in (IMP, ACC, REL):
                access = "none"
            else:
                access = "read"
            table[opcode] = Opcode(
                code=opcode,
                mnemonic=mnemonic,
                mode=mode,
                length=MODE_LENGTH[mode],
                legal=legal,
                access=access,
            )
    return table


@dataclass(frozen=True)
class Opcode:
    code: int
    mnemonic: str
    mode: str
    length: int
    legal: bool
    access: str

    @property
    def is_branch(self) -> bool:
        return self.mnemonic in _BRANCH_MNEMONICS

    @property
    def is_jump(self) -> bool:
        return self.mnemonic in {"JMP", "JSR"}

    @property
    def is_return(self) -> bool:
        return self.mnemonic in {"RTS", "RTI"}

    @property
    def ends_flow(self) -> bool:
        """True when execution does not fall through to the next instruction."""

        return self.mnemonic in {"RTS", "RTI", "BRK", "JAM"} or (
            self.mnemonic == "JMP"
        )


OPCODES: list[Opcode] = _parse_rows()  # type: ignore[assignment]


def opcode_at(opcode: int) -> Opcode:
    return OPCODES[opcode & 0xFF]


@dataclass(frozen=True)
class DecodedInstruction:
    address: int
    offset: int
    length: int
    raw: bytes
    opcode: int
    mnemonic: str
    mode: str
    legal: bool
    access: str
    value: int | None = None  # immediate, zero-page or absolute operand value
    target: int | None = None  # resolved branch/jump target where static
    text: str = ""

    @property
    def operand_address(self) -> int | None:
        """The effective 16-bit address for address-bearing modes (best effort)."""

        mode = self.mode
        if mode in (ZP, ZPX, ZPY, ABS, ABSX, ABSY, IND) and self.value is not None:
            return self.value
        if mode == IZX and self.value is not None:
            return self.value  # zero-page pointer address
        if mode == IZY and self.value is not None:
            return self.value  # zero-page pointer address
        return None

    @property
    def is_branch(self) -> bool:
        return self.mnemonic in _BRANCH_MNEMONICS

    @property
    def is_jump(self) -> bool:
        return self.mnemonic in {"JMP", "JSR"}

    @property
    def is_return(self) -> bool:
        return self.mnemonic in {"RTS", "RTI"}



def decode(data: bytes, offset: int, address: int) -> DecodedInstruction:
    """Decode one instruction at ``data[offset]`` that lives at CPU ``address``."""

    if offset < 0 or offset >= len(data):
        raise IndexError(f"offset {offset} outside data of length {len(data)}")
    opcode = data[offset]
    info = OPCODES[opcode]
    length = info.length
    if offset + length > len(data):
        # Not enough bytes for the instruction: treat as truncated 1-byte data.
        raw = bytes(data[offset:])
        return DecodedInstruction(
            address=address,
            offset=offset,
            length=1,
            raw=raw,
            opcode=opcode,
            mnemonic="???",
            mode=IMP,
            legal=False,
            access="none",
            text="???",
        )

    raw = bytes(data[offset : offset + length])
    mode = info.mode
    mnemonic = info.mnemonic
    value: int | None = None
    target: int | None = None

    if mode == IMM:
        value = raw[1]
        text = f"#${value:02X}"
    elif mode in (ZP, ZPX, ZPY, IZX, IZY):
        value = raw[1]
        if mode == ZP:
            text = f"${value:02X}"
        elif mode == ZPX:
            text = f"${value:02X},X"
        elif mode == ZPY:
            text = f"${value:02X},Y"
        elif mode == IZX:
            text = f"(${value:02X},X)"
        else:
            text = f"(${value:02X}),Y"
    elif mode in (ABS, ABSX, ABSY, IND):
        value = raw[1] | (raw[2] << 8)
        if mode == ABS:
            text = f"${value:04X}"
        elif mode == ABSX:
            text = f"${value:04X},X"
        elif mode == ABSY:
            text = f"${value:04X},Y"
        else:
            text = f"(${value:04X})"
    elif mode == REL:
        rel = raw[1]
        if rel >= 0x80:
            rel -= 0x100
        value = rel
        target = (address + 2 + rel) & 0xFFFF
        text = f"${target:04X}"
    elif mode == ACC:
        text = "A"
    else:
        text = ""

    if info.is_jump and value is not None:
        if mode == ABS:
            target = value
        # JMP (ind) target is data-dependent and left unresolved.

    if not info.legal:
        text = (text + " ; undocumented") if text else "; undocumented"

    return DecodedInstruction(
        address=address,
        offset=offset,
        length=length,
        raw=raw,
        opcode=opcode,
        mnemonic=mnemonic,
        mode=mode,
        legal=info.legal,
        access=info.access,
        value=value,
        target=target,
        text=text,
    )


def format_instruction(ins: DecodedInstruction, label: str | None = None) -> str:
    """Format a decoded instruction as a single listing line."""

    mnemonic = ins.mnemonic
    operand = ins.text.split(" ;")[0] if ins.text else ""
    if ins.mode == ACC:
        full = f"{mnemonic} A"
    elif operand:
        full = f"{mnemonic} {operand}"
    else:
        full = mnemonic
    hex_bytes = " ".join(f"{b:02X}" for b in ins.raw)
    prefix = f"{label}:" if label else " "
    return f"{prefix}{ins.address:04X}: {hex_bytes:<8} {full}"


def is_legal_opcode(opcode: int) -> bool:
    return OPCODES[opcode & 0xFF].legal
