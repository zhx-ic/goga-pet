"""Copy Conda Qt runtime DLLs that PyInstaller does not discover automatically."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import pefile


QT_MODULES = ("Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll")


def copy_dependency_closure(
    initial_files: list[Path],
    source_dir: Path,
    destination_dirs: list[Path],
) -> int:
    pending = list(initial_files)
    copied: set[str] = set()

    while pending:
        source = pending.pop()
        name = source.name
        key = name.lower()
        if key in copied or not source.is_file():
            continue
        copied.add(key)

        for destination_dir in destination_dirs:
            destination_dir.mkdir(parents=True, exist_ok=True)
            destination = destination_dir / name
            if not destination.exists():
                shutil.copy2(source, destination)

        imports = getattr(pefile.PE(str(source)), "DIRECTORY_ENTRY_IMPORT", ())
        for entry in imports:
            dependency = entry.dll.decode("utf-8", errors="ignore")
            dependency_path = source_dir / dependency
            if dependency_path.is_file():
                pending.append(dependency_path)

    return len(copied)


def find_plugin_file(prefix: Path, relative: str) -> Path | None:
    candidates = (
        prefix / "Library" / "plugins" / relative,
        prefix / "Library" / "lib" / "qt6" / "plugins" / relative,
    )
    return next((path for path in candidates if path.is_file()), None)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--python-exe", required=True)
    parser.add_argument("--app-dir", required=True)
    args = parser.parse_args()

    prefix = Path(args.python_exe).resolve().parent
    qt_bin = prefix / "Library" / "bin"
    modules = [qt_bin / name for name in QT_MODULES]
    if not all(path.is_file() for path in modules):
        # pip PyQt6 wheels already include their runtime where PyInstaller expects it.
        return 0

    app_dir = Path(args.app_dir).resolve()
    internal_dir = app_dir / "_internal"
    qt_target = internal_dir / "PyQt6" / "Qt6" / "bin"
    copied = copy_dependency_closure(modules, qt_bin, [internal_dir, qt_target])

    plugin_paths = [
        find_plugin_file(prefix, "platforms/qwindows.dll"),
        find_plugin_file(prefix, "imageformats/qico.dll"),
    ]
    plugins = [path for path in plugin_paths if path is not None]
    if plugins:
        plugin_target = internal_dir / "PyQt6" / "Qt6" / "plugins"
        for plugin in plugins:
            destination = plugin_target / plugin.parent.name
            destination.mkdir(parents=True, exist_ok=True)
            shutil.copy2(plugin, destination / plugin.name)
            copy_dependency_closure(
                [plugin],
                qt_bin,
                [internal_dir],
            )

    print(f"Qt runtime repair: copied {copied} dependency files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
