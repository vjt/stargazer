# Stargazer: the telescope from the phone

A web app that commands a telescope from a phone: the sky, "Vai" and STOP, autoguiding, pictures with their flats and darks. It recognises the stars in a picture and puts the object in the middle. It runs on a small Linux box on the telescope and needs no internet.
Below it works [INDIGO](https://www.indigo-astronomy.org) 3.0-12, which talks to the mount and to the cameras; the sky is [Stellarium Web Engine](https://github.com/Stellarium/stellarium-web-engine).
The app speaks Italian.

<table align="left"><tr><td width="270"><img src="docs/tour/choose.gif" width="244" alt="An object is chosen, and the telescope goes there"><br>Choose, "Vai", there</td></tr></table>
<table align="left"><tr><td width="270"><img src="docs/screenshots/app-best-list.jpg" width="244" alt="The best of tonight"><br>What is worth looking at tonight</td></tr></table>
<table align="left"><tr><td width="270"><img src="docs/screenshots/app-92-live.jpg" width="244" alt="The axis to the pole"><br>The axis to the pole</td></tr></table>
<br clear="all">
<table align="left"><tr><td width="270"><img src="docs/screenshots/app-34-guiding.jpg" width="244" alt="Guiding"><br>Autoguiding</td></tr></table>
<table align="left"><tr><td width="270"><img src="docs/screenshots/app-darks-none.jpg" width="244" alt="Pictures"><br>Pictures, with their flats and darks</td></tr></table>
<br clear="all">

**[An evening with it, page by page](docs/tour.md)**: everything it does, in the order in which it is needed. All simulated.

**It has not had a night under the sky yet.** A true mount has been moved by hand, true cameras have taken pictures with the lid on; everything else was tried on simulators. INDIGO goes where it is told, into the ground and to the Sun too: a program of ours beside it, the keeper, refuses that, for every client, and stops the mount before the tube touches something. It runs on the telescope: no phone has to be there.

- [docs/tour.md](docs/tour.md): what the app does, in pictures
- [docs/app.md](docs/app.md): the app, how it is made and why, and what was measured
- [docs/keeper.md](docs/keeper.md): what refuses dangerous orders, stops the mount and remembers; what happens when it dies
- [docs/book.md](docs/book.md): the book of the night, a line for each picture
- [docs/findings.md](docs/findings.md): what was proved, what was only read, what would break the design
- [docs/protocol.md](docs/protocol.md): the messages that our app needs
- [docs/darks.md](docs/darks.md): the list of darks on the telescope, for whoever wants to write or read it
- [darkroom](darkroom): another program, for a computer at home: it turns the raw pictures of a night into finished ones
- [docs/screenshots](docs/screenshots): INDIGO's own pages at the size of a phone, and ours (`app-*.jpg`)

## Start and stop

```sh
./stargazer start
./stargazer stop
./stargazer sky      # builds the sky of the app again, after a change in docker/sky
```

`start` builds the images the first time (it downloads a 70 MB package from INDIGO's repository and checks its SHA-256, and Node from Debian), starts three containers and waits until
<http://127.0.0.1:17624/mng.html> answers. `stop` removes the containers; settings and pictures stay in the volume `stargazer_indigo-home`
(`docker volume rm stargazer_indigo-home` to forget them).

The first `start` also compiles INDIGO's library with our patch (four minutes), and builds the sky of the app (650 MB to download, then two minutes) into `app/sky`, which is not in git.

The app is at <http://127.0.0.1:17624/app/>. INDIGO's own pages stay where they are. The GPS of a phone only works over https.

For a second copy beside the one in use, with its own port, settings and pictures, see the lines at the top of `compose.second.yaml`.

After a restart of the machine the containers come back by themselves, unless they were stopped.

## On the telescope

Every change on `main` becomes a [release](https://github.com/vjt/stargazer/releases) with the package for `armhf` and `arm64`, built and tried by `.github/workflows/package.yml`. By hand:

```sh
packaging/build.sh armhf                              # from what is committed; needs app/sky (./stargazer sky)
packaging/test.sh dist/stargazer_*_armhf.deb          # installs it in an empty Debian container and asks for the app and for INDIGO
scp dist/stargazer_*_armhf.deb root@the-telescope:
apt install ./stargazer_*_armhf.deb                   # there; the same command for a new version, and for an old one
```

One package for a machine that does only this: the app, the keeper, the few files of INDIGO that it uses, nginx as the only door. The keeper needs Debian's own `nodejs` and `node-ws`: 23 MB to download, 102 MB of disk (arm64). INDIGO runs as the user `stargazer`, talks only to its own machine,
and sees only its USB devices. The same commit makes the same bytes.

Two things it does to the whole machine. A connection that gets no answer for some 7 seconds is given up, not after Linux's 15 minutes: a phone that goes out of reach may have had a finger on an arrow. And a clock that no time server
has set yet takes the time of the phone.

| Where | What |
|---|---|
| `/etc/stargazer/indigo.conf` | the drivers that INDIGO loads; as it comes, the simulators. In the package there are also `indigo_mount_lx200` (StarGO and other mounts that speak LX200; compiled here, with a patch for a StarGO that does not know where it looks), `indigo_ccd_ptp` (Canon; compiled here, with a patch for a camera without a card) and `indigo_ccd_qhy5l`, ours (QHY5L-II-M and PoleMaster, source in `drivers/`) |
| `/etc/stargazer/name` | optional, one line: one more name for the telescope, `telescope.example.org`, in its certificate and in the DNS of its own network. Elsewhere it is up to your DNS |
| `/etc/stargazer/web/` | `fullchain.pem` and `privkey.pem`: a certificate of yours for that name. Without them the machine makes its own, see below. `*.conf`: more lines for nginx's `server` |
| `/etc/stargazer/wifi.conf` | names and keys of the two networks, for the user root only; copy `/usr/share/stargazer/wifi.conf.example`. The machine joins the home network when it is there and makes its own when it is not. Without this file the WiFi is not touched. It counts from the next start. A WiFi stick in a USB port is used instead of the radio of the board, also when it is plugged in later; without it the radio of the board starts at once |
| `/var/lib/stargazer` | INDIGO's settings; in `indigo_image_cache` the pictures, the guiding logs and the book of the night; in `keeper` what the keeper remembers; in `darks` the list of darks. Removing the package leaves them |

**The address is always `https://10.42.0.1/app/`**: on the machine's own network, where a name would need a DNS that a phone may not ask, and at home, with one route on the router: `10.42.0.1/32` by way of the address
that the machine has there. In a VPN towards home put `10.42.0.0/16`, not the single address, or the phone goes home for it while it stands next to the telescope. Without the route, at home it is
`https://<hostname>.local/app/`, which phones find by themselves on the same network.

**https.** A phone gives its position only to a page on https with a certificate that it trusts, and in a field there is nobody to ask for one. So the machine makes an authority of its own the first time,
signs with it the certificates of the next ten years, and throws its key away: who trusts it trusts the names of this telescope and nothing else. On http the app says how to put it on the phone (once), at
"Usa il GPS"; the file is `/ca.crt`. Another name, or `rm -r /etc/stargazer/own`, makes a new one at the next start of nginx, and the phones must be told again.

The pictures of the objects are a package of their own, for all machines and rarely new: `apt install ./stargazer-pictures_*_all.deb`. The app works without it. To make it again, from the internet, in two hours:

```sh
docker/pictures/recipe.py pictures ~/survey           # 3100 cuts of the Digitized Sky Survey
docker/pictures/photos.py ~/photos                    # the photographs that docker/pictures/photos.json names, each with its author
docker/pictures/near.py ~/survey                     # M 42 in the sky: a photograph of 2024 in the place of the plate
docker/pictures/recipe.py together ~/survey ~/photos app/pictures
packaging/pictures.sh
```

The faint stars are another one: `apt install ./stargazer-stars_*_all.deb`. Without it the sky ends at magnitude 7. To make it again, from the internet, in an hour and with 2 GB of disk:

```sh
docker/stars/recipe.py fetch ~/gaia                   # 37 million stars of Gaia DR3, from ESA's archive
docker/stars/recipe.py tiles ~/gaia app/stars
packaging/stars.sh
```

A card for the pictures, once: `mkfs.ext4 -L pictures /dev/mmcblk0p1`, and in `/etc/fstab`
`LABEL=pictures /var/lib/stargazer/indigo_image_cache ext4 noatime,nofail,x-systemd.device-timeout=10 0 2`. Without the card the pictures go to the disk of the system.

## What runs

| Container | What | Network |
|---|---|---|
| `indigo` | INDIGO: server, simulators, agents | only the internal one: no internet, no home network, not even this host |
| `keeper` | judges every order, watches the mount, writes the book of the night | the internal one |
| `gate` | nginx, the only door; serves `app/`, read-only | the internal one, and `127.0.0.1:17624` |

All: no capabilities, no new privileges, not root, read-only root, together at most 1.25 GB of memory and 2.5 CPUs.

## To put another nginx in front

Pass the host name unchanged, and pass the WebSocket:

```nginx
location / {
    proxy_pass http://127.0.0.1:17624;
    proxy_http_version 1.1;
    proxy_set_header Host       $http_host;   # not $proxy_host: the gate compares it with Origin
    proxy_set_header Upgrade    $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_read_timeout 12h;
    send_timeout 5s;                          # a sleeping phone must be dropped, see findings.md
}
```

The gate refuses a WebSocket (403) when the page that opens it comes from another host: INDIGO itself does not check. **There is no password anywhere yet**:
who reaches the port commands everything, and can delete files.

One thing gets worse behind a second nginx. The gate notices in about 7 seconds that a phone has vanished (WiFi lost), and INDIGO then stops a movement by hand (one of our app has ended long before, by its own brake).
Behind another nginx the gate only sees that nginx, and Linux gives up on a silent phone after many minutes. Until our app has its own dead-man's switch,
do not hold the arrows of INDIGO's page on a real mount that way.

## The scripts

Python 3 with `aiohttp`; nothing of INDIGO runs on the host. Each one can run again at any time, one at a time.

Each one must be told which telescope it commands, and refuses to run otherwise: `export INDIGO_URL=ws://127.0.0.1:17624/ PROJECT=stargazer` for what `./stargazer start` has started. `PROJECT` is the docker project, whose containers some of them stop. Those that look past the keeper want `STRAIGHT=ws://127.0.0.1:17625/` too.

`app_*.py`, `keeper.py`, `brake.py` and `setup.py` run against all of it. The others find out what INDIGO does by itself, also where the keeper would not let it go: they want it alone, `docker compose -f compose.yaml -f compose.bare.yaml up -d`.
`brake.py`, `keeper.py`, `clock.py` and `app_keeper.py` also look past the keeper: `docker compose -f compose.yaml -f compose.straight.yaml up -d`. `alone.py` wants more, see its head: a container with systemd, the units of the package and a simulated StarGO.

| Script | What it proves |
|---|---|
| `scripts/setup.py` | connects the simulators, sets the site |
| `scripts/mount.py` | goto, track, STOP half way, park |
| `scripts/stop_races.py` | STOP at the wrong moment |
| `scripts/guide.py` | star, calibration, two minutes of guiding |
| `scripts/drift.py` | guiding against a drift, integral part off and on |
| `scripts/sequence.py` | three pictures, preview, files |
| `scripts/dither.py` | what a dither costs, a series without a guider, the end after the picture that is being taken |
| `scripts/away.py` | the phone goes away in the middle and comes back |
| `scripts/frozen.py` | a phone that stops reading |
| `scripts/last_word.py` | does INDIGO lose the last word about a property? |
| `scripts/lost.sh` | a phone that vanishes with the finger on an arrow |
| `scripts/two.py` | two phones at once |
| `scripts/limits.py` | what INDIGO refuses |
| `scripts/restart.py` | what is left after a restart |
| `scripts/config.py` | saves and loads the choices of the devices |
| `scripts/crash.py` | INDIGO's worker dies in the middle of a slew |
| `scripts/long.py` | a long guided sequence, and INDIGO's memory |
| `scripts/details.py` | small facts of the protocol |
| `scripts/origin.sh` | which web pages may connect |
| `scripts/token.sh` | INDIGO's own access control |
| `scripts/closed.sh` | the container has no way out |
| `scripts/pages.py` | pictures of INDIGO's own pages at 390 by 844 |
| `scripts/pages_live.py` | the same for guider and imager while they work |
| `scripts/fingers.py` | taps on INDIGO's own pages, and what the mount does |
| `scripts/keeper.py` | the keeper: dangerous orders, the keeper killed or hung in the middle of a slew, two phones, a phone that vanishes, INDIGO started again |
| `scripts/brake.py` | the brake alone, with the keeper stopped: what nobody watches stops, and a STOP that comes twice |
| `scripts/alone.py` | no phone, no page: marks, arrows, way and park; the keeper and INDIGO killed and hung; the mount switched off and on |
| `scripts/app_keeper.py` | our app with a finger: marks, what sinks, a way that is too low, two phones, the keeper dead and hung, the alert |
| `scripts/clock.py` | the clock of the machine jumps by hours while the mount follows (with `compose.clock.yaml`) |
| `scripts/app_walk.py` | our app with a finger: the whole evening, lost line, sleep, refusals, night |
| `scripts/app_evening.py` | our app after "Vai": the focus of the guide camera, guiding, pictures, what interrupts them and what goes wrong; the graph against INDIGO's log |
| `scripts/app_solve.py` | our app: where a picture looks, "Centra", a mount that is lost, a STOP in the middle of it, slow and broken lines, what is shown while a picture comes; true pictures with `PICTURES=folder` |
| `scripts/app_darks.py` | our app: flats that find their time, darks with the cap off and on, what is missing, the list on the telescope with two phones at once |
| `scripts/app_off.py` | our app: the button that switches the machine off, against a door that only pretends |
| `scripts/app_safe.py` | our app without https: what "Usa il GPS" shows there |
| `scripts/app_stop.py` | our app: STOP in milliseconds, with the sky moving and a slow processor, or with guiding and pictures at work |
| `scripts/app_best.py` | our app: the equipment written with a finger, tonight's best, the page of an object, the frame in the sky |
| `scripts/app_look.py` | our app: the card that he closes, the sky that stands still, the words that say where he looks |
| `scripts/app_sky.py` | our app: weight, memory and speed of the sky |
| `scripts/app_near.py` | our app: the sky from near, with its pictures and its faint stars: do they lie in the same places, and what does a finger find |
| `scripts/app_planets.py` | our app: the planets from near, as large, as lit and as turned as JPL Horizons says? Is the Great Red Spot where observers see it? |
| `scripts/app_sky_back.py` | our app: the sky comes back when the browser takes the graphics away |
| `scripts/app_awake.py` | our app: the screen stays on when he wants it, where an iPhone would allow it |

`pages.py`, `pages_live.py`, `fingers.py` and `app_*.py` need a browser, which runs in its own container on the internal network: `docker build -t stargazer-browser docker/browser` (650 MB).

`node --test tests/*.test.js` (node 20 or later, a second) proves the mirror against recorded frames of INDIGO, the refusals and the hour at which something sinks against known positions, the keeper's judgement of every order that the app gives, the Moon, the dark and the fields against JPL's Horizons,
the past of the graph against a log of INDIGO, the movement of the stars on pictures made there, the rule of the dithering against all other ways to share the same time, what a raw file says of itself, the time of a flat,
and the list of darks with several phones that write.
`tests/record.py` records the frames again.

## Licence

AGPL-3.0 (`LICENSE`), like Stellarium Web Engine, whose source is fetched at a fixed commit and changed by `docker/sky/engine.patch`. The package also holds some files of INDIGO, with the licence of
its authors (`packaging/files/usr/share/doc/stargazer/INDIGO-LICENSE.md`).

The first commits of this repository, of 2013, are a Ruby script that took pictures with a DSLR. Nothing of it is left.
