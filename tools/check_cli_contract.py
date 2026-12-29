#!/usr/bin/env python3
"""Check that firmware frameworks and native tests use the same example CLI."""

from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
CLI = ROOT / "examples/common/Tca9548aCli.cpp"
ADAPTERS = (
    ROOT / "examples/01_basic_bringup_cli/main.cpp",
    ROOT / "examples/espidf_basic/main/main.cpp",
)
COMMANDS = (
    "help", "?", "version", "ver", "color", "verbose", "bus", "console", "diag",
    "cfg", "settings", "snapshot", "addr", "timeout", "resettimeout", "offline",
    "begin", "init", "end", "unbind", "scan", "discover", "detect",
    "read", "dump", "select", "mask", "enable", "disable", "verify", "off",
    "recover", "reset", "hardreset", "invalidate", "health", "drv", "state",
    "online", "probe", "selftest", "hil", "hilmark", "sweep", "stress", "stress_mix",
    "watch", "soak", "stop", "cancel", "stats", "result", "xfer_stats",
    "counters", "xfer_reset", "xfer_assert",
)
PUBLIC_SURFACE = (
    "begin", "tick", "end", "probe", "recover", "hardReset", "selectChannel",
    "writeChannelMask", "disableAll", "readChannelMask", "getSettings", "state",
    "driverState", "isBound", "isInitialized", "isOnline", "getConfig",
    "lastOkMs", "lastErrorMs", "lastError", "consecutiveFailures", "totalFailures",
    "totalSuccess", "channelMaskObservation", "invalidateChannelMask",
)

# Match complete tokens first. A leftover opener signals malformed input.
# Backslash-newline can split comment delimiters or continue a line comment.
# It stays literal in a raw string.
CPP_TOKEN = re.compile(
    r'''
      (?P<comment>
        / (?:\\\n)* / (?:\\\n|[^\n])*
      | / (?:\\\n)* \* .*? \* (?:\\\n)* /
      )
    | \b(?:u8|[uUL])?R"(?P<delimiter>[^()\\\s]{0,16})\(.*?\)(?P=delimiter)"
    | "(?:\\.|[^"\\\n])*"
    | '(?:\\.|[^'\\\n])*'
    | \b[0-9]\w*(?:'\w+)+  # Digit separators in numeric literals.
    | (?P<invalid>/ (?:\\\n)* \* | \b(?:u8|[uUL])?R" | ["'])
    ''',
    re.VERBOSE | re.DOTALL,
)


def function_body(text: str, signature: str, errors: list[str]) -> str:
    text = text.replace("\r\n", "\n")
    structure = list(text)
    source = list(text)
    for token in CPP_TOKEN.finditer(text):
        if token["invalid"]:
            kind = "block comment" if token[0].startswith("/") else "literal"
            errors.append(f"unterminated {kind} at offset {token.start()} while extracting {signature}")
            return ""
        span = slice(*token.span())
        structure[span] = " " * len(token[0])
        if token["comment"]:
            source[span] = structure[span]

    # Keep offsets aligned so command checks see literals but no comments.
    code = "".join(structure)
    # Finish a partial signature without crossing a declaration, a braced
    # default argument or the start of another parameter list.
    parameters = r"[^;{}()]*\)" if signature.endswith("(") else ""
    definition = re.search(r"\b" + re.escape(signature) + parameters + r"\s*\{", code)
    if definition is None:
        errors.append(f"missing function body: {signature}")
        return ""
    # A missing closing brace could otherwise borrow the namespace's brace.
    if code.count("{") != code.count("}"):
        errors.append(f"unbalanced braces while extracting {signature}")
        return ""
    depth = 1
    for index in range(definition.end(), len(code)):
        if code[index] == "{":
            depth += 1
        elif code[index] == "}":
            depth -= 1
            if depth == 0:
                return "".join(source[definition.end():index])
    errors.append(f"unterminated function body: {signature}")
    return ""


def check_commands(text: str, errors: list[str]) -> None:
    dispatch = function_body(text, "void Cli::processCommand(", errors)
    help_body = function_body(text, "void Cli::printHelp(", errors)
    if errors:
        return
    for command in COMMANDS:
        if f'"{command}"' not in dispatch:
            errors.append(f"shared dispatch missing command: {command}")
        if re.search(rf"(?<![A-Za-z0-9_]){re.escape(command)}(?![A-Za-z0-9_])", help_body) is None:
            errors.append(f"shared help missing command: {command}")


def check_extraction(errors: list[str]) -> None:
    signature = "void Cli::printHelp("
    sample = r'''
        // void Cli::printHelp() { unrelated(); }
        /* void Cli::printHelp() { unrelated(); } */
        const char* fake = "void Cli::printHelp() { unrelated(); }";
        const char* raw = u8R"tag()ta\
g" void Cli::printHelp() { unrelated(); } // )tag";
        void Cli::printHelp(const char* topic = {});
        void before() { unrelated(); }
        void Cli::printHelp(const char* topic) {
            // } in a comment \
            } still in the comment
            if (ready) { /* { */ show("}\"\\", '}', '\'', '\\', COLOR"text"); }
            helpItem("xfer_assert", "tail");
        }
        void Cli::processCommand() { unrelated(); equals(name, "xfer_assert"); }
    '''
    body = function_body(sample, signature, errors)
    if "show(" not in body or '"xfer_assert"' not in body or "unrelated" in body:
        errors.append("CLI extraction regression: wrong function boundaries")
    for tail in ("; void next() {}", "void next() {}", "{", "{ /* }", '{ " }', "{ ' }", '{ R"( }"'):
        malformed = "namespace test { " + signature + ") " + tail + "\n}"
        failures: list[str] = []
        body = function_body(malformed, signature, failures)
        if body or not any(signature in error for error in failures):
            errors.append(f"CLI extraction regression: expected failure for {malformed!r}")

    # Remove the command from both functions, leaving it in comments.
    missing: list[str] = []
    check_commands(sample.replace('"xfer_assert"', '/* "xfer_assert" */ "removed"'), missing)
    for name in ("dispatch", "help"):
        if f"shared {name} missing command: xfer_assert" not in missing:
            errors.append(f"CLI extraction regression: comment supplied {name} command")


def main() -> int:
    errors: list[str] = []
    text = CLI.read_text(encoding="utf-8")
    check_commands(text, errors)
    check_extraction(errors)
    for method in PUBLIC_SURFACE:
        if f"_device.{method}(" not in text:
            errors.append(f"shared CLI does not exercise public API: {method}")
    for token in ("MAX_COUNT = 1000", "MAX_SOAK_SECONDS = 86400",
                  "MAX_INTERVAL_MS = 60000", "%-32s", "Session transfers:",
                  "final verified mask restore", "hardReset seed readback",
                  "line parser rejects controls and overflow"):
        if token not in text:
            errors.append(f"shared CLI missing diagnostic contract: {token}")
    for relative in ("examples/common/Tca9548aCli.h", "examples/common/Tca9548aCli.cpp", "examples/common/ConsoleOutput.h"):
        source = (ROOT / relative).read_text(encoding="utf-8")
        if re.search(r'#\s*include\s*[<"](?:Arduino|Wire|driver/|esp_|freertos/)', source):
            errors.append(f"{relative} must remain framework-neutral")
    for path in ADAPTERS:
        source = path.read_text(encoding="utf-8")
        for token in ("Tca9548aCli.h", ".feed(", ".tick(", "prepareAddress", "probeAddress"):
            if token not in source:
                errors.append(f"{path.relative_to(ROOT)} missing shared adapter hook: {token}")
        if re.search(r"\bvoid\s+processCommand\s*\(", source):
            errors.append(f"{path.relative_to(ROOT)} duplicates the shared dispatcher")
    ini = (ROOT / "platformio.ini").read_text(encoding="utf-8")
    arduino = ADAPTERS[0].read_text(encoding="utf-8")
    for token in ('#error "The Arduino example supports ESP32-S2 and ESP32-S3 only"',
                  '#error "The S2 example requires TinyUSB CDC on boot"'):
        if token not in arduino:
            errors.append(f"Arduino adapter lacks explicit USB target guard: {token}")
    cmake = (ROOT / "examples/espidf_basic/main/CMakeLists.txt").read_text(encoding="utf-8")
    if "examples/common/Tca9548aCli.cpp" not in ini or "../../common/Tca9548aCli.cpp" not in cmake:
        errors.append("both firmware builds must compile the shared CLI")
    if "[env:native_cli_commands]" not in ini or not (ROOT / "test/test_cli_commands/test_cli_commands.cpp").is_file():
        errors.append("shared command handlers lack their executable native test suite")
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    if "-e native_cli_commands" not in workflow:
        errors.append("CI does not execute the shared CLI command tests")
    if "[env:native_console]" not in ini or "-e native_console" not in workflow:
        errors.append("CI does not execute bounded console tests")
    if errors:
        print("CLI contract FAILED:\n" + "\n".join(f"- {error}" for error in errors))
        return 1
    print("CLI contract PASSED (shared Arduino, native ESP-IDF, and host commands)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
