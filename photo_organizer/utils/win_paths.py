import os
from pathlib import Path


def to_extended_path(path: str | Path) -> str:
    """Add the \\?\\ prefix to get past the Windows MAX_PATH (260 chars) limit."""
    p = Path(path).resolve()
    path_str = str(p)
    if os.name == "nt" and not path_str.startswith("\\\\?\\"):
        if path_str.startswith("\\\\"):
            return "\\\\?\\UNC\\" + path_str.lstrip("\\")
        return "\\\\?\\" + path_str
    return path_str


def from_extended_path(path_str: str) -> str:
    """Strip the \\?\\ prefix for clean display."""
    if path_str.startswith("\\\\?\\UNC\\"):
        return "\\\\" + path_str[8:]
    if path_str.startswith("\\\\?\\"):
        return path_str[4:]
    return path_str
