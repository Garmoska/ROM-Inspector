"""Resource manager for Game IR extracted assets."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..errors import GameIrResourceError


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class TilemapData:
    id: str
    width: int
    height: int
    tiles: bytes
    attributes: bytes | None
    collision: bytes | None
    pattern_table: int
    palette_ref: str
    kind: str


class ResourceManager:
    """Loads and verifies resource files referenced by Game IR."""

    def __init__(self, ir_data: dict[str, Any], base_dir: str | Path):
        self.ir = ir_data
        self.base_dir = Path(base_dir).resolve()
        self.assets_base = (self.base_dir / ir_data["project"].get("asset_base_dir", ".")).resolve()
        self.files: dict[str, dict[str, Any]] = {}
        self.palettes: dict[str, dict[str, Any]] = {}
        self.tilemaps: dict[str, TilemapData] = {}
        self.sprite_tables: dict[str, dict[str, Any]] = {}
        self.animations: dict[str, dict[str, Any]] = {}
        self.tables: dict[str, list[int]] = {}
        self.decor: dict[str, dict[str, Any]] = {}
        self.audio: dict[str, dict[str, Any]] = {}
        self._load_all()

    def _resolve(self, rel: str) -> Path:
        p = (self.base_dir / rel).resolve()
        if not p.is_file():
            # also allow paths relative to assets base (e.g. 'assets/...')
            p2 = (self.base_dir / "assets" / rel).resolve()
            if p2.is_file():
                return p2
        if not p.is_file():
            raise GameIrResourceError(f"missing resource file: {rel} (resolved {p})")
        return p

    def _load_json(self, rel: str) -> dict[str, Any]:
        p = self._resolve(rel)
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            raise GameIrResourceError(f"invalid JSON resource {rel}: {e}") from e

    def _load_bytes(self, rel: str) -> bytes:
        return self._resolve(rel).read_bytes()

    def _load_all(self) -> None:
        res = self.ir["resources"]
        for r in res["files"]:
            p = self._resolve(r["path"])
            if "sha256" in r:
                actual = sha256_file(p)
                if actual != r["sha256"]:
                    raise GameIrResourceError(f"hash mismatch for {r['id']}: expected {r['sha256']} got {actual}")
            if "byte_length" in r and p.stat().st_size != int(r["byte_length"]):
                raise GameIrResourceError(f"size mismatch for {r['id']}: expected {r['byte_length']} got {p.stat().st_size}")
            self.files[r["id"]] = {"path": p, "meta": r, "data": None}
        for r in res["palettes"]:
            doc = self._load_json(r["path"])
            self.palettes[r["id"]] = {"path": self._resolve(r["path"]), "meta": r, "data": doc}
        for r in res["tilemaps"]:
            tiles = self._load_bytes(r["tiles_path"])
            w, h = int(r["width_tiles"]), int(r["height_tiles"])
            if len(tiles) != w * h:
                raise GameIrResourceError(f"tilemap {r['id']}: tiles length {len(tiles)} != {w}*{h}")
            attrs = self._load_bytes(r["attributes_path"]) if r.get("attributes_path") else None
            coll = self._load_bytes(r["collision_path"]) if r.get("collision_path") else None
            if coll is not None and len(coll) != w * h:
                raise GameIrResourceError(f"tilemap {r['id']}: collision length mismatch")
            if r.get("tileset_ref") not in self.files:
                raise GameIrResourceError(f"tilemap {r['id']}: unknown tileset_ref {r.get('tileset_ref')}")
            if r.get("palette_ref") not in self.palettes:
                raise GameIrResourceError(f"tilemap {r['id']}: unknown palette_ref {r.get('palette_ref')}")
            self.tilemaps[r["id"]] = TilemapData(
                id=r["id"], width=w, height=h, tiles=tiles, attributes=attrs,
                collision=coll, pattern_table=int(r["pattern_table"]), palette_ref=r["palette_ref"], kind=r.get("kind", "background"),
            )
        for r in res["sprite_tables"]:
            doc = self._load_json(r["path"])
            self.sprite_tables[r["id"]] = doc
        for r in res["animations"]:
            doc = self._load_json(r["path"])
            self.animations[r["id"]] = doc
        for r in res["tables"]:
            doc = self._load_json(r["path"])
            vals = doc.get("values")
            if not isinstance(vals, list) or not all(isinstance(v, int) for v in vals):
                raise GameIrResourceError(f"table {r['id']}: missing integer values array")
            if len(vals) != int(r["length"]):
                raise GameIrResourceError(f"table {r['id']}: length mismatch")
            self.tables[r["id"]] = vals
        for r in res["decor"]:
            self.decor[r["id"]] = self._load_json(r["path"])
        for r in res["audio"]:
            self.audio[r["id"]] = {"meta": r, "data": self._load_json(r["path"])}

    # -- accessors -----------------------------------------------------
    def file_bytes(self, rid: str) -> bytes:
        if rid not in self.files:
            raise GameIrResourceError(f"unknown file resource {rid}")
        entry = self.files[rid]
        if entry["data"] is None:
            entry["data"] = entry["path"].read_bytes()
        return entry["data"]

    def palette_colors(self, pid: str) -> list[int]:
        if pid not in self.palettes:
            raise GameIrResourceError(f"unknown palette {pid}")
        return list(self.palettes[pid]["data"]["colors"])

    def presentation_rgb(self, pid: str) -> list[list[int]]:
        if pid not in self.palettes:
            raise GameIrResourceError(f"unknown presentation palette {pid}")
        return list(self.palettes[pid]["data"]["colors"])

    def tilemap(self, tid: str) -> TilemapData:
        if tid not in self.tilemaps:
            raise GameIrResourceError(f"unknown tilemap {tid}")
        return self.tilemaps[tid]

    def collision_map(self, tid: str) -> TilemapData:
        tm = self.tilemap(tid)
        if tm.collision is None:
            raise GameIrResourceError(f"tilemap {tid} has no collision layer")
        return tm

    def metasprite(self, table_id: str, frame_index: int, flip: bool) -> list[dict[str, Any]]:
        if table_id not in self.sprite_tables:
            raise GameIrResourceError(f"unknown sprite table {table_id}")
        doc = self.sprite_tables[table_id]
        want = {"index": int(frame_index) & 0xFF, "flip": 1 if flip else 0}
        for fr in doc.get("frames", []):
            if fr.get("index") == want["index"] and int(fr.get("flip", 0)) == want["flip"]:
                return fr.get("parts", [])
        raise GameIrResourceError(f"metasprite frame {frame_index} flip={want['flip']} not found in {table_id}")

    def animation_script(self, anim_id: str, state: int) -> list[int]:
        if anim_id not in self.animations:
            raise GameIrResourceError(f"unknown animation resource {anim_id}")
        states = self.animations[anim_id].get("states", {})
        if str(state) not in states:
            raise GameIrResourceError(f"animation state {state} not found in {anim_id}")
        return list(states[str(state)]["script"])

    def table_values(self, table_id: str) -> list[int]:
        if table_id not in self.tables:
            raise GameIrResourceError(f"unknown table {table_id}")
        return self.tables[table_id]

    def audio_descriptor(self, aid: str) -> dict[str, Any]:
        if aid not in self.audio:
            raise GameIrResourceError(f"unknown audio resource {aid}")
        return self.audio[aid]
