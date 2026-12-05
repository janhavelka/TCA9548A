#!/usr/bin/env python3
"""Synchronize generated version fields and Doxygen from library.json.

Default behavior:
- as a PlatformIO ``pre:`` extra script: sync generated outputs if needed
- as a PlatformIO ``post:`` extra script: add the Git identity defines
  (TCA9548A_GIT_COMMIT, TCA9548A_GIT_STATUS) to the project-source environment
  only. The framework and libraries keep identical flags, so PlatformIO reuses
  their objects instead of recompiling them whenever the commit or clean/dirty
  state changes. List the script in both phases:
      extra_scripts = pre:scripts/generate_version.py, post:scripts/generate_version.py
  Without the ``post:`` entry, the ``pre:`` run falls back to the global
  environment, which works but recompiles the framework on identity changes.
- when run standalone: sync generated outputs if needed

Standalone commands:
  sync
      Regenerate outputs only if source metadata changed.
  check
      Exit with code 1 when generated outputs are out of date.
  identity
      Print the example source commit and tree state, separated by a semicolon.
  identity-header PATH
      Refresh an example-only build header when Git identity changes.
  bump patch|minor|major
      Update library.json, then regenerate generated outputs.
  set X.Y.Z
      Set an explicit semantic version, then regenerate generated outputs.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Tuple

ENV = None
PROJENV = None
try:
    Import("env")  # type: ignore[name-defined]  # PlatformIO / SCons built-in
    ENV = env  # type: ignore[name-defined]
except Exception:
    ENV = None

if ENV is not None:
    try:
        # PlatformIO exports projenv once the project builder exists, so only
        # post: scripts see it. SCons raises UserError before that.
        Import("projenv")  # type: ignore[name-defined]
        PROJENV = projenv  # type: ignore[name-defined]
    except Exception:  # pylint: disable=broad-except
        PROJENV = None

SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
DOXYGEN_PROJECT_NUMBER_RE = re.compile(
    r"^(PROJECT_NUMBER\s*=\s*).*$", re.MULTILINE
)
IDF_COMPONENT_VERSION_RE = re.compile(
    r'^(version:\s*)["\']?[^"\'\s]+["\']?\s*$', re.MULTILINE
)


def _find_project_root(start_dir: Path) -> Path:
    for candidate in [start_dir] + list(start_dir.parents):
        if (candidate / "library.json").is_file():
            return candidate
    return start_dir


def _resolve_project_root() -> Path:
    if ENV is not None:
        return Path(ENV["PROJECT_DIR"]).resolve()

    if "__file__" in globals():
        return _find_project_root(Path(__file__).resolve().parent.parent)

    return _find_project_root(Path.cwd())


def _read_text(path: Path) -> str:
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)


def _load_library_json(path: Path) -> Dict[str, object]:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _write_library_json(path: Path, data: Dict[str, object]) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def _parse_semver(version: str) -> Tuple[int, int, int]:
    match = SEMVER_RE.match(version)
    if not match:
        raise ValueError(f"Invalid semantic version: {version}")
    return tuple(int(part) for part in match.groups())


def _bump_semver(version: str, part: str) -> str:
    major, minor, patch = _parse_semver(version)
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    if part == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise ValueError(f"Unknown bump target: {part}")


def _macro_prefix(namespace: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in namespace).upper()


def _git_identity(project_root: Path) -> Tuple[str, str]:
    """Do not attribute an unpacked archive to a containing application's Git."""
    try:
        def git(*args: str) -> str:
            return subprocess.run(
                ["git", *args], cwd=project_root, capture_output=True,
                text=True, check=True, timeout=5,
            ).stdout.strip()

        if Path(git("rev-parse", "--show-toplevel")).resolve() != project_root.resolve():
            return "unknown", "unknown"
        commit = git("rev-parse", "HEAD")
        changes = git("status", "--porcelain", "--untracked-files=normal")
        return commit, "dirty" if changes else "clean"
    except (OSError, subprocess.SubprocessError):
        return "unknown", "unknown"


def _post_phase_configured() -> bool:
    if ENV is None:
        return False
    scripts = ENV.GetProjectOption("extra_scripts", [])
    if isinstance(scripts, str):
        scripts = [scripts]
    for entry in scripts:
        entry = str(entry).strip().replace("\\", "/")
        if entry.startswith("post:") and entry.endswith("/generate_version.py"):
            return True
    return False


def _append_git_identity_defines(target_env, project_root: Path) -> None:
    commit, state = _git_identity(project_root)
    target_env.Append(CPPDEFINES=[
        ("TCA9548A_GIT_COMMIT", '\\"' + commit + '\\"'),
        ("TCA9548A_GIT_STATUS", '\\"' + state + '\\"'),
    ])


def _render_version_header(namespace: str, version: str) -> str:
    major, minor, patch = _parse_semver(version)
    version_code = major * 10000 + minor * 100 + patch
    prefix = _macro_prefix(namespace)

    return f'''/**
 * @file Version.h
 * @brief Version information for {namespace}.
 *
 * This file is AUTO-GENERATED by scripts/generate_version.py from library.json.
 * DO NOT EDIT MANUALLY. Update version metadata via library.json or
 * scripts/generate_version.py bump/set commands.
 */

#pragma once

#include <stdint.h>

#ifndef {prefix}_VERSION_STRING
/// Semantic version override; defaults to the library.json version.
#define {prefix}_VERSION_STRING "{version}"
#endif

#ifndef {prefix}_BUILD_DATE
/// Build-date override; defaults to the compiler-provided date.
#define {prefix}_BUILD_DATE __DATE__
#endif

#ifndef {prefix}_BUILD_TIME
/// Build-time override; defaults to the compiler-provided time.
#define {prefix}_BUILD_TIME __TIME__
#endif

#ifndef {prefix}_BUILD_TIMESTAMP
/// Combined build timestamp override.
#define {prefix}_BUILD_TIMESTAMP {prefix}_BUILD_DATE " " {prefix}_BUILD_TIME
#endif

#ifndef {prefix}_GIT_COMMIT
/// Source-revision override supplied by an optional build integration.
#define {prefix}_GIT_COMMIT "unknown"
#endif

#ifndef {prefix}_GIT_STATUS
/// Source-tree status override supplied by an optional build integration.
#define {prefix}_GIT_STATUS "unknown"
#endif

#ifndef {prefix}_VERSION_FULL
/// Full display-version override combining version and build metadata.
#define {prefix}_VERSION_FULL {prefix}_VERSION_STRING " (" {prefix}_GIT_COMMIT ", " {prefix}_BUILD_TIMESTAMP ", " {prefix}_GIT_STATUS ")"
#endif

namespace {namespace} {{

/// @brief Major version (breaking changes).
static constexpr uint16_t VERSION_MAJOR = {major};

/// @brief Minor version (backward-compatible features).
static constexpr uint16_t VERSION_MINOR = {minor};

/// @brief Patch version (backward-compatible fixes).
static constexpr uint16_t VERSION_PATCH = {patch};

/// @brief Full semantic version string.
static constexpr const char* VERSION = {prefix}_VERSION_STRING;

/// @brief Encoded version for numeric comparison: MAJOR*10000 + MINOR*100 + PATCH.
static constexpr uint32_t VERSION_CODE = {version_code};

/// @brief Backward-compatible alias used by older repositories.
static constexpr int VERSION_INT = {version_code};

/// @brief Build date string.
static constexpr const char* BUILD_DATE = {prefix}_BUILD_DATE;

/// @brief Build time string.
static constexpr const char* BUILD_TIME = {prefix}_BUILD_TIME;

/// @brief Build timestamp string.
static constexpr const char* BUILD_TIMESTAMP = {prefix}_BUILD_TIMESTAMP;

/// @brief Git commit string.
static constexpr const char* GIT_COMMIT = {prefix}_GIT_COMMIT;

/// @brief Git working tree status string.
static constexpr const char* GIT_STATUS = {prefix}_GIT_STATUS;

/// @brief Full version string with build metadata.
static constexpr const char* VERSION_FULL = {prefix}_VERSION_FULL;

}}  // namespace {namespace}
'''


def _expected_outputs(project_root: Path) -> Dict[Path, str]:
    library_json = project_root / "library.json"
    library_data = _load_library_json(library_json)
    version = str(library_data.get("version", "0.0.0"))
    namespace = "TCA9548A"
    doxyfile = project_root / "Doxyfile"
    doxyfile_text = _read_text(doxyfile)
    expected_doxyfile, replacements = DOXYGEN_PROJECT_NUMBER_RE.subn(
        rf'\g<1>"{version}"', doxyfile_text
    )
    if replacements != 1:
        raise ValueError("Doxyfile must contain exactly one PROJECT_NUMBER field")

    idf_component = project_root / "idf_component.yml"
    idf_component_text = _read_text(idf_component)
    expected_idf_component, replacements = IDF_COMPONENT_VERSION_RE.subn(
        rf'\g<1>"{version}"', idf_component_text
    )
    if replacements != 1:
        raise ValueError(
            "idf_component.yml must contain exactly one top-level version field"
        )

    return {
        project_root / "include" / namespace / "Version.h": _render_version_header(namespace, version),
        doxyfile: expected_doxyfile,
        idf_component: expected_idf_component,
    }


def _sync_outputs(project_root: Path, check_only: bool, quiet: bool) -> bool:
    outputs = _expected_outputs(project_root)
    clean = True

    for path, expected in outputs.items():
        current = _read_text(path) if path.exists() else None
        if current == expected:
            if not quiet:
                print(f"Up to date: {path}")
            continue

        clean = False
        if check_only:
            print(f"Out of date: {path}")
            continue

        _write_text(path, expected)
        print(f"Updated: {path}")

    return clean


def _set_version(project_root: Path, new_version: str) -> str:
    _parse_semver(new_version)
    library_json = project_root / "library.json"
    data = _load_library_json(library_json)
    data["version"] = new_version
    _write_library_json(library_json, data)
    return new_version


def _usage() -> str:
    return (
        "Usage:\n"
        "  scripts/generate_version.py sync\n"
        "  scripts/generate_version.py check\n"
        "  scripts/generate_version.py identity\n"
        "  scripts/generate_version.py identity-header PATH\n"
        "  scripts/generate_version.py bump patch|minor|major\n"
        "  scripts/generate_version.py set X.Y.Z"
    )


def main(args: List[str]) -> int:
    project_root = _resolve_project_root()

    if not args:
        _sync_outputs(project_root, check_only=False, quiet=True)
        return 0

    command = args[0]
    if command == "identity" and len(args) == 1:
        print(";".join(_git_identity(project_root)))
        return 0
    if command == "identity-header" and len(args) == 2:
        commit, state = _git_identity(project_root)
        content = ("// Generated example build identity.\n#pragma once\n"
                   f'#define TCA9548A_GIT_COMMIT "{commit}"\n'
                   f'#define TCA9548A_GIT_STATUS "{state}"\n')
        destination = Path(args[1])
        if not destination.is_file() or _read_text(destination) != content:
            _write_text(destination, content)
        return 0
    if command == "sync":
        _sync_outputs(project_root, check_only=False, quiet=False)
        return 0
    if command == "check":
        return 0 if _sync_outputs(project_root, check_only=True, quiet=False) else 1
    if command == "bump":
        if len(args) != 2:
            print(_usage(), file=sys.stderr)
            return 2
        current_version = str(_load_library_json(project_root / "library.json").get("version", "0.0.0"))
        new_version = _bump_semver(current_version, args[1])
        _set_version(project_root, new_version)
        _sync_outputs(project_root, check_only=False, quiet=False)
        print(f"Version bumped: {current_version} -> {new_version}")
        return 0
    if command == "set":
        if len(args) != 2:
            print(_usage(), file=sys.stderr)
            return 2
        new_version = _set_version(project_root, args[1])
        _sync_outputs(project_root, check_only=False, quiet=False)
        print(f"Version set: {new_version}")
        return 0

    print(_usage(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

if PROJENV is not None:
    _append_git_identity_defines(PROJENV, _resolve_project_root())
else:
    result = main([])
    if result != 0:
        raise SystemExit(result)
    if ENV is not None and not _post_phase_configured():
        print(
            "generate_version.py: no post: entry in extra_scripts; the Git "
            "identity goes to the global environment and forces framework "
            "rebuilds when it changes",
            file=sys.stderr,
        )
        _append_git_identity_defines(ENV, _resolve_project_root())
