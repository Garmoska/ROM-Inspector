from __future__ import annotations

from rom_inspector.cpu6502 import OPCODES, decode, format_instruction, is_legal_opcode


def test_opcode_table_complete_and_legal_count():
    assert len(OPCODES) == 256
    assert all(op is not None for op in OPCODES)
    legal = [op for op in OPCODES if op.legal]
    assert len(legal) == 151  # documented NMOS 6502 legal opcode count


def test_known_encodings():
    # JSR $C020
    ins = decode(bytes([0x20, 0x20, 0xC0]), 0, 0xC00D)
    assert ins.mnemonic == "JSR" and ins.mode == "abs" and ins.length == 3
    assert ins.value == 0xC020 and ins.target == 0xC020
    assert format_instruction(ins).strip() == "C00D: 20 20 C0 JSR $C020"

    # LDA #$1E
    ins = decode(bytes([0xA9, 0x1E]), 0, 0xC000)
    assert ins.mnemonic == "LDA" and ins.mode == "imm" and ins.value == 0x1E and ins.length == 2
    assert ins.access == "read"

    # STA $2001
    ins = decode(bytes([0x8D, 0x01, 0x20]), 0, 0xC002)
    assert ins.mnemonic == "STA" and ins.operand_address == 0x2001 and ins.access == "write"

    # LDA $4016 (absolute read)
    ins = decode(bytes([0xAD, 0x16, 0x40]), 0, 0xC00A)
    assert ins.operand_address == 0x4016 and ins.access == "read"


def test_branch_resolution():
    # BNE $C000 at address $C010: offset = -0x12 = 0xEE
    ins = decode(bytes([0xD0, 0xEE]), 0, 0xC010)
    assert ins.is_branch
    assert ins.target == 0xC000
    assert ins.text == "$C000"

    ins2 = decode(bytes([0xF0, 0x02]), 0, 0xC000)
    assert ins2.target == 0xC004


def test_illegal_opcodes_flagged():
    assert is_legal_opcode(0x02) is False  # JAM
    assert is_legal_opcode(0xEA) is True
    assert is_legal_opcode(0x1A) is False  # undocumented NOP (imp)
    assert is_legal_opcode(0x80) is False  # undocumented NOP (imm)
    assert is_legal_opcode(0x04) is False  # undocumented NOP (zp)
    ins = decode(bytes([0x02]), 0, 0xC000)
    assert ins.legal is False
    assert "undocumented" in ins.text


def test_jmp_indirect_and_acc_mode():
    ins = decode(bytes([0x6C, 0xC3, 0x00]), 0, 0xEFB5)
    assert ins.mnemonic == "JMP" and ins.mode == "ind" and ins.operand_address == 0x00C3
    assert ins.target is None

    ins_acc = decode(bytes([0x0A]), 0, 0xC000)
    assert ins_acc.mnemonic == "ASL" and ins_acc.mode == "acc" and ins_acc.length == 1


def test_control_flow_flags():
    assert decode(bytes([0x4C, 0x10, 0xC0]), 0, 0xC000).is_jump
    assert decode(bytes([0x60]), 0, 0xC000).is_return
    assert decode(bytes([0x40]), 0, 0xC000).is_return
    assert decode(bytes([0xEA]), 0, 0xC000).mnemonic == "NOP"


def test_truncated_instruction_returns_unknown():
    ins = decode(bytes([0x20, 0x00]), 0, 0xC000)
    assert ins.mnemonic == "???"
    assert ins.length == 1
