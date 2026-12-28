"""Used by token.sh: tries to command a server that protects the Mount Agent with a token."""
import asyncio

from indigo import Indigo, Timeout
from setup import setup

M = "Mount Agent"


async def attempt(i, what, device, name, items, seen, token=None):
    since = len(i.messages)
    await i.change(device, name, items, token=token)
    try:
        await i.until(seen, 3, what)
        result = "obeyed"
    except Timeout:
        result = "nothing happens"
    print(f"{what}: {result}; said {[m[4] for m in i.messages[since:]]}")


async def main():
    async with Indigo("stranger") as i:
        await i.quiet()
        print("without a token everything can be read:", len(i.props), "properties; is the token among them?",
              any("c0ffee" in str(p).lower() for p in i.props.values()))
        lat = lambda v: lambda: i.get(M, "GEOGRAPHIC_COORDINATES", "LATITUDE") == v
        await attempt(i, "no token", M, "GEOGRAPHIC_COORDINATES", {"LATITUDE": 46.0}, lat(46.0))
        await attempt(i, "wrong token", M, "GEOGRAPHIC_COORDINATES", {"LATITUDE": 46.0}, lat(46.0), token="1234")
        await attempt(i, "device token", M, "GEOGRAPHIC_COORDINATES", {"LATITUDE": 46.0}, lat(46.0), token="c0ffee")
        await attempt(i, "master token", M, "GEOGRAPHIC_COORDINATES", {"LATITUDE": 45.0}, lat(45.0), token="bada55")
        await i.change(M, "FILTER_MOUNT_LIST", {"Mount Simulator": True}, token="c0ffee")
        await i.until(lambda: i.get("Mount Simulator", "MOUNT_PARK"), 10, "the mount")
        await attempt(i, "no token, but straight to the mount, past the agent", "Mount Simulator", "MOUNT_PARK", {"UNPARKED": True},
                      lambda: i.get("Mount Simulator", "MOUNT_PARK", "UNPARKED") and i.state("Mount Simulator", "MOUNT_PARK") == "Ok")
        await attempt(i, "no token, unload a driver", "Server", "DRIVERS", {"indigo_agent_scripting": False},
                      lambda: ("Scripting Agent", "INFO") not in i.props)


asyncio.run(main())
