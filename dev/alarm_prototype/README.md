# Alarm indicator prototype

Compares today's status dot (severity by colour only) with pcdswidgets' `AlarmSummaryLED` glyphs (colour and shape, per ISA-101), on the same groups of PVs.

```bash
ctrlenv-shell ctrlenv-widgets/<version>
./run_demo.sh                          # test PVs only
PVS="PV:ONE,PV:TWO" ./run_demo.sh      # plus a group of real PVs
```

`run_demo.sh` starts a soft IOC that listens only on this machine, with four test PVs (`ALMTEST:<user>:A` to `D`). Pick each one's state (OK, MINOR, MAJOR, INVALID) in the combo boxes at the top. The IOC stops when the demo closes.

| File | What it is |
|---|---|
| `indicators.py` | `AlarmCircle`: `AlarmSummaryLED` (`pcdswidgets/common/tools/alarm_summary_led.py`) drawn as a typhos-coloured dot. The glyph view is `AlarmSummaryLED` itself. |
| `alarm_demo.py` | The comparison screen: each PV group as a 10 px circle, as glyphs at 10 / 14 / 16 / 22 px, and both on a floor-plan-sized icon. |
| `alarm_test.db` | The test PV: an `mbbo` whose state sets its alarm severity. |

Open questions:
- INVALID has its own glyph (`invalid.svg`, a magenta X). Is it clear enough next to ERROR?
- `disconnected.svg` is also magenta (typhos uses magenta for INVALID and white for disconnected), so INVALID and disconnected share a colour and differ only by shape.
