#!/usr/bin/env python3
"""INDIGO's worker process dies in the middle of a slew. Who notices, and what is left?"""
import asyncio
import subprocess
import time

from indigo import Indigo, told
from mount import M, STARS, goto, slew_to
from setup import setup

KILL = r'''for p in /proc/[0-9]*; do
    [ "$(cat $p/comm 2>/dev/null)" = indigo_worker ] && kill -SEGV ${p#/proc/} && echo "killed ${p#/proc/}"
done'''


async def main():
    i = await Indigo("crash").__aenter__()
    await setup(i)
    await slew_to(i, *STARS["Capella"])
    await goto(i, STARS["Capella"][0], -20.0)
    await asyncio.sleep(1)
    print(subprocess.run(["docker", "exec", told("PROJECT") + "-indigo-1", "sh", "-c", KILL], capture_output=True, text=True).stdout.strip())
    start = time.monotonic()
    while not i.reader.done():
        await asyncio.sleep(0.01)
    print(f"the client sees the connection closed after {time.monotonic() - start:.2f} s")
    await i.http.close()
    while True:
        try:
            async with Indigo("crash") as b:
                await b.until(lambda: b.get(M, "FILTER_MOUNT_LIST"), 5, "the mount agent")
                print(f"INDIGO is back after {time.monotonic() - start:.1f} s, mount chosen: {b.get(M, 'FILTER_MOUNT_LIST', 'Mount Simulator')}")
                return
        except Exception:
            await asyncio.sleep(0.1)


asyncio.run(main())
