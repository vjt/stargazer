# An evening with Stargazer

What the app does, in the order in which an evening needs it. The app speaks Italian; the words on the buttons are explained below each picture.

**Everything here is simulated**: the mount, the cameras, the stars in their pictures, the error of the axis. The pictures are taken by the tests (`scripts/app_*.py`) in a browser of the size of a phone, so they show the app as it is,
and not what a night under the sky is like: it has not had one yet.

STOP is on every page, always in the same place. It is an outline when nothing moves, and full when something moves or when nobody knows.

## 1. Switch on, open the page, connect

| | | |
|---|---|---|
| ![Where are you?](screenshots/app-1-where.jpg) | ![The mount is not connected](screenshots/app-2-connect.jpg) | ![The sky, with the mount parked](screenshots/app-3-sky.jpg) |
| "Dove sei?": the place, from the GPS of the phone or typed. | "Collega" connects the mount. Before that it asks whether the place is still the same: a mount with the wrong place points wrong. | The sky as it is now. The circle is where the telescope looks: here at the pole, parked. |

| | | |
|---|---|---|
| ![Is it at the pole, with the weights down?](screenshots/app-15-unpark.jpg) | ![Where does it look?](screenshots/app-64-lost.jpg) | ![The other page](screenshots/app-11-menu.jpg) |
| "Togli dal parcheggio" asks one thing: is it at the pole, with the weights down? From there the mount counts. | A mount that has just been switched on and does not know where it looks: at the pole, on a star, or skip it and move by hand. | "Altro", all the rest: the pages, the place, the lowest height, the clock, night and day. |

The first time, the phone needs a certificate to give its position to the page. The app says how:

| | | |
|---|---|---|
| ![How to install the certificate](screenshots/app-81-safe-own.jpg) | ![The site, typed](screenshots/app-16-typed-site.jpg) | ![The clock of the telescope is wrong](screenshots/app-14-clock.jpg) |
| Once for each phone. | Without GPS: latitude and longitude by hand. | The clock of the telescope is compared with the one of the phone. |

## 2. The axis to the pole

| | | | |
|---|---|---|---|
| ![Before it starts](screenshots/app-90-pole.jpg) | ![It turns](screenshots/app-91-turns.jpg) | ![What to turn, and how much](screenshots/app-92-live.jpg) | ![Done](screenshots/app-93-there.jpg) |
| "L'asse al polo", with a camera that looks along the axis. | The mount turns by itself, three pictures: the stars turn around the axis, so the app knows where it is. | How far to turn each knob, live, while a hand is on it: up 12′, right 5′. The circle is the pole, the cross is the axis. | "Ci sei". Tighten the screws, and look whether it stays. |

## 3. Move it by hand, and say which star it is

| | | |
|---|---|---|
| ![Arrows](screenshots/app-60-move.jpg) | ![Speeds](screenshots/app-60-speeds.jpg) | ![With a game controller](screenshots/app-61-pad.jpg) |
| "Sposta": it moves as long as a finger is on an arrow. Above the arrows, how far each axis is from home. | Four speeds, and on a mount that lets us, how fast each of them is. | A game controller does the same: the stick moves, the circle (B) is STOP. |

| | | |
|---|---|---|
| ![Is the star in the middle?](screenshots/app-62-align.jpg) | ![Aligned](screenshots/app-63-aligned.jpg) | ![It would touch there](screenshots/app-64-touches.jpg) |
| "È già qui": the star is in the middle, so the mount learns where it looks. | From here on it goes to the right places. | "Qui quasi tocca" marks where the tube almost hits the tripod. Past a mark no arrow and no goto takes it. |

## 4. Choose what to look at

![The sky under a finger, a name, Go, and the telescope gets there](tour/choose.gif)

One finger drags the sky, two make it larger; then "Cerca", a few letters, "Vai".

| | | | |
|---|---|---|---|
| ![Search](screenshots/app-4-search.jpg) | ![A few letters](screenshots/app-5-typed.jpg) | ![Chosen](screenshots/app-6-chosen.jpg) | ![A tap on the sky](screenshots/app-10-tap.jpg) |
| "Cerca" begins with what is well placed now, and how high it is. | A few letters are enough. The keys are ours: the ones of the phone are white, and they cover STOP. | What it is, how large, how high, whether it rises or sinks. | Or a tap on the sky. |

| | | |
|---|---|---|
| ![Tonight's best](screenshots/app-best-list.jpg) | ![The page of an object](screenshots/app-best-object.jpg) | ![The frame of the camera in the sky](screenshots/app-best-frame.jpg) |
| "Il meglio di stanotte": the objects worth a look with this equipment, in the order of the night, with the dark and the Moon. | "Foto e dati": a picture, the size, the distance, when it stands highest. | What the camera sees, as large as it is. |

| | | |
|---|---|---|
| ![Equipment](screenshots/app-best-gear.jpg) | ![A setup](screenshots/app-best-setup.jpg) | ![What the eyepiece sees](screenshots/app-best-circle.jpg) |
| "Attrezzatura": telescopes, eyepieces, Barlow lenses, cameras. | A setup is put together from them: magnification, field, exit pupil. | The field of the eyepiece in the sky. |

## 5. Go

| | | | |
|---|---|---|---|
| ![On its way](screenshots/app-7-travel.jpg) | ![Stopped half way](screenshots/app-8-stopped.jpg) | ![Arrived](screenshots/app-9-arrived.jpg) | ![Refused](screenshots/app-15-refused.jpg) |
| "Vai", and how many degrees are left. | STOP half way: how far it is from there, and "Vai" goes on. | There. It follows the stars, and says at what time the object gets too low. | Under the horizon, or near the Sun, it does not go. |

## 6. Guiding

| | | | |
|---|---|---|---|
| ![Which camera guides](screenshots/app-31-which.jpg) | ![Ready](screenshots/app-32-ready.jpg) | ![It learns](screenshots/app-33-calibrating.jpg) | ![It guides](screenshots/app-34-guiding.jpg) |
| "Guida": first which camera, once. | One button. | The first time of the evening it learns how the mount moves: six steps, about two minutes. | Then it guides: the star, how much it wobbles, and the graph of both axes. |

| | | |
|---|---|---|
| ![Settings](screenshots/app-35-settings.jpg) | ![The star is lost](screenshots/app-36-lost.jpg) | ![The same on the sky](screenshots/app-37-lost-sky.jpg) |
| "Guida bene": the star wobbles by less than one point of the picture. Below, what can be changed while it guides. | A cloud: it waits, and goes on when the star is back. A tap on another star guides on that one. | Every page says it, not only this one. |

## 7. Pictures, with their flats and darks

The three buttons at the top are the order of the evening: flats, pictures, darks. Each one says how many there are and which is next.

| | | | |
|---|---|---|---|
| ![Flats](screenshots/app-flats.jpg) | ![A flat](screenshots/app-flats-running.jpg) | ![How many seconds](screenshots/app-41-number.jpg) | ![Before the start](screenshots/app-44-dither.jpg) |
| Flats: what light they need. | It finds the time of each one by itself, and sees when the light is uneven. | How many pictures, how many seconds, which ISO. | How long the series takes, and what it costs to move the stars a little between two pictures (dithering). |

| | | | |
|---|---|---|---|
| ![A series](screenshots/app-42-series.jpg) | ![Pictures while it guides](screenshots/app-50-both.jpg) | ![Pictures are being taken](screenshots/app-51-asks.jpg) | ![The end of the series](screenshots/app-43-finished.jpg) |
| The last picture, and at what time the series ends. The phone can be away: the telescope goes on alone. | The sky says it too: it guides, picture 1 of 20. | Another "Vai" during a series asks first. | Done. |

| | | | |
|---|---|---|---|
| ![Darks for these pictures?](screenshots/app-darks-asked.jpg) | ![The cap](screenshots/app-darks-cap.jpg) | ![There was light](screenshots/app-darks-lit.jpg) | ![Darks done](screenshots/app-darks-done.jpg) |
| It knows which darks these pictures need: now, or later at home. | "Metti il tappo": the cap on, and it starts. | It sees when the cap was not there. | Done, and written in the list on the telescope. |

## 8. Park, and switch off

| | | | |
|---|---|---|---|
| ![Park?](screenshots/app-16-park.jpg) | ![On the way to the park](screenshots/app-12-parking.jpg) | ![Switch off?](screenshots/app-71-off-asks.jpg) | ![Off](screenshots/app-73-off.jpg) |
| "Parcheggia" asks once: look at the cables. | On its way home. | "Spegni" stops the telescope, the guiding and the pictures, then the machine. | Now the current can be cut. |

## When something goes wrong

| | | |
|---|---|---|
| ![No contact](screenshots/app-13-lost.jpg) | ![It sinks](screenshots/app-62-sinks.jpg) | ![The guide camera is gone](screenshots/app-63-cable.jpg) |
| No contact with the telescope: the app shows no position rather than an old one, and tries again by itself. | What it follows gets too low. | A cable that came off: it no longer guides, and the pictures go on. |

## By day

At night every point of the screen is red on black. By day ("Schermo", "Giorno"):

| | | | |
|---|---|---|---|
| ![The sky by day](screenshots/app-day-sky.jpg) | ![Search by day](screenshots/app-day-search.jpg) | ![Guiding by day](screenshots/app-day-guide.jpg) | ![Pictures by day](screenshots/app-day-pictures.jpg) |

## To make these pictures again

By day the sky of the tests has a Sun in it. `LONGITUDE` and `TIMEZONE` put them where it is night. Set them before the second copy (`compose.second.yaml`) starts, because INDIGO needs the time zone too. The Pleiades must still be east of the meridian, and stay there until the scripts end: after the meridian INDIGO turns its calibration as for a true mount, but the simulated guide camera does not turn, so the guiding runs away in declination. For ten in the morning, UTC, at the end of December:

```sh
export LONGITUDE=135 TIMEZONE=Asia/Tokyo
scripts/app_walk.py; scripts/app_best.py; scripts/app_evening.py; scripts/app_darks.py; scripts/app_off.py; scripts/app_safe.py; scripts/app_pole.py
scripts/app_film.py docs/tour/choose
```
