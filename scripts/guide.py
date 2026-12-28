#!/usr/bin/env python3
"""Picks a guide star, calibrates and guides, then says how good it was.

usage: guide.py [--seconds N] [--csv FILE] [--wire FILE] [--mount-guider]
"""
import argparse
import asyncio
import csv
import statistics

from indigo import Indigo
from mount import STARS, slew_to
from setup import setup

G = "Guider Agent"
# AGENT_GUIDER_STATS.PHASE, from indigo_names.h
PHASES = {-2: "ignore", -1: "preview", 0: "guiding", 1: "starting", 2: "clearing dec", 3: "clearing ra",
          4: "north", 5: "south", 6: "west", 7: "east", 8: "failed", 9: "done"}
COLUMNS = ("PHASE", "FRAME", "DRIFT_X", "DRIFT_Y", "DRIFT_RA", "DRIFT_DEC", "DRIFT_RA_S", "DRIFT_DEC_S",
           "CORR_RA", "CORR_DEC", "RMSE_RA", "RMSE_DEC", "RMSE_RA_S", "RMSE_DEC_S", "SNR")


async def pick_star(i):
    """One frame, the list of the stars on it, then the best one: the first.

    INDIGO deletes the list and defines it again when it changes: for a moment it is not there.
    """
    def names():
        return [k for k in (i.get(G, "AGENT_GUIDER_STARS") or {"items": {}})["items"] if k != "REFRESH"]

    await i.change(G, "AGENT_START_PROCESS", {"CLEAR_SELECTION": True})
    await asyncio.sleep(0.5)
    await i.change(G, "AGENT_GUIDER_STARS", {"REFRESH": True})
    await i.until(names, 30, "the list of stars")
    await asyncio.sleep(0.5)
    stars = {k: v.get("label") for k, v in i.get(G, "AGENT_GUIDER_STARS")["items"].items() if k != "REFRESH"}
    first = next(iter(stars))
    await i.change(G, "AGENT_GUIDER_STARS", {first: True})
    await i.until(lambda: i.get(G, "AGENT_GUIDER_SELECTION", "X") > 0, 10, "the selection")
    return stars, first


class Stats:
    """Every row of guiding statistics: this is what the graph will draw."""

    def __init__(self, i):
        self.i, self.rows, self.phases = i, [], []
        i.listeners.append(self.see)

    def see(self, now, kind, body):
        if (body.get("device"), body.get("name")) == (G, "AGENT_GUIDER_STATS"):
            values = {k: v.get("value") for k, v in self.i.get(G, "AGENT_GUIDER_STATS")["items"].items()}
            if not self.phases or self.phases[-1][1] != values["PHASE"]:
                self.phases.append((now, values["PHASE"]))
            if not self.rows or self.rows[-1][1]["FRAME"] != values["FRAME"] or self.rows[-1][1]["PHASE"] != values["PHASE"]:
                self.rows.append((now, values))
            else:
                self.rows[-1] = (now, values)


async def start_guiding(i):
    await i.change(G, "AGENT_START_PROCESS", {"CALIBRATION_AND_GUIDING": True})
    await i.until(lambda: i.state(G, "AGENT_START_PROCESS") == "Busy", 10, "the calibration to start")
    await i.until(lambda: i.get(G, "AGENT_GUIDER_STATS", "PHASE") == 0 or i.state(G, "AGENT_START_PROCESS") != "Busy",
                  240, "the end of the calibration")
    return i.state(G, "AGENT_START_PROCESS")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=120)
    ap.add_argument("--csv")
    ap.add_argument("--wire")
    ap.add_argument("--mount-guider", action="store_true", help="pulses to the mount instead of the guide camera")
    args = ap.parse_args()
    log = []
    async with Indigo("guide", log=log) as i:
        await setup(i)
        if args.mount_guider:
            await i.change(G, "FILTER_GUIDER_LIST", {"Mount Simulator (guider)": True})
            await asyncio.sleep(2)
        print("slew to Capella:", await slew_to(i, *STARS["Capella"]))
        stars, first = await pick_star(i)
        print(f"{len(stars)} stars found, first five: {dict(list(stars.items())[:5])}")
        print(f"chosen {first}, at X {i.get(G, 'AGENT_GUIDER_SELECTION', 'X'):.2f} Y {i.get(G, 'AGENT_GUIDER_SELECTION', 'Y'):.2f}")

        stats = Stats(i)
        begin = asyncio.get_running_loop().time()
        state = await start_guiding(i)
        took = asyncio.get_running_loop().time() - begin
        print(f"calibration: {took:.1f} s, process {state}, phases: {', '.join(PHASES[int(p)] for _, p in stats.phases)}")
        s = i.get(G, "AGENT_GUIDER_SETTINGS")["items"]
        print("calibration result:", {k: round(s[k]["value"], 3) for k in ("STEP0", "ANGLE", "SIDE_OF_PIER", "BACKLASH", "SPEED_RA", "SPEED_DEC")})
        if state == "Busy":
            stats.rows.clear()
            await asyncio.sleep(args.seconds)
            rows = [r for r in stats.rows if r[1]["PHASE"] == 0 and r[1]["FRAME"] > 0]
            print(f"guiding for {args.seconds:.0f} s: {len(rows)} frames, one every {(rows[-1][0] - rows[0][0]) / (len(rows) - 1):.2f} s")
            for axis in ("RA", "DEC"):
                d = [r[1][f"DRIFT_{axis}"] for r in rows]
                a = [r[1][f"DRIFT_{axis}_S"] for r in rows]
                print(f"  {axis:3} error, our own RMS over the rows: {statistics.fmean(x * x for x in d) ** .5:.3f} px, "
                      f"{statistics.fmean(x * x for x in a) ** .5:.3f} arcsec, worst {max(map(abs, a)):.3f} arcsec; "
                      f"INDIGO says {rows[-1][1][f'RMSE_{axis}']:.3f} px, {rows[-1][1][f'RMSE_{axis}_S']:.3f} arcsec")
            await i.change(G, "AGENT_ABORT_PROCESS", {"ABORT": True})
            end = await i.until(lambda: i.state(G, "AGENT_START_PROCESS") != "Busy", 10, "the guiding to stop")
            print("stopped, process", i.state(G, "AGENT_START_PROCESS"))
            if args.csv:
                with open(args.csv, "w", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(("seconds",) + COLUMNS)
                    for t, r in rows:
                        w.writerow([round(t - rows[0][0], 2)] + [round(r[c], 4) for c in COLUMNS])
        for _, device, prop, st, text in i.messages:
            if "Guider" in (device or ""):
                print(f"message: {device} {prop or ''}: {st}: {text}")
    if args.wire:
        with open(args.wire, "w") as f:
            for t, d, text in log:
                f.write(f"{t - log[0][0]:9.3f} {d} {text}\n")


if __name__ == "__main__":
    asyncio.run(main())
