# Running notes

Newest at the bottom. What is finished moves to `docs/app.md` and leaves here.

## Step 1: done on 28 December 2026
How and why is in `docs/app.md`.

## Step 2: done on 28 December 2026
Guiding and pictures. How and why is in `docs/app.md`.

## Not proved
Step 1:
- The light of the phone's own status bar (iOS draws it, not us), frames for each second and battery on the owner's iPhone.
- That a refused order is always told apart from a lost one: INDIGO says the same nothing for both.
- Seen, not cured: a tap on the name of a constellation chooses the constellation, and the card offers "Vai" to its middle.

Step 2, all of it on simulators and in Chromium without a graphics chip:
- Any true camera. The simulated ones answer at once, give square pictures and always have stars. A DSLR (the owner's 6D) goes through gphoto2 or its own driver: whether it gives a preview of its
  raw files, how long that takes, whether the exposure must be one of its own list. The page takes any number of seconds.
- A true mount. The simulated star moves at once when a pulse comes: no backlash, no wind, and its worm is a clean curve. Whether 0.5 and 10 are right for his, only a night says.
- A calibration carried to another place, and over the meridian. The StarGO does not have to say on which side of the pier it is: then the calibration is wrong after a flip, and nobody warns.
- Guide and pictures on the iPhone: STOP while another finger scrolls (measured in Chromium only), `createImageBitmap` with a size and a worker that is a module (Safari 15 has both, READ), the memory
  for a picture of 20 million points.
- How far the stars moved, on true pictures: clouds, a satellite, a bright nebula, a field that turns. It is made to say "non so di quanto" when the stars do not agree.
- The graph after a whole night: the log is then one or two megabytes, read again each time the phone comes back.
- Two phones at once on the guiding page: both draw, either can start and stop.
- The card can say "Foto interrotte: fatte 8 di 9" of a whole series, when another main camera is chosen after it: the counts are INDIGO's, the state of the last file is the camera's.
- A guide camera that goes away and comes back was a simulated one that was disconnected, not a cable that was pulled.
- The alarm for what sinks, with a phone that sleeps: there is none.
- Dithering on a true sensor: that the sum of the pictures is better for it, and how strong the pattern of the 6D is against the noise of one picture (`PATTERN` in `dither.js` is a guess). A few dark pictures would say.
- Dithering with a true mount: backlash and wind can make the star stand still later than on the simulator, where the main camera does not even see it: its picture is always the same. How far its stars move is worked out from the two focal lengths.
- The end after this picture with a Canon: that its file is there before INDIGO comes to the pause.

## To decide (from step 1, still open)
- The refusals live only in the page. Another client, or INDIGO's own pages, can send the telescope into the ground or the Sun. `app/guard.js` is ready for a program next to INDIGO.
- They judge the target at the moment of the order. The way there can pass near the Sun by day. An object that is followed goes down in the end: the page says when, and nobody stops it.
- The clock is only compared. INDIGO's machine without internet (a Raspberry in a field) starts with a wrong one, and INDIGO as we run it cannot be given the phone's time
  (`docs/protocol.md`, "Time"): it needs a clock chip, or somebody on that machine who sets it.
- After a park the agent drops orders for a moment (`AGENT_START_PROCESS` still Busy when `MOUNT_PARK` is already Ok).
- There is still no password: who is on the same network commands the telescope.

## To decide (from step 2)
- **A small program next to INDIGO**, or not. In it would belong: the refusals; stopping what sinks to the lowest height, and what comes near the Sun on the way; an end to a movement by hand when the phone
  vanishes; the choice of the devices after a restart; the clock; how far the stars moved in every picture, from the full files.
- The focal lengths of his telescope and of the guide scope must be typed once: without them the graph has no arc seconds and the verdict no measure.
