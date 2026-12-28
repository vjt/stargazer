#!/usr/bin/env python3
"""Two clients at once: what the second one sees, and who can command.
"""
import asyncio

from guide import G
from indigo import Indigo
from mount import M, STARS, Track, goto, slew_to
from sequence import I
from setup import setup


async def main():
    async with Indigo("phone-a") as a, Indigo("phone-b") as b:
        await setup(a)
        await b.quiet()
        await slew_to(a, *STARS["Capella"])
        track_a, track_b = Track(a), Track(b)

        sent = await goto(a, STARS["Capella"][0], -20.0)
        seen = await b.until(lambda: b.state(M, "MOUNT_EQUATORIAL_COORDINATES") == "Busy", 5, "b sees the slew")
        print(f"A orders a slew: B sees it after {(seen - sent) * 1000:.0f} ms")
        await asyncio.sleep(2)
        sent = await b.change(M, "AGENT_ABORT_PROCESS", {"ABORT": True})
        seen = await a.until(lambda: a.state(M, "MOUNT_EQUATORIAL_COORDINATES") != "Busy", 5, "a sees the stop")
        print(f"B stops it: A sees it after {(seen - sent) * 1000:.0f} ms, state {a.state(M, 'MOUNT_EQUATORIAL_COORDINATES')}")
        same = {(round(p[1], 6), round(p[2], 6)) for p in track_a.points} ^ {(round(p[1], 6), round(p[2], 6)) for p in track_b.points}
        print(f"positions: A {len(track_a.points)}, B {len(track_b.points)}, seen by one only {len(same)}")

        # both order at the same moment: who wins, and does anybody get told?
        ma, mb = len(a.messages), len(b.messages)
        await asyncio.gather(goto(a, STARS["Capella"][0], 60.0), goto(b, STARS["Capella"][0], 20.0))
        await a.until(lambda: a.state(M, "AGENT_START_PROCESS") == "Busy", 5, "a slew")
        await a.until(lambda: a.state(M, "AGENT_START_PROCESS") != "Busy", 60, "its end")
        print(f"A orders DEC 60 and B orders DEC 20 together: the mount is at DEC {a.get(M, 'MOUNT_EQUATORIAL_COORDINATES', 'DEC'):.2f}, "
              f"process {a.state(M, 'AGENT_START_PROCESS')}")
        print("  told to A:", [m[4] for m in a.messages[ma:]], "\n  told to B:", [m[4] for m in b.messages[mb:]])

        # a goto over a goto
        await goto(a, STARS["Capella"][0], -20.0)
        await asyncio.sleep(1.5)
        mb = len(b.messages)
        await goto(b, STARS["Capella"][0], 80.0)
        await a.until(lambda: a.state(M, "AGENT_START_PROCESS") != "Busy", 60, "the end")
        print(f"B orders DEC 80 while A's slew to DEC -20 runs: the mount ends at DEC {a.get(M, 'MOUNT_EQUATORIAL_COORDINATES', 'DEC'):.2f}, "
              f"told to B: {[m[4] for m in b.messages[mb:]]}")

        diff = []
        await asyncio.sleep(1)
        for key in set(a.props) | set(b.props):
            pa, pb = a.props.get(key), b.props.get(key)
            if not pa or not pb or set(pa["items"]) != set(pb["items"]):
                diff.append(key)
        print(f"properties: A {len(a.props)}, B {len(b.props)}, different {sorted(diff)}")
        for name in ("SESSION_FEATURES",):
            print(f"Server.{name} seen by B:", {k: v.get("value") for k, v in (b.get("Server", name) or {"items": {}})["items"].items()})
        print("things any client can order on the server:", sorted(n for d, n in b.props if d == "Server" and b.props[(d, n)].get("perm") != "ro"))


if __name__ == "__main__":
    asyncio.run(main())
