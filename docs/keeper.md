# The keeper and the brake

INDIGO moves the telescope wherever it is told: into the ground, to the Sun, and for whoever asks. Two programs of ours stand in the way.

- **The keeper** (`keeper/`, JavaScript, a process of its own) knows the rules. Every WebSocket goes through it. It judges orders, watches what moves, decides who commands, remembers, and writes the [book of the night](book.md).
- **The brake** (`drivers/aux_brake`, C, inside INDIGO) knows no rules. It stops what nobody watches, and does STOP.

```
phone ──► nginx ──► keeper ──► INDIGO (with the brake inside)     orders, and all that INDIGO says
              ├── POST /stop ─────► the brake                     STOP, past the keeper
              └── (no keeper) ────► INDIGO                        by hand, and to look
```

The keeper reads `app/guard.js`, `app/mount.js` and `app/indigo.js` as they are: no rule is written twice.

## What it refuses

An order passes only when the app gives such orders: `ORDERS` in `keeper/keeper.js`. No loading of drivers, no scripts, no restart. `tests/keeper.test.js` reads the orders out of `app/*.js` and fails when one of them is not on the list.

A goto is judged before it leaves:

1. **The target**: not below the lowest height, not within 20 degrees of the Sun.
2. **The way.** READ in the logs of a true StarGO (findings.md): both axes begin together, equally fast, and the shorter one ends first. So the way is known before. When the mount says a side of the pier that is not the one that the target needs, or
   none, it may turn over the pole: then both ways must be good. A small correction stays on its side, and only its short way is judged.
   About 1 goto in 20 between places above 15 degrees is refused for its way (20000 made-up ones, seen from 45 north). The page then names a famous object that can be reached, and from which the goal can: he chooses it himself.
3. **The start.** A telescope that stands in a forbidden place may leave it, never go deeper.

**While it moves**, whoever ordered it, the keeper looks at every position and at where the mount can be two positions later. The StarGO speaks every 0.9 s and turns up to 2.5 degrees a second in a goto, 3.7 by hand. Something wrong: STOP, never park.
So by hand at full speed the telescope stands still some degrees before the limit.

**Parking** cannot be judged before: a StarGO does not say where it parks. It is watched like all the rest, and can end half way: under the lowest height, and also a little above it, because the keeper looks two steps ahead. MEASURED on the simulator: from 17.3 degrees, lowest 15, it stopped at
16.2. The page says so, and what to do.

**What it follows** is stopped at the lowest height, also when every phone sleeps.

A telescope that stands still is not moved, also when the Sun comes to it.

## When the keeper dies, or hangs

Nothing goes on by itself unless somebody watches it. After every position of a goto the keeper tells the brake "3 seconds more" (the longest silence of the StarGO was 2.0 s). While the mount follows the stars it says how many seconds are left until it sinks, and says it again at
each word of the mount: after a new lowest height, another place, a clock that has jumped, the number is another one. The brake counts on a clock that does not jump. When the time is over it gives STOP.

The gate connects the phones straight to INDIGO when the keeper is dead (at once) or hangs (2 s). There the arrows work, with their own brake, and STOP; **"Vai" and the parking do not, for nobody**: a goto that nobody watches is stopped at once. The page says it, and goes back by itself.

**Known gap**: the brake sees a goto and a parking of the mount's agent, a parking of the mount, and a movement by hand. While the keeper is dead, a goto that some other client orders past the agent is seen by nobody. The app gives no such order, and the keeper lets none pass.

## STOP

It leaves the finger twice: on the WebSocket, and as `POST /stop` with its name in `X-Stop`, which nginx gives to an address that the brake adds to INDIGO's own web server. It is refused to nobody.

The two may arrive one after the other, the second when he has already given the next order. So:

- Each STOP has a name, the same on both ways. The brake counts the STOPs (`STOPS.COUNT`).
- Before an order goes how many of them its sender knows (`KNOWS`). An order from before a STOP does nothing after it.
- A STOP whose name the brake has done already does nothing *when somebody who knew of it has given an order since*. Otherwise it stops once more. A doubt always ends in a STOP.
- **After a STOP nothing begins to move, or to follow, until somebody who knows of it gives an order for the mount.** What does is stopped again, each time that the mount says something of itself: its place, the time of the stars (each second), the end of a parking. One abort is not enough: INDIGO's agent says that it works and tells the mount only afterwards, so an abort
  between the two ended the work of the agent while the mount went all the way. MEASURED: 40 STOPs, 0 to 6 ms after a goto or a parking; 14 did not stop the mount, or left it following. To stop it again only when it *began* to move was not enough either, 9 of 80 on a busy machine: the driver says `Busy` and only then puts the order in its queue, it drops an abort while the one before
  is at work, and while it parks it takes no "following off". With this rule none of 400. An order for a camera does not count: after a STOP the page puts the pictures in order by itself, and the mount may still be about to begin.
- The page repeats it, under the same name, each second until the brake says that name.

## Who commands

The first phone that gives an order. The others see everything, and have STOP. "Comanda tu" takes over without asking; what the finger of the first one was moving stops. A phone keeps the command while it sleeps, by a random name that it keeps. A program without a name loses it when it goes.

It is not a lock against people: who reaches the gate commands. The keeper is the place where a key would be checked.

## What it remembers

`keeper.json`: the lowest height, one for all phones, and the devices that he chose. When INDIGO alone starts again, the keeper connects them again. After a start of the machine it does not: the clock and the place must be right before the mount.

## The messages

The keeper adds a device, `Keeper`, to what INDIGO says; its properties stand at the top of `keeper/keeper.js`, those of the brake at the top of its source.

## Measured on 29 and 30 December 2026, on the simulators

`scripts/brake.py`, `scripts/keeper.py` and `scripts/clock.py` do all of this again. The site of the tests is where it is midnight: they go to fixed places in the sky, and by day the Sun may stand near one.

| What | Result |
|---|---|
| a goto under the lowest height; one whose way dips to 14.9 degrees; one to the Sun; one past it at 19.7 degrees | refused |
| an arrow held towards the ground, lowest height 15 | stands at 20.1 degrees, one step of the simulator is 3.75 |
| an arrow held towards the Sun | stands 23.5 degrees from it |
| a star that sinks, no phone there, lowest height 30.260 | stands at 30.261, follows no more |
| STOP, everything alive, 5 times each: WebSocket; POST; both | answer after 5 to 26 ms; 6 to 63; 6 to 89 |
| STOP, keeper dead; keeper hung | POST answered after 5 ms; 23 ms |
| STOP up to 6 ms after a goto or a parking, 400 times | never lost (14 of 40 with INDIGO's own abort); the mount stands still after 0.06 s at the latest |
| the keeper killed in a goto | the mount stands still after 3.0 to 3.2 s; the phones straight on INDIGO after 0.1 s; a new goto moves for 0.02 s at the most; the keeper is there again after 1.3 s |
| the keeper hung in a goto (all its processes frozen) | the mount stands still after 2.9 to 3.1 s; straight on INDIGO after 2.0 to 2.1 s; a new goto moves for 0.00 s |
| systemd with the lines of our unit (`WatchdogSec=10`), a keeper that hangs; one that is killed | killed after 10 s and there again 0.9 s later; there again after 0.9 s |
| a goto, or a goto and a STOP, given to a keeper that hangs and wakes up | nothing moves |
| a phone that vanishes with a finger on an arrow; in a goto | stands still at once (the connection was closed); the goto goes on, watched |
| two phones: the other one presses STOP; takes over with the first finger still down | ended after 13 to 144 ms; after 12 to 75 ms |
| INDIGO started again | mount, cameras and their relations are back after 2.3 s |
| the clock jumps by 3 hours, forwards and back, while it follows | it goes on; the hour is worked out again; with the keeper dead the brake still stops it, by the seconds it was told |
| the page, when the keeper dies; when it is back | says it after 1.8 to 3.3 s; after 0.9 s |

**Not proved**: the unit of the package started by systemd itself (its lines were tried as a unit of a normal user, its command in an empty Debian without systemd), anything on a true mount, anything on the 32-bit board, a goto over the meridian (the logs hold none).
