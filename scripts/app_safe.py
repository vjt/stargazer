#!/usr/bin/env python3
"""Our app on a page without https: there a phone gives no GPS, so "Usa il GPS" shows the way to the same app on https. The simulators do not
have that door (/https.json), so the browser answers in its place. On a page that the browser trusts, the GPS is asked for as ever."""
import asyncio
import json

import app_browser
from app_browser import NETWORK, Phone


async def main():
    async with Phone(NETWORK) as b:
        await b.call("Page.addScriptToEvaluateOnNewDocument", source="""(() => { const real = window.fetch;
            window.fetch = (url, o) => url === '/https.json' ? Promise.resolve(new Response(JSON.stringify({ names: ['telescope.example.org', '10.42.0.1'], ca: !location.hash }))) : real(url, o); })()""")
        trusted = app_browser.URL
        for hash, ways in (("", ["Scarica", "Apri la pagina protetta"]), ("#ours", ["Apri la pagina protetta"])):
            app_browser.URL = "http://gate:8080/app/?" + hash.strip("#") + hash
            await b.go(0)
            assert not await b.js("isSecureContext")
            await b.press("Altro")
            await b.press("Usa il GPS", "#page")
            found = await b.js("[...document.querySelectorAll('#sheet button')].map(e => e.innerText.trim())")
            assert found == ways, found
            fits = await b.js("(() => { const e = document.querySelector('#sheet .rows'); return [e.scrollHeight, e.clientHeight]; })()")
            await b.picture("app-8" + ("1-safe-own" if len(ways) > 1 else "2-safe-ours"))
            print(json.dumps(found, ensure_ascii=False), "height", fits)

        app_browser.URL = trusted
        await b.go(0)
        await b.press("Altro")
        await b.press("Usa il GPS", "#page")
        words = await b.words()
        assert "protetta" not in words, words
        print("on a page that is trusted:", words[:120])
        print("good")


asyncio.run(main())
