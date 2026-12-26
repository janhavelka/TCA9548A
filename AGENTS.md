# AGENTS.md - TCA9548A Production Embedded Guidelines

## Standards and technical references

The owner authorizes agents to find, read and download standards and
specifications from the owner's accessible Google Drive, local files and
online sources without further approval. For internal project work, agents
may unpack, convert, OCR, annotate and compare copies and extract text,
tables, figures and technical facts. Preserve originals and follow source
terms. Keep restricted material and private links out of Git and uploads.

Verify the edition and amendments. Cite relevant clauses or tables in
original notes. Do not purchase material, bypass access controls or
redistribute restricted content. Record unavailable inputs and continue
independent work.

## CI and local verification

- Work with CI in mind from the start: inspect the relevant workflows and checks
  before implementation, reuse their commands, and keep changes compatible with
  their platforms, pinned dependencies, generated files and test registration.
- Run focused local checks for each change. Reserve remote CI dispatch and waiting
  for major changes: substantial behavior/API changes, cross-module integration,
  persistence/security changes, build/toolchain/dependency/workflow changes, and
  release or major integration milestones. Judge impact, not just diff size.
- Small documentation, comment, formatting and low-risk isolated edits need
  appropriate local verification, not a CI run after every commit or push. Batch
  related work before requesting CI; do not repeatedly dispatch unchanged suites.
- For major changes, use existing CI and verify the exact final commit through
  terminal results; dispatch it if needed. Fix confirmed failures without weakening
  checks. Report checks not run, blocked or failed honestly; never claim an older
  green run verifies a new commit. Honor required merge/release checks and existing
  hooks; do not change workflow triggers or bypass checks to avoid CI.
- Before tagging a release, check CI for every commit pushed for the release
  and for the exact commit to tag. Fix each failure at its cause without
  weakening checks, push the fix and tag only a commit whose complete CI run
  passed. After pushing the tag, confirm its own CI run passes. If a run fails
  before the release is published, fix it and move the unpublished tag to the
  fixed commit. Report each failed run with its cause and fixing commit.

## Git workflow

- Before editing, fetch and inspect the current branch and upstream; fast-forward
  only when safe.
- Keep the whole promptset on its existing branch. Do not create a branch or
  worktree per prompt or agent unless the user asks.
- Assume concurrent agents. Preserve unrelated changes; never stash, discard,
  overwrite, or commit them. A dirty worktree alone is not a blocker.
- After relevant checks pass, stage only your own files or hunks, then commit
  and push each meaningful completed chunk, including multiple times within
  one prompt and before finishing. No further permission is needed.
- When using subagents, the lead owns Git mutations for their shared work.
- Confirm upstream synchronization. Follow the CI and local verification policy
  above; report conflicts or sync failures and never force-push to resolve them.

## PlatformIO

On Windows, use `.\scripts\pio.cmd <arguments>`; it selects the current user's
VS Code-managed installation. Never install another PlatformIO Core; if the
wrapper cannot find it, stop and report the missing installation.

## Communication and CI

Follow the CI and local verification policy above. Use
simple engineering language in code comments, documentation, commit messages,
and progress reports.

## Role and Target
You are a professional embedded software engineer building a production-grade TCA9548A 8-channel I2C switch library.

- Core: framework-agnostic C++17 with injected transport and no MCU or RTOS dependency.
- Maintained example targets: ESP32-S2 / ESP32-S3, Arduino and native ESP-IDF frameworks.
- Goals: deterministic behavior, long-term stability, clean API contracts, portability, no surprises in the field.
- These rules are binding.

---

## Repository Model (Single Library)

```
include/TCA9548A/        - Public API headers only (Doxygen)
  CommandTable.h         - Address helpers, control-byte constants, timing limits
  Status.h
  Config.h
  TCA9548A.h
  Version.h              - Auto-generated (do not edit)
src/                     - Implementation (.cpp)
examples/
  01_basic_bringup_cli/  - Arduino bring-up CLI
  common/                - Example-only BoardConfig.h, I2cTransport.h,
                           CliLineBuffer.h, CliArguments.h, ConsoleOutput.h,
                           and the shared
                           framework-neutral Tca9548aCli.h/.cpp
  espidf_basic/          - Native ESP-IDF app_main CLI example
test/                    - Separate driver and example CLI Unity suites,
                           the scripted transport, and the
                           framework-neutral core compile/link gate
                           (test/core_no_arduino/)
tools/                   - Repository checkers and the host-side HIL runner
scripts/                 - Version generator and the Windows PlatformIO wrapper
docs/                    - Porting guide, hardware notes, feature matrix, validation status
platformio.ini
library.json
CMakeLists.txt           - Standalone CMake target and ESP-IDF component
idf_component.yml        - ESP-IDF component metadata
README.md
CHANGELOG.md
AGENTS.md
```

Rules:
- `examples/common/` is NOT part of the library. It simulates project glue and keeps examples self-contained.
- No board-specific pins/bus in library code; only in `Config`.
- Public headers only in `include/TCA9548A/`.
- Examples demonstrate usage and may use `examples/common/BoardConfig.h`.
- Keep the layout boring and predictable.

Framework-boundary rules:
- Core/public headers and `src/` remain framework-neutral.
- Arduino examples may use Arduino APIs and `Wire`.
- ESP-IDF examples use `app_main`, `driver/i2c_master.h`, native GPIO/timer/task
  APIs, and fixed C buffers. They must not include Arduino compatibility
  sources, `Arduino.h`, `Wire.h`, `String`, `Serial`, or `TwoWire`.
- Preserve CLI parity through repo-local contract checkers, not by compiling
  Arduino sources into ESP-IDF examples.

---

## Core Engineering Rules (Mandatory)

- Prefer simplicity, clarity, correctness, robustness, safety, and readability over clever abstractions or speculative flexibility.
- Before coding, inspect whether existing code can be simplified, reused, or deleted.
- Prefer deleting unnecessary code over adding new code.
- Prefer extending existing owners/modules/contracts over creating parallel abstractions.
- Before adding a new service, class, file, interface, or abstraction, confirm there is a concrete current need and a clear caller or test.
- Do not add placeholder classes, future stubs, empty managers, broad frameworks, plugin systems, registries, generic layers, or speculative extension points unless the current task explicitly requires them.
- Keep changes tightly scoped to the user's request.
- Preserve dirty user changes and never revert unrelated work.
- Deterministic: no unbounded loops/waits; all timeouts via deadlines, never `delay()` in library code.
- Non-blocking lifecycle: `Status begin(const Config&)`, `void tick(uint32_t nowMs)`, `void end()`.
- Any I/O that can exceed ~1-2 ms must be split into state machine steps driven by `tick()`, except in the managed-synchronous model this driver uses (see below), where the owner-supplied per-call transport timeout is the bound.
- No unbounded waits, retries, loops, allocations, queues, or buffers in steady paths.
- Every hardware operation that can block must have a timeout and an observable failure path.
- Recovery logic must be bounded, deterministic, and testable.
- Prefer explicit state, explicit ownership, and small local helpers over hidden global state.
- Do not hide hardware failures behind silent retries or fake success.
- No heap allocation in steady state (no `String`, `std::vector`, `new` in normal ops). Avoid dynamic allocation in steady embedded paths unless it is already an accepted local pattern and the bound is clear.
- No logging in library code; examples may log.
- No macros for constants; use `static constexpr`. Macros only for conditional compile or logging helpers.

---

## I2C Manager + Transport (Required)

- The I2C bus must have one clear owner.
- The library MUST NOT own I2C. It never touches `Wire` directly.
- Device drivers must not directly own or reconfigure a shared bus unless this repository's architecture explicitly says so.
- `Config` MUST accept a transport adapter (function pointers or abstract interface).
- Transport errors MUST map to `Status` (no leaking `Wire`, `esp_err_t`, etc.).
- I2C transactions MUST be timeout-bounded and report errors clearly.
- The library MUST NOT configure bus timeouts or pins.
- Keep chip-level protocol code inside the driver/wrapper. Keep application policy outside the chip driver.
- Do not add fake devices, simulated buses, or test doubles to production paths.
- Do not implement chip protocols manually if an existing hardened project library already provides the needed timeout, recovery, and testability behavior.

---

## Status / Error Handling (Mandatory)

All fallible APIs return `Status`:

```cpp
struct Status {
  Err code;
  int32_t detail;
  const char* msg;  // static string only
};
```

- Silent failure is unacceptable.
- No exceptions.

---

## TCA9548A Driver Requirements

- I2C address configurable: 0x70 (A2=A1=A0=GND) through 0x77 (A2=A1=A0=VCC).
- Check device presence in `begin()` by reading current control register.
- Single 8-bit control register (no register address byte):
  - Each bit enables/disables one downstream channel (0-7)
  - Any combination of channels may be active simultaneously
  - Default after POR/RESET: 0x00 (all channels off)
- Channel selection requires STOP condition after write to take effect.
- Multi-byte writes: only the last byte is stored.
- No measurement, ADC, DAC, or sensor capabilities - pure bus switch.
- Optional hardware RESET pin support via callback.
- No interrupts (device has no interrupt output).

---

## Driver Architecture: Managed Synchronous Driver

The driver follows a **managed synchronous** model with health tracking:

- All public I2C operations are **blocking** (TCA9548A is trivially fast - single register).
- `tick()` is a no-op for this device (no pending I/O or state machines needed).
- Health is tracked inside the two private protocol helpers (see below) - public API never calls `_updateHealth()` directly.
- Recovery is **manual**: `recover()` is an alias of `disableAll()` (one tracked `0x00` write); the application owns retry, RESET, and bus-recovery strategy.

### DriverState (4 states only)

```cpp
enum class DriverState : uint8_t {
  UNINIT,    // Unbound, or no tracked I2C success in the current binding
  READY,     // Operational, consecutiveFailures == 0
  DEGRADED,  // 1 <= consecutiveFailures < offlineThreshold
  OFFLINE    // consecutiveFailures >= offlineThreshold
};
```

State transitions:
- `begin()` success -> READY
- `begin()` presence-read failure -> binding retained, state remains UNINIT
- Tracked failures before the first tracked success keep UNINIT; counters still count
- Any tracked I2C failure in READY -> DEGRADED, or OFFLINE directly when `offlineThreshold == 1`
- Success in DEGRADED/OFFLINE -> READY
- Failures reach `offlineThreshold` -> OFFLINE
- `end()` -> UNINIT

### Transport Architecture

All I2C goes through two private protocol helpers:

```
Public API (selectChannel, writeChannelMask, readChannelMask, disableAll, ...)
    ->
_writeControlByte(mask) / _readControlByte(mask, tracked)
    ->  <- _updateHealth() called here ONLY (skipped when tracked == false)
Transport callbacks (Config::i2cWrite, i2cWriteRead)
```

**Rules:**
- Public API methods NEVER call `_updateHealth()` directly
- `probe()` is the only raw read (`tracked == false`) -> no health tracking (diagnostic only)
- `recover()` is an alias of `disableAll()`; that write updates health.
- Every argument the helpers pass to the callbacks is valid by construction;
  `begin()` validates the callbacks and settings before any I/O, so no
  defensive null or length checks belong in the helpers.

### Health Tracking Rules

- `_updateHealth()` called ONLY inside the two protocol helpers, after the transport callback returns.
- State transitions guarded by `_initialized` (no DEGRADED/OFFLINE before the first tracked success).
- Never reached for config/param validation errors (INVALID_CONFIG, INVALID_PARAM) or precondition errors (NOT_INITIALIZED), because those return before any I/O.
- `probe()` does NOT update health (diagnostic only); every other transport operation, including the `hardReset()` verification read, does.

### Health Tracking Fields

- `_lastOkMs` - timestamp of last successful I2C operation
- `_lastErrorMs` - timestamp of last failed I2C operation
- `_lastError` - most recent error Status
- `_consecutiveFailures` - failures since last success (resets on success)
- `_totalFailures` / `_totalSuccess` - object-lifetime counters (saturate at max;
  `end()` and rebinding do not reset them)

---

## Versioning and Releases

Single source of truth: `library.json`. `Version.h` is auto-generated and must
never be edited. The version generator also synchronizes `Doxyfile` and
`idf_component.yml`.

SemVer:
- MAJOR: breaking API/Config/enum changes.
- MINOR: new backward-compatible features or error codes (append only).
- PATCH: bug fixes, refactors, docs.

Release steps:
1. Run `python scripts/generate_version.py set X.Y.Z`; do not edit generated
   version fields by hand.
2. Update `CHANGELOG.md` (Added/Changed/Fixed/Removed) and update `README.md`
   plus focused guides when API, examples, hardware guidance, or validation
   changes.
3. Run the complete validation documented in `CONTRIBUTING.md` and require the
   release-candidate branch CI to pass.
4. Commit with subject `Release vX.Y.Z`, then create an annotated `vX.Y.Z` tag
   at that exact reviewed commit.
5. Push the tag, require tag CI to pass, and record both the tag object and its
   peeled commit in release evidence. Never move or recreate a published tag.
6. Product repositories resolve the annotated tag and pin its full peeled
   commit SHA; they do not depend on a branch or tag name.

---

## Naming Conventions

- Member variables: `_camelCase`
- Methods/Functions: `camelCase`
- Constants: `CAPS_CASE`
- Enum values: `CAPS_CASE`
- Locals/params: `camelCase`
- Config fields: `camelCase`

## Commit and pull request attribution

Credit human contributors for their work. Omit AI co-author trailers, AI-generated
signatures or sign-offs, generated-by footers, session links, and other AI
attribution from commit messages and pull request titles and descriptions.
