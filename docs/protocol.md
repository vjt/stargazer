# The messages that our app needs

INDIGO 3.0-12, as seen on the wire on 27 December 2026 with the simulated devices. The examples are real frames,
shortened where `...` stands. What was only read in the source or in INDIGO's documents says READ.

## The connection

One TCP port does everything: web pages, files, pictures and commands. The commands are JSON text frames on a WebSocket at `/`.
(In this repository: `ws://127.0.0.1:17624/`, through the gate.)

First we ask, then we listen. The whole state comes at once: 182 properties, 95 kB, in 33 ms with nothing connected;
375 properties, 193 kB, in 40 ms with mount and cameras.

```
> {"getProperties":{"version":512,"client":"mount"}}
< { "defNumberVector": { "version": 768, "device": "Mount Agent", "name": "GEOGRAPHIC_COORDINATES", ... "perm": "rw", "state": "Ok",
    "items": [ { "name": "LATITUDE", "label": "...", "min": -90, "max": 90, "step": 0, "format": "%m", "target": 45, "value": 45 }, ... ] } }
```

Everything is a **property**: a device, a name, a state, some items. The app keeps a mirror of them, with four rules:

| Message | What to do |
|---|---|
| `def{Text,Number,Switch,Light,BLOB}Vector` | add the property, or replace it |
| `set...Vector` | change it. **Only the items that changed are there**, sometimes none: then only the state changed |
| `deleteProperty` | remove it. Without a `name`: remove everything of that device |
| `new...Vector` | what we send to ask for a change |

- States: `Idle`, `Ok`, `Busy` (working), `Alert` (failed or stopped).
- A number has `value` (what it is) and `target` (what was asked).
- A list that changes is **deleted and defined again**: for a moment it is not there. The list of guide stars does it at every refresh.
- A picture is a URL, not data.

### There are no answers, and no errors

A request has no number and its result does not come back to who asked. The app sees that a request worked because the state changes.
**A request that INDIGO does not accept is dropped in silence.** So the app needs its own time limit on every command: if the
state does not move within, say, two seconds, it must say so.

What went wrong, when it is said at all, comes as text for people, in one of two forms:

```
< { "setNumberVector": { ..., "state": "Alert", "message": "..." } }
< { "message": "Calibration started", "device": "Guider Agent", "name": "IDLE" }
```

In the second form `name` is a severity (`IDLE`, `OK`, `BUSY`, `ALERT`) or the name of a property. Some that the app will meet:

| Text | When |
|---|---|
| `Mount did not reach the target, it is 3000.0' away` | a limit stopped the slew (`name`: `AGENT_START_PROCESS`) |
| `Hour angle tracking limit reached` | the mount parks by itself (`name`: `ALERT`) |
| `Device 'Mount Agent' is protected or locked for exclusive access` | tokens are in use and ours is not right |

## Who to talk to: the agents

The app talks to the **agents**, not to the devices. An agent copies the properties of the device it holds under its own name, does the
long jobs on the server, and goes on when the app leaves. So every value comes two or three times (`Mount Agent`,
`Mount Simulator`): read the agent's one.

| Agent | Holds | Chosen with |
|---|---|---|
| `Mount Agent` | the mount | `FILTER_MOUNT_LIST` |
| `Guider Agent` | guide camera and pulses | `FILTER_CCD_LIST`, `FILTER_GUIDER_LIST` |
| `Imager Agent` | main camera | `FILTER_CCD_LIST` |

### Connect

Choosing a device in the list connects it. `NONE` disconnects it. The agents must also know each other.

```
> {"newSwitchVector":{"device":"Mount Agent","name":"FILTER_MOUNT_LIST","items":[{"name":"Mount Simulator","value":true}]}}
> {"newSwitchVector":{"device":"Mount Agent","name":"FILTER_RELATED_AGENT_LIST","items":[{"name":"Guider Agent","value":true},{"name":"Imager Agent","value":true}]}}
```

Done when the item is `true` and the state is `Ok`. The device's properties then appear under the agent.

**INDIGO forgets these choices every time it starts again.** The `Configuration Agent` keeps them under a name, and gives them back with one
message (1.5 s, everything as before). Nobody sends that message by itself: it is our app's job, or our server's.

```
> {"newTextVector":{"device":"Configuration Agent","name":"AGENT_CONFIG_SAVE","items":[{"name":"NAME","value":"evening"}]}}
> {"newSwitchVector":{"device":"Configuration Agent","name":"AGENT_CONFIG_LOAD","items":[{"name":"evening","value":true}]}}
```

`AGENT_CONFIG_LAST_CONFIG` has the name of the last one.

### Site

```
> {"newNumberVector":{"device":"Mount Agent","name":"GEOGRAPHIC_COORDINATES","items":[{"name":"LATITUDE","value":45.0},{"name":"LONGITUDE","value":10.0},{"name":"ELEVATION","value":100.0}]}}
```

It has reached the mount when `Mount Agent.MOUNT_GEOGRAPHIC_COORDINATES` has the same numbers. Longitude is positive to the east.

### Time

There is no message for it here. INDIGO takes the time from the clock of the machine, and the simulated mount has no clock of its own.

The package has a door of its own, next to INDIGO: `POST /clock` with the seconds since 1970 in the header `X-Time`. It answers 204 when the clock is set, 400 to something that is not a time, 409 when the machine
already has its time from the network or a mount is connected (the script asks the keeper), 403 to another page. The app uses it when its phone and the machine are more than 2 seconds apart, and only before the mount is connected.

READ, in the source of 3.0-12: a phone could give INDIGO's machine the time, but not as we run it.

- The message is `Server.HOST_TIME`, one text item `TIME`, `2026-12-28T21:00:00+0100`. It runs `s_rpi_ctrl.sh --set-date`, which is `date -s` with root's rights.
- INDIGO offers it only when it is started with `--enable-rpi-management` and finds that script. The script is not in the package that we use, and our container
  may not set a clock: no root, no capabilities. The same switch also lets anybody on the network turn the machine off, change its WiFi and install another INDIGO.
- `MOUNT_SET_HOST_TIME` gives the clock of the machine to a mount that has one: a wrong clock goes to the mount too. `UTC_TIME` (text, `UTC` and `OFFSET`) sets the
  mount's own clock and could carry the phone's time, but INDIGO's agent goes on with the machine's.
- **The StarGO has no clock.** Its driver gives it the sidereal time, worked out from the machine's clock, every 22 seconds. No other time gets there.
- What hangs on it: the sidereal time, and with it where a goto ends on a mount that nobody has aligned on a star (a minute of error is a quarter of a degree);
  heights and directions; the limits; dates in files, logs and names.

## Mount

### Goto

First the target (hours and degrees, J2000), then the order. The agent unparks and starts tracking by itself.

```
> {"newNumberVector":{"device":"Mount Agent","name":"AGENT_MOUNT_EQUATORIAL_COORDINATES","items":[{"name":"RA","value":5.27815},{"name":"DEC","value":45.99799}]}}
> {"newSwitchVector":{"device":"Mount Agent","name":"AGENT_START_PROCESS","items":[{"name":"SLEW","value":true}]}}
< { "setSwitchVector": { "device": "Mount Agent", "name": "AGENT_START_PROCESS", "state": "Busy", "items": [ { "name": "SLEW", "value": true } ] } }
< { "setNumberVector": { "device": "Mount Agent", "name": "MOUNT_EQUATORIAL_COORDINATES", "state": "Busy", "items": [ { "name": "DEC", "target": -10, "value": 29.49799 } ] } }
```

Positions arrive five times a second during a slew, once a second otherwise. Arrived: `AGENT_START_PROCESS` goes to `Ok`.

**A goto sent while another one runs is dropped in silence**, but its target is taken: the mount can end at the second target with the first order.
First `AGENT_ABORT_PROCESS`, wait until the state is no longer `Busy`, then the new goto.

What to show: `MOUNT_EQUATORIAL_COORDINATES` (RA, DEC), `MOUNT_HORIZONTAL_COORDINATES` (ALT, AZ), `MOUNT_LST_TIME`, the lights
`AGENT_MOUNT_STATE` (SLEW, PARK, HOME, TRACK), and `AGENT_MOUNT_DISPLAY_COORDINATES_PROPERTY` (hour angle, transit, air mass; the name
really ends in `_PROPERTY` in this version, and INDIGO's own pages look for other names too).

### Track

`AGENT_START_PROCESS` with `TRACK_ON` or `TRACK_OFF`. The result is in `MOUNT_TRACKING` (`ON`, `OFF`).

### STOP

```
> {"newSwitchVector":{"device":"Mount Agent","name":"AGENT_ABORT_PROCESS","items":[{"name":"ABORT","value":true}]}}
< { "setSwitchVector": { "device": "Mount Agent", "name": "MOUNT_ABORT_MOTION", "state": "Busy", "items": [ { "name": "ABORT_MOTION", "value": true } ] } }
< { "setNumberVector": { "device": "Mount Agent", "name": "AGENT_MOUNT_EQUATORIAL_COORDINATES", "state": "Alert", "items": [ ] } }
```

- Use **`AGENT_ABORT_PROCESS`, never `MOUNT_ABORT_MOTION`**. Both stop the mount, but the second one, during a park, leaves the agent
  busy for more than three minutes, and in that time every goto is dropped in silence.
- After a STOP the state is `Alert`: the app must write "stopped", not "error". **Tracking stays on.**
- The guider and the imager have their own `AGENT_ABORT_PROCESS`. A STOP for everything is three messages, and `MOUNT_TRACKING` off. All three answer within 10 ms.
- `Brake.STOP.ID`, ours, does all four, with a name that the sender makes up; `POST /stop` with the same name in `X-Stop` is the second way ([keeper.md](keeper.md)). Done when `STOP.ID` has that name, or the POST answers 200.
- READ: a slew, a park and a limit of the mount end what a related guider and imager do; the abort of the mount does not.

### Park

`AGENT_START_PROCESS` with `PARK`. Done when `MOUNT_PARK` has `PARKED` true **and** state `Ok`: the item is already true while the mount
still moves (state `Busy`). Tracking goes off.

### By hand

`MOUNT_SLEW_RATE` (`GUIDE`, `CENTERING`, `FIND`, `MAX`), then `MOUNT_MOTION_RA` (`WEST`, `EAST`) or `MOUNT_MOTION_DEC` (`NORTH`, `SOUTH`): true
when the finger goes down, false when it goes up. If the connection closes with the finger down, INDIGO stops the movement by itself. **If the phone vanishes
without closing it (WiFi lost), the mount goes on until somebody notices**: seconds with our gate, a minute and a half with a plain nginx (see `findings.md`).
For this there is `Brake.BRAKE.SECONDS`, ours: for how long the mount may still move by hand, to be said again before it is over; 0 ends the count. `STOPS` beside it says how many STOPs the sender knows of: after another one it counts for nothing.

### An order through the keeper

Before each order `Brake.KNOWS.STOPS` with `Brake.STOPS.COUNT`, so that an order from before a STOP does nothing after it. A refusal comes back as `Keeper.REFUSED`, state `Alert`, to this phone alone; `NO` is JSON, `why` in it a key of `text.refused`.
The rest of the device `Keeper` stands at the top of `keeper/keeper.js`.

### Limits

`AGENT_PROCESS_FEATURES` (`ENABLE_HA_LIMIT`, `ENABLE_TIME_LIMIT`) and `AGENT_LIMITS`:

```
< { "setNumberVector": { "device": "Mount Agent", "name": "AGENT_LIMITS", "state": "Ok", "items": [ { "name": "HA_TRACKING", "target": 24, "value": 16.20146133 }, { "name": "LOCAL_TIME", "target": 12, "value": 21.12222222 } ] } }
```

Here `value` is where the mount and the clock are **now**; the limit is in `target`. The unit is hours. What they do is in `findings.md`.

## Guider

### Star, calibration, guiding

```
> {"newSwitchVector":{"device":"Guider Agent","name":"AGENT_GUIDER_STARS","items":[{"name":"REFRESH","value":true}]}}
< { "deleteProperty": { "device": "Guider Agent", "name": "AGENT_GUIDER_STARS" } }
< { "defSwitchVector": { ..., "name": "AGENT_GUIDER_STARS", ... "items": [ { "name": "REFRESH", ... }, { "name": "0", "label": "[1218, 656]", "value": false }, { "name": "1", "label": "[883, 694]", "value": false }, ... ] } }
> {"newSwitchVector":{"device":"Guider Agent","name":"AGENT_GUIDER_STARS","items":[{"name":"0","value":true}]}}
< { "setNumberVector": { "device": "Guider Agent", "name": "AGENT_GUIDER_SELECTION", "state": "Ok", "items": [ { "name": "X", "target": 1218.847365, "value": 1218.847365 }, { "name": "Y", "target": 656.7919206, "value": 656.7919206 } ] } }
> {"newSwitchVector":{"device":"Guider Agent","name":"AGENT_START_PROCESS","items":[{"name":"CALIBRATION_AND_GUIDING","value":true}]}}
```

- `REFRESH` takes one frame. The stars are ordered, the best one first; the position is in the label. Without a choice INDIGO picks by itself.
- Setting `AGENT_GUIDER_SELECTION` `X` and `Y` chooses the star under a finger on the picture.
- **One order is enough**: `CALIBRATION_AND_GUIDING` with `AGENT_GUIDER_SELECTION` at 0, 0 takes a picture, picks a star, calibrates (131 s with the simulator) and guides.
- A list of devices does not change while its agent works: the order is dropped.
- `CCD_LENS_FOV` (degrees of sky in a point) goes away when the pulses are changed, and only comes back when the camera is chosen again. The same number comes from
  `CCD_LENS` `FOCAL_LENGTH` (centimetres), `CCD_INFO` `PIXEL_SIZE` (thousandths of a millimetre) and `CCD_BIN`.
- `AGENT_START_PROCESS`: `PREVIEW_1`, `PREVIEW`, `CALIBRATION`, `CALIBRATION_AND_GUIDING`, `GUIDING`, `CLEAR_SELECTION`. Stop: `AGENT_ABORT_PROCESS`.
- **The last picture of the guider can become a file.** While it guides INDIGO sets `CCD_UPLOAD_MODE` of the camera to `CLIENT`, and at the end puts back what it was. MEASURED: with `LOCAL`, which stays on a camera that took
  the pictures before it guided, a picture that was still being taken at the stop was kept, with the name and in the folder of the main camera's pictures, at 9 of 45 stops; with `CLIENT` at none of 45. So the app says `CLIENT` before it starts the guiding.
- **A new goto clears the choice of the star** (it runs `CLEAR_SELECTION` in both agents). The calibration stays.
- **So does every movement by hand.** As soon as the mount says that its position changes, its agent orders `CLEAR_SELECTION` from the other two, when they are related. They are `Busy` for 1 to 20 ms and
  do no work (MEASURED: 20 ms after the start with the simulated mount, 0.4 to 1.2 s with the LX200 driver, which asks for the position once a second). A page that takes every `Busy` for work and draws in
  just those milliseconds stops the movement: ours did, about once in ten. `Mirror.works()` knows the difference.
- The calibration is in `AGENT_GUIDER_SETTINGS`: `SPEED_RA`, `SPEED_DEC` (0: there is none), `ANGLE`, `SIDE_OF_PIER`. One that was broken off leaves half of its
  numbers there, and `PHASE` 8; so does a guiding that finds no star ("Guiding failed"), with a calibration that is still good. READ: a calibration sets `SIDE_OF_PIER` to 0 at its
  start and writes it as its very last number, so with a side there it is whole. INDIGO corrects it for the declination, and turns it after a meridian flip if the mount says on which side of the pier it is (`SIDE_OF_PIER` 0: it does not).

When it does not go well, on the wire:

| What | How it looks |
|---|---|
| the star is lost while it guides | still `Busy`, `PHASE` 0, `SNR` 0, `FRAME` stands still; messages "No stars detected", "Pausing and waiting for stars to reappear" |
| it comes back | "Guiding recovered", 1.5 s after the stars, and `FRAME` goes on |
| the star is lost while it calibrates | only a message, "Resetting and waiting for stars to reappear": the numbers stand still. The calibration begins again by itself when the star is back |
| the calibration fails | `AGENT_START_PROCESS` `Alert`, `PHASE` 8, and the reason in a message |

### The graph

One of these for every guide frame:

```
< { "setNumberVector": { "device": "Guider Agent", "name": "AGENT_GUIDER_STATS", "state": "Ok", "items": [ { "name": "FRAME", "value": 5 }, { "name": "DRIFT_X", "value": 1.368 }, ... ] } }
```

| Item | What |
|---|---|
| `DRIFT_RA_S`, `DRIFT_DEC_S` | the error, in arc seconds: the two lines of the graph (`DRIFT_RA`, `DRIFT_DEC` in pixels) |
| `CORR_RA`, `CORR_DEC` | the correction, in seconds of pulse |
| `RMSE_RA_S`, `RMSE_DEC_S` | the error so far, in arc seconds |
| `SNR` | how good the star is |
| `DITHERING` | not zero while the star is moved on purpose |
| `PHASE` | 0 guiding, 1 starting, 2 and 3 taking up the backlash, 4 to 7 the four directions, 8 failed, 9 done, -1 preview |

A value that did not change is not sent, so two equal errors in a row look like one: **count the points by `FRAME`, not by the drift.**
The past of the graph is not in the properties. It is in the guiding log (below), if the log is on.

### The settings that fight the drift

`Guider Agent.AGENT_GUIDER_SETTINGS`. These are the parts of the default controller, proportional and integral:

| Item | Label | Range, step | Default |
|---|---|---|---|
| `AGGRESSIVITY_RA`, `AGGRESSIVITY_DEC` | Proportional aggressiveness (%) | 0 to 150, 5 | 80 |
| `I_GAIN_RA`, `I_GAIN_DEC` | Integral gain | 0 to 10, 0.05 | 0.5 |
| `STACK` | Integral stack size (frames) | 1 to 20, 1 | **1** |
| `MIN_ERROR` | Min error (px), below it nothing is corrected | 0 to 5, 0.1 | 0 |
| `EXPOSURE`, `DELAY` | seconds | | 1, 0 |

**`STACK` 1 switches the integral part off, whatever the gain says.** It is a factory setting. INDIGO's tuning guide says to start from
10 to 15 frames (READ, `GUIDING_PI_CONTROLLER_TUNING.md`).

```
> {"newNumberVector":{"device":"Guider Agent","name":"AGENT_GUIDER_SETTINGS","items":[{"name":"I_GAIN_RA","value":0.5},{"name":"I_GAIN_DEC","value":0.5},{"name":"STACK","value":10.0}]}}
```

It works while guiding too: accepted at once, and used from the next frame.

The other controllers are chosen with `AGENT_GUIDER_CORRECTION_MODE_RA` (`PI_CONTROLLER`, `HYSTERESIS`, `LINEAR_TREND`, `PPEC`, `MKGP`) and
`AGENT_GUIDER_CORRECTION_MODE_DEC` (`PI_CONTROLLER`, `HYSTERESIS`, `LINEAR_TREND`, `RESIST_SWITCH`). `PPEC` and `MKGP` learn the period of the worm. Not tried.

### The guiding log

Off by default. INDIGO writes it by itself, on the server, when this is on:

```
> {"newSwitchVector":{"device":"Guider Agent","name":"AGENT_PROCESS_FEATURES","items":[{"name":"ENABLE_LOGGING","value":true}]}}
```

- **It needs the folder of the pictures**, `indigo_image_cache`, which INDIGO makes with the first picture. Before that no log is written, only INDIGO's own output
  says so, and `/guiding` is 404. Our image has the folder now.
- **It is opened after `PHASE` 0 with `FRAME` 0 is told**: whoever asks at once gets the log of before, or a 404 when INDIGO has just started (MEASURED, 5 of 5). At `FRAME` 1 it is there.
- Line n of the log is `FRAME` n + 1: the first frame is the reference. A lost star adds neither.
- The times are those of the machine's place, without saying which.
- One CSV file for every start, named by `AGENT_GUIDER_LOG` (`DIR`, `TEMPLATE` = `GUIDING_%y%m%d_%H%M%S.csv`).
- `GET /guiding` gives the one being written, or the last one: this is how a phone that comes back draws the past of the graph.
- The older ones are under `/files` like the pictures.

It has some lines for people (camera, coordinates, settings, calibration), a line of names, then one line for each frame:

```
"Timestamp","X Dif","Y Dif","RA Dif","Dec Dif","RA Dif("")","Dec Dif("")","RMSE RA","RMSE Dec","RMSE RA("")","RMSE Dec("")","RA Corr","Dec Corr","Dither"
"2026-12-27 21:30:07.449",-0.044,0.083,0.083,0.045,1.000,0.539,0.057,0.029,0.687,0.355,-0.159,0.057,0
```

## A PoleMaster, without an agent

The device is `QHY PoleMaster`: 1280 x 960 points of 3.75 µm, 8 bits, gain 1 to 60 (8 at the start), exposure up to 22 s. MEASURED on the real one, cap on: a picture of 1 s is there after 1.8 s, its darkness is 14 of 255 with a
noise of 0.8, and 135 dead points shine over 50 in 4 s.

| Step | Message to `QHY PoleMaster` |
|---|---|
| connect, and disconnect at the end | `CONNECTION` `CONNECTED`, `DISCONNECTED` |
| a JPEG of each picture | `CCD_PREVIEW` `ENABLED`, `CCD_JPEG_SETTINGS` `QUALITY` |
| a picture | `CCD_EXPOSURE` `EXPOSURE` (seconds); the address comes in `CCD_PREVIEW_IMAGE` `IMAGE` |

## Polar alignment by INDIGO (READ, nothing tried)

Source: `indigo_docs/POLAR_ALIGNMENT.md`, `indigo_docs/mcp/agents/platesolver.md`, `indigo_drivers/agent_platesolver/README.md`.

It belongs to a plate solver agent: `Platesolver Agent` (module `indigo_agent_platesolver`, INDIGO's own solver; it is in the package we have) or
`Astrometry Agent` (it calls astrometry.net from outside). Only one of the two can be loaded. It takes three pictures at three hour angles, solves
them and computes where the axis points. It takes the pictures through the Imager Agent or, without one, through the Guider Agent.

| Step | Message to `Platesolver Agent` |
|---|---|
| choose camera and mount | `FILTER_RELATED_AGENT_LIST`: `Imager Agent` or `Guider Agent`, and `Mount Agent` |
| choose the star index | `AGENT_PLATESOLVER_USE_INDEX` |
| exposure | `AGENT_PLATESOLVER_EXPOSURE` `EXPOSURE` (seconds) |
| how far to move | `AGENT_PLATESOLVER_PA_SETTINGS` `HA_MOVE` (degrees, 15 to 25 advised), `COMPENSATE_REFRACTION` (0 or 1) |
| start: three pictures, two moves | `AGENT_START_PROCESS` `CALCULATE_PA_ERROR` |
| read the result | `AGENT_PLATESOLVER_PA_STATE`: `POLAR_ERROR`, `ALT_POLAR_ERROR`, `AZ_POLAR_ERROR` in degrees, `ALT_CORRECTION_UP` (1 up), `AZ_CORRECTION_CW` (1 clockwise), `ACCURACY_WARNING` |
| turn the knobs, then measure again | `AGENT_START_PROCESS` `RECALCULATE_PA_ERROR` (one picture), as many times as needed |
| stop | `AGENT_ABORT_PROCESS`: the reference is lost, start again |

`STATE` in the result: 0 idle, 1 start, 2 to 4 the three pictures, 5 measuring again, 6 waiting for the knobs.

What it asks of the person: a first alignment within 5 degrees; a field 35 to 50 degrees high, near the meridian, not near the zenith, the pole, due
east or due west; room for the tube to turn twice `HA_MOVE`.

The star indexes are files to download once (`X_AGENT_SOLVER_INDEX`, from GitHub); after that no internet is needed:

| Index | Frame size | File |
|---|---|---|
| `INDEX_00_2DEG_GAIA` | up to 0.45 degrees | 1216 MB |
| `INDEX_00_5DEG_GAIA` | 0.45 to 1 | 911 MB |
| `INDEX_01DEG_TYC2` | 1 to 2 | 538 MB |
| `INDEX_02DEG_TYC2` | 2 to 4.5 | 358 MB |
| `INDEX_05DEG_TYC2` | 4.5 to 10 | 178 MB |
| `INDEX_10DEG_TYC2` | 10 to 20 | 92 MB |
| `INDEX_20DEG_TYC2` | over 20 | 36 MB |

Only the one that fits the camera is needed.

## Sequence

```
> {"newSwitchVector":{"device":"Imager Agent","name":"CCD_UPLOAD_MODE","items":[{"name":"LOCAL","value":true}]}}
> {"newSwitchVector":{"device":"Imager Agent","name":"CCD_PREVIEW","items":[{"name":"ENABLED","value":true}]}}
> {"newTextVector":{"device":"Imager Agent","name":"CCD_LOCAL_MODE","items":[{"name":"OBJECT","value":"test"},{"name":"PREFIX","value":"step0_%3S"}]}}
> {"newNumberVector":{"device":"Imager Agent","name":"AGENT_IMAGER_BATCH","items":[{"name":"COUNT","value":3.0},{"name":"EXPOSURE","value":5.0},{"name":"DELAY","value":0.0}]}}
> {"newSwitchVector":{"device":"Imager Agent","name":"AGENT_START_PROCESS","items":[{"name":"EXPOSURE","value":true}]}}
< { "setNumberVector": { "device": "Imager Agent", "name": "AGENT_IMAGER_STATS", "state": "Ok", "items": [ { "name": "FRAMES", "value": 3 }, { "name": "BATCH", "value": 1 }, { "name": "BATCHES", "value": 1 } ] } }
< { "setNumberVector": { "device": "Imager Agent", "name": "AGENT_IMAGER_STATS", "state": "Ok", "items": [ { "name": "FRAME", "value": 1 }, { "name": "PHASE", "value": 3 } ] } }
< { "setNumberVector": { "device": "Imager Agent", "name": "AGENT_IMAGER_STATS", "state": "Ok", "items": [ { "name": "EXPOSURE", "value": 4 } ] } }
< { "setTextVector": { "device": "Imager Agent", "name": "CCD_IMAGE_FILE", "state": "Ok", "items": [ { "name": "FILE", "value": "/home/indigo/indigo_image_cache/step0_001.fits" } ] } }
```

- `LOCAL` keeps the pictures on the server: this is what must be on, or the sequence needs the phone.
- `%3S` in `PREFIX` is a number that counts up and does not overwrite. `%o` is `OBJECT`, `%-N` the date of the evening, also after midnight: `%o_%-N_%3S` gives `M13_2026-12-27_001`.
- `SUBDIR` in `CCD_LOCAL_MODE` is a folder under the one in `DIR`, with the same marks as `PREFIX`; INDIGO makes it when it is not there, in several levels too (`%o/%-N/light`). The number counts within the folder and for each ending, so a CR2 and
  its JPEG have the same one (READ); when the folder has been emptied it begins at 001 again.
- `CCD_FRAME_TYPE` `LIGHT`, `DARK`, `FLAT`: it goes into the header of a FITS. A camera without a shutter for it does not close anything: the cap is for the hand.
- The order of the messages at the end of a picture: `CCD_PREVIEW_IMAGE` `Ok`, 10 ms later `CCD_IMAGE_FILE` `Ok`, then `FRAME` + 1 and `CCD_IMAGE_FILE` `Busy`.
- `PREVIEW_1` takes one picture with the exposure of the batch and keeps no file (`FRAMES` is 0). With a Canon it is always a RAW file, slow to develop, so the app takes a trial as a series of one with `CCD_UPLOAD_MODE` `CLIENT`:
  the picture is shown and no file is kept.
- `AGENT_IMAGER_STATS`: `EXPOSURE` seconds left (once a second), `FRAME` of `FRAMES`, `PHASE`: 0 idle, 1 filter, 2 focusing, 3 capturing, 4 dithering, 5 waiting, 6 rotating, 7 slewing, 8 calibrating.
- End: `AGENT_START_PROCESS` goes to `Ok`. Stop: `AGENT_ABORT_PROCESS`, and then it is `Alert`.
- `AGENT_PROCESS_FEATURES` `ENABLE_DITHERING` is on by default.

### Dithering

The imager asks the guider (`AGENT_GUIDER_DITHER` `TRIGGER`), and takes the next picture when the guider says that the star stands still again. MEASURED with `dither.py`, unless it says READ.

| What | Where |
|---|---|
| on or off; the switch is read again after every picture | Imager Agent, `AGENT_PROCESS_FEATURES` `ENABLE_DITHERING` |
| after how many pictures | Imager Agent, `AGENT_IMAGER_BATCH` `FRAMES_TO_SKIP_BEFORE_DITHER`: 0, as it comes, is after each one; never after the last |
| how far at most, in points of the guide camera | Guider Agent, `AGENT_GUIDER_SETTINGS` `DITHERING_MAX_AMOUNT`: 1 as it comes, up to 15 |
| where to | Guider Agent, `AGENT_GUIDER_DITHERING_STRATEGY`. `RANDOM`: anywhere in the square of that size around the first place. READ: `RANDOMIZED_SPIRAL`, as it comes, stays within one point the first four times, whatever the amount |
| when the star stands still | `DITHERING_LIMIT` pictures of the guider (5 as it comes, up to 50) with an error under 1.5 times the usual one, or after `DITHERING_SETTLE_TIME_LIMIT` (60 s) in any case. **The first is not to be trusted**, see below |

- On the wire it is `PHASE` 4 in `AGENT_IMAGER_STATS`, with `EXPOSURE` 0 and the picture before it already a file. `PHASE` 5 comes for a moment after it, and before every picture.
- **`PHASE` 4 can be missing on the wire, with INDIGO's own library.** MEASURED: in 3 of 299 dithers no phone was told of it, and in 1 of 300 when it was tried again. In a faster setup (the guider's pictures of 0.2 s, 3 s at the most to stand still) it did not happen in 600. READ: the numbers of the imager have two writers, and a dither makes both write within 20 ms:
  the series its `PHASE`, and what the guider says its `DITHERING`. What is written while the word before is told was lost (`findings.md`, section 1). With our library 0 of 600 in the setup of the 1 of 300. That is what one would expect of the cure, but such a rare fault can stay away by chance; the proof of the cure is in `findings.md`.
  `AGENT_GUIDER_DITHER` of the guider, `Busy` from the order until the star stands still, came all 299 times. It is what the imager itself waits for, so the app goes by that.
- What it costs: `DITHERING_LIMIT` pictures of the guider, the seconds of the pulses, and sometimes some pictures more. Up to 3 points away, `STACK` 10, 0.44 points for each second of pulse:

| Picture of the guider | `DITHERING_LIMIT` | One dither | How far the star still was |
|---|---|---|---|
| 1 s | 5, as it comes | 10 to 17 s, 12 on average | 0.03 to 2.6 points |
| 1 s | 19 | 26 to 35 s, 30 on average | 0.01 to 0.1 |
| 2 s | 19 | 44 to 82 s, 60 on average | 0.01 to 0.12 |

- Nobody guides, or there is no guider: 0.2 s, or nothing, for each one. The series neither hangs nor fails.
- The star is lost: each one lasts the whole 60 s, and then the series goes on. The guiding ends during one: the next picture begins 0.4 s later.
- **INDIGO can say that the star stands still while it is on its way.** READ: with the integral part on (`STACK` over 1) an error more than five times larger than usual is left out of the numbers, and a dither is just that: then
  INDIGO looks at the quiet pictures from before, and `DITHERING_LIMIT` is only a number of pictures to wait. MEASURED: with 5, and up to 3 points away, the next picture began while the star was still 1.3 to 2.6 points
  from its place, in about every third dither. So the number must have room for the way: the star goes `SPEED_RA` x cos(declination) points for each second of pulse, with one pulse of at most `MAX_PULSE` after each picture.
  With that room, 10 of 10 were within 0.12 points when the next picture began.
- **The end of the series does not end the dither.** MEASURED: the guider went on for 41 seconds. READ: until it is done it ignores another `TRIGGER`; the imager waits 3 seconds for it and takes the next picture without a dither.
  So the first pictures of a series that begins right then can have a star that is still on its way.

### The end after the picture that is being taken

`AGENT_ABORT_PROCESS` ends the exposure too. INDIGO has no order for an end after it, only for a pause: `AGENT_IMAGER_BREAKPOINT` `PRE_DELAY`, which comes after the picture is a file and after the dither.
There it waits (`AGENT_PAUSE_PROCESS` `Busy`, `AGENT_START_PROCESS` still `Busy`) until somebody sends `AGENT_ABORT_PROCESS`; without anybody it waits for ever, and takes no more. MEASURED with `dither.py last`:

- The counts are right then: `FRAME` is the number of files, `CCD_IMAGE_FILE` is `Ok`, `AGENT_START_PROCESS` `Alert`.
- While the breakpoint is set there are no dithers. An order that comes during one is seen at its end.
- Twice is the same as once. READ: `PAUSE_WAIT` of `AGENT_PAUSE_PROCESS` waits in the same way, but a second one takes the first back.
- 60 series of short pictures, with the order at any moment and every third time a STOP up to 0.4 s after it: the files and the counts agreed each time, and no picture was begun after the one of the order.
- The abort ends a series that waits within 2 ms, one that takes a picture within 0.2 s.
- The breakpoint stays set until somebody takes it back: the next series would stop after its first picture. READ: a restart of INDIGO forgets it.

Set `CCD_IMAGE_FORMAT` before a series, as the app does. The agents set the camera to `RAW` for a trial and for guiding, and set it back at the end; when the camera goes away in the middle it stays `RAW`,
and the files of the next series are `.raw`, without a header (seen with the simulator). A DSLR has `NATIVE`, its own files, and starts with that (READ).

`CCD_IMAGE_FILE` is `Busy` until the picture is a file. After a series that broke off it stays so: `FRAME` less one are the pictures that are there. `AGENT_START_PROCESS` is `Alert` then, also when
somebody ended it, but only until the next goto; "Batch failed" or "Batch aborted" is only in a message.

### Preview

```
< { "setBLOBVector": { "device": "Imager Agent", "name": "CCD_PREVIEW_IMAGE", "state": "Busy", "items": [ { "name": "IMAGE" } ] } }
< { "setBLOBVector": { "device": "Imager Agent", "name": "CCD_PREVIEW_IMAGE", "state": "Ok", "items": [ { "name": "IMAGE", "value": "/blob/0x7fff141d2cb0.jpeg" } ] } }
```

`GET` that path on the same port: a JPEG, 1600 by 1200, 800 kB. **The path is the same for every picture**, and the answer says nothing about caching: the app
must add something to it (`?frame=2` works), or the browser may show the old one. The guide camera has the same under `Guider Agent`.

A lighter picture: `CCD_JPEG_SETTINGS` `QUALITY`, in the agent. It is one setting for everybody. The size in points is always the one of the sensor.

| `QUALITY` | 90 (as it comes) | 60 | 20 | 10 |
|---|---|---|---|---|
| main camera, 1600 by 1200 | 800 kB | 308 kB | 98 kB | |
| guide camera, 1600 by 1200 | | | 26 kB | 24 kB |
| 5472 by 3648, almost only sky | | | 238 kB | |

**INDIGO goes on offering a picture that it no longer has** (state `Ok`, a path, and 404 behind it), for instance after the camera was changed: ask once for each offer.

### Files

`GET /files` lists the folders, `GET /files/<folder>/` the files in it (name, size, checksum, separated by tabs), `GET /files/<folder>/<file>` gives one.
`DELETE` on the same path deletes it (204), and nobody asks who you are. Files in folders of `SUBDIR` are listed with their folders in the name. No `Range`: a file comes whole.

## Phone away and back

Nothing to do: on a new connection `getProperties` gives everything again. What the properties do not hold is the past: the graph (take `/guiding`)
and the messages for people (lost).

After a restart of INDIGO the choices of the devices must be loaded again (see "Connect").

READ: a text frame of more than 256 KiB from the client is refused.

## Access control

Off by default. INDIGO can ask for a token (`"token":"bada55"` beside `device` and `name`, a hexadecimal number), for each device or one for all. It
only guards the orders to the devices named in its list; everything can still be read. INDIGO's own document says that it is not a security feature.
The gate in front must do this job.
