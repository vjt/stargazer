#!/usr/bin/env python3
"""Guides against an error that never stops, with and without the integral part.

Two errors that the simulated guide camera can make: a wrong polar alignment (the
star goes away at a steady speed) and a worm (it goes back and forth). Each one is
guided with the integral part off and on, in turns: off, on, off, on.

usage: drift.py [--seconds N] [--turns N] [--csv DIR] [--only polar|worm]
"""
import argparse
import asyncio
import csv
import os
import statistics

from guide import COLUMNS, G, Stats, pick_star, start_guiding
from indigo import Indigo
from mount import STARS, slew_to
from setup import setup

CAMERA = "CCD Guider Simulator"
# IMAGE_AGE 0: the camera places the stars again on every frame. By default it does it once a
# minute, and a polar error comes out as one jump a minute instead of a drift.
QUIET = {"ALT_POLAR_ERROR": 0.0, "AZ_POLAR_ERROR": 0.0, "PER_ERR_CYCLE": 0.0, "PER_ERR_VAL": 0.0, "IMAGE_AGE": 0.0}
DEFAULT = {"ALT_POLAR_ERROR": 0.0, "AZ_POLAR_ERROR": 0.0, "PER_ERR_CYCLE": 432.0, "PER_ERR_VAL": 2.0, "IMAGE_AGE": 0.0166667}
ERRORS = {
    "polar error, 5 deg in altitude and 5 in azimuth": {**QUIET, "ALT_POLAR_ERROR": 5.0, "AZ_POLAR_ERROR": 5.0},
    # not more: at 5 px most of the pulses hit MAX_PULSE, and that is not the integral part's business
    "worm, 1.5 px in 120 s": {**QUIET, "PER_ERR_CYCLE": 120.0, "PER_ERR_VAL": 1.5},
}
OFF = {"I_GAIN_RA": 0.5, "I_GAIN_DEC": 0.5, "STACK": 1.0}  # INDIGO's defaults
ON = {"I_GAIN_RA": 0.5, "I_GAIN_DEC": 0.5, "STACK": 10.0}  # what its tuning guide says to start from


async def stop(i):
    await i.change(G, "AGENT_ABORT_PROCESS", {"ABORT": True})
    await i.until(lambda: i.state(G, "AGENT_START_PROCESS") != "Busy", 20, "the guiding to stop")


async def run(i, stats, seconds):
    await pick_star(i)
    stats.rows.clear()
    await i.change(G, "AGENT_START_PROCESS", {"GUIDING": True})
    await i.until(lambda: any(r[1]["PHASE"] == 0 and r[1]["FRAME"] > 1 for r in stats.rows), 30, "the first frame")
    await asyncio.sleep(seconds)
    rows = [r for r in stats.rows if r[1]["PHASE"] == 0 and r[1]["FRAME"] > 1]
    await stop(i)
    return rows


def show(label, rows):
    out = []
    for axis in ("RA", "DEC"):
        d = [r[1][f"DRIFT_{axis}_S"] for r in rows]
        out.append(f"{axis} RMS {statistics.fmean(x * x for x in d) ** .5:5.2f}, mean {statistics.fmean(d):+5.2f}, worst {max(map(abs, d)):5.2f}")
    full = sum(abs(r[1][f"CORR_{axis}"]) >= 0.999 for r in rows for axis in ("RA", "DEC"))
    print(f"  {label:14} {len(rows):3} frames, {full} pulses at the limit, arcsec: " + "; ".join(out), flush=True)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=120)
    ap.add_argument("--turns", type=int, default=2)
    ap.add_argument("--csv")
    ap.add_argument("--only", choices=("polar", "worm"))
    args = ap.parse_args()
    async with Indigo("drift") as i:
        await setup(i)
        await slew_to(i, *STARS["Capella"])
        await i.change(CAMERA, "SIMULATION_SETUP", QUIET)
        await i.change(G, "AGENT_GUIDER_SETTINGS", OFF)
        await pick_star(i)
        print("calibration without errors:", await start_guiding(i), flush=True)
        await stop(i)
        s = i.get(G, "AGENT_GUIDER_SETTINGS")["items"]
        aggressivity = {k: s[k]["value"] for k in ("AGGRESSIVITY_RA", "AGGRESSIVITY_DEC")}
        print("settings:", {k: round(s[k]["value"], 3) for k in ("EXPOSURE", "DELAY", "MIN_ERROR", "MIN_PULSE", "MAX_PULSE", *aggressivity)},
              "mode:", [n for p in ("AGENT_GUIDER_CORRECTION_MODE_RA", "AGENT_GUIDER_CORRECTION_MODE_DEC", "AGENT_GUIDER_DETECTION_MODE")
                        for n, v in i.get(G, p)["items"].items() if v["value"]], flush=True)
        stats = Stats(i)
        try:
            for name, error in ERRORS.items():
                if args.only and not name.startswith(args.only):
                    continue
                await i.change(CAMERA, "SIMULATION_SETUP", error)
                print(name, flush=True)
                await i.change(G, "AGENT_GUIDER_SETTINGS", {**OFF, "AGGRESSIVITY_RA": 0.0, "AGGRESSIVITY_DEC": 0.0})
                show("not corrected", await run(i, stats, 20))
                for turn in range(args.turns):
                    for label, setting in (("integral off", OFF), ("integral on", ON)):
                        await i.change(G, "AGENT_GUIDER_SETTINGS", {**setting, **aggressivity})
                        rows = await run(i, stats, args.seconds)
                        show(label, rows)
                        if args.csv:
                            path = os.path.join(args.csv, f"{name.split(',')[0]}-{label}-{turn + 1}.csv".replace(" ", "-"))
                            with open(path, "w", newline="") as f:
                                w = csv.writer(f)
                                w.writerow(("seconds",) + COLUMNS)
                                w.writerows([round(t - rows[0][0], 2)] + [round(r[c], 4) for c in COLUMNS] for t, r in rows)
        finally:
            if i.state(G, "AGENT_START_PROCESS") == "Busy":
                await stop(i)
            await i.change(CAMERA, "SIMULATION_SETUP", DEFAULT)
            await i.change(G, "AGENT_GUIDER_SETTINGS", {**OFF, **aggressivity})
            await i.quiet()


if __name__ == "__main__":
    asyncio.run(main())
