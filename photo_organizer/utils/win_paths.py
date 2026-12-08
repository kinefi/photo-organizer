import os
from pathlib import Path


def to_extended_path(path: str | Path) -> str:
    """Windows MAX_PATH (260 karakter) sınırını aşmak için \\?\\ ön eki ekler."""
    p = Path(path).resolve()
    path_str = str(p)
    if os.name == "nt" and not path_str.startswith("\\\\?\\"):
        if path_str.startswith("\\\\"):
            return "\\\\?\\UNC\\" + path_str.lstrip("\\")
        return "\\\\?\\" + path_str
    return path_str


def from_extended_path(path_str: str) -> str:
    """Arayüzde temiz göstermek için \\?\\ ön ekini kaldırır."""
    if path_str.startswith("\\\\?\\UNC\\"):
        return "\\\\" + path_str[8:]
    if path_str.startswith("\\\\?\\"):
        return path_str[4:]
    return path_str
