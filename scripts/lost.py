"""Used by lost.sh: watches the mount while the phone is unplugged."""
import asyncio
import subprocess
import sys
import time

from indigo import Indigo, Timeout
from mount import M


async def main():
    async with Indigo("watcher") as i:
        dec = lambda: i.get(M, "MOUNT_EQUATORIAL_COORDINATES", "DEC")
        moving = lambda: i.get(M, "MOUNT_MOTION_DEC", "NORTH")
        await i.until(moving, 10, "the finger on the key")
        await asyncio.sleep(1)
        subprocess.run(["docker", "network", "disconnect", sys.argv[1], "stargazer-lost-phone"], check=True)
        cut, at = time.monotonic(), dec()
        print(f"unplugged at DEC {at:.2f}, moving {moving()}")
        try:
            t = await i.until(lambda: not moving(), 170, "the end of the movement")
            print(f"the mount went on for {t - cut:.1f} s and {dec() - at:.2f} degrees")
        except Timeout:
            print(f"after 170 s it still moves, {dec() - at:.2f} degrees further on: stopped by hand")
            await i.change(M, "AGENT_ABORT_PROCESS", {"ABORT": True})
            await i.quiet()


asyncio.run(main())
