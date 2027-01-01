# What INDIGO does, and what it does not

INDIGO 3.0-12 (package `indigo3`, arm64) with simulated mount, cameras and guider, in a container on a Raspberry Pi 5, 27 December 2026.
**MEASURED** means seen here, with the script named. **READ** means found in the source, in the package or in INDIGO's documents, and not tried.
A simulator is not a mount: it has no inertia, no cable, no wind. Times to stop, errors in arc seconds and limits must be measured again on the real one.

## What changes in the design

1. **"We do not need a server program of our own" is wrong.** INDIGO moves the telescope wherever it is told: under the horizon, to the Sun (7). It has no
   password that counts (6), drops orders without saying so (6), forgets the chosen devices when it restarts (1), and does not notice for a long time
   that a phone has vanished with a finger on an arrow (5). Rules 2 and 3 of the design ("limits on the server", "never near the Sun") need a small
   program of ours between nginx and INDIGO. It passes the messages on, and:
   - checks every order that moves the mount (altitude, Sun) and watches the position while it moves; when something is wrong it sends STOP, not park;
   - keeps a dead-man's switch: a movement by hand lives only while the phone repeats "still pressed";
   - lets one phone command and the others look, and answers when INDIGO is silent;
   - passes only the orders that the app needs: no loading of drivers, no scripts, no deleting of files, no restart;
   - after a restart loads the saved choice of devices, and sets the clock (see 2).

   This program is there now: [keeper.md](keeper.md).
2. **"The first night with INDIGO's own pages, without a line of ours" is not safe for the mount page.** On our test browser its STOP did not get through
   during a slew (8). For that night: someone within reach of the power switch, and the hand controller connected.
3. **The hour angle limit cannot be used as it is**: on the simulator it stops every goto that starts from park (7).
4. **The integral part of the guider is worth switching on, but it is not a cure for "it always drifted"** (3). See the section on drift for what is.
5. **INDIGO's packages are not signed** (last section). On the EAGLE CORE this needs a decision of the owner.

## 1. Start and restart

- MEASURED: the container starts with its 7 modules (two simulators; agents for mount, guider, imager, configuration, scripts) and answers in less than a second.
  `docker restart` takes 0.4 s, and INDIGO answers 0.2 s after that. (`restart.py`)
- MEASURED: **it does not come back the same.** The settings of the agents are there (site, limits, integral part, log, sequence); the choice of the devices, their
  connections and the links between the agents are gone: 379 properties before, 182 after.
- MEASURED: one message to the Configuration Agent brings everything back in 1.5 s, if the choice was saved before (`config.py`). READ: INDIGO has no way to do it by itself.
- MEASURED: when the worker process dies in the middle of a slew, the clients lose the connection within 0.1 s and INDIGO is back after 2.4 s, with no mount chosen (`crash.py`).
- **A mount goes on without INDIGO.** MEASURED on the simulated StarGO, INDIGO killed: a goto goes to its end and then follows the stars, following goes on, an arrow turns the axis for as long as we looked. Nothing in INDIGO tells the mount to stop when its server ends. Ours does ([keeper.md](keeper.md)).
- **The first guiding after a goto can fail at once**, "Calibration failed" 5 ms after its start. The guider allows the mount's agent to abort it (`ABORT_RELATED_PROCESS.GUIDER`), and takes that back only after it has said that it has ended. A goto or a park in those milliseconds makes the mount's agent clear the star
  and abort the guider; when the abort comes while the star is cleared it stays `Busy`, and the next process takes it for its own. MEASURED on the simulators: 3 of 4 times that a script parked the mount right after the end of a calibration, and none of 3 when it waited for that switch first. So our page waits for it before it sends the mount away.
- **INDIGO can lose the last word about a property. Ours does not.** The cause, READ in `indigo_bus.c`: `indigo_update_property` looks for what differs from the word before, tells the clients one after the other, and only afterwards keeps the values as told (`clear_previous_state()`).
  A driver writes to its property without INDIGO's lock. So what it writes while the clients are being told counts as told, and the update that would say it finds nothing new. MEASURED (`last_word.py`): "off" twice for an axis of the simulated mount, up to 8 ms apart: in 21 of 1489 pairs, and with eight more clients
  that listen in 33 of 883, the mount's agent went on saying `Busy` of a mount that stood still, for ever, and took no other order. NOT MEASURED: how often on a true mount.
  The same with a check that writes in the middle of the telling (`docker/drivers/last_word.c`): INDIGO's library loses it each time, for texts, numbers, switches, lights and states alike.
  The cure is in the library (`docker/drivers/libindigo.patch`): what counts as told is taken **before** telling, the state as well as the values, so that what is written in between differs from it and goes out with the next update. And an item that a driver marks for the next update keeps its mark while the one before is told. MEASURED with it:
  0 of 6611 pairs, 0 of 2454 with the eight, and the check hears all five; the library is not built when it does not. Before, our brake compared the two once a second and said again what was lost; that is gone.
  What the cure does not cover: one message can still hold a value from before and one from after (the next update puts it right); a long text that a driver replaces while it is told can be read after it was freed; and a driver that changes something and never calls for an update is not heard, as before.
- Memory, MEASURED: 60 to 70 MB after the start, 90 to 170 MB at work; nginx 4 to 7 MB. Processor: about 10% of one core while guiding.
- **The memory grows during a sequence** (`long.py`): 87 MB at the start, 172 MB after 13 minutes, 148 pictures and 577 guide frames; 254 MB was the most we saw, after an hour of all the tests. We read INDIGO's memory to see why: nothing
  is kept that should not be (63 MB in use), the rest is holes between the pieces. Six minutes of guiding alone did not add anything. A real night has fewer pictures (240 of 120 s in 8 hours) but
  larger ones. On a board with 1 GB this must be watched for a whole night in step 3, with a limit in the service file.

## 2. The mount

All MEASURED on the simulator, `mount.py` and `stop_races.py`.

| What | Result |
|---|---|
| goto Capella | 9.8 s, 51 positions on the way, arrives exactly; altitude 86.5 degrees, our own sum says 86.8 (we did not correct for precession) |
| track for 20 s | RA does not move, the altitude does |
| **STOP during a slew, `AGENT_ABORT_PROCESS`** | the answer after **3 ms** (3 to 4, five times), and no movement after it |
| STOP with `MOUNT_ABORT_MOTION` | 3 to 28 ms, but see below |
| park | 10.4 s, tracking goes off |

- The simulated mount stops at once, without a ramp. So 3 ms is the time of the software; a real mount adds its own braking.
- STOP at bad moments (together with the goto, in a slew ordered past the agent, in a movement by hand, during a park) worked 8 times out of 8.
- **`MOUNT_ABORT_MOTION` during a park leaves the agent busy for more than three minutes**, and every goto in that time is dropped in silence. `AGENT_ABORT_PROCESS` does not
  have this fault, and frees an agent that is stuck this way.
- After STOP tracking stays on.
- **A STOP some milliseconds after an order can be lost.** MEASURED, 14 times of 40: the agent sets its process to `Busy`, and gives the mount its order from another thread after that. An `AGENT_ABORT_PROCESS` between the two ends the process, and the mount goes on to its target.
  And an order for a property that is still `Busy` is dropped without a word: `MOUNT_TRACKING` off right after on, or an abort while the one before is at work. During a parking "following off" is refused, and after an abort of it the mount follows. Eight good tries out of eight, above, did not see it. Our brake stops the mount again when it moves after a STOP ([keeper.md](keeper.md)).
- **Setting the time was not proved**: the simulated mount has no clock property, and INDIGO as we run it takes no message for its own (`protocol.md`, "Time"). It uses the clock of the machine. Without internet
  the EAGLE CORE may start with a wrong one, and then every altitude and hour angle is wrong. Something of ours must take the time from the phone.

## 3. The guider

MEASURED, `guide.py`: 41 stars found, the first one taken; calibration 123 s in four directions; then 120 s of guiding, 93 frames, one every 1.3 s.

| | RMS | worst |
|---|---|---|
| RA | 0.69" (0.057 px) | 1.56" |
| DEC | 0.40" (0.033 px) | 0.89" |

The numbers of the graph come with every frame, and our own RMS is the same as INDIGO's. A new goto clears the chosen star; the calibration stays.

### Hot points taken for stars

On the first evening with the true guide camera (QHY5L-II-M, a tube of 430 mm, gain 8 of 60) no star was in focus, and INDIGO's guider took hot points for stars and began to calibrate with them.

- **The pictures.** MEASURED, raw ones of 8 bits: a flat sky of 16 at 1 s, 19 at 2 s, 24 at 5 s, from the middle to the corners within 0.3; the noise of single points 0.73, 1.01 and 1.33. At 5 s 175 points are more than 12 above the sky,
  up to 255. Each of them is alone: its neighbours are sky.
- **INDIGO has a rule against them, and a dark sky of 8 bits switches it off.** READ in `indigo_find_stars_precise_threshold`: of the eight neighbours of a star six must be 5 times the noise above the sky. The noise is the middle
  value of how far the points of a cell differ from its sky. When more than half of them are the same number, that is 0, and then one step above the sky is enough for a neighbour, and the noise does that by itself.
  MEASURED with INDIGO's own library and made pictures (`docker/drivers/dark_sky.c`): with 200 weak hot points in such a sky it finds 28 stars; without hot points none. At 2 s and 5 s, or with three times the gain, the noise is more than one step, and it finds none.
- **The cure is in the library** (`docker/drivers/libindigo.patch`): numbers without a fraction cannot show a noise under half a step, so it is never taken for less. The same pictures then give the one true star, also one whose highest point is
  16 above a sky of 16, and nothing where there is none. So INDIGO is right also when it looks for a star by itself after one that was lost. NOT PROVED on the true camera.
- **A dark is not needed for this.** READ: the guider can take away a dark of its own (`CAPTURE_DARK`, then `SUBTRACT_DARK` or `USE_DARK_DEFECT_MAP`), one for each exposure, with the cap on; and with that switched on it refuses to start
  at an exposure that has none.
- **`PREVIEW` of the guider only takes pictures**: it looks for no star (READ). Until somebody ends it every other order to the guider is refused. Exposure and gain can be changed meanwhile (MEASURED on the simulator).

### Against drift

The guiding built into the EAGLE CORE "always drifted", so this is what INDIGO's guider will be judged on.

The controller is proportional and integral, and **the integral part is off by default**: its gain is 0.5, but `STACK` is 1, and with 1 the gain does nothing (READ in the code, and it
agrees with what follows). The settings are in `protocol.md`.

MEASURED, `drift.py`. The simulated guide camera can make both a steady drift (a wrong polar alignment) and a periodic one (the worm). Two minutes each, off and on in turns, twice. "On" is
`STACK` 10, gain 0.5. Arc seconds:

| Error put in | Guiding | RA RMS | RA mean | DEC RMS | DEC mean |
|---|---|---|---|---|---|
| polar alignment wrong by 5 + 5 degrees | none, 20 s | 13.94 | (goes away) | 12.64 | (goes away) |
| | integral off | 2.30, 2.27 | +2.19, +2.17 | 1.93, 1.99 | +1.80, +1.86 |
| | **integral on** | **1.32, 1.33** | +1.17, +1.14 | **1.16, 1.18** | +0.99, +1.01 |
| worm, 1.5 px in 120 s | none, 20 s | 10.64 | (goes away) | 0.49 | +0.37 |
| | integral off | 1.34, 1.32 | +0.01 | 0.49, 0.43 | 0.00 |
| | **integral on** | **0.86, 0.84** | +0.01 | 0.50, 0.53 | -0.01 |

- With the integral part the error is about **40% smaller** in both cases. DEC has no worm, and there it does nothing, or a little harm.
- With a steady drift the star sits at a constant distance from its place. The integral part makes that distance smaller; **it does not bring it to zero**. READ in the code: it is the average of the last
  `STACK` errors, not a sum that grows until the error is gone. The simulated error is far larger than a real one, on purpose; with a real one the distance is smaller in proportion.
- That camera needs `IMAGE_AGE` 0 to make a steady drift. As it comes it makes one jump a minute.
- 5 px of worm instead of 1.5 was too much for any controller: the pulses hit their limit of 1 s (`MAX_PULSE`), and the RMS was 11". A mount that needs long pulses shows it this way.

**What this means for the complaint.** Our reasoning, not a measurement: guiding without an integral part leaves the star a little out of place, but always by the same amount. It does not make it go away. So if the
pictures of the EAGLE CORE drifted from one to the next, the likelier causes are others: the guide scope bends differently from the main tube; the field turns around the guide star because the polar alignment is wrong; the
calibration was wrong or old; pulses were lost. **The graph of the guider cannot show the first two**: it only sees the guide star, and that stays in its place. The app should compare the pictures of the main
camera with each other, and offer the polar alignment. Before writing any of it, one look at an old series of pictures (do the stars go away in a line, or turn around a point?) would say which.

**The guiding log.** MEASURED: INDIGO writes one by itself, but it is off by default. One CSV file for each start, a line for each frame, on the server; the one being written is at `GET /guiding`. The switch stays on
after a restart. Format in `protocol.md`. Our app only has to switch it on.

## 4. A sequence

MEASURED, `sequence.py`: 3 exposures of 5 s in 16.2 s; three FITS files on the server; a JPEG preview (1600 by 1200, 800 kB) offered 0.2 s after the end of the exposure and fetched
in 4 to 9 ms on this machine. It was seen in a browser: [imager-working-bottom.jpg](screenshots/imager-working-bottom.jpg). 800 kB for each picture is a lot for a slow
WiFi; the quality can be set: 90 (as it comes) gives 800 kB, 60 gives 308 kB, 30 gives 154 kB.

## 5. The phone goes away

MEASURED:

- **The sequence and the guiding go on** (`away.py`). Cut at picture 3 of 20; 30 s later picture 6 and 23 more guide frames, with the same error.
- **The whole state is there on return**: 377 properties before and after. The past of the graph is in the guiding log, if it is on. Messages for people are lost.
- A phone asleep for 90 s does not disturb another one: 179 orders, the slowest answered in 10 ms.
- **A client that stops reading can hold up everybody** (`frozen.py`). INDIGO writes to its clients one after the other and waits up to 5 s for each. In a test made to be bad
  another client waited 10 s. With the short `send_timeout` of our gate: 0.16 s in the same test, 4.6 s in a slower one. STOP sent during it was obeyed in 0.1 s.
- **Finger on an arrow and the phone is lost** (`lost.sh`):

| How it is lost | The mount goes on for |
|---|---|
| page closed, browser killed | about 0.5 s: INDIGO sees the end of the connection and stops the movement |
| WiFi gone, straight to INDIGO | 20 s |
| WiFi gone, behind a plain nginx | **88 s, 26 degrees** at the "find" speed |
| WiFi gone, behind our gate (`tcp_retries2` = 3) | 7 s, 2 degrees (three times) |

  Seven seconds are too many with a tube near the tripod: a real StarGO at its full speed made 12.6 degrees with the finger down for 3.4 s. So there is a brake of ours beside INDIGO (`drivers/aux_brake`, see `app.md`): 0.6 to 0.7 s, on the simulators.

  On the EAGLE CORE, with the mount connected and standing still: the connection of a phone out of reach was given up after 135 s with Linux's own setting, after 4.0 and 7.3 s with `tcp_retries2` = 3. The package brings this setting
  (`sysctl.d/60-stargazer.conf`); it counts for all the connections of the machine, because nginx has none of its own.

## 6. Two phones, and who may command

MEASURED, `two.py`, `origin.sh`, `token.sh`:

- Both see everything, 5 to 8 ms after it happens, and **both can command**. Nothing says who did what.
- Two gotos together: the mount goes to the target of the second. A goto during a goto is **dropped in silence**: the second phone is told nothing.
- **There is no password.** Who reaches the port can also load and unload drivers, run scripts, restart INDIGO and delete pictures.
- **Any web page could command it.** INDIGO accepts a WebSocket from a page of any site, so a browser on the home network is enough. Our gate refuses it (403).
- There are tokens, off by default. A protected agent refuses orders without the token, but everything can be read, and the mount itself still obeys to whom goes past its agent.
  READ: INDIGO's document says that they are "not meant to be security features".

## 7. Limits

MEASURED, `limits.py`:

| Order | What INDIGO does |
|---|---|
| goto 15 degrees under the horizon, and 25 | goes |
| **goto the Sun** | **goes** |
| tracking past the hour angle limit | parks by itself (7 s), says "Hour angle tracking limit reached" |
| goto past the hour angle limit | starts, then parks |
| time limit reached | parks by itself |

- **Nothing guards a goto** against altitude, horizon or Sun: no such setting in the running mount and its agent, nor in their source.
  READ: the Planner and Scheduler agents know a lowest altitude and the height of the Sun, but only to choose when to run their own tasks. A goto from the app does not pass through them.
- The two limits that it has act **after** the mount has got there. Nothing is refused before.
- **With the hour angle limit on, no goto from park works**: 7 out of 7 failed, legal ones too, with limits of 0.9, 3 and 8 hours. The check runs during the slew as well, and the parked position is
  beyond the limit. The real mount may park elsewhere, but the check is the same.
- The time limit is in the local time of the machine.
- READ: when a limit acts, it also stops the imager and the guider.

## 8. INDIGO's own pages on a phone

Pictures in [screenshots](screenshots), 390 by 844. They were taken with a
browser of our own, in a container (`pages.py`, `pages_live.py`, `fingers.py`). It imitates a phone: size, touch, the name of an iPhone. It is Chromium, not Safari.

All nine fit the width; nothing is cut off at the side. The buttons are 40 points high, a little under the 44 that Apple asks for. Buttons have only a drawing on them, no words.

| Page | With a finger | Notes |
|---|---|---|
| mount | **not for STOP** | search by name works ("Vega"), arrows and map too; see below |
| guider | yes | the picture and the graph are at the bottom, under 1200 points of settings; the histogram covers half of both; two texts run out of their box |
| imager | yes | the clearest one; the preview arrives and fits |
| server manager | yes | loads and unloads drivers: not for every evening |
| control panel | yes, slowly | everything there is, as a tree; 3700 points long, closed |
| planner, script | opens | not used; the script page needs a keyboard |
| astrometry | not seen | its agent needs `astrometry.net` and `curl`, which our container does not have |
| scheduler | opens | not used |

- **The STOP of the mount page is late during a slew.** MEASURED: the page draws its sky map again at every position, five times a second, and our browser cannot keep up. The page hangs for longer and longer, up to 4 s. The
  finger on STOP was obeyed after 3.9, 4.7 and 6.0 s, and twice too late: the slew had ended by itself. Without the map, the same finger stops the mount in 0.1 s. (Our simulated finger is three messages in the queue of the page; a true one
  waits a little less.) This browser draws without a graphics chip, on 2 CPUs of a Raspberry; a real phone is faster, and must be tried. But the lesson holds for our app, whose sky is heavier: **STOP must not wait for the sky to be drawn.**
- **An arrow can be covered.** MEASURED: after "left", its hint ("Move west") stays for a while on top of the arrow "right", and a finger there does nothing. In `fingers.py` it happens every time,
  one second after the first tap; in another test with the same pauses it never did, and we did not look for what decides it.
- What the pages do well, and we should copy: the arrow stops when the finger goes up, when the system takes the touch away, and when the page is hidden (the last two READ).
- MEASURED: **opening a page changes the server for everybody.** `planner.html` and `scheduler.html` load their agents by themselves (one shuts out the other), and `astrometry.html` tried eight times in a second.
- The menu button shows no drawing in our browser, but it works. Not looked into.

## Without internet

- MEASURED: everything above ran in a container with no way out. From inside, an address on the internet, the router, this host and its bridge cannot be reached; the gate can (`closed.sh`).
- `internal: true` of Docker was not enough: a container on such a network still reached the ports of this host (22, 443) by the address of the bridge. It took `inhibit_ipv4` to close it.
- INDIGO asked for nothing, and READ: the parts that we load have no code that downloads. Its pages bring their own scripts and star catalogue.
- READ: the only download is the index of the plate solver, on request, once (table in `protocol.md`).

## Polar alignment

The app has its own, with a PoleMaster (`docs/app.md`, "The axis to the pole"), because INDIGO's wants a field away from the pole and an index of hundreds of megabytes. What follows is INDIGO's.

READ, not tried; the messages are in `protocol.md`. The `Platesolver Agent`, which is in the package that we have, takes three pictures at three hour angles through the main or the guide camera,
solves them and says how far to turn the two knobs, in degrees; after each turn it takes one more picture. It wants a field away from the pole and the zenith.

- It works without internet once the index is there. The Canon needs the index of 1 or 2 degrees (538 or 358 MB), depending on the focal length, which we do not know. A guide camera with a short
  guide scope sees more sky and may need less.
- The index is mapped into memory. The two largest (911 and 1216 MB) are doubtful on a 32-bit board with little memory.
- It takes pictures, so it needs a dark sky and a camera that works. It is not a replacement for a rough alignment first (5 degrees).

## The packages are not signed

The brief asked for "INDIGO's own signed repository". **There is none.**

- MEASURED: the repository has no signature (`InRelease` and `Release.gpg` do not exist). READ: its settings switch signing off, the instructions tell users to write `[trusted=yes]`,
  the commits and the tag are not signed, and no key is published.
- In plain words: nobody promises that the file is the one its authors made. HTTPS says that it comes from their site; if someone takes over their account, every telescope that updates gets
  what he put there.
- What we did: one version, fetched over HTTPS, its SHA-256 written in the Dockerfile (`9e1aa75a...c996d71`). The same file from the history of their repository on GitHub has the same hash. That proves that
  it has not changed since then. It does not prove who built it, because both come from the same account. Its installation scripts are not run.
- Here a bad package would be shut in a container without network. **On the EAGLE CORE it would not be**: it runs outside a container, with the USB ports, on the home network.

READ, what the package does when it is installed the normal way: creates a user `indigo` in the groups `dialout` and `plugdev`; installs a small service that runs as root at every start (USB memory);
installs 54 files of USB rules, with 109 rules that open a device to every user of the machine, and one maker's rules that run a loader as root when a camera is plugged in; starts a server that listens
on every network with no option to restrict it, announces itself, and has no confinement at all.

**Proposal for the EAGLE CORE**, to be approved before step 3:

1. We keep our own copy of the one `.deb` that we tested, with its hash, signed with a key of ours. The EAGLE CORE installs only that. Their repository is never added to the system.
2. We unpack it without its installation scripts, and take only the USB rules and the drivers of the devices that he owns, after reading them.
3. A service file of ours: its own user, only the devices it needs, no new privileges, the system read-only, no address except the machine itself (`IPAddressDeny=any`, `IPAddressAllow=localhost`), a limit on memory.
4. Port 7624 closed from outside, by the firewall too. Only our nginx and our program talk to INDIGO.
5. The Scripting Agent is not loaded: it lets whoever reaches the port run scripts inside INDIGO. (It is loaded here. The orders in `protocol.md` do not go through it, but we did not repeat the tests without it.)
6. A new version is a decision: fetch, compare, run these scripts against the simulators, then sign.

What is left: we still run a program that we did not build. The step beyond is to build it from the source at a fixed commit, which moves the trust from their package to their source. Some camera drivers contain closed libraries of the makers in any case (READ).

**The library is built here already** (`docker/drivers`), at the commit of the package, because it needs a patch (section 1, the last word). The server and the agents are still theirs. Can it be changed alone? MEASURED, against the library in the package, for both processors:

- the same 1708 symbols can be seen from outside, and it needs the same libraries; the compiler is the same (gcc 12.2, Debian 12);
- with the information for debuggers of both, `abidiff` finds no difference on arm64, and one on armhf: a field inside `pthread_cond_t` of the C library, of the same size;
- the patch makes one byte of two structures an `unsigned char` that was a `bool`. It stays where it was, and only the library writes a 2 into it.

It takes four minutes, once, on a Raspberry Pi 5. On arm64 all the tests of the keeper, the brake and the page ran with it. NOT MEASURED: the one for armhf. It was compiled and compared, but this machine cannot run it, not even in an emulator (its pages of memory have 16 kB); `packaging/test.sh` does it in the CI.

**On armhf the drivers must come from Debian 12 too.** READ: from Debian 13 on, `time_t` has 64 bits on armhf, and in INDIGO's package it has 32. A function of the library that gets a `time_t` finds its other arguments in the wrong place when a driver of Debian 13 calls it. Ours were compiled there until 31 December 2026. In the driver of the mount this was one call, `indigo_timetoisogm`,
for a time that a StarGO does not have, and nobody saw anything of it. The libraries of Debian 13 that they meet on the telescope's machine have 64 bits: no time may go to those, except to the C library, which has both (see the QHY cameras, below).

## The drivers of the real devices, read before use

READ, INDIGO 3.0-12 (tag `3.0-12`, commit 85730cbd): the parts of `indigo_mount_lx200` that a StarGO uses, and the Canon parts of `indigo_ccd_ptp`. What they do with the real
devices is in the next section.

**Safety.** Both are plain source with no closed library. Neither starts a program nor opens a file. The mount driver opens a serial port, or a network address if the port is written as `lx200://`; the camera
driver talks through libusb. The symbols that the two published armhf files import say the same. What this does not prove: that the published files were built from this source.

**StarGO**

- It is recognised by its answer to `:GVP#`, which must start with `Avalon`. The driver takes the first USB serial line that is free: with the mount as the only one, nothing has to be chosen.
- When it connects it moves nothing: it reads the state and the guide rates, switches the ST4 port on (`:TTSFh#`), and sets the sidereal time.
- **The StarGO has no clock.** The driver works out the sidereal time from the clock of the machine and its longitude, and sends it again every 22 seconds when no goto is running. So a wrong clock points the telescope at the wrong place,
  and a clock that is corrected later moves the sky under it. The time and the place must be right **before** the mount is connected.
- STOP is `:Q#`; tracking on and off are `:X122#` and `:X120#`. A goto does not start the tracking: MEASURED on the mount, after a STOP (which sends `:X120#` too) three gotos arrived, `:X34#` said 0 for the motor and the right ascension grew with the sidereal time. A StarGO that tracked before the goto tracks after it, and one that comes out of the park tracks at once. The simulated StarGO of INDIGO starts it with every goto.
- When the driver disconnects it sends `:Q#`. When INDIGO dies it sends nothing.
- **The light of the polar scope is `:X07n#`**, n from 0 (off) to 9. READ in the makers' own program for Windows (StarGo.exe 7.0.9: its slider "POLAR FINDER LED" sends this, and shows n × 10 %, "Off" at 0 and "Max" at 9); their Android app has the same
  `:X07`. No public list of the commands has it. Their manual says that the light is off when the mount is switched on, and that Fn with SPEED+ or SPEED- on the keypad changes it too. We found no question that asks for it. Our patch gives it as `X_STARGO_POLAR_LIGHT`.
  MEASURED on the mount (firmware 64.0): `:X079#` gets no answer, and what the mount says of itself is the same before and after. NOT TESTED: that the light goes on. On that mount it stays dark with the keypad too, so its LED or the cable is in doubt,
  and nobody has seen this command light anything yet.
- **The two middle speeds of the arrows are `:X03aaaabbbb#`**, "center" (`:RC#`) and "find" (`:RM#`). READ in StarGo.exe 7.0.9. Each is four hexadecimal digits, but a to f are written `:;<=>?`, the six characters after 9; they are the time between two steps of the
  motor, in whole numbers n. `:X480#` asks for the ratio of the right ascension (`:X481#`: declination): MEASURED `i0000:<55;#`, 705.883, the M-Uno. MEASURED on that mount (firmware 64.0), in declination, there and back, from the positions: it takes the command, answers nothing,
  and turns at 93494 / ratio / n times the speed of the stars with "center" (n = 132, 66, 33, 16: 1.0, 2.0, 4.0, 8.3), but at **twice** that with "find" (n = 6, 4, 3, 2, 1: 43, 67, 88, 132, about 270), which the program does not know: it calls 30 times what is 66. Before the first
  command it had 3.75 and 66. No question found that asks for the two numbers. Our patch gives them as `X_STARGO_SPEEDS`. NOT MEASURED: whether a movement that is running changes its speed with it, or with `:RC#` and `:RM#`.
- **The fastest speed is `:TTMXaadd#`**, right ascension and declination, asked with `:TTGMX#`, which answers `09a09#`: 6, 8 and 9 are low, medium and fast of the keypad, and 12, ultra, wants 15 V. MEASURED at 9: a goto turns at 2.66 degrees a second, 640 times the stars, and a movement by hand at 2.49, about 600 times. Our
  patch gives it as `X_STARGO_TOP_SPEED`, without 12, and refuses it while the mount moves.
- **INDIGO's driver stops the motor and starts it again at every order to move**, also when it already moves that way, and orders that come while the mount is still thinking wait in a queue: a stick that went through its speeds made the mount stop and start once for each. With our
  patch an order that asks for what is already so does nothing.
- The limits and the meridian flip are left as they are set in the controller.
- **Switched on, it does not know where it looks**, and says it: `:X39#` answers `PX#`. The driver did not ask, and published a position that meant nothing, on the meridian and the equator. In this state the mount refused two
  gotos at once (why, the driver does not say), and the tracking was on afterwards. Our patch
  (`docker/drivers/mount_lx200.patch`) asks at every poll, and gives the home of the StarGO (`:X31` with the sidereal time: the pole, with the counterweights down) to `MOUNT_HOME_SET`. MEASURED on the mount: `PX#`, and that the home ends it (answer `a00`, then a side)
  and a goto and the parking work from there.
- **Told a star before its home, it is wrong by six hours for good.** MEASURED on the mount, switched off and on three times in one evening. Twice it was told its home first, though it was not there, and what came after was right (a goto once, two syncs the other
  time). Once it was told a star at once: the first `:CM#` ended `PX#`, but left the declination at 90 and the right ascension six hours past the star, and so did the next two syncs, with the declination right. So our driver sends `:X31` before the first `:CM#` when
  `:X39#` answers `PX#`. Tried on a simulated StarGO that goes wrong by the same numbers ("204.9' away"): the old driver fails with it, the new one does not. NOT MEASURED yet: whether the side of the pier is right after it for a star in the east and for one in the west.
- **It aligns in five ways, and keeps the one it has when it is switched off.** READ in StarGo.exe 7.0.9 and MEASURED on the mount (1 January 2027, firmware 64.0, at its home, without a tube): `:X474#` one star (it then says `s34`), `:X477#` a model of up to 24
  stars (`s37`), `:X479#` the main offset (`s39`), `:X475#` the nearest star (`s35`), `:X471#` three stars (`s31`). None of them gets an answer, also not while the mount is parked; `:X476#` asks for the way, `:X473#` for the number of stars in the model (`a00`). The mount here was in `s37`
  on two days, with the power off between them, and nobody had chosen it in our app. In one star `:CM#` answers `0#`; with a model `0#n01#` for a new star or `0#r01#` for one that took the place of another: three syncs from the same place of the axes stayed one star, and so did twelve with other coordinates all over the sky. With the declination at the pole also RA turned by 6 degrees gave no second star (2 January 2027): there the tube looks at the same place however RA turns, so a second star needs the declination to move; with the main offset `0#s39#`. `:X31` answers `a00#0#`:
  it empties the model and the offsets, and keeps the way.
- **Another way to align changes the place that the mount believes, at once.** MEASURED, the same day: with one star in the model it said declination 30; after `:X474#` it said 90 again, with the star still in its memory (`a01`), and after `:X477#` 30 again. After the main offset and then the model the
  place was wrong by 2 degrees, on the other side of the pole. With an empty model the place stayed, also when one star had been told with `:X474#` and `:X477#` came after it. So our patch gives the way as `X_MOUNT_ALIGNMENT` (`ONE`, `MANY`, or neither of them) and the number as `X_MOUNT_ALIGNMENT_STARS`, always as the mount says them; it refuses a
  change while the mount moves or tracks; and after any change it says that the mount does not know where it looks, and lets no goto pass, until it is told its home. Before a star the driver tells it that by itself, as after switching on, so each alignment begins with an empty model. A mount that has one star for
  its way and still stars in its model was changed by somebody else, and is treated the same when the driver connects. Tried on the simulated StarGO only. NOT MEASURED: a second star in the model, how far from the first one it must be, how well the model points, and whether the mount writes ten stars as `a10`, which is what the driver expects.
- **`:Mn#` and `:Ms#` turn the motor, not the sky.** MEASURED on the mount, `:Mn#` for some seconds: with the telescope in the east of the meridian (`:X39#` `PE#`) the declination grew from 70.6 to 88.2 degrees; in the west (`PW#`) it fell from
  89.2 to 82.8. Going over the pole changes the side, and so the way. East and west need nothing. Our patch adds a switch, `X_STARGO_ARROWS`: `MOTOR`, as it was, or `SKY`: it asks for the side when a movement begins from rest and gives the order
  that fits. A movement that goes over the pole goes on as it began, also when it is given a new speed. Tried on a simulated StarGO that turns its motor like the real one. Measured in the northern hemisphere only.
- **On the pole it does not say how far its right ascension turns.** MEASURED (31 December 2026, firmware 64.0): at a declination of exactly 90 the arrow to the east ran for 31 s at the highest speed, and all the while the right ascension was
  that of home, 6 hours before the south. When the declination left the pole, the first position said 76 degrees. So nothing may wait there for a right ascension that changes. Our page for the pole did: on a simulated StarGO that is silent in
  the same way it still turned after 35 s, instead of 10. It leaves the pole first now.
- **The mount counts in the numbers that it is told.** READ: `MOUNT_EPOCH` of INDIGO's mounts is 2000 when nobody changes it, and then positions go in and come out as they are; the mount knows nothing of J2000. So its home is a declination of exactly 90 in those numbers (MEASURED, the simulated mount parked and
  told its home: declination 90, hour angle 6 hours), and not the pole of today, which lies 0.15 degrees beside it. Whoever turns a place to the sky of today before counting the axes gets another hour angle: near the pole any other one.
- **The side of the pier is asked after the position**, and near the pole the tube can go over between the two: then they belong to two places that are half a turn apart. MEASURED on the real one, in some of the passes over the pole. Our
  patch asks for the position again when the side has changed.
- **The position came every 0.9 s while it moves**, and at the highest speed of the arrows that is 3 degrees. The driver waits 0.5 s between two readings of a mount that moves, any mount; nothing in its code or its history says why. Our patch waits 0.1 s for a StarGO.
  MEASURED on the simulated one: a new position every 0.35 s, before 0.75 to 0.9; a STOP during a goto takes 0.16 s at most, as before. NOT MEASURED yet on the real one, which answers more slowly.
- **Side and position are two readings.** Near the pole the side of the pier can change between the two, and for one reading the place is 180 degrees of right ascension away from the truth. MEASURED on the mount: at the end of a fast goto to the pole it goes about 0.3 degrees
  past it and comes back, so this happens at each return home. Who guards the axes must take the side and the position at the moment the position arrives, and near the pole must not trust the right ascension.
- **A sync that was done looked like one that failed.** MEASURED on the real one (its bytes, with the log of INDIGO at `DEBUG`): it answers `:CM#` with `0` after 13 ms, still reports the old position 0.16 s later, and the new one 0.7 s
  after the answer. The driver read it at once, and the agent found it farther than its 0.25 degrees from the star: "Mount did not reach the target", "Sync failed". Nearer than that it passed, so it failed only now and then. The driver now reads until
  the position is nearer to the star than to where it was, for 2 s at most, and then once more: it asks one coordinate after the other, and the change can come between the two. The simulated StarGO keeps the old position for 0.5 s like the real one: the old driver fails with it every time.
- **Switched on, it tracks at once**, and says that it is parked. MEASURED on the mount: `:X34#` 1 for the motor, `:X38#` `p2`, `:X39#` `PX`. INDIGO refuses to end the tracking of a parked mount, so no STOP reached it. Our patch ends it
  (`:X120#`) when the driver connects to a StarGO that does not know where it looks. MEASURED: switched on, it said `m10`, `PX` and this time `p0`, not parked; after our driver had connected the tracking was off. Parked (`p2`) it is still tried on the simulated one only.
- **A goto could arrive with a position on its way.** The driver read the position, then asked whether the mount still moved. When the movement ended between the two, it published the end with the place of a second before, and the agent said
  "Mount did not reach the target". Our patch reads the position again when a goto ends. On the simulated StarGO 2 of 10 gotos failed so, and 0 of 10 with the patch.
- MEASURED on the real one (2026-12-28, log level DEBUG): at the end of a goto it says `ge#` by itself. When this comes in the 15 to 30 ms between a question and its answer, the driver took it for the answer: twice in 45 gotos, once for the declination and once for the side of the pier, which was then lost for a second. The place stayed right. Our patch reads past `ge#` and `:Z...#`. On the simulated StarGO, made to say `ge#` before each answer about its side, the side was lost 20 times of 20, and 0 of 20 with the patch.
- **How it moves.** MEASURED on the mount without a tube, out of the logs of 28 December 2026. In a goto both axes begin together and have the same highest speed, 2.3 to 2.5 degrees a second; the shorter way ends first; the last 0.6 degrees go at 0.08 degrees a second.
  Between two positions the driver is silent for 0.90 s (median) and 1.02 s at most, and for 1.8 to 2.0 s when a goto begins. By hand at `MAX` it makes about 3.7 degrees a second, 3.3 from one position to the next, and it went on for 1.0 to 4.1 degrees after the last
  position that came before the finger went up.
- **The side of the pier** is `PE` whenever it looks east (830 readings of 830) and `PW` when it looks west (54 of 54). 15 gotos, small and large, stayed on their side. NOT MEASURED: a goto over the meridian.
- By hand, on the mount, without a tube: it goes all four ways and stops, at the speeds `CENTERING`, `FIND` and `MAX`. The position is read once a second, so the few arc minutes "after the finger" are mostly the age of the position. The driver
  gives a new speed only to the next movement: the app orders the running one again.

**Canon 6D**

- It is in the table of the driver (04a9:3250). It is not among the models that the authors say they tested (1000D, 1100D, 600D).
- The pictures go to this machine and **do not stay on the card of the camera**, for two reasons, and both are defaults. The app must change both: the card is the quick way to carry a night to a computer. `DSLR_CAPTURE_DESTINATION` is set to the memory of the camera (4) at every connection if the camera offers it; 2 is the card, 6 is both. And
  `DSLR_DELETE_IMAGE` is `ON`: with the card as destination, each picture is deleted from it after the download. To keep a second copy on the card, the app sets 6 and `DSLR_DELETE_IMAGE.OFF` at every start.
- Its README says that the driver does not work with a camera without a card. The source uses the memory of the camera when there is no room on a card, so this is worth a try.
- The codes for formatting the card and updating the firmware have a name in the source; the Canon code never sends them.

**The real mount driver with a fake StarGO.** `mount_lx200_simulator.c`, next to the driver, can answer as a StarGO. MEASURED with it, over a pseudo-terminal, so without the time that a real serial line takes:

- It is recognised, takes the place that we set, and goes where it is told.
- STOP in the middle of a slew, `AGENT_ABORT_PROCESS`: the answer after 53 to 57 ms, four times (3 ms with INDIGO's own simulated mount). The slew ended short of the target each time.
- After `:Q#` alone the fake mount goes on tracking. `MOUNT_TRACKING.OFF`, which the app sends together with STOP, ends it.
- When it connects, the driver first sets the sidereal time for longitude 0, and again as soon as it has the place: 50 minutes of difference in ours.

**A mount that follows a star says nothing of its place.** INDIGO tells a value only when it has changed. MEASURED on the simulator: while it follows, only the sidereal time comes, once a second. A program that waits for positions to look at the height waits for ever.

## The real devices on the EAGLE CORE

MEASURED on 2026-12-28 with all of them attached to the hub of the EAGLE CORE (Orange Pi PC Plus, 32-bit ARM), INDIGO 3.0-12, lids on.

**StarGO**

- It is recognised (`Avalon StarGO`) and it connects. It was never moved.
- **It tracks from the moment it is switched on**: the right ascension stays the same. After `MOUNT_TRACKING.OFF` it advances with the sidereal time.

**Canon 6D**

- It connects with the dial on M and on B. Two connections failed before the camera was switched off and on; the cause was not found, the dial is not it.
- **Without a card, INDIGO's driver loses the picture.** The camera offers card, both (6) and its memory (4) all the same, and accepts 6. The driver then deletes the picture that it cannot find on a card, and the exposure never ends.
  So the package has this driver with a patch (`docker/drivers/ccd_ptp.patch`): as long as no storage has room, only 4 is offered. An order for 6 then leaves 4 in place. With a card: still to be tried.
- On M the shutter time is the one of the camera, and the driver ignores the seconds that it is asked for. On B it opens and closes the shutter itself: 40 s were asked for, the file says 40 s, and it was on the machine after 41.7 s. A
  picture is about 20 MB. The app wants B, and says so when the dial is somewhere else.
- **A series of RAW files has no preview**, and to develop one takes this machine about 20 s. With RAW and a JPEG of the smallest size together (`CCD_MODE` `1006000410010e03`) INDIGO shows the JPEG, 0.07 s after the file; each picture then takes
  about 2 s besides its exposure. The app sets this mode at every start.
- With the lid on, the app said "stelle spostate di meno di un punto": in a JPEG the dead points of the sensor are not single any more, and count as stars. To be looked at with a real sky.

**The QHY cameras**, QHY5L-II-M (guide) and PoleMaster. Plugged in, both wait for a firmware; with it they come back as 1618:0921 and 1618:0941.

- **The closed library of QHY never delivers a picture on 32-bit ARM**: tried with INDIGO's `indigo_ccd_qhy2` and `indigo_ccd_qhy`, and alone, with single pictures and with a stream. The camera does send whole frames,
  as the USB traffic shows. So there is a driver of ours, `drivers/ccd_qhy5l`, with no closed part.
- The sensor is an Aptina MT9M034, 1280 × 960. Its registers are written with the vendor request 0xbb (index = address, two bytes, the high one first) and read with 0xb7. Request 0xcd chooses 8 bits (0) or 16 (1), 0xb3 with
  the value 100 means "from the next frame on"; both do nothing while the sensor is stopped. Pictures come from endpoint 0x82; each ends with `aa 11 cc ee` and one more byte.
- A frame takes 342 ms. A picture is ready 0.37 s after the end of its exposure. The longest exposure is 22 s.
- **The sensor takes the time of an exposure only where a frame begins.** Written 10 ms too late, it counts from the next frame, and the one before is a whole and good-looking picture, but dark. Bit 0 of register 0x303c
  tells when it was taken: the driver waits for it.
- **With 16 bits a line (2560 bytes) is longer than what the camera can hold**: 4 pictures out of 39 lost a piece while the Canon was sending its own. With 8 bits none did, so the driver uses 8 bits.
- **Cancelling USB transfers makes the other devices on the same hub lose data**, 1024 bytes at a time. The first version of the driver cancelled those that were left at the end of each exposure: with the guide camera running the
  Canon lost 2 pictures out of 13, and each took 10 s to fail; alone it lost none out of 8. The error counters of the USB controller did not move. Now the transfers stay queued as long as the camera is connected. With this
  version, the three cameras at once: 15 of 15 from the Canon, 45 of 45 from the guide camera, 45 of 45 from the PoleMaster. Canon and guide camera: 14 of 14 and 36 of 36. What loses the data, the controller or its
  driver in the kernel (6.18.71), is not known. Connecting and disconnecting a camera still cancels: not while another one is sending a picture.
- **No `struct timeval` goes to libusb.** On armhf the drivers are compiled where a `time_t` has 32 bits, and since 31 December 2026 ours too; the libusb of Debian 13 (1.0.28) has 64. The thread that collects the transfers
  called `libusb_handle_events_timeout`: libusb read 16 bytes where there are 8, found on the stack something that is no time, and came back at once with `LIBUSB_ERROR_INVALID_PARAM`. MEASURED on 1 January 2027: this thread of
  each camera took a whole processor and made no system call, and the transfers were collected only when another thread happened to do it. A picture is 75 full transfers of 16384 bytes and one of 5. The 64 that are queued were
  full after 0.28 s, nobody queued them again for 0.45 to 0.7 s, and the camera lost the rest: 1048581 bytes (64 × 16384 + 5) instead of 1228805, and "The camera gave no whole picture" for 7 exposures of 1 s out of 9. On arm64
  both have 64 bits. The thread now calls `libusb_handle_events_completed`, which has no time among its arguments. Not `libusb_handle_events`: when another thread collects the last transfer that was cancelled, this one can wait for 60 s with nothing
  left to come (READ in `io.c` of 1.0.28, and MEASURED there: 60 s, against 4 µs), and so would whoever closes the camera. What else our drivers, the two patched ones and the library import (`nm -D`): a time goes only to the C
  library, which has the functions for both sizes. MEASURED with this change, the same evening, the PoleMaster alone: 19 whole pictures
  out of 20 exposures of 1 s, and no thread that turns for nothing. The one that failed was the first after connecting; why is not known.

## How bright a raw picture is

MEASURED on 1864 files of a Canon 6D and a 7D, taken over some years. `app/raw.js` reads the same things in the page.

- **The first 2 kB of a CR2 say camera, ISO, seconds and temperature** (`CameraTemperature`, whole degrees). Compared with exiftool: no difference in 1864 files. INDIGO gives a file only whole (no `Range`), but the page can end the answer when it has enough.
- **A CR2 has a small picture that is not compressed**, 16 bits, three colours, 1.3 to 10.8 MB into the file (half of them within 3.1 MB). It is proportional to the raw points: green less 2048 is 0.85 times the raw green less 2048, at every ISO and every
  brightness that we have. So nobody has to unpack the raw data to know how full the sensor is.
- **It ends at 13629 (green) at ISO 100, 200 and 400**; at other ISOs between 10455 and 13771. Flats are taken at ISO 100, so that is the number in the app.
- **The JPEG does not tell the truth**: it shows a well lit picture (107 to 110 of 255) when the sensor is 4.5% full. All of the 279 flats in that archive are only 2 to 9% full.
- The 6D adds 2048 to every point, so a bias is not needed.

## What was not tried

- Flats and darks with the true Canon through the app: the dial on M, the orders for ISO and shutter, the names of its files.

- Gotos, tracking and parking of the mount, and stars: every picture was taken with the lid on.
- Pictures on the card of the Canon.
- The package for i386.
- A real phone, Safari, a real WiFi.
- Polar alignment, plate solving, autofocus, the planner, scripts.
- The other guiding methods, backlash.
- A whole night. The longest sequence was 14 minutes; the server was never up for much more than an hour.
