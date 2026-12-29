# Validation Status

## Datasheet review

The protocol, timing and interface references below use the Texas Instruments
[TCA9548A datasheet SCPS207H](https://www.ti.com/lit/pdf/SCPS207) (Rev. H,
September 2024), confirmed against section 10 on 2026-12-29.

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

## Automated evidence

Use the [CI run](https://github.com/janhavelka/TCA9548A/actions/workflows/ci.yml)
for the **exact commit** under review. The [local validation commands](../CONTRIBUTING.md#local-validation)
require a full checkout. The following checks establish software behavior.

| Check | Coverage |
| --- | --- |
| `native` | All eight addresses and 256 masks, single-byte transfers, timeout propagation, failed reads and ambiguous writes, RESET, health, rebinding and multiple instances on a shared owner |
| `native_cli_commands` | Shared handlers with a recording controller, address preflight, staged settings, scan results, cancellation, restoration, stress, soak and receive-fault handling |
| `native_cli`, `native_console` | Fixed buffers, partial input and output, numeric limits, overflow, wrap and loss reporting |
| `native_transport` | Wire adapter transaction shape, STOP requests, error mapping and short transfers using a test double |
| Host HIL tests | Parser and framing, deadlines, device-reported identity, route checks, interruption, cleanup, health and console history, artifact creation and error reporting using scripted responses |
| Build and package checks | C++17 core without Arduino, strict warnings, standalone CMake consumer, archive contents, isolated consumer, Doxygen, version metadata and example contracts |
| Firmware builds | Arduino on ESP32-S2/S3 and native ESP-IDF 5.4.4 and 5.5.5 on both chips |

The driver suite tests 8-bit consecutive-failure saturation. Saturation of the
32-bit lifetime counters was checked by inspection. The owner deadline tests
exercise an example policy. The adapters and controller still need timing
measurements on the intended hardware.

The [functional audit](https://github.com/janhavelka/TCA9548A/blob/38d6472ead7f82da48a894dde949c5a71e912416/docs/functional-audit-2026-12-25.md)
and [follow-up review](https://github.com/janhavelka/TCA9548A/blob/9d91c6d641016a9954d3041fee93063b2375ff03/docs/audit-review-2026-12-29.md)
describe earlier revisions. The [changelog](../CHANGELOG.md#unreleased)
records the subsequent documentation and checker fixes.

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

   This checks complete command responses, healthy READY state, discovery
   across the eight possible mux addresses, configured target ACK, console loss, scan errors,
   parser behavior, every one-hot control mask, arbitrary mask `0xA5`, recovery,
   enable/disable read-modify-write operations and verified entry-mask
   restoration. RESET must clear a verified `0x01` seed. Confirm the pulse
   on the actual pin as described below.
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
   This option adds checks to the run. The simultaneous masks in step 3
   still apply. The two example targets at `0x48` must stay isolated from
   each other. Do not combine this wiring with the exhaustive sweep,
   1,000-round mixed stress or host soak. Even `stress_mix 8` selects
   `0xEF`, which connects both channels 0 and 1.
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
`manifest.json` and, for live runs, `transcript.log`. The JSON records exact
arguments, start/end host provenance, the firmware version response when
available, per-step evidence and an overall
status separate from process exit. A bundle is complete only when its manifest
exists and all recorded hashes match. The manifest hashes the runner and artifacts;
these hashes detect changes but do not authenticate a device. Dry runs write no
serial transcript and leave hardware results at `NOT_RUN`. For individual files,
use `--report` and/or `--transcript` without `--output-dir`. The runner checks
output paths before opening serial and never overwrites existing files. Artifact I/O,
serial admission, synchronization, interruption, and serial-close failures are fatal even with
`--allow-not-run`. Without output options, results
are displayed without persisted evidence.

Reports record host checkout identity separately from runtime version output.
The Markdown report records the runner invocation. Its optional
`--target-env` label defaults to `unspecified` and cannot verify firmware identity.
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
