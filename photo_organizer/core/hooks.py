"""
Plugin API for custom post-scan hooks.

A hook is a callable that receives a `ScanContext` after a successful scan and may
return a short status message. Hooks are discovered from:

* installed packages exposing an entry point in the `photo_organizer.post_scan` group;
* `*.py` files in the user plugin directory that define `post_scan(context)`.

Plugins are ordinary Python code and run with the user's full permissions.
"""

import copy
import importlib.util
import sys
from collections.abc import Callable
from dataclasses import dataclass
from importlib.metadata import entry_points
from pathlib import Path

API_VERSION = 1
ENTRY_POINT_GROUP = "photo_organizer.post_scan"


@dataclass(frozen=True)
class ScanContext:
    """Input of a post-scan hook. `result` is a private copy; changing it has no effect."""

    folder: str
    result: dict
    api_version: int = API_VERSION


PostScanHook = Callable[[ScanContext], str | None]


class HookManager:
    def __init__(self):
        self._hooks: list[tuple[str, PostScanHook]] = []
        self.load_errors: list[str] = []

    @property
    def names(self) -> list[str]:
        return [name for name, _ in self._hooks]

    def register(self, name: str, hook: PostScanHook) -> None:
        if not callable(hook):
            raise TypeError(f"Hook '{name}' is not callable")
        self._hooks.append((name, hook))

    def load_entry_points(self) -> None:
        for entry in entry_points(group=ENTRY_POINT_GROUP):
            try:
                self.register(entry.name, entry.load())
            except (Exception, SystemExit) as e:
                self.load_errors.append(f"{entry.name}: {e}")

    def load_directory(self, directory: str | Path) -> None:
        for path in sorted(Path(directory).glob("*.py")):
            if path.name.startswith("_"):
                continue
            module_name = f"photo_organizer_plugin_{path.stem}"
            try:
                spec = importlib.util.spec_from_file_location(module_name, path)
                module = importlib.util.module_from_spec(spec)
                sys.modules[module_name] = module
                spec.loader.exec_module(module)
                self.register(path.stem, module.post_scan)
            except (Exception, SystemExit) as e:
                sys.modules.pop(module_name, None)
                self.load_errors.append(f"{path.name}: {e}")

    def run(self, folder: str, result: dict) -> tuple[list[str], list[str]]:
        """Run all hooks in registration order. A failing hook never fails the scan."""
        messages = []
        errors = list(self.load_errors)
        for name, hook in self._hooks:
            try:
                message = hook(ScanContext(folder=folder, result=copy.deepcopy(result)))
                if message:
                    messages.append(f"{name}: {message}")
            except (Exception, SystemExit) as e:
                errors.append(f"{name}: {type(e).__name__}: {e}")
        return messages, errors
