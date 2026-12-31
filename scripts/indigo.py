"""A small INDIGO client over WebSocket, for the scripts in this folder.

It keeps a mirror of what the server says, exactly as our web app will have to:
def* adds a property, set* changes it, deleteProperty removes it.
"""
import asyncio
import json
import os
import sys
import time

import aiohttp


def told(name):
    """Which telescope: from the environment, and without a default. A script that was started without it must not find one by itself and command it."""
    return os.environ.get(name) or sys.exit(f"{name} is not set: which telescope? See README.md, \"The scripts\".")


URL = told("INDIGO_URL")

PHONE = "scripts"


class Timeout(Exception):
    pass


class Indigo:
    def __init__(self, name="stargazer-step0", url=URL, log=None):
        self.name, self.url = name, url
        self.props = {}      # (device, property) -> {"state", "perm", "items": {name: item}, ...}
        self.messages = []   # (time, device, property, state, text)
        self.log = log       # list that gets (time, direction, text) of every frame
        self.listeners = []
        self.changed = asyncio.Event()

    async def __aenter__(self):
        self.http = aiohttp.ClientSession()
        try:
            self.ws = await self.http.ws_connect(self.url, max_msg_size=0)
        except BaseException:
            await self.http.close()
            raise
        self.t0 = time.monotonic()
        self.reader = asyncio.create_task(self._read())
        # For the keeper all of these scripts are one phone, and the pages that they open are the same one (app_browser.py).
        await self.change("Keeper", "PHONE", {"ID": PHONE})
        await self.send({"getProperties": {"version": 512, "client": self.name}})
        return self

    async def __aexit__(self, *_):
        await self.close()

    async def close(self):
        self.reader.cancel()
        await self.ws.close()
        await self.http.close()
        if self.reader.done() and not self.reader.cancelled():
            self.reader.result()  # an error in the reader must not pass in silence

    async def cut(self):
        """Goes away as a phone does: no closing handshake."""
        self.reader.cancel()
        self.ws._response.connection.transport.abort()
        await self.http.close()

    async def send(self, message):
        text = json.dumps(message, separators=(",", ":"))
        if self.log is not None:
            self.log.append((time.monotonic(), ">", text))
        await self.ws.send_str(text)
        return time.monotonic()

    async def _read(self):
        async for frame in self.ws:
            now = time.monotonic()
            if frame.type != aiohttp.WSMsgType.TEXT:
                continue
            if self.log is not None:
                self.log.append((now, "<", frame.data))
            message = json.loads(frame.data)
            if "message" in message:  # a text on its own: "name" is a severity or a property
                self.messages.append((now, message.get("device"), None, message.get("name"), message["message"]))
            else:
                for kind, body in message.items():
                    self._apply(now, kind, body)
            self.changed.set()

    def _apply(self, now, kind, body):
        device, name = body.get("device"), body.get("name")
        key = (device, name)
        if kind.startswith("def"):
            self.props[key] = {**body, "items": {i["name"]: dict(i) for i in body.get("items", [])}}
        elif kind.startswith("set") and key in self.props:
            prop = self.props[key]
            prop["state"] = body.get("state", prop.get("state"))
            for item in body.get("items", []):
                prop["items"].setdefault(item["name"], {}).update(item)
        elif kind == "deleteProperty":
            for k in [k for k in self.props if k[0] == device and name in (None, k[1])]:
                del self.props[k]
        if body.get("message"):
            self.messages.append((now, device, name, body.get("state"), body["message"]))
        for listener in self.listeners:
            listener(now, kind, body)

    # reading

    def get(self, device, name, item=None):
        prop = self.props.get((device, name))
        if prop is None or item is None:
            return prop
        return prop["items"].get(item, {}).get("value")

    def state(self, device, name):
        return (self.props.get((device, name)) or {}).get("state")

    async def until(self, condition, seconds, what="condition"):
        """Waits until condition() is true, returns the time at which it was seen."""
        end = time.monotonic() + seconds
        while not condition():
            self.changed.clear()
            left = end - time.monotonic()
            if left <= 0:
                raise Timeout(what)
            try:
                await asyncio.wait_for(self.changed.wait(), left)
            except asyncio.TimeoutError:
                raise Timeout(what) from None
        return time.monotonic()

    async def quiet(self, seconds=0.5, at_most=3):
        """Waits until nothing has arrived for a while, for example after connecting.

        A connected mount speaks every second, so there is an upper bound too.
        """
        end = time.monotonic() + at_most
        while time.monotonic() < end:
            self.changed.clear()
            try:
                await asyncio.wait_for(self.changed.wait(), seconds)
            except asyncio.TimeoutError:
                return

    # writing

    async def change(self, device, name, items, kind=None, token=None):
        first = next(iter(items.values()))
        kind = kind or ("Switch" if isinstance(first, bool) else "Text" if isinstance(first, str) else "Number")
        body = {"device": device, "name": name}
        if token:
            body["token"] = token
        body["items"] = [{"name": k, "value": v} for k, v in items.items()]
        return await self.send({f"new{kind}Vector": body})

    async def settle(self, device, name, seconds=20):
        """Waits for the answer to a change: Ok or Alert, after any Busy."""
        await self.until(lambda: self.state(device, name) in ("Ok", "Alert", "Idle"), seconds, f"{device}.{name}")
        return self.state(device, name)
