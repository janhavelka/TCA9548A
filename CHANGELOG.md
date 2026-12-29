# Changelog

All notable changes are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Entries describe changes relative to the previous release.

## [Unreleased]

### Added

- Standalone CMake target `TCA9548A::TCA9548A` with C++17 and include paths.
  The portable core no longer restricts PlatformIO frameworks or platforms
  or ESP-IDF chip targets.
- Shared Arduino and ESP-IDF CLI with topic help, address detection, staged
  settings, transfer checks and cancellable diagnostics. `stats` retains the
  last run and `console` reports USB backlog, loss and RX visibility.
- Host hardware-in-the-loop (HIL) checks for firmware Git identity, routing
  (`--route`), all 256 masks (`--sweep-masks`), stress and soak. Optional
  evidence bundles include JSON, Markdown, a live transcript and a SHA-256
  manifest. Live hardware qualification remains pending.
- Host coverage for the Wire adapter, shared bus ownership, deadline handling,
  CLI commands, USB buffering and HIL evidence. CI checks the packaged
  library with an isolated consumer and builds native ESP-IDF 5.4.4 and
  5.5.5 examples on both ESP32-S2 and ESP32-S3.

### Changed

- **Default I2C timeout reduced from 50 ms to 20 ms** in the driver and both
  examples. Explicit values from 1 to 60000 ms remain valid. RESET still
  defaults to 10 ms. The host runner checks the reported I2C timeout.
- USB consoles start without a terminal, queue up to 8 KiB and drain up to
  64 bytes per loop. Observable disconnects and RX overflow discard partial
  input. The monitor and runner default to DTR on and RTS off.
- Stress counts verified rounds. Mixed stress visits every channel in eight
  rounds and checks seven transfers per round. Host soak checks complete
  batches, all-off readback, health and console counters.
- Removed superseded example helpers, redundant session state, unused test
  options and duplicate HIL bookkeeping. The public driver API is unchanged.
- Updated author, copyright and contact metadata for THYMOS Solution s.r.o.
  and Jan Havelka. Consolidated audit findings into the maintained guides.

### Fixed

- Example startup checks the address before reading. After a receive fault,
  both examples require a controller restart even if the address changes.
  Scans skip reserved addresses and distinguish bus faults from missing devices.
- Wire preserves ambiguous write result 2 as `OTHER` with detail 2 and
  rejects invalid transfer shapes and timeout truncation. Native device
  registration runs outside timed callbacks.
- CLI parsing rejects overflow and lines containing invalid control bytes.
  Diagnostic failures and cancellation preserve primary and cleanup results.
- HIL requires fresh response markers, checks a nonzero seed before RESET,
  detects new health failures and rejects incomplete transfer evidence.
  Reports show the runner invocation without assuming an ESP32-S3 build
  or upload. Dry runs no longer infer whether hardware is attached.
- Scoped Git build identity to project sources to avoid rebuilding Arduino
  dependencies. Excluded generated documentation and native build output
  from version control and included the Windows wrapper in packages.
- Corrected RESET timing and loading guidance, simultaneous-address limits,
  bus-free timing, backend limitations and fixture requirements.

## [1.1.0] - 2026-09-07

### Added

- Native ESP-IDF 5.4/5.5 component and an ESP32-S2/S3 `app_main` CLI with
  command parity with the Arduino example. The native example uses bounded
  I2C transfers with STOP, retains ownership after failed device removal,
  requires external pull-ups, and yields to the idle task during console and
  stress operations. The installed library includes the component manifest
  and needs no configure-time Python version check.
- Allocation-free enum names: `errorName()`, `driverStateName()`,
  `maskProvenanceName()`, and matching `toString()` overloads.
- `Err::RESET_ERROR`, appended without changing existing error values, for
  non-timeout RESET callback failures. `hardReset()` accepts only `OK`,
  `TIMEOUT`, and `RESET_ERROR` from the callback and preserves valid failures.
  Another callback code returns `INVALID_CONFIG` with the original code in
  `Status::detail` and no verification I2C.
- A shared fixed-size line accumulator for both example CLIs. Commands run
  only after CR or LF, overlong lines are discarded whole, and numeric input
  follows the same range-error policy on both frameworks.
- Separate native driver and example CLI test suites, CLI and ESP-IDF contract
  checkers, a repository hygiene guard, and a Windows wrapper for the existing
  VS Code-managed PlatformIO installation. CI builds both frameworks on both
  ESP32 targets and checks lifecycle, health, RESET, and no-op `tick()` behavior.
- A feature matrix and validation-status guide distinguishing automated checks
  from validation that requires a hardware fixture.

### Changed

- Simplified the private transport implementation and made `recover()` an
  alias of `disableAll()`, preserving the existing single tracked `0x00` write.
  Published 1.x compatibility helpers and constants remain available.
- Example builds pin pioarduino `55.03.311` (Arduino-ESP32 `3.3.11`, ESP-IDF
  `5.5.5`), with explicit ESP32-S3 QSPI PSRAM configuration. The `version`
  command reports MCU, flash, PSRAM, Arduino, and ESP-IDF identity.
- Both CLIs test all eight one-hot channels and restore the entry mask in
  `selftest`, print the active mask before `scan`, and show the bound driver
  snapshot in `cfg`. The Arduino adapter sets the bus frequency in `begin()`.
- Version generation synchronizes the public version header, Doxygen project
  number, and ESP-IDF component manifest from `library.json`.
- Documented lifecycle and health edge cases, RESET bounds, retained
  compatibility APIs, and conservative adapter error mapping. The contribution
  guide owns the validation commands and release procedure.

### Fixed

- Arduino CLI console output, including style and scan helpers, honors
  `LOG_SERIAL`, matching console input and logging. HIL protocol messages
  remain visible regardless of `LOG_LEVEL`.
- Example RESET setup deasserts the pin before enabling its output, avoiding
  a spurious boot pulse. Unconfigured RESET callbacks report `RESET_ERROR`.
- HIL stress results reject `safe_off=FAILED` and nonzero failure counts;
  historical health errors no longer fail subsequent successful soak steps.
  Parser self-tests also work with `--skip-reset`.
- Hardware guidance now uses TI's `Vpass(max)` voltage-translation criterion
  and corrects STOP versus repeated START behavior, mux-address collisions,
  RESET's effect on stuck downstream targets, the one-byte read limit, POR
  thresholds, high-temperature supply limits, capacitance specifications, and
  aggregate sink current. Expectations without vendor guarantees are identified.

## [1.0.0] - 2026-07-22

### Added

- First production release of the TCA9548A 8-channel I2C switch driver for the
  Arduino framework, with ESP32-S2 and ESP32-S3 example targets.
- Framework-neutral driver core with an injected, timeout-aware transport; the
  library never owns, configures, or accesses `Wire` directly.
- Configurable addresses from `0x70` through `0x77`, typed channels and masks,
  exact one-byte control-register reads and writes, multi-channel selection,
  verified safe-off, diagnostic probe, and explicit mask-evidence invalidation.
- Managed synchronous lifecycle with bounded `begin()`, no-op `tick()`,
  bus-silent `end()`, manual one-write recovery, and optional timeout-aware
  hardware RESET with exact `0x00` readback verification.
- Distinct transport and public error identities for address NACK, data NACK,
  timeout, bus failure, generic I2C failure, invalid configuration or parameter,
  unsupported operations, and RESET state mismatch.
- Passive READY, DEGRADED, OFFLINE, and UNINIT health diagnostics with
  saturating object-lifetime counters, timestamps, last-error reporting, and no
  hidden retry or application-policy ownership.
- Fixed-storage Arduino bring-up CLI with bounded scan, stress, health, mask,
  recovery, RESET, and safe hardware-in-the-loop commands.
- Native contract tests, framework-neutral and strict-warning compilation,
  ESP32-S2/S3 builds, HIL parser tests, strict Doxygen generation, package
  validation, and pinned GitHub Actions CI.
- Complete public Doxygen comments, integration and hardware guides, security
  and contribution policies, release procedure, and an explicit library-package
  export list.

[Unreleased]: https://github.com/janhavelka/TCA9548A/compare/v1.1.0...HEAD
[1.1.0]: https://github.com/janhavelka/TCA9548A/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/janhavelka/TCA9548A/tree/v1.0.0
