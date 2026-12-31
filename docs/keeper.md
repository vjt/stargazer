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
- **On the exact pole** a StarGO does not say how far its right ascension has turned (MEASURED: turned by 76 degrees it said 0). With marks there, east and west are off, `pole`; north and south are on and lead away from there. A goto that begins there is judged as one that begins at home, which looks at the pole.
  No mark can be made there.

## What it remembers

`keeper.json`, on the telescope, one for all phones: the lowest height; the marks and the degrees before them; the speeds of the arrows, the greatest speed and the sense of the arrows; the devices that he chose; the alerts that nobody has read.

- **Speeds.** A mount forgets them when it is switched off, and a goto uses the greatest one. So they are given back when the mount is there again, before anything moves: an order that comes earlier is refused, `settling`.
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
