"""Lightweight model objects for Game IR documents."""
from dataclasses import dataclass
from typing import Any

@dataclass
class GameIrDocument:
    path: str
    data: dict[str, Any]
    schema_valid: bool = True
