# The keeper and the brake

INDIGO moves the telescope wherever it is told: into the ground, to the Sun, into its own tripod, and for whoever asks. Two programs of ours stand in the way.
Both run on the telescope. **No check depends on an open page**: with every phone off, closed or asleep each of them works the same.

- **The keeper** (`keeper/`, JavaScript, a process of its own) knows the rules. Every WebSocket goes through it. It judges orders, watches what moves, decides who commands, remembers, and writes the [book of the night](book.md).
- **The brake** (`drivers/aux_brake`, C, inside INDIGO) knows no rules. It stops what nobody watches, and does STOP.

```
phone ──► nginx ──► keeper ──► INDIGO (with the brake inside) ──► mount     orders, and all that INDIGO says
              └── POST /stop ────► the brake                               STOP, past the keeper
                                   stand ──────────────────────► mount     when INDIGO is gone
```

There is no way past the keeper but STOP. The page asks it (`ASK`), and shows what it says: which arrows are off and why, what stopped the mount, until when it may follow. The keeper reads `app/guard.js`, `app/reach.js` and `app/mount.js` as they are: no rule is written twice.

**Why the keeper is not a driver inside INDIGO.** Inside, its crash is INDIGO's crash, and then nobody is left to give STOP: a dead INDIGO sends nothing to the mount. As it is, each of the two can stop the mount when the other one falls.

## What it refuses

An order passes only when the app gives such orders: `ORDERS` in `keeper/keeper.js`. No loading of drivers, no scripts, no restart. `tests/keeper.test.js` reads the orders out of `app/*.js` and fails when one of them is not on the list.

A goto is judged before it leaves:

1. **The target**: not below the lowest height, not within 20 degrees of the Sun, not past a mark.
2. **The way.** READ in the logs of a true StarGO (findings.md): both axes begin together, equally fast, and the shorter one ends first. So the way is known before. When the mount says a side of the pier that is not the one that the target needs, or
   none, it may turn over the pole: then both ways must be good. A small correction stays on its side, and only its short way is judged.
   About 1 goto in 20 between places above 15 degrees is refused for its way (20000 made-up ones, seen from 45 north). The page then names a famous object that can be reached, and from which the goal can: the keeper finds it, he chooses it.
   **The way begins where the axes are by the count of the mount**, and is counted as the mount counts: each place on it is turned to the sky of today only to look at it. Until 1 January 2027 its two ends were turned first. That moves the pole by 0.15 degrees and, seen from home, the hour angle by up to half a turn. Of 4000 made-up gotos from home, at any hour of a year, it refused 779 that were free, and let 8 go whose way leads to the Sun. Now it lets none of those go, and refuses 125 free ones,
   all by day, for the Sun: when the mount says the other side of the pier both ways are judged, as above. `tests/guard.test.js` compares the way with the axes of `reach.js`, and goes from home to the whole sky.
3. **The start.** A telescope that stands in a forbidden place may leave it, never go deeper.
4. **What goes on.** Not while the mount moves, is parked, or does not know where it looks; not while guiding or pictures work.

**While it moves**, whoever ordered it, the keeper looks at every position and at where the mount can still get: one step more, until the keeper looks again, and what it runs until it stands. MEASURED on a true StarGO at 3.7 degrees a second: 4.1 degrees at most, and less when it is slower. Something wrong: STOP, never park.
So by hand at full speed the telescope stands still some degrees before the limit.

**By hand** the keeper says for each arrow and each speed whether it is on (`HAND`), before a finger is there. An arrow is off when it leads into the ground, to the Sun or to a mark before a mount that moves at that speed stands again: 2.1 s of it. One that is held is asked the same at each position, and ends where it would be off. The way out is always on.

**What it follows** is stopped at the lowest height or before a mark, whichever comes first, and guiding and pictures end with it. The page shows the hour (`UNTIL`).

**Parking** is judged by the marks only: home is where both axes are 0, so that way is known. How high it leads is not, because a StarGO does not say where it parks. It is watched like all the rest, and can end half way: under the lowest height, and also a little above it, because the keeper looks ahead.

A telescope that stands still is not moved, also when the Sun comes to it.

## Where the tube touches

The marks of [app.md](app.md#where-it-touches). "It almost touches here" is an order without numbers (`MARK.HERE`): the keeper takes the axes from the mount itself. It stops so many degrees before a mark as he has chosen (`LIMITS.BEFORE`, 1 to 10, 2 at the beginning).
A mark is a limit of the right ascension axis, on its side of home.

- **The mount does not know where it looks** (switched on, before its home): the marks are worth nothing, because they are counted from home. The keeper then lets nothing go by itself, neither a goto, nor the park, nor following. By hand everything is on, at every speed: there is a finger
  on the arrow and an eye on the tube, and it is the only way home. A mark cannot be made.
- **It knows where it looks, but not on which side of the pier**: with marks there, nothing moves, also not by hand.
- **On the exact pole** a StarGO does not say how far its right ascension has turned (MEASURED: turned by 76 degrees it said 0). So the keeper remembers what happened there: after a parking, or when the mount is told that this is home, it is at home; following the stars turns it by 15 degrees an hour; after any other movement, and when
  the keeper or INDIGO has started again while it stood there unparked, nobody knows. Then no goto goes, `pole`, with marks or without, until it is told its home or its declination has left the pole a little: from there it says it. With marks there, east and west are off; north and south are on and lead away from there.
  No mark can be made there. What is turned with the keypad on the pole the keeper cannot see; then only the watch is left, which looks at each position on the way.

## What it remembers

`keeper.json`, on the telescope, one for all phones: the lowest height; the marks and the degrees before them; the speeds of the arrows, the greatest speed and the sense of the arrows; the way to align; the devices that he chose; the alerts that nobody has read.

- **Speeds.** A mount forgets them when it is switched off, and a goto uses the greatest one. So they are given back when the mount is there again, before anything moves: an order that comes earlier is refused, `settling`.
- **The way to align**, with one star or with more, on a mount that offers it (`X_MOUNT_ALIGNMENT`; the keeper does not ask which mount it is). One star when nobody has chosen: in a model of many a single wrong sync stays in every goto after it. A StarGO keeps its way when it is switched off, and another program can have changed it,
  so it gets his choice when it is connected, once. Another way changes the place that the mount believes ([findings.md](findings.md)). So it is changed only while the mount stands: the order is refused while it moves (`moves`) or follows the sky (`follows`), and is not remembered then; a mount that follows when it is connected gets it as soon as it stands.
  After the change the mount does not know where it looks, and the rules for that hold: nothing goes by itself, and the page asks. Nothing new was made for it. A mount that does not take his choice says so, and may go all the same.
- **Devices.** When INDIGO alone starts again, the keeper connects them again. After a start of the machine it does not: the clock and the place must be right before the mount.
- **When it cannot be read**, nobody knows the marks. Then nothing moves, by hand neither, and the page says why and offers to begin anew. The broken file stays beside the new one. When it cannot be written, the page says that too.

Marks that an older app has written into `gear.json` are taken over once.

## When the keeper dies, or hangs

Then nobody looks where the mount goes, so **everything stops: the goto, the arrow, the following, the guiding, the pictures of the sky.** The brake does it. After every position the keeper tells it for how many seconds from now the mount may go on (`WATCH.SECONDS`), and the brake counts them on a clock that does not jump:

| What goes on | Lease | Why |
|---|---|---|
| a goto, a park, an arrow | 3 s | the longest silence of a true StarGO between two positions is 2.0 s |
| following the stars | 1 s + `WatchdogSec` + `RestartSec` + the start of the keeper itself, which it measures: about 12 s | the mount speaks each second; the rest is what systemd needs to see that a keeper hangs and to start it again |

So a keeper that dies and is back at once costs no picture, and one that does not come back leaves a mount that stands still.

The lease ends with the parking. MEASURED before that was so: who parked and chose a star within three seconds got a STOP in the middle of the departure, because the time of the parking ran out.

Meanwhile the page has **only STOP**: the gate lets no order through, at once when the keeper is dead, after 2 s when it hangs. The arrows neither, because nobody would look at the marks. The page says it, and goes on by itself when the keeper is back.

Darks go on: the mount stands still, and nobody has to look at it.

## When INDIGO dies, or hangs

A mount goes on without INDIGO. MEASURED on the simulated StarGO, INDIGO killed: a goto goes on to its end and then follows the stars, following goes on, and an arrow turns the axis for ever. So:

- INDIGO is **one process** (`--do-not-fork`), and systemd sees its end. The brake tells systemd that INDIGO lives, each time after the bus has answered. When it says nothing for 10 s (`WatchdogSec`), systemd kills it.
- Then systemd runs **`/usr/lib/stargazer/stand`** (`ExecStopPost`), and only when that has ended does INDIGO start again. So there are never two programs on the line. It opens the port that the brake had written down, says `:Q#` and `:X120#` (following off), and asks the motors until they say `m00#`.
- **A mount with the LX200 driver that is no StarGO** is told `:Q#` and not asked. A goto and an arrow end; whether it follows the stars is not known, and the alert says so. **With another driver** nothing is told to the mount: we know the line of this one only.

10 s are not less, because INDIGO can say nothing for 8.3 s and be well: its longest work under a lock was 5 s, and the brake speaks every 3.3 s. **So a hanging INDIGO lets the mount go on for up to 10 s**, at the greatest speed 27 degrees.

## The alert

Each time that one of the two was gone there is an alert, also when it was back at once: which one, since when, for how long, what was stopped, and after an end of INDIGO whether the mount is known to stand. It stands on every page until somebody has read it, on a phone that slept too, over a start of the machine, and in the
book of the night (`alert`). A keeper that slept, because the whole machine did, says it too. Who falls again and again is one alert that counts.

No alert: systemd ended the program, as in an update, and nothing was going on.

## When both are gone

The machine has no current, or is frozen. Nothing of ours runs then, and the mount goes on with the last thing that it was told: a goto to its end, then the stars; the stars; **an arrow for ever**, until the controller's own limits, when it has some, or somebody cuts its current. MEASURED on the simulated StarGO only for a dead INDIGO, which is the same for the mount.
A mount that loses its current with the machine stands still. Afterwards it does not know where it looks: see above.

## STOP

It leaves the finger twice: on the WebSocket, and as `POST /stop` with its name in `X-Stop`, which nginx gives to an address that the brake adds to INDIGO's own web server. It is refused to nobody.

The two may arrive one after the other, the second when he has already given the next order. So:

- Each STOP has a name, the same on both ways. The brake counts the STOPs (`STOPS.COUNT`).
- Before an order goes how many of them its sender knows (`KNOWS`). An order from before a STOP does nothing after it.
- A STOP whose name the brake has done already does nothing *when somebody who knew of it has given an order since*. Otherwise it stops once more. A doubt always ends in a STOP.
- **After a STOP nothing begins to move, or to follow, until somebody who knows of it gives an order for the mount.** What does is stopped again, each time that the mount says something of itself: its place, the time of the stars (each second), the end of a parking. One abort is not enough: INDIGO's agent says that it works and tells the mount only afterwards, so an abort
  between the two ended the work of the agent while the mount went all the way. MEASURED: 40 STOPs, 0 to 6 ms after a goto or a parking; 14 did not stop the mount, or left it following. To stop it again only when it *began* to move was not enough either, 9 of 80 on a busy machine: the driver says `Busy` and only then puts the order in its queue, it drops an abort while the one before
  is at work, and while it parks it takes no "following off". With this rule none of 160. An order for a camera does not count: after a STOP the page puts the pictures in order by itself, and the mount may still be about to begin.
- The page repeats it, under the same name, each second until the brake says that name.

## Off, and the clock

Two buttons are scripts of the machine (`/usr/lib/stargazer/off` and `clock`), and ask the keeper themselves, not the page (`/mount` on the keeper's own port: `none`, `stands`, `moves` or `unknown`). `off` gives STOP and switches off only when the mount stands. `clock` takes the hour of a phone only when no time server has given one and no mount is
connected.

## Who commands

The first phone that gives an order. The others see everything, and have STOP. "Comanda tu" takes over without asking; what the finger of the first one was moving stops. A phone keeps the command while it sleeps, by a random name that it keeps. A program without a name loses it when it goes.

It is not a lock against people: who reaches the gate commands. The keeper is the place where a key would be checked.

## The messages

The keeper adds a device, `Keeper`, to what INDIGO says; its properties stand at the top of `keeper/keeper.js`, those of the brake at the top of its source.

## Measured on 31 December 2026, on simulators

All of it was run once more with our build of INDIGO's library, which no longer loses the last word about a property ([findings.md](findings.md), section 1). Before that the brake had to say such words again.

In the first table no phone and no page is open. A simulated StarGO on a serial line, the units of the package under systemd, everything in a container (`scripts/alone.py`). When the motors stand is read from the simulated mount itself.

| What | Result |
|---|---|
| it follows a star into a mark, 2 degrees before it set | the motors stand 2.01 degrees before the mark, the pictures have ended |
| an arrow held into a mark, 0.008, 0.021, 0.37 and 2.7 degrees a second | stand 2.02, 2.04, 2.66 and 6.28 degrees before it; the same way is refused then, the other one is not |
| the same with a mount that needs half a second more to stand and tells its place every 0.6 or 1 s, at up to 2.7 and up to 3.7 degrees a second, begun 0.15 to 20.5 degrees before the limit: 40 times | never past the limit: it stands 0.005 to 4.98 degrees before it. Four of them were too near to begin: the arrow was off |
| a goto whose end, or whose way, is past a mark; the park past a mark | refused, nothing is told to the mount |
| the keeper killed while it follows | there again after 0.7 to 1.1 s, following and pictures go on, an alert |
| the keeper hung while it follows | killed and there again after 8.7 to 10 s, following and pictures go on, an alert |
| the keeper gone for good while it follows | the motors stand after 11.0 s, the pictures have ended |
| the keeper killed in a goto | the motors stand after 3.1 to 3.5 s |
| INDIGO killed under an arrow, in a goto, while it follows | the motors stand after 0.09 to 0.30 s; the alert is there after 2.6 to 3.4 s |
| INDIGO hung in the same three | the motors stand after 7.8 to 9.8 s; the alert is there after 11 to 13 s |
| the mount switched off and on | its speeds are given back before the first goto; an order before that is refused |

INDIGO's own simulators, in docker (`scripts/keeper.py`, `brake.py`). The site of the tests is where it is midnight: they go to fixed places in the sky, and by day the Sun may stand near one.

| What | Result |
|---|---|
| a goto under the lowest height; one whose way dips to 14.95 degrees, lowest 15; one to the Sun; one past it at 19.7 degrees | refused |
| an arrow held towards the ground, lowest height 15 | stands at 19.97 degrees, one step of the simulator is 3.75 |
| an arrow held towards the Sun | stands 23.6 degrees from it |
| a star that sinks, no phone there, lowest height 30.209 | stands at 30.209, follows no more |
| STOP, everything alive: WebSocket; POST; both | answer after 4 to 35 ms; 6 to 32; 6 to 40 |
| STOP, keeper dead; keeper hung | POST answered after 3 to 12 ms; 5 ms |
| STOP up to 6 ms after a goto or a parking, 160 times | never lost; the mount stands still after 0.11 s at the latest |
| the keeper killed in a goto | the mount stands still after 3.0 s; a phone gets no line at once; the keeper is there again after 0.8 to 1.3 s |
| the keeper hung in a goto | the mount stands still after 3.0 s; a phone gets no line after 2.0 s |
| an order past everything while the keeper is dead | the mount moves for 0.02 s at the most |
| an order given to a keeper that hangs and wakes up | nothing moves |
| a phone that vanishes with a finger on an arrow; in a goto | stands still at once (the connection was closed); the goto goes on, watched |
| two phones: the other one presses STOP; takes over with the first finger still down | ended after 11 to 36 ms; after 20 to 28 ms |
| INDIGO started again | mount, cameras and their relations are back after 1.6 to 2.1 s |
| the clock jumps by 3 hours forward, and back, while it follows (`scripts/clock.py`) | it stops at the lowest height by the new clock; with the keeper dead the brake ends it after 2.7 and 2.8 s |
| the page, when the keeper dies; when it is back | says it after 0.4 to 1.9 s; after 2.2 s |

On the telescope itself, the 32-bit board under its own systemd, the package is installed and both units run: no restart, `/keeper` answers 204, the ports of INDIGO and of the keeper are closed from outside, no system call was refused, and the keeper takes 12 MB. The mount was parked and not connected, and nothing was ordered.

**Not measured**: the keeper with a true mount, a goto over the meridian (the logs hold none), a mount that is no StarGO on a serial line.
