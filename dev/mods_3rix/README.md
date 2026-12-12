# 3RIX MODS (LM3K2) home screen

The `mods_3rix` home screen on the shared [home_screen](../home_screen/README.md) package: the 3RIX MODS table, stations in beam order INJ → ATM → EJX. How clicking, docking and status glyphs work: [Using a home screen](../home_screen/README.md#using-a-home-screen).

![floor plan](floorplan.png)

## Run it

```bash
pcdswidgets/dev/mods_3rix/mods_3rix_home.sh &                               # dev
pydm --hide-nav-bar --hide-menu-bar --hide-status-bar mods_3rix_home.py     # production ("Option 4"), from this directory
```

It connects to the real IOCs. There is no `mods_3rix` shell function yet; the dev launcher runs `subnet_check 3rix las rix`, like `mods_qrix`'s `qrix las rix`.

## What you can click

| Where | Opens |
|---|---|
| **Station** | Its devices by function (Cameras, SmarAct Motors). |
| **Cameras** / **SmarAct** icons | That station's devices of that function. |

| Station | happi location groups |
|---|---|
| INJ | `1_lm2k2_inj` |
| ATM | `2_lm2k2_atm` (cameras), `3_lm2k2_atm` (SmarActs) |
| EJX | `5_lm2k2_ejx` |

3RIX_MODS has no COM or OPA devices in happi, no spectrometers, elliptecs, environmental sensors or shutters, and its toolbar has no station-specific tools, so every toolbar button (Cam Viewer, nf-ff-alignment, SmarActs, iocmanager) is only in the toolbar.

## Devices

17 active devices (snapshot: `home_screen/tests/snapshots/mods_3rix.yaml`):

| Class | Count | Screen (`home_screen/screens/`) |
|---|---|---|
| `LasBasler` | 7 | `las_basler.ui` |
| `SmarAct` | 5 | `smaract.py` |
| `SmarActTipTilt` | 5 | `tip_tilt.py` |

## happi data to check

- The location groups say `lm2k2` while the devices are `lm3k2_*`, and the ATM cameras are in `2_lm2k2_atm` while its SmarActs are in `3_lm2k2_atm`. The ATM station takes both groups.
- The five `SmarActTipTilt` devices (`lm3k2_atm_mp1_dly1`, `lm3k2_ejx_mp1_ls1_x/y/z`, `lm3k2_inj_mp1_att1_wp1`) have their own name as `ioc_name`, so they have no IOC heartbeat on their status glyph.
