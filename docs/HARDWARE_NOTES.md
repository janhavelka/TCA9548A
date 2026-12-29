# Hardware Notes

Section numbers refer to the [TI TCA9548A datasheet, SCPS207H](https://www.ti.com/lit/pdf/SCPS207)
(Rev. H, September 2024). Check the latest revision and qualify the actual
board voltage, pull-ups, wiring and device population before deployment.

## Device Model

- TCA9548A is an 8-channel bidirectional I2C/SMBus switch.
- The upstream bus is connected to zero or more downstream `SCn`/`SDn` channel
  pairs through pass-FET switches.
- The 7-bit address range is `0x70` through `0x77`, selected by `A0`, `A1`, and
  `A2`.
- Up to eight TCA9548A addresses can be visible on one bus at a time. Isolated
  branches may reuse addresses, but every simultaneously visible target and
  mux must have a distinct address. This is not a global driver-instance limit.
- Address pins must be tied directly to `VCC` or `GND`; do not leave them
  floating.
- No target on an enabled branch may share the mux's strapped address.
  Include group addresses when checking for collisions. For example, the
  [PCA9685](https://www.nxp.com/docs/en/data-sheet/PCA9685.pdf#page=8)
  enables its All Call address `0x70` by default (Rev. 4, section 7.1.2).

## Control Register

- The chip has one 8-bit control register and no register address byte.
- Bit `N` enables channel `N`; any combination of bits can be enabled.
- A write transaction is just the target address plus one mask byte, followed by
  STOP.
- The new channel selection takes effect only after the STOP condition. A
  repeated START after the control byte does not switch the channels: TI
  SCPA063 section 4.1 documents that a repeated-START read after such a write
  returns the new byte while the switches have not moved. Write the byte, send
  STOP, then start a new transaction for the readback or the downstream target.
- If multiple bytes are written in one transaction, the chip stores only the
  last byte.
- A read transaction returns the current 8-bit control register value. Read
  exactly one byte, terminate it with a controller NACK, then STOP; the content
  of any further byte is undocumented.
- POR and hardware RESET clear the control register to `0x00`, disabling all
  downstream channels.

## Reset And Recovery

- `RESET` is active low and must be pulled up to `VCC` (keep it at or below
  `VCC + 0.5 V`). Treat the device as unusable while `RESET` is held low: the
  datasheet specifies what happens when RESET is asserted, not how the part
  behaves while it stays low. A floating `RESET` picks up noise and causes
  spurious resets (TI SCPA063, section 2.4).
- Hardware RESET clears the control register and resets the internal I2C state
  machine without power-cycling the part.
- SCPS207H section 5.7 specifies a 6 ns minimum RESET-low pulse and 0 ns
  minimum recovery from release to the next START.
- The maximum time from RESET assertion low to SDA high is 500 ns at
  `CL <= 100 pF` over the recommended free-air temperature range (section 5.8,
  note 2). The 400 pF limit per connected bus line (section 5.6) is separate.
  At other loads, the owner must establish board-specific timing and ensure
  the bus is ready within the RESET callback timeout.
- When a downstream target holds SDA low, RESET (or a `0x00` write if the
  upstream bus is still usable) disconnects every channel and frees the
  upstream bus. It does not clear the downstream target. UM10204 section 3.1.16
  gives the generic remedy: for SDA stuck low the controller sends nine clock
  pulses, and if that fails, or if SCL is the stuck line, the target needs its
  own hardware reset or a power cycle. Because the switch is only a pass gate,
  those pulses reach the target only while its channel is enabled, so the
  channel must be re-selected first or the pulses driven from a per-channel
  GPIO. That routing requirement is this library's inference from the pass-gate
  topology, not a UM10204 statement.
- The driver's `hardReset()` invalidates cached mask state before invoking the
  callback, which must finish within `Config::resetTimeoutMs`. On callback
  success the driver reads once to verify an exact `0x00` control byte.
  It never reconnects a previous branch.
- A failed RESET callback leaves mask provenance unknown. A completed read that
  observes a nonzero byte is retained as verified evidence and reported as
  `RESET_STATE_MISMATCH`.
- For a power-cycle reset, lower `VCC` below the falling POR threshold and
  return it to operating voltage (section 7.5.6). Section 5.5 gives 0.8 V
  minimum and 1.0 V typical for the falling threshold, and 1.2 V typical
  and 1.5 V maximum for the rising threshold.
- TI recommends the following supply sequence, measured at 25 °C (section
  8.3.1, Figure 8-5 and Table 8-1, note 1). Allow 1–100 ms for the fall.
  After `VCC` drops below `VPORF(min) - 50 mV` (0.75 V) or reaches ground,
  wait at least 40 µs (`VCC_TRR`) before ramping back up over 0.1–100 ms.
  Section 8 excludes application guidance from the component specification.
  Rev. H names PCA9548A in the text introducing Table 8-1. Validate this
  sequence on the intended TCA9548A board across its operating conditions.

## Bus Electrical Rules

- Section 5.6 specifies clock frequencies down to 0 kHz. The datasheet gives
  no automatic transaction timeout to rely on for a hung bus. Set a finite
  controller timeout and plan for hardware RESET or power cycling.
- The controller/transport must observe the datasheet section 5.6 timing
  limits, including these minimum intervals between transactions:

  | Bus mode | Maximum SCL | Bus-free time (`tBUF`), STOP to next START |
  | --- | --- | --- |
  | Standard-mode | 100 kHz | 4.7 us minimum |
  | Fast-mode | 400 kHz | 1.3 us minimum |

  Back-to-back library calls do not insert software delays; the controller or
  adapter supplies this timing, including between mux selection and a target
  transfer. Measure it at the pins during board qualification.
- The datasheet specifies no SCL output driver for the switch. Its only
  switching characteristics are the SDA/SCL-to-`SCn`/`SDn` propagation delay and
  the RESET-to-SDA release, and UM10204 section 3.1.9 notes that most targets
  have no SCL driver and so cannot stretch. Treat "the switch itself does not
  stretch SCL" as an expectation rather than a guarantee. A downstream target on
  an enabled channel can stretch SCL, and because the channel is a transparent
  pass gate that stretch is seen upstream.
- `VCC` range is 1.65 V to 5.5 V from -40 C through 85 C and 1.65 V to
  3.6 V above 85 C through 125 C. Check the actual orderable part's temperature
  grade as well; the package addendum includes parts rated only through 85 C.
- For level translation, choose `VCC` so the datasheet's resulting
  `Vpass(max)` is at or below the lowest bus pull-up voltage. `VCC` itself is
  not the clamp voltage; TI's example uses 3.3 V `VCC` with a 2.7 V lowest
  bus. Verify the current `Vpass` curve for the selected supply and temperature.
- Each upstream and downstream bus segment needs its own pull-up resistors.
- Size pull-ups per segment, where `tr` is the maximum rise time for the bus
  mode (300 ns for Fast-mode, 1000 ns for Standard-mode). Use the weakest
  connected device's guaranteed `VOL(max)`/`IOL`; TI's example uses 0.4 V at
  3 mA above 2 V and `0.2 x Vpullup` at 2 mA at or below 2 V:
  - `Rp(min) = (Vpullup - VOL(max)) / IOL`
  - `Rp(max) = tr / (0.8473 x Cb)`
- Keep the total connected capacitance of each bus line within 400 pF,
  including upstream wiring and every enabled branch. This is not a separate
  400 pF allowance for each simultaneously enabled segment.
- Every device driving a line low must sink current from the connected
  pull-ups. Check the combined current and low voltage at both ends of the
  switch for the worst permitted channel combination (section 8.2.2).
- Datasheet off-capacitance is 20 pF typical and 28 pF maximum on upstream
  `SCL`/`SDA`, and 5.5 pF typical and 7.5 pF maximum on each disabled
  downstream `SCn`/`SDn` pin.
- The datasheet does not give a fixed `Cio(ON)` value; it depends on internal
  capacitance plus the external capacitance connected to the enabled channel.
- The pass-FET path is not a buffer and does not regenerate edges or add drive
  strength. Its on-resistance raises the low level seen on the far side of an
  enabled channel above the driving device's own `VOL`, in whichever direction
  the current flows.

## Topology Guidance

- Use one channel at a time when isolating identical downstream target
  addresses.
- Disable all channels when idle if the application does not need a persistent
  downstream connection.
- In cascaded mux trees, enable paths top-down and keep TCA9548A addresses
  unique across the visible bus segment.
- Check which side of a buffer faces the switch. Keep external pull-ups,
  including those reachable through an enabled switch, off the
  [TCA9800 B-side](https://www.ti.com/lit/ds/symlink/tca9800.pdf#page=17)
  (SCPS264B section 10.1.2.1, Figures 15–16). For the
  [TCA9509 A-side](https://www.ti.com/lit/ds/symlink/tca9509.pdf#page=12),
  verify the pull-down meets `VILC` with the internal current source,
  switch resistance and all enabled pull-ups (SCPS225E sections 7.3.2 and
  8.2.2.2).
- If a downstream branch has many devices or long wiring, use repeaters only
  after checking capacitance, rise time, and repeater propagation delay for the
  chosen clock speed.

## PCB Bring-up Provisions

Provide a GPIO-controlled RESET with an external pull-up to the mux supply,
test points on upstream SDA/SCL and RESET, and access to each downstream pair.
RESET must remain controllable when I2C is stuck; putting its only control
behind the affected I2C bus defeats that recovery path. With different MCU and
mux supplies, check RESET input thresholds and use a suitable open-drain or
level-shifted drive instead of assuming direct GPIO compatibility.

Match the symbol and footprint to the exact package: PW/DGS and RGE have
different pin numbering. Include local supply bypassing and review the
package's exposed-pad assembly requirements against the vendor drawing.
Keep address straps fixed and accessible for inspection. Populate external
pull-ups on each used segment and budget the worst permitted channel mask.
Never enable two branches sharing a target address at the same time.
Arbitrary-mask HIL and mixed stress require a fixture on which every
exercised combination is electrically and logically safe.

## Hot Swap And I3C Caveats

- The part powers up with all channels disabled and supports hot insertion into
  a live backplane, but upstream bus disturbance is still a board-level concern.
- False clock edges during insertion and bad downstream POR can still leave a
  downstream target holding SDA or SCL low.
- For hot-swap systems, prefer presence detection before enabling a channel, and
  stagger connectors so ground mates first, then power, then SDA/SCL.
- On a shared I3C bus, disable all downstream channels during I3C traffic
  as TI recommends in SCPA067 Table 1. The note lists a 50 ns filter on
  SDA and SCL. Include the switch's upstream off-capacitance (20 pF typical,
  28 pF maximum per line) in the bus budget even with all channels off.

## Behaviors Not Promised By This Library

The documented interface exposes one programmable 8-bit control byte, a
RESET input, no interrupt output and no identity register (SCPS207H Table 4-1
and sections 7.5.3–7.5.5). Neither an address ACK nor a control-byte read
identifies the part.

The datasheet leaves these behaviors undocumented.

- General-call handling or software reset.
- Dynamic runtime re-sampling of `A0`, `A1`, or `A2`.
- Whether the device acknowledges its address while `RESET` is held low or `VCC`
  is below the POR threshold.

## Source References

- [TI SCPA063, "How to Debug I2C"](https://www.ti.com/lit/pdf/SCPA063) (STOP
  requirement for TI I2C switches, RESET biasing).
- [NXP UM10204, "I2C-bus specification and user manual"](https://www.nxp.com/docs/en/user-guide/UM10204.pdf)
  (reserved addresses, bus clear).
- [TI SCPA067, "Best Practices: I2C Devices on an I3C Shared Bus"](https://www.ti.com/lit/pdf/SCPA067).
- [TI SCPA058A, "I2C Solutions for Hot Swap Applications"](https://www.ti.com/lit/pdf/SCPA058).
- [TI SLVA695, "Maximum Clock Frequency of I2C Bus Using Repeaters"](https://www.ti.com/lit/pdf/SLVA695).
