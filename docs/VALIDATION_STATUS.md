# Validation Status

## Datasheet review

The 2026-10-03 protocol and constants review used the Texas Instruments
TCA9548A datasheet SCPS207H (Rev. H, September 2024). The 2026-12-29
timing and interface review confirmed the same revision (section 10).

- the strap-selected 7-bit address range is `0x70` through `0x77`;
- the device has one 8-bit control byte and no register-address phase;
- bit N enables channel N and any combination of the eight channels is valid;
- a control write is one data byte followed by STOP; a multi-byte write
  retains only the final byte;
- a read returns the current control byte;
- POR and RESET clear the control byte to `0x00`;
- Standard-mode and Fast-mode operation are supported through 400 kHz, with
  minimum STOP-to-START bus-free times of 4.7 us and 1.3 us respectively;
- eight distinct mux addresses may be simultaneously visible; this imposes no
  limit on driver objects or address reuse across isolated branches.

Active-low RESET requires at least 6 ns low and has a 0 ns minimum recovery
from release to START (section 5.7). The maximum from RESET assertion low
to SDA high is 500 ns at `CL <= 100 pF` over the recommended free-air
temperature range (section 5.8, note 2). The 400 pF limit per connected bus
line is separate (section 5.6).

Table 4-1 and sections 7.5.3–7.5.5 document one programmable control byte,
a RESET input, no interrupt output and no identity register. An ACK or a
control-byte read alone cannot identify the part. General-call handling,
software reset, dynamic address strap resampling and ACK behavior during
RESET or below the POR threshold are undocumented.

Primary source: [TI TCA9548A datasheet SCPS207H](https://www.ti.com/lit/ds/symlink/tca9548a.pdf).

## Automated evidence

The native driver test suite in `test/test_driver/test_driver.cpp` covers:

- exact transaction shape: address, one-byte write payload, read-only
  control-byte read with a null transmit buffer, timeout propagation;
- every strap address and every one of the 256 control masks;
- output assignment only on success and distinct mapping of every transport
  error;
- cache provenance after successful and ambiguous writes and reads, probe,
  RESET, and explicit invalidation;
- lifecycle: bound-but-failed `begin()`, rebind rejection, bus-silent `end()`,
  lifetime counters surviving rebind;
- `tick()` performs no I/O or RESET and preserves settings, mask evidence,
  health counters, timestamps, and last error across lifecycle states,
  including a failed initial binding;
- passive health transitions, consecutive-failure saturation, and timestamp wrap,
  including failures before the first tracked success keeping `UNINIT`, an
  `offlineThreshold` of 1 reaching `OFFLINE` without a `DEGRADED` step, and a
  missing `nowMs` hook leaving both timestamps at zero;
- `recover()` and `hardReset()` bounds: one callback each, no retry, no route
  restore, exact-zero verification, the callback result domain, and the tracked
  verification read that leaves `state()` at `READY` on a mismatch;
- allocation-free enum names, including invalid casts, and the bus-silent
  settings snapshot.

The lifetime `uint32_t` counter saturation branches are code-reviewed; the
suite does not execute billions of transfers to reach them. The tests also
cover copied configuration with separate borrowed contexts, raw probe across
UNINIT/DEGRADED/OFFLINE, malformed transport enum values, and preserving caller
output when a failed read already modified its temporary receive byte.
Two mux instances sharing one serialized transport are tested for independent
addresses, health, mask observations, timestamps, and lifecycle.

The default 20 ms timeout is verified at every I2C entry point. A test-only
owner adapter also exercises deferred `begin()`, a separate 20 ms owner cap,
remaining-budget clipping, uptime beyond 32 bits and across 64-bit wrap,
expired work without physical I/O, late successful writes that become timeout
with unknown mask state, original backend errors, and failed cleanup under a
separately granted deadline. This proves compatibility with that callback
policy, not an internal driver scheduler or a real owner's implementation.

The separate `native_cli` suite in `test/test_cli_line_buffer/` tests the
shared fixed-line accumulator used by both examples without compiling driver
sources. It covers trimming, CRLF handling, capacity boundaries, discarded
overlong lines, invalid destination buffers, and recovery on the next command.
It additionally rejects embedded control bytes and signed/wrapping, overflowing,
or trailing numeric arguments through the same helper used by both CLIs.

The `native_cli_commands` suite executes the shared command handlers with the
real core and a test-only controller fixture. Its 40 tests cover staged settings,
address preflight, all channel operations, detection, physical counter assertions,
parser rejection, cache/health reporting, exhaustive sweep, all eight mixed-stress
channels, cancellation, failed restoration, receive-fault retirement, and
watch/soak deadlines across clock wrap, soak drift including terminal readback,
topic help, retained detection outcomes, discarding partial console input, and
bounded bus-silent HIL markers.
This is software evidence, not a device
simulator embedded in production code.

The `native_console` suite tests the fixed output queue: partial/zero backend
writes, wrap, saturation, and preserving a visible loss marker before later
records or prompts. These tests cannot establish physical USB delivery.

The `native_transport` suite exercises the actual example Wire adapter against
a test-only recording double: exact one-byte shapes, explicit STOP, independent
bus context, clock/timeout bounds, ambiguous NACK mapping, short writes,
failed reads, and preserving output. It cannot validate the real Wire/SDK
implementation or electrical timing.

Configured CI additionally compiles the core with strict C++17 warnings and no Arduino
include paths, links/runs a standalone CMake consumer using only the exported
target's include path and C++17 requirement, builds the Arduino example for ESP32-S2/S3, builds the native
ESP-IDF example for both targets on SDK versions 5.4.4 and 5.5.5, runs the CLI, ESP-IDF, and hygiene checkers
plus the HIL parser self-test, and builds the Doxygen documentation with
warnings as errors. The package checker verifies exported file contents against
the checkout, rejects unexpected files, and builds and runs an isolated native
consumer of the archive. Each CI job checks for tracked and untracked changes
after validation. The commands are listed in
[CONTRIBUTING.md](../CONTRIBUTING.md).

`tools/test_tca9548a_hil.py` adds host regression tests for strict result parsing,
serial prompt/deadline handling, route isolation, mask sweep, cleanup, and
argument rejection. It also covers oversized numeric fields, extracting masks
and addresses only from validated records, transcript failures, and reporting
route checks that never ran. Configuration checks require exactly one valid reported
I2C timeout, a bound initialized driver, matching snapshot, and a usable
controller. Scan must contain the configured mux; stress must provide nonzero
transfer evidence. Tests cover serial control-line setup before open, required
firmware identity, rejection of contradictory summaries, actual startup/reset
banners, completed discovery evidence, console loss and counter saturation,
complete eight-round soak batches, empty coverage and cleanup after lost framing.
It also covers input cancellation, fresh response markers, absolute command
deadlines, partial responses on serial failure, complete health history, and
read-modify-write controls. `tools/test_hil_artifacts.py` tests evidence-file
reservation, JSON/manifest integrity, exact invocation metadata, and output
failures without device access.
The timeout is
recorded in the result notes; this is not a timing
measurement. These use scripted responses and are not hardware evidence.

Local validation on 2026-10-11 passed 47 driver, 3 line/parser, 40 executed
CLI-command, 6 console-queue, and 7 Wire-adapter tests (103 total), plus 101 Python HIL regressions.
The framework-neutral build, standalone CMake consumer/CTest, both Arduino
builds, Doxygen, repository contracts, and packed-archive consumer are checked
for this change. Check the CI run attached to the exact commit for all four
native ESP-IDF target/SDK builds; `idf.py` is unavailable locally. No live
fixture was accessed and no physical qualification result is implied.

For the Windows Arduino builds, the installed compiler's directory
`%USERPROFILE%\.platformio\packages\toolchain-xtensa-esp-elf\bin` had to be
added to the build process's PATH. The existing managed Core and toolchain
were used; no system-wide PATH change or new installation was made.

## Live HIL Procedure

1. Set the firmware's SDA/SCL, strapped mux address, and wired RESET pin for the
   actual fixture. Arduino uses `examples/common/BoardConfig.h`; native IDF uses the constants at the top of its
   `main.cpp`. RESET defaults to disabled in both examples. Supply the mux and
   use reviewed external pull-ups; see [Hardware Notes](HARDWARE_NOTES.md).
2. Build and flash the appropriate example, close other serial monitors, and
   install `pyserial` into the Python environment used for live runs if absent.
   Confirm `cfg` and `version`. `--address` checks the flashed configuration;
   it does not change the firmware address. No runner mode flashes firmware.
3. Use a fixture safe for every selection, including all one-hot masks,
   simultaneous masks `0xA5` and `0x81`, and restoration of the entry mask.
   Check for address conflicts and combined electrical loading before running
   any live command.

   ```powershell
   python tools/tca9548a_hil.py --port COM8 --address 0x70 --output-dir .pio/hil --fixture-note "PCB revision, MCU, RESET GPIO, rails, pull-ups, targets and flashed binary identity"
   ```

   This checks complete command responses, healthy READY state, all eight
   possible mux addresses, configured target ACK, console loss, scan errors,
   parser behavior, every one-hot control mask, arbitrary mask `0xA5`, recovery,
   enable/disable read-modify-write operations and verified entry-mask
   restoration. RESET must clear a verified `0x01` seed, so an unwired pin
   cannot pass merely because the device was already all-off.
4. To check physical route visibility, declare every occurrence of the selected
   downstream fixture addresses, for example:

   ```powershell
   python tools/tca9548a_hil.py --port COM8 --route 0:0x48 --route 1:0x48 --output-dir .pio/hil
   ```

   Declared addresses must be absent upstream with all channels off, visible
   on exactly their declared branches across all eight one-hot scans, then
   absent again all-off. Upstream devices must remain visible. Shared addresses
   across isolated branches are supported; this checks reachability, not target
   identity or payload correctness. The pinned SDK's probes run at 100 kHz.
5. On a fixture allowing **all channel combinations**, add `--sweep-masks` to
   write/read all 256 control bytes. The sweep and route checks capture and
   restore the entry mask, including on failures while serial framing remains
   usable. After a lost command boundary, cleanup is reported unverified; the
   runner does not send further blind commands.
6. Add `--sample-count 1000 --stress-count 1000 --soak-duration-s 3600` for
   bounded repetition. Mixed stress and soak require a fixture safe for
   every mask they select. The 1,000 mixed rounds above use all 256 masks.
   Each firmware stress command is capped at 1,000 rounds. Soak is capped at
   one day and 86,401 batches, with at most one new batch per second.
   Each quiet batch executes
   `stress_mix 8` (all eight channels, exactly 58 successful transfers), then
   all-off readback, health and console checks. At least one complete batch
   and verified all-off cleanup are required. Prior verbosity is restored
   while the serial session remains usable.

The runner has separate finite command budgets: 5 s normally, 30 s for scan,
and 240 s for firmware stress by default, configurable through `--timeout-s`,
`--scan-timeout-s`, and `--stress-timeout-s`. Receive storage is capped at
64 KiB per response and optional transcripts are flushed after each bounded
exchange, including fresh markers and partially received failed commands. Soak may extend
past its scheduling deadline by the in-flight command and bounded cleanup.
These host budgets do not establish the firmware's physical timing bound.
At startup the runner discards buffered input with a control byte and requires
a fresh `hilmark` exchange. Command completion also requires a fresh marker,
so a stale prompt alone cannot establish success. The marker is bus-silent;
its serial overhead is included in host elapsed time. Firmware without this
command is rejected before live checks. Lost framing, resets and late responses
stop the session; the runner never retries a hardware command blindly.
Incomplete responses, skipped required RESET checks, unknown results, scan
faults, mismatched readbacks, and incomplete stress all fail the run.
Console loss-counter changes and saturation fail evidence checks; zero RX
overflow counters do not prove reception when the backend cannot observe loss.
Reset banners retire the session and prohibit restoration of stale captured
routing. Reconnect and establish a new session before continuing.
Health checkpoints compare complete lifetime counters. Historical errors before
the initial snapshot are allowed if the device is READY, but any new tracked
failure fails the run even after recovery. Saturated failure counts cannot prove
an error-free interval and are rejected.

`--output-dir` creates a unique child directory with `report.md`, `results.json`,
`transcript.log`, and `manifest.json`. The JSON records exact arguments, start/end
host provenance, full firmware version response, per-step evidence and an overall
status separate from process exit. A bundle is complete only when its manifest
exists and all recorded hashes match. The manifest hashes the runner and artifacts;
these hashes detect changes but do not authenticate a device. Dry runs write no
serial transcript and remain NOT_RUN hardware evidence. Existing `--report` and
`--transcript` options remain available separately; all output paths are checked
before opening serial and existing files are never overwritten. Artifact I/O,
serial admission, synchronization, interruption, and serial-close failures are fatal even with
`--allow-not-run`. Without output options, results
are displayed without persisted evidence.

Reports record host checkout identity separately from runtime version output.
`--target-env` is an operator-supplied label, not a verified firmware identity.
Both firmware builds refresh their full Git identity on each build. Add
`--expect-commit <full-40-character-SHA> --require-clean` to reject missing,
wrong, dirty, or unknown reported firmware identity. These checks compare
firmware-reported metadata; they do not authenticate the flashed binary. Record its hash,
board revision, wiring, voltage, pull-ups, target population, and measurements
in fixture evidence. `--skip-reset` and `--allow-not-run` are diagnostic
exceptions, not release qualification. `--dry-run` and `--parser-self-test`
never open a port.

Before field qualification, collect these separate measurements on each
supported board and framework. The runner cannot capture waveforms or inject
faults. Mask readback alone cannot establish physical routing.

- Capture SDA and SCL at the pins. Verify STOP after each mask write before
  readback or downstream access, and controller NACK then STOP after the
  single control byte on reads. Measure STOP to next START against the
  bus-free minimum for the active mode (section 5.6).
- Record the actual SDA load including probe and fixture capacitance
  (Figure 6-2). Capture RESET low width, assertion to SDA high and release
  to START. Check the limits above where applicable. At other loads, verify
  board-specific release timing and bus readiness within `resetTimeoutMs`.
- With a selected downstream branch deliberately holding SDA low, pulse
  wired RESET. Verify upstream release and a `0x00` readback while the
  branch remains stuck. Clear the downstream fault separately, then reselect
  the branch and verify communication.
- Check rise times and low levels under worst permitted loading, compare
  cold POR with MCU-only reboot and run real target payloads at the intended
  clock.

The [CLI and endurance guide](CLI.md) adds interactive detection, staged
configuration, physical transfer assertions, cooperative sessions, cancellation,
and independently powered USB disconnect/reconnect procedures. Use DTR on and
RTS off (runner defaults); `--dtr`/`--rts` overrides are available for a different
console adapter. The host runner does not modify the host's USB power policy.

## Not validated

No hardware fixture backs the evidence above. Nothing here claims live device
identity, electrical timing, voltage translation, address straps, RESET wiring,
simultaneous-channel loading, downstream routing, hot insertion, or
long-duration stability. Firmware compilation, static CLI checks, HIL parser
self-tests, and HIL dry runs are not physical validation. Physical evidence
requires `tools/tca9548a_hil.py` against an attached fixture whose RESET pin is
wired and named in the example's `TCA_RESET` or `RESET_GPIO` constant; a run
against an unmodified checkout fails the RESET case by design.
