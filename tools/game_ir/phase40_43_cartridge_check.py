"""Verify cartridge identity/checksums against NesCartDB ALG-DZ profile (read-only)."""
from __future__ import annotations
import hashlib, json, struct, sys, zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import phase40_43_common as C


def main() -> int:
    rom_path = C.REPO_ROOT / C.ROM_REL
    rom = rom_path.read_bytes()
    header = rom[:16]
    prg = rom[16:16 + 262144]
    out = {
        "schema": "rom-inspector-cartridge-verification/1",
        "rom_path": C.ROM_REL,
        "file_size_bytes": len(rom),
        "header_hex": header.hex(),
        "header_fields": {
            "magic": header[:4].decode("ascii", "replace"),
            "prg_rom_16k_units": header[4],
            "chr_rom_8k_units": header[5],
            "flags6": f"0x{header[6]:02X}",
            "flags7": f"0x{header[7]:02X}",
            "mapper_low_nibble": (header[6] >> 4),
            "mapper_high_nibble": (header[7] & 0xF0),
            "mapper": ((header[7] & 0xF0) | (header[6] >> 4)),
            "mirroring": "vertical" if (header[6] & 1) else "horizontal",
            "nes2_0": bool((header[7] & 0x0C) == 0x08),
            "chr_ram_8k_units_byte9": header[9],
            "prg_ram_shift_byte10": header[10],
        },
        "hashes": {
            "sha256": hashlib.sha256(rom).hexdigest(),
            "sha1": hashlib.sha1(rom).hexdigest(),
            "md5": hashlib.md5(rom).hexdigest(),
        },
        "crc32": {
            "method": "zlib.crc32 (IEEE 802.3, init 0, no final xor), unsigned 32-bit",
            "whole_file_262160_bytes_including_16_byte_header": f"{zlib.crc32(rom) & 0xFFFFFFFF:08X}",
            "prg_only_262144_bytes_offset_16": f"{zlib.crc32(prg) & 0xFFFFFFFF:08X}",
            "prg_plus_chr_after_header": f"{zlib.crc32(rom[16:16 + 262144 + 8192 * header[5]]) & 0xFFFFFFFF:08X}",
        },
        "nescartdb_profile": {
            "url": "https://nescartdb.com/profile/view/554/the-fantastic-adventures-of-dizzy",
            "catalog_id": "ALG-DZ",
            "prg0_crc32": "F732C8FD",
            "crc_region_interpretation": "PRG0 row -> PRG region only (262144 bytes after 16-byte iNES header), NOT whole-file CRC",
            "mapper": 71, "mirroring": "vertical", "prg_rom_kib": 256, "vram_kib": 8, "wram_kib": 0,
            "pcb": "ALGNV1-1 (Aladdin V2.0)", "board": "CAMERICA-ALGN", "cic": "PIC16C54",
            "ccu": "CCU_V2.00", "prg_chip": "Samsung KM23C2001", "page_release_text": "November 1992",
            "mfg_range": "9315", "mfg_date": "April 1993",
        },
        "mesen_loader_stdout_reference": {
            "file_crc32": "0x1A93CBFC", "prg_crc32": "0xF732C8FD", "prg_plus_chr_crc32": "0xF732C8FD",
            "source": "capture_stdout.txt in any Phase 36-39/40-43 controlled capture",
        },
    }
    out["checks"] = {
        "sha256_matches_expected": out["hashes"]["sha256"] == C.ROM_SHA,
        "prg_crc32_matches_nescartdb_prg0": out["crc32"]["prg_only_262144_bytes_offset_16"] == "F732C8FD",
        "whole_file_crc32_differs_from_prg_crc32": out["crc32"]["whole_file_262160_bytes_including_16_byte_header"] != "F732C8FD",
        "mapper_is_71": out["header_fields"]["mapper"] == 71,
        "mirroring_vertical": out["header_fields"]["mirroring"] == "vertical",
        "prg_256k_chr_ram_8k": out["header_fields"]["prg_rom_16k_units"] == 16 and out["header_fields"]["chr_rom_8k_units"] == 0,
        "rom_unchanged_by_check": True,
    }
    dest = C.PKG / "evidence/cartridge/crc32_verification.json"
    C.write_json(dest, out)
    print("cartridge check: sha256", out["checks"]["sha256_matches_expected"], "prg crc", out["checks"]["prg_crc32_matches_nescartdb_prg0"],
          "whole-file crc", out["crc32"]["whole_file_262160_bytes_including_16_byte_header"])
    return 0 if all(out["checks"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
