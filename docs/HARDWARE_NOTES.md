# Hardware Notes

These notes preserve the driver-relevant facts from the original chip
documentation extracts without keeping local copies of vendor PDFs. They were
rechecked on 2026-10-03 against TI datasheet SCPS207H (Rev. H, September 2024); production
hardware must still be reviewed against the latest vendor revision and the
actual board voltage, pull-ups, wiring, and device population.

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
- The pass gates are transparent, so the mux answers at its own strapped
  address on every enabled channel as well. No downstream target visible on an
  enabled channel may use that address. Common occupants of `0x70` through
  `0x77` are other PCA954x/TCA954x muxes, HT16K33 LED drivers, SHTC3 (`0x70`),
  the PCA9685 All-Call address (`0x70`, enabled by default), and
  BMx280/BME680/MS56xx barometers (`0x76`/`0x77`).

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

- Supported bus modes are Standard-mode and Fast-mode only, 0 kHz to 400 kHz.
  There is no minimum clock and no internal transaction time-out, so the device
  will not free a hung transaction by itself; RESET and POR are the documented
  recovery paths.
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
- Enabling multiple channels at the same time combines the capacitance of all
  enabled downstream buses as seen by the upstream controller.
- Enabling several channels also parallels their pull-ups: the total `IOL` the
  controller must sink is the sum of the currents through every enabled
  segment's `Rp`, so size `Rp(min)` for the worst-case combination rather than
  for one channel.
- A rough early estimate is 10 pF to 15 pF per attached I2C target, plus wiring,
  connector, trace, and switch capacitance.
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
- Do not place current-source I2C buffers such as `TCA9509` or `TCA9800` in
  series with TCA9548A switch channels. TI app notes call this topology
  incompatible with pass-FET switch resistance and buffer low-level detection.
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
Duplicate downstream addresses require one-hot routing; arbitrary-mask HIL
and mixed stress require a fixture on which every exercised combination is
electrically and logically safe.

## Hot Swap And I3C Caveats

- The part powers up with all channels disabled and supports hot insertion into
  a live backplane, but upstream bus disturbance is still a board-level concern.
- False clock edges during insertion and bad downstream POR can still leave a
  downstream target holding SDA or SCL low.
- For hot-swap systems, prefer presence detection before enabling a channel, and
  stagger connectors so ground mates first, then power, then SDA/SCL.
- TCA9548A can segment legacy I2C devices away from a mixed I3C bus, but its
  off-capacitance is significant against the tighter I3C capacitance budget.
  Keep downstream channels disabled during I3C traffic unless the design has
  explicitly budgeted the loading.
- TI app notes call out a 50 ns deglitch filter on TCA954xA switches for
  mixed-bus use, but I3C has a much tighter 50 pF total capacitance budget; the
  TCA9548A upstream off-capacitance alone is about 20 pF.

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

- [TI TCA9548A datasheet, SCPS207H (Rev. H)](https://www.ti.com/lit/ds/symlink/tca9548a.pdf).
- [TI SCPA063, "How to Debug I2C"](https://www.ti.com/lit/pdf/SCPA063) (STOP
  requirement for TI I2C switches, RESET biasing).
- [NXP UM10204, "I2C-bus specification and user manual"](https://www.nxp.com/docs/en/user-guide/UM10204.pdf)
  (reserved addresses, bus clear).
- [TI SCPA067, "Best Practices: I2C Devices on an I3C Shared Bus"](https://www.ti.com/lit/pdf/SCPA067).
- [TI SCAA137, "I2C Dynamic Addressing"](https://www.ti.com/lit/pdf/SCAA137).
- [TI SSZTC18, "How to Simplify I2C Tree When Connecting Multiple Slaves to an I2C Master"](https://www.ti.com/lit/pdf/SSZTC18).
- [TI SCPA058A, "I2C Solutions for Hot Swap Applications"](https://www.ti.com/lit/pdf/SCPA058A).
- [TI SLVA695, "Maximum Clock Frequency of I2C Bus Using Repeaters"](https://www.ti.com/lit/pdf/SLVA695).
- [TI SLUAAY3, "PassFET Hang Time with TCA39306 I2C/I3C Level Translator"](https://www.ti.com/lit/pdf/SLUAAY3).
- [TI SLYT658, "I2C Infographics"](https://www.ti.com/lit/pdf/SLYT658).
