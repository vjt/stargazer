#!/usr/bin/env python3
"""The clock of the telescope jumps by hours while the mount follows a star: it still stops at the right moment, and the brake alone too.

The clock is a false one, for INDIGO and for the keeper (compose.clock.yaml says how to start them). It looks past the keeper: compose.straight.yaml.
usage: PROJECT=stargazer clock.py
"""
import asyncio
import subprocess
import time

from brake import count, follows, why
from keeper import BOX, K, M, Phone, docker, eyes, setup

FILE = "/home/indigo/clock"
shift = [0]


def jump(hours):
    shift[0] += hours
    subprocess.run(["docker", "exec", BOX.format("indigo"), "sh", "-c", f"echo '{shift[0] * 3600:+.0f}' > {FILE}.new; mv {FILE}.new {FILE}"], check=True)


async def main():
    jump(0)
    for hours in (3, -3):
        async with Phone("a") as p:
            await p.change(K, "COMMAND", {"TAKE": True})
            await setup(p)
            await p.give("LIMITS", {"LOWEST": 15}, K)
            await p.give("MOUNT_PARK", {"UNPARKED": True})
            await p.until(lambda: p.get(M, "MOUNT_PARK", "UNPARKED") and p.state(M, "MOUNT_PARK") == "Ok", 10, "the way out of the park")
            await p.arrive(1 if hours > 0 else 4, 45)  # it sinks, before the jump and after it
            assert follows(p)
            before, height = p.lst, p.height()
            jump(hours)
            await asyncio.sleep(2.5)
            turned = (p.lst - before + 12) % 24 - 12
            print(f"the clock jumps by {hours:+d} h, the sidereal time by {turned:+.2f} h: height {height:.1f} becomes {p.height():.1f}, follows {follows(p)}")
            assert abs(turned - hours) < 0.1 and follows(p)
            # Now a lowest height just under it, by the new clock.
            began = await p.give("LIMITS", {"LOWEST": p.height() - 0.05}, K)
            await p.until(lambda: not follows(p), 60, "the keeper")
            print(f"  the lowest height just under it: stopped after {time.monotonic() - began:.1f} s, {p.no('STOPPED')['why']}")
            assert p.no("STOPPED")["why"] == "low"
            await asyncio.sleep(1)  # the agent is still ending it
            # The keeper dies, and the clock jumps back.
            await p.give("LIMITS", {"LOWEST": 15}, K)
            await p.arrive(1, 45)
            assert follows(p)
            n, began = count(p), time.monotonic()
        docker("kill", "keeper")
        jump(-hours)
        q, _ = await eyes()
        await q.until(lambda: count(q) > n and why(q) == "unwatched", 60, "the brake")
        print(f"  the keeper is dead, the clock jumps back: stopped by the brake after {time.monotonic() - began:.1f} s")
        await q.until(lambda: not follows(q), 1, "the following to end")
        await q.close()
        docker("start", "keeper")
        await asyncio.sleep(1.5)
    async with Phone("a") as p:
        await p.give("LIMITS", {"LOWEST": 15}, K)
        await asyncio.sleep(0.2)
    print("all right")


if __name__ == "__main__":
    asyncio.run(main())
