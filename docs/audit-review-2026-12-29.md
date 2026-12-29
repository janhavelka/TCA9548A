# TCA9548A audit review

Reviewed 2026-12-29 against [main at 1381a75](https://github.com/janhavelka/TCA9548A/tree/1381a7552b3544eb0b157b2ecc511ca4b10bd930).

**No reviewed finding establishes an outstanding functional bug in the portable
driver.** The [December audit](functional-audit-2026-12-25.md) reported none.
The older reports include real defects in earlier versions, compatibility
decisions and proposed cleanups. The tables below distinguish what was true
at the time from what still applies.

Jump to the [December audit](#december-25-functional-audit),
[July suitability review](#july-18-suitability-audit) and [follow-up](#july-19-follow-up),
[August reviews](#august-feature-and-naming-reviews), [September findings](#september-code-audit)
and [decisions](#open-decisions-from-the-september-report), or
[pull request comments](#additional-pull-request-comments).

## What remains

| Priority | Keep | Evidence and scope |
| --- | --- | --- |
| Before hardware qualification | H-14, H-15 | No live fixture evidence in the reviewed material. Verify physical STOP timing, RESET, routing and fault isolation on the intended board. The [fixture procedure](VALIDATION_STATUS.md#live-hil-procedure) describes how to collect evidence. An absent test result says nothing about whether the board will pass. |
| Hardware documentation | September protocol review | The 500 ns RESET-to-SDA maximum runs from assertion at **CL ≤ 100 pF**. [TI SCPS207H §5.8, note 2](https://www.ti.com/lit/pdf/SCPS207#page=8) gives that condition. The 400 pF bus limit in §5.6 does not extend it. Qualify the wording in [CommandTable.h](../include/TCA9548A/CommandTable.h), [Config.h](../include/TCA9548A/Config.h), [hardware notes](HARDWARE_NOTES.md), [porting guide](PORTING.md) and [validation status](VALIDATION_STATUS.md). The numeric constant is correct. |
| Hardware documentation | September items 30 and 34 | Describe the 40 µs re-ramp interval as TI's recommended sequence at 25 °C. Describe features through the documented pin and register interface. In particular, general-call reset is undocumented. The [validation summary](VALIDATION_STATUS.md#datasheet-review) currently states its absence more strongly than the [hardware notes](HARDWARE_NOTES.md#behaviors-not-promised-by-this-library). |
| Low priority, tooling | September decision 9e | [The CLI checker](../tools/check_cli_contract.py) can silently truncate a function at a brace in a comment or string. Both current functions were extracted completely. A small regression case would be useful if the checker changes. |

The timing condition and the wording about undocumented functions are
qualifications found while checking the September conclusions. The original
auditor considered those areas correct. This review leaves the driver,
public API, release tags and fixture requirements unchanged.

## December 25 functional audit

The [report](functional-audit-2026-12-25.md) describes coverage and gives one
bounded conclusion. Between its baseline `373a75d` and `1381a75`, only the
report and `AGENTS.md` changed. The 103 native cases reproduced locally.

| Claim checked | Verdict | Evidence |
| --- | --- | --- |
| Driver lifecycle and health | Supported | [Driver](../src/TCA9548A.cpp) validates before binding, retains a failed presence binding and tracks I/O only in the two control-byte helpers. `probe()` bypasses health. |
| Masks, errors and RESET | Supported | [Driver tests](../test/test_driver/test_driver.cpp) cover all 256 masks, failed reads that touched the receive byte, ambiguous writes, RESET mismatch and recovery. Lifetime counter saturation at 32 bits is established by inspection. |
| Example bus owners | Supported at source level | [Arduino](../examples/01_basic_bringup_cli/main.cpp) and [ESP-IDF](../examples/espidf_basic/main/main.cpp) guard subsequent I/O after receive faults. [Wire tests](../test/test_wire_transport/test_wire_transport.cpp) use a recording double. Neither SDK was exercised on a board. |
| CLI cancellation and restoration | Supported | [Shared CLI](../examples/common/Tca9548aCli.cpp) restores the captured mask for sweep and live self-test. Stress targets zero. Failure of a write or its verification remains visible. [Command tests](../test/test_cli_commands/test_cli_commands.cpp) exercise cancellation, cleanup failures and the final soak read. |
| Host HIL results | Supported for tested inputs | [Runner tests](../tools/test_tca9548a_hil.py) exercise framing loss, deadlines, result parsing, health history and cleanup. [Artifact tests](../tools/test_hil_artifacts.py) exercise output failures. No live hardware result follows. |

## July 18 suitability audit

The [original findings](https://github.com/janhavelka/TCA9548A/blob/817c8e8225b92b0bc65eb2ebe1c4ff0b91719520/docs/TUNNELMONITOR_NODE_SUITABILITY_AUDIT.md#hard-library-findings)
refer to [349c529](https://github.com/janhavelka/TCA9548A/blob/349c5298d2fa8fe621124207271720a926654517/src/TCA9548A.cpp).
The main driver changes landed in `9ec4e8b`. The current evidence is in the
[driver](../src/TCA9548A.cpp), [callback contracts](../include/TCA9548A/Config.h)
and [driver tests](../test/test_driver/test_driver.cpp).

| ID | Verdict | What the source establishes |
| --- | --- | --- |
| H-01 | Owner conflict resolved | The old offline latch could reject `disableAll()`. Recovery had an exception. Current health is passive and a bound driver still attempts the write when offline. Removing diagnostics was unnecessary. |
| H-02 | Conditional risk resolved | Both recovery paths could restore a nonzero mask and reconnect a bad branch. Today `recover()` writes zero once without readback. Only `hardReset()` verifies zero internally. Neither restores a route. |
| H-03 | Confirmed and fixed | Failed restores cached the desired mask and shutdown reported zero without proof. Current provenance distinguishes unknown, completed write and observed readback. The owner invalidates external changes. |
| H-04 | Confirmed and fixed | A successful read of any value used to pass RESET. A nonzero value now returns `RESET_STATE_MISMATCH` with that byte in `detail`. |
| H-05 | Conditional risk resolved in core | Cancellation and instruction overrun could clear a job without restoring its route. Cancellation was explicitly bus-silent. Core jobs are gone. Example cleanup is tested, while product cleanup remains the owner's responsibility. |
| H-06 | Owner conflict resolved | The downstream callback could keep returning `IN_PROGRESS` across bounded polls without a job deadline. The callback and scheduler were removed. An unbounded single poll was never demonstrated. |
| H-07 | Integration constraint resolved | Read-modify-write could take two transfers. The output lifetime of a pending read was documented. Ordinary primitives now use at most one I2C call. RESET can add one GPIO callback. |
| H-08 | Confirmed and fixed | An invalid rebind cleared live state and `end()` discarded write errors. A bound rebind now returns `BUSY` and `end()` does no I/O. The required presence read stays in `begin()`. |
| H-09 | Heading overstated, restriction removed | Another `begin()` could try again. Previously `probe()` and `recover()` could not. Now binding survives a failed read and a tracked success initializes health. |
| H-10 | Confirmed and fixed | Presence failures lost their error class but retained numeric detail. `mapTransportStatus()` preserves distinct reported failure causes and falls back to `I2C_ERROR` for unknown ones. |
| H-11 | Header omission fixed | The old porting guide already required STOP. Both callback declarations now require completed STOP. No missing physical STOP was demonstrated. |
| H-12 | Partly valid, resolved | Poll and synchronous recovery shared one backoff timestamp from potentially different clocks. Omitting the clock intentionally disabled backoff, as documented then. Only passive timestamps remain. |
| H-13 | Historical release gap | The audit recorded an absent release tag. A full commit was still pinnable. The current remote advertises annotated `v1.0.0` and `v1.1.0`, peeling to `0bd81c6` and `8b8cba8`. Use the [current pinning instructions](../README.md), independent of old 2.x publication claims. |
| H-14 | Partial, host gap closed | The old double did handle payload bytes but did little to check address, shape or timeout. [ScriptedTransport](../test/support/ScriptedTransport.h) and driver tests now cover those and ambiguous effects. Simulated route tests cannot validate physical topology. |
| H-15 | Live evidence still missing | The old COM8 report recorded eight unexecuted steps. The old runner could return success for missing live work. `result_exit_code()` now fails required live omissions by default and `overall_status()` keeps unexecuted evidence distinct. No physical qualification was found. |

The product questions about fitted parts, address conflicts, RESET wiring,
boot dependencies, health policy, scan scope and sensor identity require the
actual product design. The proposed one-hot routing, all-off idle state and
single mux are integration choices. The chip supports all 256 masks.

### July 19 follow-up

The [self-audit](https://github.com/janhavelka/TCA9548A/blob/562975b9215ec7a68ae6a4b672e92035ee40c41f/docs/TUNNELMONITOR_NODE_SUITABILITY_AUDIT.md#gaps-found-and-closed-by-the-self-audit)
also revisited H-01 through H-15. The nine additional items are assessed below.

| Item | Verdict | Evidence |
| --- | --- | --- |
| Lifetime diagnostics | Confirmed and fixed | `22b2856` preserved lifetime totals through shutdown and rebind. `_resetBindingState()` still clears binding-local diagnostics. |
| Append-only status contract | Coverage gap closed | The old enum used implicit numbering. No actual renumbering was shown. [Status.h](../include/TCA9548A/Status.h) and tests now pin 0–15. |
| No-health paths | Coverage gap closed | `22b2856` strengthened invalid-channel and failed-probe assertions. Failed probes invalidate the observation while leaving health alone. |
| Example startup/cleanup | Historical policy changed | `4f84321` addressed inherited routing. Startup and stress check all-off. Current self-test and sweep deliberately restore their entry mask. Requiring all diagnostics to finish at zero would be wrong. |
| HIL false positives | Confirmed, fixed in stages | `4f84321` tightened scan completion, empty soak responses, plural failure counts, RESET defaults and operator annotations. See September items 17 and 18 for the later counter and sticky-error fixes. |
| Timeout and long diagnostics | Confirmed omission, fixed | [Wire callbacks](../examples/common/I2cTransport.h) apply the supplied timeout. Long scans and stress now progress across ticks. Lack of a yield alone did not establish starvation. |
| Documentation version | Maintenance risk resolved | `2c83f45` added version synchronization. A duplicated version source was present, with no demonstrated incorrect release number. |
| Release pin/evidence | Incomplete record, historical | The original closeout deferred the tag step. The later report supplied object IDs and run references. The 2.x names are absent from today's remote. Historical publication and run results were not independently verified. |
| Immutable release guidance | Overstated, clarified | `b784580` identified the previous release accurately in an example. `d17a2f3` changed the advice to resolve the selected annotated tag and pin its full target. |

## August feature and naming reviews

The [August validation summary](https://github.com/janhavelka/TCA9548A/blob/0fb66e69856c361440fb868dec359ed800d29a4b/docs/VALIDATION_STATUS.md)
and [naming audit](https://github.com/janhavelka/TCA9548A/blob/bc86e1f12eec09e6d14a4be929d580cad690a44b/docs/NAMING_HYGIENE.md)
mix observations with design decisions. Only the TCA9548A side was verified.
Peer firmware behavior and product topology were outside this checkout.

| Feature claim | Verdict | Evidence |
| --- | --- | --- |
| Chip operation coverage | Supported | One control byte represents all 256 masks. A raw multi-byte write would add no final state. See [TI SCPS207H §7.5.4](https://www.ti.com/lit/pdf/SCPS207#page=17). |
| Arduino and ESP-IDF parity | Capability added | `3ebef0c` supplied native CLI and component support. `d715970` later moved dispatch into common code. This was example coverage. |
| Status names and RESET error identity | Capability added | `3ebef0c` added enum names and a distinct non-timeout RESET failure. The invalid-result defect was separate. |
| Version drift | Prevention added | The [generator](../scripts/generate_version.py) checks the header, Doxygen and component manifest. The review did not establish a version-dependent runtime fault. |
| Configuration display | Corrected | The old Arduino `printConfig()` used requested values for several fields. Current CLI distinguishes staged settings and a driver snapshot. |
| Partial console input | Confirmed risk, fixed | `3ebef0c` dispatched any successful `fgets()`. [ESP-IDF 5.5 console behavior](https://docs.espressif.com/projects/esp-idf/en/release-v5.5/esp32s2/api-guides/stdio.html#blocking-and-non-blocking-i-o) depends on the backend, and a full buffer can also lack a terminator. `039a55e` added complete-line handling. |
| Dispatch versus help coverage | Improved, limited | `039a55e` checked individual function bodies. Text matches alone cannot prove execution. The current native command suite exercises the shared handlers. |
| Voltage translation | Valid correction | `0fb66e6` replaced the overly restrictive supply rule with the `Vpass(max)` criterion from [TI §8.2.1, Figure 8-2](https://www.ti.com/lit/pdf/SCPS207#page=21). |
| Invalid RESET callback result | Confirmed and fixed | The original guard caught only `IN_PROGRESS`. `0fb66e6` rejects any result outside OK, TIMEOUT and RESET_ERROR and reports the original code in `detail`. |
| Scan context | Usability gap closed | `tickScan()` reads the active mask before scanning. Address ACK establishes reachability only. |
| Self-test coverage | Gap closed | `runHilMaskChecks()` exercises all eight one-hot masks and `0xA5`. It seeds a nonzero mask before requested RESET. |
| Restoration on every exit | Narrow the claim | After a successful capture, `runHil()` attempts restoration and checks the result. A failed transfer can prevent restoration. The host must also stop issuing commands after loss of framing. |

### Naming and hygiene

| Audit item | Verdict | Evidence |
| --- | --- | --- |
| Fallible result | Retain | `Status` carries a typed code, detail and static message. `errorName()` and its alias have invalid-value tests. |
| Passive state | Retain | Four named states describe transport history. No state blocks a transfer on a bound driver. |
| Lifecycle aliases | Partly overstated | `driverState()` and `state()` are identical. Binding, initialization and online status do answer different questions. |
| Health access | Retain | Binding-local fields reset on `end()`. Lifetime totals survive. No need for a second public reset was shown. |
| Lifecycle operations | Retain | `begin()` reads, `end()` is bus-silent, `probe()` is untracked and `recover()` writes zero. |
| Cache evidence | Retain | `known()` includes completed writes. `verified()` requires readback. Neither detects out-of-band changes on its own. |
| Transport internals | Superseded | The private raw and tracked layers had callers but no compatibility obligation. `094ccf6` merged them without changing the public interface. |
| Device helpers | Superseded in part | The control-byte names and binding reset remain. `_recordMask()` was inlined. |
| Parameter spelling and alias tests | Cleanup confirmed | `bc86e1f` aligned the private parameter and strengthened invalid-name and state/snapshot tests. The old parameter spelling had no effect on a call. |
| LED | Removed unused example setting | The report called it `BoardConfig::LED`. At `0fb66e6` the declaration was `board::LED`. No in-tree use was found. |
| Boolean line reader | Removed unused wrapper | `cli_shell::readLine()` wrapped `pollLine()`. The latter was the real entry point. |
| Boolean and color helpers | Removed unused helpers | Searches at `0fb66e6` found only definitions of `log_bool_str`, `LOG_COLOR_RESULT` and `LOG_COLOR_STATE`. |
| Debug, trace and verbose macros | Narrow the claim | No call sites for `LOGD`, `LOGT` or `LOGV` were found. Blue was used by `LOGD`. The cleanup also narrowed accepted example `LOG_LEVEL` from 0–4 to 0–2, affecting overrides. |
| Windows commands | Corrected | The HIL report previously suggested bare `pio`. Windows instructions and metadata lookup were changed to the repository wrapper. Linux CI uses its own pinned Core. |
| Clean Git status | Confirmed and fixed | Successful empty output once fell back to `unknown`. `git_text(..., allow_empty=True)` preserves the clean case. |
| Parser version fixture | Cleanup confirmed | A hard-coded sample version became a fixture value. This did not check the actual flashed version. |
| Package description | Wording corrected | `library.json` dropped the readiness claim. Fixture qualification is still open. |
| Support policy | Historical wording superseded | The 1.1.5 development manifest was not a release. [SECURITY.md](../SECURITY.md) now defines support by the latest tagged release. |
| Instruction encoding | Cosmetic | The diff replaced punctuation and arrows. It did not establish a source or compiler defect. |
| Generated output and one-time files | Resolved in current tree | `7a3d5d7` set the ignored Doxygen location. A later generated-output cleanup was needed in `7b0ed8c`. Claims about moved local ignored files cannot be checked in Git. |
| CI pin and hygiene coverage | Historical checks confirmed | The old guard counted three checkout pins and matched source tokens. [CI](../.github/workflows/ci.yml) still pins checkout and runs the guard. Its exact old token checks were intentionally reduced. |
| No more unused helpers | Limit to inspected revision | The cited private transport functions had callers. An in-tree search cannot prove every downstream use or make private layering permanent. |

## September code audit

The [full report with added row 6a](https://github.com/janhavelka/TCA9548A/blob/c01a63df2fafaeb8c0139d8f43e999cdbc54ac54/docs/CODE_AUDIT.md)
described changes already present in [094ccf6 compared with bc86e1f](https://github.com/janhavelka/TCA9548A/compare/bc86e1f12eec09e6d14a4be929d580cad690a44b...094ccf651e09bdf0dbff04d85395bf86c75e0cb5).
`5b7b358` added the report alone. The driver implementation is unchanged
since `094ccf6`. The examples and host runner have changed substantially.
The 45 rows retain the report's numbering, including 6a. The decision list
restarts at 1 in the original.

### Core and documented behavior

| ID | Verdict | Evidence |
| --- | --- | --- |
| 1 | Refactor confirmed | Seven helpers became two. `begin()` validates callbacks and the helpers construct fixed one-byte transfers. The transport mapper cannot return either deleted validation error. The implementation fell from 340 to 272 lines. |
| 2 | Refactor confirmed | Both paths already checked binding and wrote zero once. `recover()` now delegates to `disableAll()`. |
| 3 | Refactor confirmed | `ChannelMask::one()` guards the shift. An invalid cast produces zero, which `isOneHot()` rejects before I/O. |
| 4 | Refactor confirmed | `_readControlByte()` commits output only on success. Forwarding the result preserves failure details and removes redundant copies. |
| 5 | Refactor confirmed | The former `_updateHealth()` returned its input unchanged. Returning void does not alter status propagation. |
| 6 | Test improvement | [The consumer](../test/core_no_arduino/compile_main.cpp) now requires the out-of-line `probe()` symbol. The old executable linked but only used inline operations. |
| 6a | Latent contract issue fixed | The old disabled-pin branch of both RESET callbacks returned `UNSUPPORTED`. Normal setup never installed them in that case. They now return `RESET_ERROR` if invoked directly. A missing callback still yields core `UNSUPPORTED`. |
| 7 | Documentation corrected | A successful untracked probe can leave `UNINIT` with nonzero failure counters. Only a tracked success establishes initialization. |
| 8 | Documentation corrected | Crossing the failure threshold before initialization leaves `UNINIT`. The threshold determines degraded or offline state only after a tracked success. |
| 9 | Documentation corrected | Failed transport reads, including probes, invalidate mask provenance. Untracked refers to health alone. |
| 10 | Narrow the original test claim | The old suite tested mismatch and retained readback. `094ccf6` added the missing health assertions. A successful verification read puts health in READY even when the device byte mismatches and leaves the previous transport error intact. |
| 11 | Documentation corrected | At threshold one the first tracked failure from READY goes straight to OFFLINE. The driver test covers recovery on the next success. |
| 12 | Documented policy | The 1–60000 ms RESET timeout check also applies with no callback. Invalid values already had tests before the wording changed. |

### Examples, adapters and runner

| ID | Verdict | Evidence |
| --- | --- | --- |
| 13 | Scheduling risk fixed, incident unproven | At the [100 Hz default](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-reference/kconfig-reference.html#config-freertos-hz), [integer conversion](https://github.com/espressif/esp-idf/blob/v5.5.5/components/freertos/FreeRTOS-Kernel/include/freertos/projdefs.h#L39-L44) gives zero ticks for 1 ms. [A zero delay only reschedules](https://github.com/espressif/esp-idf/blob/v5.5.5/components/freertos/FreeRTOS-Kernel/tasks.c#L1425-L1456). No trace establishes watchdog events every five seconds or a measured ten-second penalty. The native loop now waits at least one tick. |
| 14 | Latent misuse addressed | [Combined transmit/receive](https://github.com/espressif/esp-idf/blob/v5.5.5/components/esp_driver_i2c/i2c_master.c#L1225-L1244) used repeated START. The driver never requested it. The old Arduino adapter separated phases with STOP. Both adapters now reject a transmit phase on a control read. |
| 15 | Guidance valid, defect overstated | Internal pull-ups were enabled. That establishes neither missing external resistors nor failed rise times. The example disables them and relies on [proper external pull-ups](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-reference/peripherals/i2c.html). |
| 16 | Conditional risk addressed | Both examples enabled output before setting RESET high. Both ship with the pin disabled. They now preload high, with Arduino first [claiming the pin](https://github.com/espressif/arduino-esp32/blob/3.3.11/cores/esp32/esp32-hal-gpio.c#L145-L173). No waveform confirmed an actual pulse. |
| 17 | Confirmed false pass, fixed | At `bc86e1f`, the stress parser accepted a summary with `status=OK safe_off=FAILED` and no other failure token. It missed singular `failure=` too. `094ccf6` fixed these matches. Current `classify()` also checks counts and session transfers. |
| 18 | Real, September fix incomplete | Replaying READY with a sticky `I2C_TIMEOUT` at `5b7b358` yielded zero soak failures but a final FAIL. `run_live()` rescanned the combined transcript. `54965b5` separated it from the summary. Current `compare_health()` checks for new failures across snapshots. |
| 19 | Scan issue confirmed, fixed | Below log level 2 the scan banner required by the old runner disappeared. The unknown-command error was also suppressed at level 0, though the HIL plan did not require it. Current output uses the shared CLI. |
| 20 | Phase claim overstated, later fixed | [Wire 3.3.11](https://github.com/espressif/arduino-esp32/blob/3.3.11/libraries/Wire/src/Wire.cpp#L421-L452) can return 2 for two backend errors. It cannot identify a failed data-transfer phase. `094ccf6` still inferred address NACK. `54965b5` mapped this write result to `OTHER` with detail 2. |
| 21 | Specific claim false, guard improved | `i2c_master_transmit_receive` contains `i2c_master_transmit` but never `i2c_master_receive`. Bare `Serial` did match USB-Serial-JTAG. [The checker](../tools/check_idf_example_contract.py) now checks both call prefixes and bans the combined name. It still matches text. |
| 22 | Confirmed, fixed | Skipping RESET changed the expected command at the same index. The old assertion required RESET unconditionally. `094ccf6` used IDs and a flag-dependent expectation. See the PR 1 replay below. |
| 23 | Cleanup, warning unproven | The changes added `[[maybe_unused]]`, aligned the error tag and checked `ERANGE`. No original compiler diagnostic was supplied. Signed inputs were a separate issue. The [shared parser](../examples/common/CliArguments.h) now rejects them. |

### Hardware guidance

Section numbers below refer to [TI TCA9548A SCPS207H, Rev. H, September 2024](https://www.ti.com/lit/pdf/SCPS207).
The comparison starts from the [prior hardware notes](https://github.com/janhavelka/TCA9548A/blob/bc86e1f12eec09e6d14a4be929d580cad690a44b/docs/HARDWARE_NOTES.md).

| ID | Verdict | Evidence |
| --- | --- | --- |
| 24 | Clarification confirmed | The old notes already required STOP. §7.5.4 and [TI SCPA063, March 2023, §4.1](https://www.ti.com/lit/pdf/SCPA063#page=11) explain why repeated START can return the new byte before the switches change. |
| 25 | Clarification confirmed | Avoid the mux's own strapped address on a connected branch. Table 7-1 gives the strap encoding. [NXP PCA9685 Rev. 4 §7.1.2](https://www.nxp.com/docs/en/data-sheet/PCA9685.pdf#page=8) confirms default All Call at 7-bit `0x70`. A single mux does not occupy the entire range. |
| 26 | Advice valid, historical attribution unsupported | RESET can isolate a downstream device holding SDA low. [NXP UM10204 Rev. 7 §3.1.16](https://www.nxp.com/docs/en/user-guide/UM10204.pdf#page=19) describes nine clocks for stuck SDA. Reconnecting a path for upstream clocks is a topology inference. The older notes contained no such NXP attribution. |
| 27 | Clarification confirmed | §7.5.3.2 and Figure 7-5 show a single-byte read followed by controller NACK and STOP. A second byte has no specified meaning. This does not establish that a longer read is electrically impossible. |
| 28 | Confirmed error, fixed | §5.5 gives falling POR at 0.8 V minimum and 1.0 V typical. The old notes labeled those values typical and maximum. |
| 29 | Confirmed omission, fixed | §5.3 limits VCC to 3.6 V above 85 °C through 125 °C for parts rated for that temperature. The previous blanket 5.5 V upper limit omitted this distinction. |
| 30 | Values corrected, guarantee overstated | [Table 8-1](https://www.ti.com/lit/pdf/SCPS207#page=23) recommends at least 40 µs after dropping below 0.75 V or to ground, with 1–100 ms fall and 0.1–100 ms rise at 25 °C. Section 8 excludes application guidance from component specifications. The sentence introducing the table names PCA9548A. |
| 31 | Confirmed error, fixed | The §5.5 columns are typical and maximum. SCL input and SDA off capacitance are 20/28 pF, and downstream off capacitance is 5.5/7.5 pF per pin. They are not min/max ranges. |
| 32 | Valid, later clarified | §§5.6 and 8.2.1–2 cover 400 pF per connected bus line in both modes and cumulative pull-up current. September still said per segment. `54965b5` made the combined loading limit explicit. |
| 33 | Reject alleged earlier guarantees | The old notes explicitly declined to promise stretching behavior. They contain neither an inert-while-RESET-low guarantee nor the alleged forum citations. [UM10204 §3.1.9](https://www.nxp.com/docs/en/user-guide/UM10204.pdf) is generic. Use caution about device-specific guarantees. |
| 34 | Partly overstated | Table 4-1 and §§7.5.3–5 document the pinout, one programmable control byte and RESET. No interrupt output or extra programmable function is exposed. The source does not explicitly deny every possible internal feature. Leave general call, strap resampling and ACK during RESET unspecified. |

### Documentation and tooling

| ID | Verdict | Evidence |
| --- | --- | --- |
| 35 | Cleanup confirmed | `094ccf6` removed the naming report and its references. Its historical recommendations did not define the public API. |
| 36 | Partial characterization | The old validation page contained a review narrative. The feature matrix already mapped chip behavior to owners and tests. Both were shortened. |
| 37 | Consolidation confirmed | The old README, porting and validation pages contained different subsets of the checks. [CONTRIBUTING.md](../CONTRIBUTING.md#local-validation) now owns the full list. Focused examples remain elsewhere. |
| 38 | Maintenance issue resolved | The former security policy named the staged version and the checker matched it. The policy now follows the latest tagged release. |
| 39 | Editorial change | The unreleased changelog was reorganized relative to v1.0.0. Some private refactor details remained. |
| 40 | Inconsistencies corrected | The old repository map, nonexistent `readChannels`, threshold-one transition, generated outputs and unconditional tick rule needed correction. [Current guidance](../AGENTS.md) describes the synchronous exception. |
| 41 | Build simplification confirmed | The root [CMake file](../CMakeLists.txt) stopped running a separate Python version check. CI checks the metadata. This makes no claim that the ESP-IDF toolchain itself is Python-free. |
| 42 | Package omission corrected | [The export list](../library.json) gained `idf_component.yml` and dropped repository checkers. Its absence did not prove all prior component builds failed. [The package check](../tools/check_package.py) now exercises an isolated consumer. |
| 43 | Rewrite confirmed, equivalence overstated | The guard went from 313 to 199 lines with six checks. The old exact pin counts and source-token assertions were removed. Compiling and testing behavior cannot ensure identical private names or CI pins. |
| 44 | Partly supported | The [hygiene guard](../tools/check_repository_hygiene.py) checks tracked and non-ignored untracked `.orig` and `.rej` files. The old `CommandHandler.h` check was in the CLI checker only. Both committed IDF checker versions covered `IdfArduinoCompat` and four README tokens. The reported intermediate losses and cause of local regeneration are unverified. |

### Open decisions from the September report

These IDs follow section 2 of the report. The later [decision list](https://github.com/janhavelka/TCA9548A/blob/7fe5849d4ec5e70f94478ef1cc21e9766c9e5533/docs/CODE_AUDIT.md)
corrected the original assertion that deleting public names was source-compatible.
`44ff510` retained the 1.x API.

| ID | Verdict | Evidence |
| --- | --- | --- |
| 1 | Reject immediate removal | No local caller of `Status::inProgress()` was found at `5b7b358`. The core never returns `IN_PROGRESS`, but [v1.0.0 already exposed the helper](https://github.com/janhavelka/TCA9548A/blob/v1.0.0/include/TCA9548A/Status.h). Removal could break consumers. |
| 2 | Retain aliases | All three `toString()` overloads forward to named helpers. The old CLIs had 32 named calls and the tests used the aliases. The overloads shipped in v1.1.0. Downstream use is unknown. |
| 3 | Retain alias | `driverState()` forwards to `state()` and shipped in v1.0.0. Tests, the shared CLI, the contract checker and HIL health parsing use the parity contract. |
| 4 | Reject deletion as a bug fix | The listed address, channel and boundary aliases had no ordinary in-tree callers. They shipped in v1.0.0. Test-only usage can change, as seen with `CONTROL_REG_LEN` and `I2C_FAST_MODE_HZ` in today's Wire adapter. |
| 4, CONTROL_REG | Misuse risk only | A standalone zero write disables channels. In a multi-byte write the last byte wins, so a prepended zero would not necessarily be the stored mask. The driver sends no pointer and the public comment warns against doing so. |
| 5 | Intentional | Uniform timeout validation is explicit in [Config.h](../include/TCA9548A/Config.h). A disabled RESET hook does not exempt a bad timeout. |
| 6 | Organization issue fixed | `7fe5849` moved the example-only line-buffer test out of the driver suite and registered [native_cli](../test/test_cli_line_buffer/test_cli_line_buffer.cpp). |
| 7 | Fixture requirement retained | Both RESET pins default to disabled. A default live run requires configured RESET hardware. A parser pass or `--skip-reset` cannot qualify it. |
| 8 | Partly incorrect | A zero-byte Arduino presence read already mapped to `OTHER`. The old address inference concerned writes. Current IDF transfer failures preserve timeout or generic detail. Separate address-only probes in both examples can report address NACK. |
| 9a | Obsolete, no starvation proven | The old loop issued up to 126 probes. Blocking calls alone do not guarantee idle time. The shared CLI now scans 112 addresses from `0x08` through `0x77` cooperatively. |
| 9b | Latent ownership defect fixed | The original removal path cleared its handle before checking the result. The old CLI could not retarget. `7fe5849` changed the order. Current `prepareAddress()` also handles replacement cleanup failure. |
| 9c | Intentional | The examples leave controller recovery to the bus owner. They retire the controller after a receive failure. The chip driver's `recover()` only writes zero. |
| 9d | Conditional output issue fixed | `Serial` and `LOG_SERIAL` could diverge with an override. The default matched. `7fe5849` aligned output, and the shared CLI now uses a common output callback. |
| 9e | Confirmed checker limitation | At `5b7b358`, passing `bool safeOffVerified()` to `function_body()` returned the following `printStatus()` body with no error. `d715970` skips declarations. A closing brace in a line comment still ends a synthetic function early without an error. The current `processCommand()` and `printHelp()` bodies were read in full. |
| 10 | Exclude as unverifiable | Git cannot establish historical contents or reclaimed space in ignored local `.pio` directories. This provides no evidence of a repository defect. |

### September closing claims

| Claim | Verdict | Limit of the evidence |
| --- | --- | --- |
| Protocol constants | Supported with timing qualification | [CommandTable.h](../include/TCA9548A/CommandTable.h) matches TI Tables 7-1 and 7-2 and §§5.6–5.8 for address, mask, frequency, capacitance and RESET values. Apply the 100 pF condition above. |
| Status mapping | Narrow the claim | Transport **failure** detail is preserved. Success becomes `Status::Ok()` with detail zero. A valid RESET callback failure goes to the caller, outside tracked I2C error history. |
| Mask and counter arithmetic | Supported | Bounds precede channel shifts and zero is excluded before one-hot testing. Increment guards saturate the counters. Tests exercise the 255 threshold. |
| Header and enum safety | Supported on the checked compiler | Five public headers compiled separately. Enum-name switches have trailing `UNKNOWN` fallbacks and no default label. This allows missing-enumerator warnings when enabled. Host builds do not prove every toolchain configuration. |
| Test accuracy | Limit to observed contracts | [Scripted transport](../test/support/ScriptedTransport.h) models ambiguous failed writes and receive buffers modified on failure. Passing tests alone cannot establish that every assertion or every code path is correct. |
| Adapters | Narrow the claim | The core requests one-byte operations, the adapters request STOP and the RESET callbacks use the allowed codes. Physical completion, timing and SDK-internal retries require independent evidence. September's phase-specific attribution was too strong in item 20. |
| CLI parity | Supported at source level | The September versions matched on 25 literal command comparisons, four numeric handlers and help string literals. That does not prove identical console bytes. Current builds use one dispatcher. |

## Additional pull request comments

These are separate from the audit files. The first duplicates September item 22.

| Review | Verdict | Evidence |
| --- | --- | --- |
| [PR 1, parser](https://github.com/janhavelka/TCA9548A/pull/1#discussion_r3629394100) | Confirmed and fixed | Running `--parser-self-test` with and without `--skip-reset` on the script from `708aa99` failed only with the flag. Both forms passed on `5b7b358` and `1381a75`. |
| [PR 1, suppressed Doxygen comment](https://github.com/janhavelka/TCA9548A/pull/1#pullrequestreview-4753341052) | Incorrect | [Doxygen's warning rules](https://www.doxygen.nl/manual/config.html#cfg_warn_if_undocumented) say enabling `EXTRACT_ALL` disables the warning. A documented type with one undocumented public member failed with `NO` and passed with `YES` under Doxygen 1.15.0 and warnings as errors. Keep `NO`. |
| [PR 2, unqualified size_t](https://github.com/janhavelka/TCA9548A/pull/2#discussion_r3952453004) | Portability advice, no demonstrated build failure | Unity 2.6.1 includes `<stddef.h>` in the tested configuration. [CliLineBuffer.h](../examples/common/CliLineBuffer.h) also includes `<cstddef>`. The latter guarantees `std::size_t` but global availability is unspecified. If removing transitive reliance, use `std::size_t` with `<cstddef>` or global `size_t` with `<stddef.h>`. See the C++17 draft N4659 [§20.5.1.2](https://www.ece.uvic.ca/~frodo/cppdraft/n4659/html/headers) and [Annex D.5](https://www.ece.uvic.ca/~frodo/cppdraft/n4659/html/depr.c.headers). |

## Verification boundaries

Local runs used the repository's Windows wrapper and PlatformIO Core 6.1.19.
All 103 Unity cases passed across driver (47), CLI commands (40), line buffer
(3), console (6) and Wire adapter (7). The framework-neutral build and strict
C++17 consumer passed. Both host parser modes passed, as did 88 runner tests
and 13 artifact tests. The historical parser comparisons used source taken
from Git and supplied responses, without opening serial ports.

No board, live HIL run, target SDK execution, or historical hardware trace
was used. Historical CI results and claims about other repositories were
not treated as proof of the current driver or board behavior.
