"""Map user columns onto standard roles (see demandsense.schema)."""

from __future__ import annotations

import re
from collections.abc import Iterable

from demandsense.exceptions import SchemaMappingError
from demandsense.schema import REQUIRED_KEYS, ROLE_BY_KEY, ROLES

Mapping = dict[str, str]  # role key -> column name in the uploaded file


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def suggest_mapping(columns: Iterable[str]) -> Mapping:
    """Guess a column for each role from its name.

    Exact (normalised) matches win over partial matches, and each column is
    used at most once. The user always reviews and can change the result.
    """
    cols = list(columns)
    normed = {c: _norm(c) for c in cols}
    used: set[str] = set()
    mapping: Mapping = {}
    for exact in (True, False):
        for role in ROLES:
            if role.key in mapping:
                continue
            for syn in role.synonyms:
                s = _norm(syn)
                match = next(
                    (
                        c
                        for c in cols
                        if c not in used and (normed[c] == s if exact else (len(s) >= 4 and s in normed[c]))
                    ),
                    None,
                )
                if match:
                    mapping[role.key] = match
                    used.add(match)
                    break
    return mapping


def validate_mapping(mapping: Mapping, columns: Iterable[str]) -> Mapping:
    """Return a cleaned mapping or raise SchemaMappingError with a clear message."""
    cols = set(columns)
    clean = {k: v for k, v in mapping.items() if v}
    unknown_roles = set(clean) - set(ROLE_BY_KEY)
    if unknown_roles:
        raise SchemaMappingError(f"Unknown role(s): {', '.join(sorted(unknown_roles))}.")
    missing = [ROLE_BY_KEY[k].label for k in REQUIRED_KEYS if k not in clean]
    if missing:
        raise SchemaMappingError(f"Map the required column(s): {', '.join(missing)}.")
    absent = [v for v in clean.values() if v not in cols]
    if absent:
        raise SchemaMappingError(f"Column(s) not in the file: {', '.join(absent)}.")
    seen: dict[str, str] = {}
    for role, col in clean.items():
        if col in seen:
            raise SchemaMappingError(
                f"'{col}' is mapped to both {ROLE_BY_KEY[seen[col]].label} and {ROLE_BY_KEY[role].label}."
            )
        seen[col] = role
    return clean
