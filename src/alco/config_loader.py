'''
Loads mapping.yaml
Translator between human-written YAML config files
and Python typed objects
'''

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Any

import yaml


'''Below represents one canoncial field'''
@dataclass(frozen=True)
class FieldMapping:
    key: str
    header: str
    aliases: List[str]

'''Represents the entire mapping.yaml in memory'''
@dataclass(frozen=True)
class MappingConfig:
    required_header: str
    fields: Dict[str, FieldMapping]


def load_mapping_config(path: Path) -> MappingConfig:
    '''
    Opens mapping.yaml
    Parses it
    Validates required fields
    Returns a mapping config object
    '''
    with path.open("r", encoding="utf-8") as f:
        raw: Dict[str, Any] = yaml.safe_load(f) or {}

    required_header = raw.get("required_header", "Financial Institution")

    fields_raw = raw.get("fields", {}) or {}
    fields: Dict[str, FieldMapping] = {}

    for key, spec in fields_raw.items():
        header = spec.get("header")
        if not header:
            raise ValueError(f"mapping.yaml fields.{key} is missing 'header'")

        aliases = spec.get("aliases", []) or []
        if not isinstance(aliases, list):
            raise ValueError(f"mapping.yaml fields.{key}.aliases must be a list")

        fields[key] = FieldMapping(key=key, header=str(header), aliases=[str(a) for a in aliases])

    return MappingConfig(required_header=required_header, fields=fields)
