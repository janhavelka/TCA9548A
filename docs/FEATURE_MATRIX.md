# TCA9548A Feature Matrix

This table maps the documented switch functions (TI SCPS207H, Rev. H) and
driver policies to their APIs, example commands and verification methods.
Host tests and source checks establish software contracts. Live fixture
checks and electrical measurements remain separate requirements.
`examples/01_basic_bringup_cli` (Arduino) and `examples/espidf_basic` (native
ESP-IDF) share one command set. Electrical constraints have no software API
and are covered in [HARDWARE_NOTES.md](HARDWARE_NOTES.md); the owner
integration pattern is in [PORTING.md](PORTING.md).

| Function or policy | Core API | CLI command | Verification |
| --- | --- | --- | --- |
| Strap address `0x70` through `0x77` | `Config::i2cAddress`, `cmd::isValidAddress()`, `cmd::addressFromPins()` | `cfg`, staged `addr`; `detect` lists ACK candidates; `stats` retains target and counts | every valid address, both invalid boundaries, cancelled/failed/absent detection |
| One control-byte read, no register-address phase | `begin()`, `readChannelMask()`, raw `probe()` | `begin`, `read`/`dump`, `probe` | null transmit pointer, zero transmit length, one receive byte |
| One-byte control write; bit N controls channel N | `selectChannel()`, `writeChannelMask()`, `disableAll()` | `select`, `mask`, `off` | all 8 one-hot values and all 256 masks as exactly one-byte writes |
| Any channel combination may be active | `ChannelMask::fromRaw()`, `all()`, `withEnabled()`, `withDisabled()` | `mask <0-255>`, `enable`, `disable`, `verify`, `sweep` | all 256 control bytes plus typed-mask helpers |
| Selection takes effect after the write ACK followed by STOP | `I2cWriteFn` must complete STOP before reporting success | commands that write a mask | callback shape and failure invalidation. Verify STOP timing at the pins |
| Standard/Fast-mode timing and bus-free interval | controller/adapter supplies up to 400 kHz and minimum `tBUF` of 4.7/1.3 us | configured by each example's bus owner | physical timing requires scope/logic-analyzer qualification |
| Eight simultaneous mux addresses; isolated branches may reuse addresses | independent instances share a serialized application transport | one mux per example firmware | two differently addressed instances share one owner with independent health, masks, and lifecycle |
| Multi-byte write keeps only the final byte | not exposed; every state is expressible in one byte | none | driver writes are asserted to be exactly one byte |
| `0x00` disables all channels | `disableAll()`, `recover()` | `off`, `recover` | exact `0x00`, no retry or restore, failure invalidation |
| RESET clears the control byte and the I2C state machine | With `HardResetFn` configured, `hardReset()` invalidates the cache and calls it once. Only callback success triggers a read to verify zero | `reset`/`hardreset`, `hil run reset` | missing callback, allowed failures, invalid result domain, zero, mismatch, read failure |
| POR clears all channels | owner calls `invalidateChannelMask()` after external power events | `invalidate`, then `read` | invalidation is bus-silent; later readback restores evidence |
| No identity register | `probe()` is a raw control-byte read without health effects | `probe`, address-only `detect` | observation updated by raw read, health unchanged; ACK does not identify silicon |
| Downstream visibility follows the mask | owner composes mask selection and downstream transfers | `scan` reads the mask and probes up to 112 addresses, stopping on a bus error | optional host `--route CH:ADDR` checks declared addresses with all channels off and on each one-hot route |
| Mask evidence after success, failure or external action | `ChannelMaskObservation` with `UNKNOWN`, `WRITE_COMPLETED`, `READBACK_OBSERVED` | `health`/`diag`, `probe`, `read`, `invalidate` | successful, ambiguous, probe, RESET and explicit-invalidation paths |
| Passive transport health | `DriverState`, timestamps, last error, saturating counters | `health`/`drv`/`state` | READY/DEGRADED/OFFLINE recovery, failed begin, consecutive-counter saturation, lifetime-counter retention, timestamp wrap; lifetime-counter saturation is code-reviewed |
| Bounded diagnostics | at most one I2C callback per core operation, plus the optional GPIO callback for `hardReset()` | synchronous `selftest`, cooperative `stress`/`stress_mix`, `sweep`, `watch`, `soak`, `stop`, retained `stats` | CLI tests cover deadlines, cancellation, every mask/channel, soak drift/final read, primary and cleanup failures |
| Application-owned transfer budget (not a chip register) | `Config::i2cTimeoutMs` defaults to 20 ms; callbacks may shorten it | `cfg`, staged `timeout`/`resettimeout`/`offline`; HIL checks the bound snapshot | all I2C primitives, owner cap/64-bit deadline clipping, expiry and late completion, separate cleanup budget |

Primary source: [TI TCA9548A datasheet SCPS207H](https://www.ti.com/lit/ds/symlink/tca9548a.pdf).

The documented control byte covers every channel combination. Verify voltage
translation, loading, POR and hot insertion on the intended board. The host
runner's optional `--sweep-masks` checks live readback of all 256 masks on a
fixture safe for every combination. Its RESET test starts from a verified
nonzero mask. Physical qualification remains open. See
[validation and fixture requirements](VALIDATION_STATUS.md).

See [CLI and endurance procedures](CLI.md) for topic help, runtime settings,
physical counters, queued console output/loss reporting, strict host evidence,
and USB disconnect tests. Console behavior belongs to the examples; it adds no
dependency or feature to the portable chip driver.
