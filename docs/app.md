# The app: how it is made, and why

`app/` is plain files that the gate serves read-only at `/app/`. No framework, no build step. The page talks to INDIGO through the WebSocket at `/`.

| File | What |
|---|---|
| `main.js` | the page: STOP first, then the orders, then what is drawn |
| `indigo.js` | the mirror of INDIGO's properties, and a connection that comes back by itself |
| `guard.js` | the refusals (horizon, Sun, the way there), the hour at which something sinks, and the sums they need. No page in it: the keeper runs it as it is ([keeper.md](keeper.md)) |
| `reach.js` | where the tube touches. Only the keeper judges with it; the page knows what it says |
| `mount.js` | what the mirror says of the mount. The keeper reads it too |
| `guide.js` | the guiding: its page, its graph, its orders |
| `pictures.js` | the pictures: their page, their orders; the orders for a series of any kind |
| `calibration.js` | flats and darks: their pages, what is still missing, what comes next in the evening |
| `flats.js` | the time of a flat, and when its light is uneven. No page in it |
| `darks.js` | the list of darks (`docs/darks.md`), and which ones a picture needs. No page in it |
| `raw.js`, `raw-worker.js` | what a raw file says of itself (camera, ISO, seconds, temperature), and how its light lies; the second asks for the file, in a thread of its own. No page in the first, and Node can run it |
| `files.js` | the files on the telescope: their names, and what is in them |
| `devices.js` | which cameras, what moves the mount for the guider, the focal lengths |
| `parts.js` | the pieces that the pages are made of; `view`, a picture from INDIGO |
| `picture-worker.js` | gets a picture, makes it small, finds its stars and where it looks, in a thread of its own |
| `shift.js` | the stars in a picture, and how far they moved. No page in it |
| `focus.js` | how wide the strongest star of a raw picture is, without the hot points of the sensor. No page in it |
| `pole.js` | the axis to the pole: its page, its turning, its pictures |
| `axis.js`, `axis-worker.js` | which stars are in a picture of the pole, and where the axis is. No page in the first |
| `pole-stars.js` | the 167 stars within 12 degrees of the pole, to magnitude 7, out of the sky's own tiles |
| `solve.js` | where a picture looks: its stars against those of the sky. No page in it |
| `spots.js` | the stars in a picture, with the smallest error in their places. No page in it |
| `best.js` | tonight's best, and the page of an object |
| `night.js` | the sums for it: the dark, the Moon and its light, when an object stands well, what it is worth, how much a telescope sees. No page in it |
| `setups.js` | the equipment, and the setups that are put together from it |
| `objects.json` | what the sky does not say of an object: constellation, axes, distance, Caldwell, double stars, how often people look it up. Made by `docker/pictures/recipe.py` |
| `text.js` | every word that he reads, and the Italian names of the objects |
| `sky.js`, `sky-worker.js` | the sky, in a thread of its own |
| `sky/` | not in git: `./stargazer sky` builds it from `docker/sky` |

**STOP.** The handler is wired before anything else and sends from the finger's own `touchstart`, on every connection that is open. Not `pointerdown`: while another finger
scrolls a page the browser gives none for a second one, and STOP did nothing (found by `app_stop.py --work`, in Chromium). It leaves twice, under one name: to the brake inside INDIGO, by way of the keeper, and as `POST /stop` past it ([keeper.md](keeper.md)). Without an answer in one second the app opens a new connection and sends it again, on both ways. Without a line it says so, and STOP leaves as soon as the
line is back. After it everything stands still: with the abort goes `MOUNT_TRACKING` off, or a mount that is stopped goes on after the stars (measured: the abort alone
leaves it on). The brake gives four orders, one after the other: abort of the mount, following off, abort of the guider, abort of the pictures. An INDIGO without the brake gets the same four from the page. **It ends the running picture too**: the mount no
longer follows, so the stars of that picture are lines from here on, and a camera that goes on for ten minutes says that something is still happening. The pictures that are done
stay on the server. What still moves, follows or guides after five seconds is an alarm. "Vai" starts the following again, with an order of its own before the goto, which the keeper sends with it: a StarGO goes back to what it did before (docs/findings.md). The abort alone is for the orders that end another one first (`free()`).
STOP never asks. "Basta guidare" and "Basta foto" end one thing only, are on their own pages, and look like any other button.
It is an outline when nothing moves and full when something moves, or when nobody knows. The menu says how long the last one took, on that phone.

**Off.** "Spegni" is in the other page, only where the machine has a door for it: `/off` answers 204 in the package, the simulators have none. It asks once, then a POST: nginx passes it to a socket of systemd that only nginx may open. The script gives STOP, and asks the keeper whether the mount stands: one that still
moves keeps the machine on, because afterwards nobody could stop it, and the page says so; a camera that does not answer does not. Then `sync` writes the
last picture, the answer comes, the machine goes. INDIGO needs no rights for it. The page counts 20 seconds and says that the current may be cut. MEASURED on the Orange Pi PC Plus: the kernel of the next start
begins 18.5 s after the order to restart, and U-Boot is in that number. Pulling the current without all this is mostly harmless too (ext4), but for the picture that is being written.

**The keys** of the search are ours, laid out as on every phone: the phone's own are white, and they cover STOP. They are 36 points wide.
A name begins with a capital and goes on in small letters; ⇧ gives one capital, and pressed again all of them. The caret goes where a finger taps, before or after that letter.

**Back to the telescope.** "Telescopio" is one movement of 0.7 seconds. A new position that comes in the middle waits for its end: it used to cut it short with a jump
(found by the owner on his iPhone; `app_walk.py follow` sends one at the worst moment).

**The truth.** The page keeps no state of the telescope: it draws the mirror, again and again. After one second of silence it asks INDIGO something that it always
answers; two seconds without an answer and the page says "Nessun contatto" and shows no position. The same happens the moment the phone puts the page away.
A mirror is shown only when it is whole.

**Orders.** INDIGO is silent when it refuses. `ask()` gives every order its condition and its time limit, and says in words what did not happen.
An order during a movement is dropped by INDIGO, so "Vai" and "Parcheggia" first stop what runs.

**By hand.** An arrow moves the telescope as long as a finger is on it. The finger that goes up, another page, a phone that is put away: each of them ends it. The end that the page cannot give, when the phone goes away, comes from a brake inside INDIGO (`drivers/aux_brake`): the page tells it every 0.2 s that the finger is still there, and 0.8 s after
the last time it releases both axes, and once more at each word of a mount that still turns. On the simulators, with the line cut under a finger, the movement ended after 0.6 to 0.7 s. **Which arrows are on, the keeper says** ([keeper.md](keeper.md)), for each arrow and each speed: they are off when the telescope is
parked, guides, takes pictures or goes somewhere, and when the arrow leads into the ground, to the Sun or to a mark; the page says why. The keeper also ends an arrow that is held. `app_walk.py hand` and `app_keeper.py marks` try it.

A game controller paired with the phone (the browser's Gamepad API, "standard" order of the buttons) does the same on every page, with the same limits. The cross presses the arrows, the shoulders change the speed; the left stick moves eight ways, faster
the further it leans; the second button (B, or the circle) is STOP, and after a STOP the stick must be let go before it moves anything again. The first button (A, or the cross) says "it is in the middle" (below). A controller that goes away ends the movement. The phone stays awake meanwhile, because nobody touches it.
Tried with a DualShock 4 on an iPhone (the cross and the shoulders) and with a made-up one. Two things of the iPhone, READ in WebKit and seen on it: it listens to the controller only for a page that keeps asking, and gives it only to a page that has been touched
since one came back to it. The second cannot be asked for: the page says "Tocca qui".
A third, READ there: a page that has not had the controller yet gets it when a button is pressed, not when the stick leans. And MEASURED once on the iPhone, cause not known: connected while the page was open, the controller was not seen until the page was closed and opened again. So connect it first. Whoever has used one before reads this under "Sposta" as long as the page sees none.

**How fast the four speeds are** can be chosen on a mount that lets us (a StarGO with our driver, `X_STARGO_SPEEDS`): under the four buttons, slower and faster for the first three. The mount has only whole parts of one speed (docs/findings.md), so these
are the steps: on an M-Uno 265 times the stars, 132, 88, 66, 53, 44 and so on for the third, 132, 66, 44, 33 down to 1 for the first two. They start as 1, 4 and 88. Each of the four buttons says its own. The fourth has only the three
values of the mount itself (`X_STARGO_TOP_SPEED`), and they are the speed of a goto too; the mount forgets all of this when it is switched off, so the keeper keeps what was chosen (the speeds, the fastest one, the way of the arrows), for every phone, and gives it back before the mount may move ([keeper.md](keeper.md)). The first speed is then no longer the one that the guiding uses, which stays as it is. The keeper gives the mount these numbers with each choice of a speed, because the mount cannot be asked which it has.
The stick reaches the fastest speed only at its rim, where the hand feels that it is there; the others share the way up to it.

**North and south of a StarGO.** Its motor turns the same way for the same arrow, so on one side of the meridian north goes to the south (`docs/findings.md`). Two hands want two things: next to the mount, or at the eyepiece, which turns with the tube, the same
arrow must do the same; on the map north must be north. So the page asks ("Nord e sud seguono"): the mount, which is the default, or the sky. With the mount the two arrows change their names with the side, so what is written on them is always true.
Only a mount that offers the switch (`X_STARGO_ARROWS`, ours) shows it.

**One star or more.** A mount that lets us choose how it aligns (`X_MOUNT_ALIGNMENT`; the page looks for that, and not for the name of the mount) has "Allineamento" in "Attrezzatura": "Una stella" or "Più stelle". What is marked is what the mount says, and with more stars the page says how many it has and how many it can have, also in
its words ("3 stelle su 24", `X_MOUNT_ALIGNMENT_STARS`). Each "È già qui" from another place adds one. While the mount moves or follows the sky the two buttons are off, and the page says why. After a change the mount does not know where it looks: the page says it, and the map asks, as after switching on ([keeper.md](keeper.md)).

**How far from home.** "Sposta" says for each axis how many degrees it is away from home, the pole with the weights down, by the count of the mount: the right ascension grows to the west, the declination is negative while the tube is in the west of the pier. These are
the numbers to say when somebody at the mount finds where something would touch; right ascension and declination change with the time and do not help there. On the pole itself the right ascension cannot be read from where it looks: a dash. They stand above the arrows, to be read with a finger on one.

**Where it touches.** A tube, or the camera behind it, can hit the tripod, and where depends on the telescope, on what hangs on it and on the mount: nothing here calculates it. Whoever uses it leads the telescope with the arrows to where
something almost touches, and presses "Qui quasi tocca". That is a mark: the degrees of both axes at that place, so it stays true at any hour and for any star. From then on the page does not go there.

- *The limit* is one of the right ascension axis, for each side of home, and it depends on the declination: between two marks of a side it goes straight from one to the other, beyond the last one it stays (`app/reach.js`). One mark on a side
  is a limit for all declinations. A side without marks has none. It stops some degrees before (2 at the start, 1 to 10, "Si ferma prima del segno").
- *The keeper judges it, not the page*: an arrow, "Vai", the park, and what follows the sky, with every phone off too ([keeper.md](keeper.md#where-the-tube-touches)). The page asks and shows: which arrows are off, that "Vai" is not there and why, and the hour at which the following ends, with an alarm in its last quarter of an hour.
- *By hand* the arrow that leads deeper is off, and one that is held ends by itself; the others lead out. It ends earlier the faster it goes.
- *On the pole* a StarGO does not say where its right ascension is, so with marks "east" and "west" are off there until the declination has moved a little.
- *One list*, kept by the keeper for every phone. It is about what is mounted now: with another tube or camera the marks are taken off and made again. It is not a safety device: a motor that slips, or a home that was given at
  the wrong place, makes the count wrong, and the marks with it.

**A mount that does not know where it looks.** A StarGO that has just been switched on says so, and one whose way to align was changed (`MOUNT_SIDE_OF_PIER` without a side: a patch of ours to its driver). Then the app shows no position, goes nowhere by itself, and asks: at the pole with the weights
down (`MOUNT_HOME_SET`), on a star (he brings it there and names it: `SYNC` of the agent), or never mind. After "never mind" it moves only by hand, and the page says that it cannot keep it away from the Sun. "È già qui" on a chosen star corrects it at any time;
it asks once, because a wrong answer sends every later goto to a wrong place.
With a controller his eye is at the eyepiece, so its first button says the same at once, without the question: for the star he has chosen, or else for the place where the mount was last sent. The page names it before he presses, and says afterwards what it
learned. While the mount moves, is parked, guides or takes pictures it only says why not. `app_walk.py here` tries it.

**The park.** Into it and out of it the app asks once, always. Out of it the mount is told that it stands at its home (`MOUNT_HOME_SET`: the pole, with the weights down), so it counts again from there,
whatever it believed before, and it stands still (the simulated mount begins to follow the stars as soon as it is out); that is why the question is about where the telescope is, and not "are you sure". Parked, the card has no "Vai": the agent leaves the park by itself before a goto, and nobody would have been
asked. On the way to the park there are no degrees left to read: a StarGO does not say where it parks, and its target is still the last star. `app_walk.py park` tries it. A StarGO that has just been switched on says that it is parked *and* does not know where it looks (MEASURED). Then the second counts: the app asks "Dove guarda?". The home takes it out of the park by itself (MEASURED); before a star, and before "Salta", the app orders the way out, and nothing follows the stars until he asks.

**"Parcheggia qui"**, under "Sposta", is for the one who has led the mount home by hand, to its marks. It asks once, tells the mount that this is home, and parks it there without a movement. It parks at no other place on purpose: out of the park the mount is told that it
stands at home, and from anywhere else it would count wrong.

**The name of the mount.** INDIGO calls a device after its driver, and the driver "Mount LX200" is for a dozen brands. Once connected the mount says its model (`MOUNT_INFO`), and from then on the page calls it by that, also before the next connection: every StarGO is "Avalon StarGO".

**The site** is the one in INDIGO, because the mount works with that; the phone's copy only fills it when it is empty. Before each connection of the mount the app asks "Sei ancora qui?": a mount that begins with the wrong place points wrong. **The clock** of INDIGO's machine is read from
the `Date` of the gate's answers, which is the same machine. The EAGLE CORE has no battery for its clock and begins with the time at which it was switched off; without a network the phone sets it (`docs/protocol.md`, "Time").

**The focus of the guide camera** comes before the first guiding of an evening: without a star there is nothing to guide with, and the one who turns the knob by hand in the dark has to see what he
does. "Metti a fuoco" asks INDIGO's guider for pictures only (`PREVIEW`), one after the other, and nothing has to be touched between one and the next:

- *The number* is the width of the strongest star, in points: twice the mean distance of its light from its middle. It does not depend on how bright the star is, nor on the exposure. Smaller is better; the words say whether
  it is better or worse than the number before it, and which was the smallest. A disc out of focus counts for two thirds of its diameter.
- *It reads the raw picture* (`CCD_IMAGE`), not the preview: in a small JPEG, stretched by INDIGO, a hot point of the sensor looks like a star. Each point counts for no more than the third of its eight neighbours, and
  hot points are gone, up to three in a heap. Then the star is looked for among points of 1, 2, 4, 8 and 16 (`spots.js`): a faint disc 180 points wide is lost in the noise of single points, and not in the one of large ones.
- *What he sees* is the picture with the sky black and what stands out of its noise bright, a ring around the star, and the star alone, enlarged, in the corner that is furthest from it.
- *"Guida" can be pressed* when the star is narrow enough for INDIGO: 1.8 times the radius in which it measures (READ in `indigo_raw_utils.c`), 14.4 points as it comes. Which star it takes is INDIGO's choice.
- *Exposure and gain* are under the number. The gain goes by tenths of what the camera has.
- *With a calibration* "Guida" starts at once, and "Metti a fuoco" is one of the other buttons.
- *Pictures that somebody else has started* are shown in the same way, and "Guida", "Vai" and STOP end them. INDIGO refuses a guiding while they run.

- *What it costs*: 1.2 MB on the WiFi for each picture of the true camera. To look at one takes 0.33 s on a Raspberry Pi 5 (MEASURED). One is read at a time, and those that come meanwhile are left out.
- *What can deceive it*: a cloud with light on it is a wide star, and the number jumps. MEASURED on 15 true pictures of the pole camera: 13 times a star, nothing in the one where all was covered, and once a bright cloud, 223 points wide.

`app_evening.py focus` tries it, with pictures made as the true camera gave them (docs/findings.md, section 3). NOT PROVED with a true star of the guide camera: on the evening on which they were measured there was none.

**Guiding.** One button. INDIGO does the work in one order (`CALIBRATION_AND_GUIDING`, or `GUIDING` when it is calibrated): it finds the star, learns, guides. The page only
says how it goes. What is on it and where it comes from:

- *The graph* has its past in INDIGO's log, read at `/guiding`; what comes after is in the mirror. The page counts pictures: when INDIGO's count does not go on from ours (the page was
  just opened, the phone was away, somebody started again) it reads the log again. So the phone keeps nothing, and what it shows is never of before. Both lines have the same scale.
- *The verdict* compares the error (RMS of the last pictures, INDIGO's own number) with one point of the main camera: less than that does not show in a picture. Without a main
  camera or its focal length it gives the number and no judgement.
- *How long the learning still takes*: six legs of about eleven pictures each. INDIGO chooses its pulse for eight; the simulator took 7 to 13. The words say "circa".
- *A tap on the picture* starts again with the star nearest to the finger, among those that INDIGO found.
- *Whether a calibration is good for this place.* INDIGO carries it from one place of the sky to another by itself (READ). The app throws it away when the guide camera or the pulses are
  connected again, because then somebody has touched them or it is another evening; "Impara di nuovo" is always there. After a passage over the meridian on a mount that does not tell its
  side of the pier the old one is wrong: the graph gets worse instead of better, and he must press it.
- *Against the drift*: `STACK` 10 is set at every start if it is under 5 (it comes as 1, which switches the integral part off); the gain is INDIGO's 0.5. Both can be changed while it guides,
  with the strength and the exposure. They live in INDIGO. The log is switched on at every start.

**Pictures.** INDIGO takes the whole series and keeps it (`CCD_UPLOAD_MODE` `LOCAL`): the phone can be off. The hour of the end
counts the time that a camera needs besides the exposure, measured between the pictures that this phone has seen; before that it counts exposures only.
With a Canon each picture has two copies, one on its card and one on the machine; without a card the page says that there is only one.

A series that breaks off by itself is an alarm on every page (`Batch failed`, or the camera gone), and the card says how the last series of that object ended, also after the phone was away:
INDIGO's own state looks "Ok" again after the next goto, so the app counts the files instead.

**Folders and names.** INDIGO makes them (`CCD_LOCAL_MODE`, `docs/protocol.md`), as Darkroom expects them. The night is the date of the evening, also after midnight.

| | |
|---|---|
| pictures of an object | `M31/2026-12-29/light/M31_2026-12-29_001.cr2` |
| of a place without a name | `2026-12-29/light/sky_2026-12-29_001.cr2` |
| darks | `calibration/2026-12-29/dark/dark_300s_ISO1600_2026-12-29_001.cr2` |
| flats | `calibration/2026-12-29/flat/flat_2026-12-29_001.cr2` |

Darks and flats are for the whole night and not for one object, so they have a folder of their own. A dark says its seconds and its ISO, so nobody has to open it to know which pictures it is for.
The app reads the kind from the folder and nothing else: a picture that lies elsewhere is none of its business.

**The order of an evening** is the row of three buttons above the pictures: flats, pictures, darks. Each says how many there are of tonight, "adesso" for the one that is next, "mancano" for flats that were not made before the pictures. It is
counted from the files on the telescope, so every phone says the same. Nothing is forbidden: any of the three can be opened and begun at any moment.

**Flats.** The page takes them one by one, each with its own time, because after sunset the sky gets darker from one to the next. ISO 100. So this phone has to stay awake, and the page keeps it awake and says so.

- *The time.* Each picture says how full the sensor was; the next time is the one that would make it half full, among those that the shutter has. The first ones are trials: they lie in `trial/` and are deleted at once. When the
  same time comes out twice, the flats begin. A Canon needs the dial on M for this, and takes the time from `DSLR_SHUTTER`; the page says so when the dial is somewhere else.
- *Not under 1/200 s*: there the curtain leaves a mark (MEASURED: at 1/400 s one edge was 1.5% brighter). Not above 30 s, the longest that the Canon has on M. Beyond that the page says "Troppa luce" or "Troppo buio" and ends.
- *Uneven light.* The last trial is cut in 9 by 9 parts, and a plane is laid through the inner 7 by 7: its slope says by how much the light changes from one edge to the other. MEASURED on the flats of one telescope and camera: 192 of a good
  night change by 5 to 8.4%, 87 that were lit from one side by 33 to 38%. The sky in the pictures of that second night changes by 1% (the middle one), so it was the light and not the telescope. The page says it above 8.5%, the most that a
  good one had: that number belongs to that telescope, and nobody knows what lies between 8.5 and 33%. He can take them all the same.
- *Tonight's flats are only for tonight*, and only as long as the camera stays where it is. The page says both; that the camera was taken off, it cannot know.

**Darks.** A series with the ISO and the seconds of the pictures, after the question whether the cap is on.

- *Is it on?* Light that comes through the telescope is brighter in the middle than in the corners, and the grain of a sensor is not. When the middle ninth is brighter than all four corners by more than three times what the grain
  allows, the first dark ends the series: "C'era luce". Then he can delete what is lit, or keep it. MEASURED on the 280 darks of an archive: 32 have light in them, most of them of two nights, the weakest of 1 s; the other 248 do not come near. All of the
  279 flats have it, and 955 of 1012 pictures of the sky of 1 s or more. Whether the cap was off on those nights nobody remembers: it is what the pictures look like. **Light that comes in evenly, or from the side, it does not see.**
- *Which ones are missing.* When pictures have ended, the page puts next to them the darks with the same camera, ISO and seconds, from the list, and says by how many degrees they miss. It does not judge the difference, because nobody has
  measured how much is too much. It asks once, on its page and before the telescope goes elsewhere: now, later (then it stands under "Dark da fare a casa" until it is made or taken off), or enough. It does not ask when there are darks of the same night, or of
  just that temperature.
- *With what to take pictures*: the ISO button shows the ISO and seconds that have darks already, with their temperatures; a tap takes both.
- *The ISO of the pictures comes back* after flats and darks, unless he has chosen another one meanwhile.

`app_darks.py` tries all of this. The simulated camera takes the same picture whatever the exposure and the cap, so the script makes the light itself; **with the true camera none of it was tried**. What was measured on true files is said above.

**The end after this picture.** STOP and "Basta foto" end the exposure too, and that picture is lost. "Finisci dopo questa", beside "Basta foto", waits for it. INDIGO knows no such order, only a pause in front of
the next picture (`docs/protocol.md`): the page asks for that, and any page that sees INDIGO wait there ends the series and takes the pause back. So the phone can sleep: no other picture is taken, but the series stays
"in corso" until a phone is there again. The order lives in INDIGO and not in the page, so every phone shows it, and a page that is loaded again too. While the stars are moved no picture is being taken: then the end comes at
once. On the last picture the button is not there. STOP is the same as before, also while INDIGO waits. `app_evening.py last` tries all of it.

**Dithering.** Between two pictures the stars are moved a little, on purpose. What the sensor does wrong (dead points, stripes) stays in its place, so when the pictures are added up it is spread out. INDIGO does it with its
guider, and the series waits until the star stands still again. It costs time, so the page does it by itself only when the series is long, says how often and what it costs, and "Sposta le stelle" turns it on or off for that series:
another number of pictures or of seconds, and the rule counts again. The rule is in `dither.js`.

- *What it is worth.* Call the noise of one picture 1, and what the sensor does wrong in all of them alike *p*. In the sum of N pictures the noise goes down with N, the wrong of the sensor only with the number of places on which the
  stars were: 1/N + *p*² / places, squared. A picture takes *e* seconds, a dither costs *c*, and this time is taken from the pictures. The least is left with a dither every √(*c*/*e*) / *p* pictures.
- *What is long.* Against no dithering at all this is a gain when the series has more than twice as many pictures as that. So "long" is not a number of minutes: it is where the time that is spent comes back. With *c* = 15 seconds:

| Series | Rule | Costs | Noise without it, against with it |
|---|---|---|---|
| 9 of 3 s | off (from 45 on) | | |
| 20 of 60 s | every 5 | 45 s, 4% | 1.05 |
| 60 of 60 s | every 5 | 3 minutes, 5% | 1.21 |
| 120 of 60 s | every 5 | 6 minutes, 5% | 1.41 |
| 24 of 5 minutes | every 2 | 3 minutes, 2% | 1.09 |
| 200 of 10 s | every 12 | 4 minutes, 12% | 1.55 |

- *The one guess in it is p = 0.1.* Nobody has measured it for any camera of ours. The rule does not depend much on it: if it is 0.05 or 0.3 in truth, a series of 20 to 120 pictures of 30 s to 5 minutes has at most 9% more noise than with the best rule for that.
- *What one costs* is worked out from the guider's exposure and from how fast its pulses move the star. INDIGO can go on while the star is still on its way (`docs/protocol.md`, "Dithering"), so the page gives it the number of
  pictures to wait: as many as the longest way needs, and five more. On the simulator, with slow pulses (0.44 points of the guide camera for each second), that is 19: one dither took 30 seconds on average with guide pictures of 1 s
  and 60 with 2 s, and the page says 26 and 45. It says "almeno", because INDIGO sometimes waits for some more pictures. How long the way is depends only on the main camera and on the pulses: with 1.35 seconds of arc in each of its points and pulses of half the speed of
  the sky it is 7 pictures, 15 seconds with 2 s each. That one is worked out, not measured.
- *How far.* Up to three points of the main camera, because the colours around a dead point are mixed from it; the page turns them into points of the guide camera, which is what INDIGO wants. If it does not know both focal lengths
  it takes them as equal. The place is chosen at random: INDIGO's own spiral stays within one point of the guide camera the first four times, which can be too little.
- *Only while it guides.* Without a guider INDIGO goes on at once and nothing moves, so the app switches it off and says so, but only for a series that would have had it. If the star is lost each dither lasts until INDIGO gives up, twice the longest that it should need, and the pictures go on.
- *A series that is ended while the stars move* leaves the guider at it for some time more (41 seconds, measured once). Another series that begins right then has its first pictures in that time, and they can be smeared.
- "How far the stars moved" counts the dithers too, and says so.

`app_evening.py between` tries it.

**When a cable goes.** INDIGO's guider stays "Busy" without its camera for some 15 seconds and then gives up; the only words about it are lost on a phone that was away. So the app looks at the
list of devices, which is `Alert` when INDIGO lost one, and at what the guider left behind: phase 8 with a good calibration means that it was guiding and broke off. While pictures go on
that is an alarm.

**A picture has its room before it comes**, from the moment he presses "Prova", "Inizia" or "Guida". The first one used to push the buttons down between the finger that lands and the one that goes up: "Inizia" did nothing, and on the page of
the guiding a tap there chooses another star. `app_evening.py pictures` presses at that moment.

**A picture on the page** comes through `picture-worker.js`: asked for once for each offer of INDIGO, made as small as the screen, and drawn with its red only at night. Everything that takes time is in
the worker: with the picture of a camera of 20 million points, decoding on the page held it for 250 ms each time, and with it STOP.

*Until it is there* the page shows which of two waits it is. From the end of the exposure until INDIGO offers the picture ("esce dalla camera") nobody knows how long it takes: something moves, and that is all. From the telescope to the
phone the server says how heavy the picture is: a bar, and how much of it has come. The picture before stays, dimmed, without its distance and its name. When it does not come, the page says so and nothing moves. All that is said of a picture stands under it, in a room of its own, and over its edge when it is long: it comes and goes, and must not
move the buttons from under a finger. The room stays also while the line is gone.

**How far the stars moved**, from the first picture of the series that this phone saw to the last one, in points of the camera. This is what the guider cannot see: a tube that bends, a field that turns.
It is 40 lines in `shift.js`: the 30 brightest stars of each preview; each pair of stars proposes a movement; the one that at least half of the stars agree on is the answer, and otherwise it says that it does not know.
Single bright points (dead ones of the sensor, which never move) are left out. Compared with the full files of the simulator: 6.8 points measured there, "7 punti" on the page; and 10 for 10 with 500 dead points.
What it cannot do: it needs a phone that was awake at the first picture and at the last; it works on the preview, so on a large sensor its grain is about two points; and it says how far, not
why, nor whether each single picture is sharp. To know that for every picture somebody must read the full files: that belongs in a program on the server.

**What is lost when he moves.** "Vai" and "Parcheggia" during a series say at which picture it is and ask once. Guiding alone does not ask: it costs nothing to start it again.

**What sinks.** What it follows goes down to the lowest height in the end, or to a mark, and there the keeper stops it, also when the phone sleeps. The card says at what hour, and in the last fifteen minutes there is an alarm, on every page.
By day the card says to keep the cap on until the telescope has arrived.

**The axis to the pole**, with a PoleMaster: a camera that turns with the right ascension and looks along the axis. From the first moment the page shows what the camera sees.
When it recognises the stars the mount goes one degree away from the pole in declination (on the pole a StarGO does not say how far it turns, and the turn would not end), turns 25 degrees to one side, 25 to the other, and comes back; from two pictures with a turn between them the page knows
which point of the camera stays still, and that is the axis. It says so at once, and the other turns make it more exact. From then on one picture is enough: "Alza 12′, verso destra 5′", again and again while he turns the knobs, without another turn of the mount.
The page talks to the camera itself, not to an agent, so the guider and the pictures keep theirs.

- *Which stars.* Two points of the picture are as far from each other as two stars of the list: each such pair is a guess, the other points vote, and seven that agree are enough. The focal length is fitted (25 mm and 3.75 µm is what the maker says).
  Nobody has to show it Polaris, and Polaris need not be in the picture. Precession, nutation and aberration are in it; refraction is not, so it aims at the pole as it is seen.
- *How exact.* Made-up skies, 380 of them in seven conditions (noise, stars missing, a camera that looks 5 degrees away): the error is 3 to 10 seconds of arc in the middle and 37 at the worst; one was not recognised, none was wrong.
- *On true noise.* Stars of a known brightness on dark pictures of the real camera, then INDIGO's own stretch and JPEG: with up to 135 dead points in the picture it recognises every one of 48 when a star of magnitude 5 gives 20 units of 255 in one second, also
  under a bright sky. MEASURED between clouds, with the camera on a mount: in one second a star of magnitude 5 gives 140 to 210, and 20 to 22 stars were recognised. So each picture is of one second.
- *The turning* is the hand's own (`move.js`), with the brake, STOP, and the same refusals; a finger elsewhere on the page does not end it. If it ends early, the page says so and nothing moves any more.
- *No stars?* The pictures go on until there are some, and the mount stands still meanwhile. Stars in the first three pictures: it turns at once, he has just pressed the button. Later it says that it sees them, and waits for his finger. Clouds after a turn: it waits there, or, when two pictures
  have given an answer already, goes on without that one.
- *No picture* is another thing, and the page says so: the camera does not answer, so many times in a row, and it is asked again. INDIGO offers the last picture of the time before as soon as the camera is connected (MEASURED); only what comes after the order for an exposure counts as new.
- *While he turns a knob* the number must not be late, or he goes too far. MEASURED with pictures of two seconds, and each one asked for when the one before was read: a number each 3.7 seconds, and 1′ became 14′. So the camera takes one picture after the other, and the newest is read
  meanwhile; a slow phone leaves some out. The page says whether the axis still moves: two answers that are more than 0.1′ apart (MEASURED: within 0.01′ when nobody touches it).
  The rings of the target have their minutes written on them, and when he comes near they grow until the next one is at the edge; who wants no movements on his phone gets the new scale at once.
- *How far it turns* is counted from home, as the mount says it (`reach.js`), and not from where it happens to stand: a run that was ended, and another, do not add up. When it stands elsewhere the page says so, and goes back first. MEASURED on a StarGO: at its highest speed it goes on for 2.5 to
  3.9 degrees after the page has seen the place, so the page says stop 5 degrees before. STOP, "Basta" and a page that was closed leave the mount where it is.
- *He took the camera off?* The phone remembers how it sits on the axis, and since when: "Riprendi" goes on without a turn, "Da capo" is for a camera that was taken off in between. The page cannot see that by itself.

`app_pole.py` tries it with pictures made for where the simulated mount is, with clouds, and with a camera that gives none.

**Where a picture looks.** Each light picture is compared with the stars of the sky, on the phone (`solve.js`, `picture-worker.js`). The page says how far the object is from the middle; "Centra" tells the mount where it really looks, sends it to the object again and takes another trial picture.

- *Which stars.* Those of the package `stargazer-stars`, the same tiles that the sky is drawn from; nothing else is downloaded. Without the package the page says so, and that is all that is missing.
- *How.* As for the pole: pairs of stars propose, the others vote, and seven that agree are a guess. So a picture with fewer than seven stars is not looked for at all. It gives the middle, the turn of the camera, whether it is mirrored, and the true focal length.
- *When it is sure.* Seven can agree by chance: MEASURED, in 7 of 246 small pictures (800 x 600) of nothing. So each guess is counted again among fainter stars, 1.5 for each point of the picture, and two in five of the 40 points must lie on one. MEASURED on 60 true pictures, each with nine focal lengths from 20% too short to 20% too long: 23 points or more agree in the right answers, 11 or fewer in the wrong ones, and 16 lies between. With fewer or more stars than 1.5 for each point the two come nearer to each other. That the focal length is the one that was typed proves nothing: typed 6% wrong, the true ones were found outside of that range, and the false ones lay in it.
- *How far it searches.* First around the place that the mount says, then wider. The whole sky only for a trial picture, and only while the page is shown: it takes long, and a series would begin it again with each picture.
- *What it teaches the mount.* Only a place that is still true. A picture that was there before this phone listened (INDIGO offers its last one at every new connection) or a mount that was moved since: then it says how far the object was, and "Centra" is not there. A mount that stands still has lost the sky meanwhile, and that is counted in (`behind`).
- *"Centra" is several orders*: sync, goto, picture. A STOP between two of them ends all of it: each order says how many STOPs there were when he pressed, and the keeper refuses what is older than the last one. The same is now so for "Vai".
- *The frame in the sky* is turned as the camera is, from the first picture that was recognised.

`app_solve.py` tries it with pictures made for where the simulated mount is, wrong by some minutes of arc, by 25 degrees, with too few stars, turned by the camera, with a line that is slow or fails, and without the package.
With `PICTURES=folder` its part `own` takes true pictures (the folder has a `list.json`: see the function); they are not in this repository.

**The light of the polar scope** is on the same page, for who looks through it instead: ten buttons, 0 is off. Only a mount that offers it (`X_STARGO_POLAR_LIGHT`, ours) shows them. The StarGO does not say how bright it is, so the page shows the last number
that was given through INDIGO, and what is changed with the keypad is not seen. Not tested: nobody has seen the light go on with it yet (`docs/findings.md`).

**Who ended the last movement** is a line in the menu: the finger, the controller, STOP, a page that was put away, a line that was cut, and after how long. A movement that stops by itself can be asked why.

**Tonight's best** is fifteen objects out of Messier's list, Caldwell's, the planets, the Moon and twenty double stars, in the order in which the night takes them away. Everything is weighed in magnitudes, so it can be summed (`night.js`):

- *What tonight takes*, at the best moment that is still to come: the air (0.2 magnitudes straight up), and the light of the Moon (Krisciunas and Schaefer, 1991). A galaxy looked at loses as much as the sky gains, a picture and a cluster half of
  that, planets and double stars nothing. So the hour that it proposes is before the Moon for a galaxy, and the highest one for a planet. "Si vede bene" is as long as it is above 30 degrees and not more than a magnitude worse than then.
- *How much it stands out*: the brightness of its surface against the sky of the place, which he chooses once out of four. A nebula whose brightness nobody gives is only proposed to a camera.
  It is the average of the whole object: M 42, whose middle is much brighter than the rest, stands lower in the list than it deserves, and under the sky of a city it is not in it.
- *Whether it fits*: too large for what is seen now; for a camera also too small. Of a double star it is the distance of the two that counts, so a camera is hardly ever sent to one.
- *Whether it is a wonder*. No catalogue says that M 42 is one and M 39 is not, and the sums alone put dull clusters at the top. People do: it is how often the article of each object is read in the English Wikipedia, the middle month of a year.
  Planets have articles that are read for other reasons: for them it is how large they look. A double star counts at most as much as Albireo, because nobody looks Rigel up for its companion.

**What looks at the sky** is not asked: with a camera that is connected it takes pictures, without one the setup that he chose last counts: with an eyepiece he looks through it, and with a camera that is not connected the sky shows how much it would see, and the words say that it is not there. That one takes no pictures; as soon as it is connected it is the one in use, with the focal length of the setup when this phone connects it. He may say otherwise: a setup that he chooses while another camera is connected counts until he takes that one ("Usa …"). "Usa questo" always answers: what is missing. The camera says its own sensor, and its focal length is the one that INDIGO has.
The field of an eyepiece comes from its field stop when he knows it, else from the apparent field that is written on it. The equipment is one file on the telescope, `/gear.json`, which nginx reads and writes by itself (64 kB at most, only for our own page):
every phone finds the same. The phone keeps a copy, for a telescope that is new.
"Elimina" asks first, and says how many setups would be left without that piece. Nothing moves meanwhile, and "No, tienilo" stands where "Elimina" was, for a finger that presses twice. Until 2 January 2027 it was "Togli", and deleted at once: the owner lost his setups with it.

**The frame** in the sky, and on the pictures of the survey, is as large as what is seen (`app_best.py frame`). It is whole where the telescope looks. While he looks somewhere else the same one is drawn in dashes in the middle of the screen, and he
drags the sky under it to see what would be in it there; "Telescopio" brings him back, and the dashes go away. At night a second colour is not possible, so they differ by the line. How the camera is turned nobody knows until a picture has been
compared with the stars: until then both are drawn with the long side east-west, and the page says so. The engine has lines of one width and no dashes, so each frame is 48 narrow pieces: 2.9 ms for each picture of the sky on the Raspberry (MEASURED), no memory lost after 12000.

**The pictures** are a package of their own, `stargazer-pictures`: photographs that their authors gave away, each with the name and the licence under it, and around every object the Digitized Sky Survey, whose scale is known, so a frame can be drawn on it.
At night they are behind a red glass: a layer that multiplies them with red, larger than the picture itself, because where two edges are blended some white went past it. Without the package the app has no pictures, and works.

**From near** the sky shows the object itself. Its picture begins when the object takes a tenth of the field (the width of the phone) and is all there at 35%: the owner asked for "30 or 40%, more and more as one zooms", and until 2 January 2027, when it began at 30% and was whole at 80%, he found it too late. It is the Digitized Sky Survey
again, in a cut of 1.6 times the object with a soft edge, north up, 1534 of them, and it lies on top of the discs that the engine draws for stars: so the discs turn into the true stars, in the same places (`app_near.py stars` measures it).
On the plate the middle of M 42 is one burnt patch, and the digital surveys are no better there: holes, seams, the same patch. So M 42 is a photograph of December 2024, which `docker/pictures/near.py` laid on the stars of the plate: 627 of them, 1.3 seconds of arc apart (MEASURED).
Another object gets one with `"near": true` beside a photograph in `photos.json`; its author is then named in "Foto e dati" too.
At night it is gray, as bright as the mean of its three colours times 0.6, and then only the red of it reaches the screen. Gray, because in the red of a blue nebula there is nothing (the Pleiades); 0.6, because the middle of M 42 was as red as red can be, and no name could be read on it.
A picture that goes out of sight gives its memory back. The most that the sky has together are 117 MB, around M 35 (COUNTED over all objects and forty zooms); in 95% of the cases it is under 67 MB.

**The planets** are globes, as large as they are: until 1 January 2027 they were dots with a halo at any zoom, because the engine had no surface for them but the Moon's. From far a planet is a dot, as large as it is bright, like a star; its globe comes out over the dot when it is as wide as that, and at half as wide again the dot is gone (`nearer`). Until 2 January 2027 the dot went away around a globe of one point, and Mars was not to be seen between a field of 58 minutes of arc and one of 10. Size, flattening, pole and turn
are the ones of the IAU, so the light side, the rings and what looks at us are those of the moment; the Moon has its libration, and its relief, which makes the shadows along the edge of the day. Checked against JPL Horizons for two evenings (`app_planets.py numbers`): the size is the same to 0.02 seconds of arc, the lit part to 0.1%, the latitude in the middle of the disc, and with it the opening of the rings, to 0.02 degrees; the moons of Jupiter are within 0.2 seconds of arc of their places, Titan and Rhea within 0.02.
In the picture itself Jupiter, Mars, Venus and the Moon are as wide as they should be to a third of a point, from 39 points (the Moon 20) to half the screen (`sizes`), and the faces of Mars and of the Moon are the right ones to half a degree (MEASURED once, against their maps turned as Horizons says). So the frame of an eyepiece shows a planet as large as the eyepiece does, if it is large enough there to be a globe: a smaller one is its dot. Only the Moon, in a view of more than 13 degrees, is larger than it is: 16 points.
At night the globes are gray, as the photographs: in the red alone the Great Red Spot is as bright as what is around it. Where the frame is larger than the mark of the telescope the mark is not drawn: it covered a fifth of Jupiter.
The surfaces are 12 MB in `sky/data/surveys` (`docker/sky/surfaces.py`), and a phone loads only what it looks at. They are as sharp as the screen until the globe is twice as wide as it; the Moon could have more (20 MB for the next step).
- *The Great Red Spot* stands where it is. It wanders, so the engine turns Jupiter by the spot itself: 100.0 degrees of System II on 1 January 2027, 19.5 degrees more each year. That is READ off the graph of JUPOS (September 2025 to November 2026) and MEASURED on seven pictures that observers made between 20 and
  30 December 2026 (ALPO-Japan), which differ by 0.6 degrees. The engine's own number would have brought it 29 minutes late. The speed is not steady: **once a year somebody should look at the graph (jupos.org) and correct `rot_w` in the engine's patch**; a month's drift of 1.6 degrees is three minutes.
- *What is not true on it*: the map is one of 11 December 2025, from Hubble. The belts and ovals at other latitudes drift at other speeds, by many turns in a year: only the spot is at its place, the rest is what Jupiter looks like and not where it is. The same holds for Saturn, Uranus and Neptune, whose maps are older.
  Venus is drawn with the clouds that a camera sees in ultraviolet; to the eye it is white. Mars has no dust storms, and its polar caps do not follow the seasons.
- *The moons*: Io, Europa, Ganymede, Callisto and the eight large ones of Saturn stand where they are, with their shadows on Jupiter; in the shadow of their planet they are not seen (`eclipse`, against the minutes of Horizons). The small ones are not drawn: the engine knows only where they were in March 2021, and Amalthea would be 66 degrees along its orbit from its place, Phobos 160.
- *Not measured yet*: the time of a frame and the memory with the globes, before and after, on a machine that does nothing else (`work`), and the lost graphics with them (`app_sky_back.py`). Nothing of this was seen on a phone.

**How many stars** follows the zoom, and is the engine's own sum: the faintest star is the one whose disc can just be seen. MEASURED at 390x844, with the size of the stars that we give it (`BRIGHT`): magnitude 6.5 in the view that the app opens with (75 degrees), 8.5 in 30, 10.9 in 10, 13.5 in 3, 16 in 1.
Its own list ends at 7. The others are 37 million stars of Gaia DR3 to G 15, a package of their own, `stargazer-stars` (`docker/stars/recipe.py`), in 20000 files. MEASURED in the densest part of Sagittarius, from 75 degrees down to 1: each step loads 2 to 32 files, 1 MB at most, in 0.1 to 2.5 s, and the engine grows from 17 to 74 MB; a frame with all those stars takes 30 to 85 ms of work on the Raspberry, as much as one of the whole sky. Without the package the sky ends at 7, as before.
A finger does not find the stars that only Gaia has: they are everywhere and have no name. In the middle of something large, with nothing else near, it finds the large thing.

**The refusals.** Below the lowest height that he set (15 degrees at the start; one for all phones), and within 20 degrees of the Sun, which has no switch. They judge where a target is when he presses, and the way to it, not where it will be in two hours. The marks of "Where it touches" are judged with them. All of it is judged by the keeper ([keeper.md](keeper.md)): the page asks before he presses, and shows the answer; it asks again when something has changed, and once a minute, and meanwhile the card keeps the answer before (`app_walk.py steady`). When only the way is wrong the card says what would happen on it (the telescope, while it turns, would point lower than the limit that he set, or pass too near the Sun), and names a famous object that he can go to first, and from which the goal can be reached: a button that chooses it, and moves nothing.
A mount that the keeper stopped says why, in the line of the alarms, until something may move again. After a parking that ended half way it says that the telescope stands in between, and what to do: a lower lowest height and the parking again, or the arrows.

**The screen.** "Schermo, se non lo tocchi: Resta acceso" keeps it on as long as the app is in front; this phone remembers it, and at the start it is off. An iPhone gives that to a page only after a tap (READ: WebKit's `WakeLock.cpp`):
when the app has been closed and is opened again, it begins with the first tap; when it only was in the background, by itself. What the phone refuses or takes back is asked for again at the next tap (`app_awake.py`, with a lock that only imitates WebKit's).

**Two phones.** One commands. The other one reads "Comanda un altro telefono", sees everything, has STOP, and may take over ("Comanda tu"). Without the keeper there is only STOP, and a line on every page says so. When the keeper or INDIGO has fallen, every phone says when, for how long and what was stopped, until somebody presses "Ho letto".

**Where it points** stands under the state, at the top: right ascension and declination, J2000, as INDIGO gives them. A mount that does not know where it looks shows none. A goal that has no
name, because something else than this page chose it, is called by its coordinates.

**Where he looks** is another thing once he has turned the sky: small, above the card, stands how much of it he sees from side to side ("Campo 1,2°"), and, while the view does not follow the telescope, which place is in the middle ("Centro"), to the minute. Four times a second at most, and only when it changes (`app_look.py where`).

**What he has chosen** has the card, with a small x in its corner. The x takes the choice away, and the ring from the sky: the card is again the one of a page where nothing is chosen (`app_look.py shut`).

**The sky** is [Stellarium Web Engine](https://github.com/Stellarium/stellarium-web-engine) (AGPL-3.0) at commit e7ed3c8, compiled to WebAssembly in docker in 45 seconds, with
the small changes in `docker/sky/engine.patch`. Of its own look nothing is left. It draws in a worker, so a slow frame cannot hold the page. At night WebGL writes only the
red of each point: nothing can escape it. It draws one frame a second when nothing moves. A browser without WebGL in a worker (Safari before 17) gets no sky and says so; search works.
A browser may take the graphics away at any moment, and a phone does it to an app that stays in the background. The engine cannot begin again after that: until 1 January 2027 the sky stayed black until the app was
closed and opened. Now the worker says it, and as soon as somebody looks at the page `sky.js` makes a new worker and a new canvas; the name that he had chosen is chosen again, the place where he had turned the sky is not kept.
MEASURED in the headless Chromium, with the loss provoked (`app_sky_back.py`): the sky is back after 2 to 4 seconds. That it is this loss which makes it black on an iPhone is READ (WebKit's bugs 261331 and 262628), not measured.

**The sky stands still.** The engine holds the view by the horizon, and the sky turns past it, 15 seconds of arc a second: in a view of one degree 1.6 points of the phone each second. So after every step of its clock the view goes back to the place in the sky that it showed, at every zoom,
unless it follows the telescope. What is chosen stays where it is, also after he has dragged it aside, and the Moon or a planet, which goes its own way, takes the view with it. The horizon stays level: the sky turns around the middle of the screen, by 15 degrees in an hour or so, which a hundred points from there is half a point a minute, and a place that sets goes under the ground.
While a finger holds the sky its clock waits. `app_look.py hold` puts the clock forward.

The data of the engine is a sample, and `docker/sky/catalog.py` mends it: two wrong names (M 48, M 93); every Theta was called Eta, 76 stars; and the places of the stars were rounded, MEASURED up to 23 seconds of arc off, a minute for the quick ones. They now come from the Hipparcos catalogue
(`docker/sky/places.csv`) and lie within 0.02 seconds of arc of Gaia's, the middle one. Until 1 January 2027 "Vai" to a star used the rounded ones.

## Measured on 28 December 2026

In a headless Chromium at 390x844, two processors of the Raspberry, no graphics chip. No real phone in this table.

On the owner's iPhone, the same day: the sky is drawn and moves well, the GPS is asked for and taken, STOP on the wire after 12 ms and answered after 24.

| STOP, from the finger given to the page, 12 times each | on the wire, median / worst | INDIGO's answer, median / worst |
|---|---|---|
| no sky | 0.4 / 3 ms | 2.7 / 6 ms |
| sky following a slew, or dragged | 3 / 9 ms | 7.5 / 15 ms |
| the same, page's processor 6 times slower | 11 / 60 ms | 14 / 69 ms |
| the guiding page: guiding, pictures of one second, a finger scrolls | 3 / 24 ms | 10 / 30 ms |
| the same, page's processor 6 times slower | 8 / 128 ms | 12 / 131 ms |
| the page of the pictures, the same work | 1 / 3 ms | 5 / 7 ms |
| the same, with a camera of 20 million points | 1 / 31 ms | 6 / 38 ms |

- The first three lines are of step 1. With step 2 in the page the second one gives 3 / 11 and 9 / 19 ms, with the load of the Raspberry at 5; the guiding page and the page of the pictures were
  measured with the load at 7 to 11. Its other services make that load.
- With the load at 13 to 16 it is slower: 25 / 116 ms on the wire during a slew, 6 / 132 ms on the guiding page. A trace of the second showed the page's own work under 5 ms, and the rest waiting for a
  processor.
- The page's own work is in pieces of less than 100 ms while it guides. One of 448 ms was seen once on the page of the pictures, and not again: not explained.
- Not in the table: the browser's test tool holds its artificial finger until a frame is done (up to 0.6 s here). A trace showed that this is before the page and not in it.
- About one second after loading, Chromium blocked the page once for 2 to 3 seconds: it takes the page before down and waits for the graphics, which here is software.
- Weight: 1.3 MB from an empty cache (engine 615 kB, sky 636 kB, names 33 kB, our files 101 kB). The engine is ready after 0.4 to 0.6 s; it uses 16 MB, the page's process 140 MB.
- Work for a frame while the telescope moves: median 15 ms, 95% under 48 ms. Without a graphics chip only 6 to 12 frames a second came out: that says nothing about a phone.
- Previews on the wire: 24 kB for each picture of the guider (1600x1200), 27 to 98 kB for one of the main camera, 238 kB for 20 million points.
- The whole evening, `app_evening.py`, on the simulators: calibration 105 to 131 s; with one that is there it guides after 5 s; the graph and INDIGO's log differ by 0.000000 arc seconds, live, after
  loading the page again, after ten seconds away, after a lost star; "Stella persa" 1 to 4 s after the last star; a series of 9 went on without the phone, and ended in the minute that it had said.
- No internet: the browser's network has no way out, every request went to the gate, and the gate's Content-Security-Policy forbids any other host.
- WebKit (the Linux port): page, connection and engine work; WebGL in a worker does not exist in that port, so that one point is open until an iPhone opens the page.

Licences of the data: stars and deep sky objects as the engine (AGPL-3.0), faint stars ESA/Gaia/DPAC (CC BY-NC 3.0 IGO: the package is not to be sold), the places of the bright ones from Hipparcos (ESA), constellations CC BY-SA, Moon and planets by Oleg Pluton CC BY 4.0, Jupiter from Hubble (OPAL, A. Simon) CC BY 4.0: `docker/sky/LICENSE-surfaces.txt`. The menu names them.
