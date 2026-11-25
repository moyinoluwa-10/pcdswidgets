# Alarm indicator prototype

Compares today's status dot (severity by colour only) with pcdswidgets' `SvgMultiStateLED` glyphs (colour and shape, per ISA-101), driven by the same alarm summaries.

```bash
ctrlenv-shell ctrlenv-widgets/<version>
./run_demo.sh                          # test PVs only
PVS="PV:ONE,PV:TWO" ./run_demo.sh      # plus a summary of real PVs
```

`run_demo.sh` starts a soft IOC that listens only on this machine, with four test PVs (`ALMTEST:<user>:A` to `D`). Pick each one's state (OK, MINOR, MAJOR, INVALID) in the combo boxes at the top. The IOC stops when the demo closes.

| File | What it is |
|---|---|
| `alarm_summary.py` | `AlarmSummary`: the worst alarm across many PVs (disconnected counts as worst), plus the tooltip text. No drawing. |
| `indicators.py` | Two views of one summary: `AlarmCircle` (typhos colours) and `AlarmGlyph` (the glyphs, centred and scaled like `SvgMultiStateLED`). |
| `alarm_demo.py` | The comparison screen: each summary as a 10 px circle, as glyphs at 10 / 14 / 16 / 22 px, and both on a floor-plan-sized icon. |
| `alarm_test.db` | The test PV: an `mbbo` whose state sets its alarm severity. |

Open questions:
- There is no INVALID glyph, so INVALID uses ERROR's, and the two can only be told apart by the tooltip.
- `disconnected.svg` is magenta, but typhos uses magenta for INVALID and white for disconnected.
