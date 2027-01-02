# Darkroom: from the raw pictures of a night to finished ones

You put the raw pictures into a folder, open a page and press one button: *Process* (in Italian, *Elabora*). Darkroom finds out what each picture is and where the telescope
looked, takes darks and flats away, adds up, takes the light of the sky and the noise away, and puts a finished picture next to the raw ones. Then you open it, and finish it as you
like it. Nobody sits at the keyboard: the work is done by [Siril](https://siril.org) and by the denoise network of [GraXpert](https://github.com/Steffenhir/GraXpert).

The plan is in [#12](https://github.com/vjt/stargazer/issues/12). It runs on any computer with Docker, not on the telescope. **amd64 only**, for now: Siril publishes its program for nothing else.

**There is no password yet.** Who reaches the port sees the pictures and can press all the buttons, *Throw away* too. It is meant for a home network: do not open the port to the internet.

## Start

```sh
cd darkroom
printf 'PICTURES=/where/the/pictures/are\nDARKROOM_USER=%s:%s\n' "$(id -u)" "$(id -g)" > .env
docker compose build                              # some 1.7 GB of images, without a GPU
docker compose run --rm darkroom catalogue        # once: the stars that Siril knows, 1.1 GB to download, 1.5 GB on disk
docker compose run --rm --entrypoint python3 darkroom -B /app/service/catalogue.py /catalogs   # once: their colours, for the white; about an hour, from ESA's archive
docker compose up -d
```

The page is at `http://this-computer:8017`. The denoise downloads its model by itself the first time (478 MB).

## The folder

```
<object>/<night>/light      for example  M13 Hercules/2020-08-08/light
                 dark
                 flat
                 processed  <- the finished pictures, "<object> <night>.jpg"
```

The night begins with its date, and may go on: `2020-08-08 in the garden`. The folder says what a picture is, what the object is called, and which night it was. All else that you drop in, in any folder, is taken
too: then the kind comes from the look of the picture, the object from the stars, and the night from the clock of the camera (what is taken before noon belongs to the evening before).

That clock may be wrong: in one archive it was 137 days late for two nights. So the date of the folder counts more, and between two pictures of which one lies in no such folder Darkroom only compares clock with
clock: how far they are apart is right even then. Correct the date of a folder, and at the next press the picture has the new name; it is still the same picture, with your stretch and your mark.

- Only `.cr2` files, and only of the cameras whose pixels are known: Canon EOS 6D and 7D (`CAMERAS` in `service/decide.py`). The page counts what it leaves out, and says why.
- **Raw files are never changed**: Darkroom gets the folder read only. It gets it a second time to write into `processed`, and does nothing else there. A finished picture that you changed or threw away stays as you left it.
- A picture is known by its content (SHA-256), not by its name. Move and rename as you like: nothing is made again. The same picture under two names counts once.
- Darks are a store for all nights: those of the same camera, exposure (within a tenth) and ISO that were as warm as the pictures, at least 3. Flats only of the same night, at least 8.
- At least 3 pictures of the same place, of 5 seconds or more.

**You can press the button too early, or twice.** A file that is being written, or that is only half there, stays out, and the page says so. Every finished picture remembers which files it was made from and
which version of the recipe made it. Press again: when the files are others than then, it is made again, otherwise nothing happens. New darks count too.

## One picture

Touch a picture and it opens. Two fingers bring it nearer, up to four points of the screen for one of the picture. What waits says for whom, and what failed says why; what Siril said is one touch away.

- **Before and after**: before is one raw frame as the camera would show it, with the white balance that it wrote into the file, cut, turned and stretched as the finished picture. It is the middle one of the
  largest set. The light of the sky, the dark corners and the hot pixels are what it really looked like.
- **Adjust**: black and middle of the stretch, two sliders. The page calculates the stretch by itself, so that the picture follows the finger; *Keep* has the picture made. The two values are yours then: they stay
  when the picture is made again from other files, until you say *As measured*.
- **Again**: made anew from the raw files, also when nothing changed. As *Process* it looks at the whole archive first.
- **Throw away**: out of the list and out of `processed`, if the file there is still the one that Darkroom made. It is not made again, whatever comes, until you bring it back: the link to the thrown ones is at
  the top of the list. Raw files stay where they are.
- **Publish** is only a mark. Who publishes, and where, is up to another program, which asks for `/published`.

How exact is the picture under the sliders? Four finished pictures with two stretches each: 93.5% to 99% of the values are the recipe's own (before the JPEG), the others are one level of 255 away, one in 340 million is two
away.

### For other programs

`GET /published` answers with a list; `data` is what Darkroom knows of the picture.

```json
[{"id": 4, "object": "M 13", "night": "2020-08-08", "made": 1786226400.0, "picture": "/pictures/4/picture.jpg",
  "data": {"sets": [{"exposure": 120.0, "iso": 1600, "light": 9, "dark": 5, "flat": 0, "used": 9, "pattern": true, "white": true}], "used": 9, "seconds": 1080.0, "focal": 987, "camera": "Canon EOS 6D",
           "at": [16.695, 36.46, 2.07], "stretch": [0.0084, 0.0206], "size": [4705, 3132], "notes": [], "folder": "M 13/2020-08-08/processed/M 13 2020-08-08.jpg"}}]
```

`made` is in seconds since 1970 and changes when the picture does; `at` is RA in hours, Dec and the width of the field in degrees. `/published` and `/state`, which is all that the page knows, have an `ETag`.
The buttons are `POST /process` and `POST /pictures/<id>/` with `again`, `throw`, `back`, `stretch?low=0.0084&mid=0.0206`, `measured`, `publish` or `unpublish`: 202 is written down and will be done, 409 is not
possible now, 403 comes from a page of somebody else.

## The denoise

It is a second image, because it is much larger and may be left out: with `DENOISE=no` in `.env` the pictures are finished without it, and `docker compose up -d darkroom` starts only the first.
The two share the work folder and nothing else.

| Machine | `DENOISE_BASE` | |
|---|---|---|
| no GPU | (nothing) | tried |
| AMD | an image with torch for ROCm, for example `rocm/pytorch` | tried with torch 2.14.1 for ROCm 7.14 in an image of our own, not with that one |
| NVIDIA | for example `pytorch/pytorch:2.14.1-cuda13.0-cudnn9-runtime` | **not tried**: there was none here |

For a GPU take the `#` away in `compose.yaml` too. At every start the network is asked about a tile whose answer is known, so a torch that calculates something else says so and stops.

A picture of 18 megapixels (5158 x 3425 points) took 58 seconds on an AMD R9700. On a processor with 8 threads a piece of one megapixel took 98 seconds: that makes some 22 minutes for the whole picture, calculated,
not waited for. It needs 2.9 GB on the GPU, or 2.8 GB of memory without one; `BATCH=1` in its environment brings the first down to 0.8 GB, in twice the time.

**A GPU that others use too**: do not start `denoise` as a service. Its other command does all that waits and ends:

```sh
docker compose run --rm denoise once
```

Let a script of yours start it, one that knows when the GPU is free. The pictures wait. It ends at once when nothing does, and with an error when the machine fails: then the pictures still wait.

**A processor that others use too**: `HOLD` in the environment of `darkroom` is a file name, with `*` if you like, for example `/jobs/busy.*` in a folder that you mount. While such a file exists
Darkroom begins nothing new: what is being calculated at that moment ends first, some 30 seconds for a sum, up to three minutes for the pattern of the sensor. The page says that it waits, and for whom: the name of the file is what it shows.

**The model** is GraXpert's denoise 3.0.2, by the GraXpert team, [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): not for commercial use. It is not in the image and not in this repository. GraXpert's
programs fetch it with a key of their own, so Darkroom takes a [copy](https://huggingface.co/jromanghf/graxpert-models) that comes with its licence, and checks it: SHA-256 `e61c880e7fb955917e91141660e66801c9de5c4f3d9946dc449e5a7dd7346563`.
Without a way out, put it by hand into the volume `model`, as `model.onnx`.

## What it does to a picture

It is the recipe of [astro.sindro.me](https://github.com/vjt/astro.sindro.me/tree/master/pipeline), where the reasons are. In short:

1. From the stars, where the telescope looked. Pictures of the same place, night and telescope are one object.
2. Darks and flats away, then the sensor's own pattern, each frame's sky flattened, aligned on the stars, made equally bright, added up without what is in one frame only: each exposure for itself, then all together.
3. The edges cut, the light of the sky away. White is a star like the sun, as the stars in the pictures show it.
4. Black and middle of the stretch are measured, **before** the denoise: how bright a picture comes must not depend on how clean it is.
5. The denoise, while the picture is still linear.
6. The stretch, stronger colours, the JPEG.

Six things are different from there:

- `seqsubsky` has `-nodither`. Siril otherwise adds a random dither to every frame, and the same files gave another sum every time (the noise up to 1.7% apart). Now the same files give the same sum, bit for bit.
- **The frames are made equally bright before they are added up.** Siril can make their noise equal, not their light. A brighter sky has more noise and often less light, and two exposures in one night have not the
  same light at all: then a bright nebula lies at another height in every frame, and what is left out for being in one frame only was taken out of the nebula itself, now from these frames and now from those. It was full
  of dots. Now the light of a frame is measured in the brightest hundredth of the picture, each exposure is added up for itself, and the sums have the same weights at every point. A frame weighs as much as a star
  stands out of its noise: (light / noise / width of the stars)². There, the frame with the widest stars weighed nothing.
- **White is what the stars say**, for each exposure by itself, before they are added together (`service/white.py`). Siril's `-rgb_equal` gives the three colours the same spread, and that is mostly how steep the sky
  is: in three nights of one camera it made a star 2.00, 1.41 and 1.44 times as red against the green. Its `pcc`, which takes the colours from the catalogue of the stars, would undo that; but it called its own answer
  imprecise for 55 of 67 pictures, and then one fixed factor stood there, which cannot know of another factor every night: galaxies were pink and globular clusters violet. The white of daylight, which the camera writes
  into every raw file, is right within 1 and 5% when nothing is in front of the camera; but in 22 of 91 sets there was a filter, of which no file says a word, and clusters were blue. The stars know. Their light is
  added up from the bare red, green and blue points of the calibrated frames (once the colours are made, a very narrow star has up to 18% too much red) and held against the colour that Gaia has measured, BP-RP: white
  is a star like the sun, as the camera saw it that night through its filter. The colour and not the temperature, which Siril's catalogue has: that knows nothing of the dust before a star, and near the Milky Way white
  would be wrong by up to 36%. Without a filter the 69 sets agree within 3.4% in the red and 4% in the blue, at every distance from the Milky Way. Through a filter the frames of one night are not alike: in one night
  the red of the stars fell by 17% from the first to the last, in another three frames of seven have a sixth of the red of the other four. So the white of a set is that of its sum, and there a star like the sun came
  out white within 1% (M27, M42). Two things remain. Very narrow stars have too much red and blue, as said (M31: 18 and 12%); galaxies and nebulae have not. And where a filter leaves little red, the faintest stars lack
  up to 22% of it in the sum (M13): most of that goes with the pattern of the sensor. Where the stars do not say it, because nobody knows where the telescope looked or `colours.dat` is not there, it is the white of
  daylight, and the page says so.
- **The colours grow stronger from the sky up**, not from a line on. Siril's `satu` doubles them above a lightness, the sky plus sigma, and leaves them alone below: where a nebula crosses it, its border was frayed. Here
  the saturation is multiplied by 1 + d² / (d² + sigma²), d being how far a point is above the sky: the same two numbers, half of the way at the same line, and next to nothing in the sky.
- **The pattern of the sensor goes too** (`service/pattern.py`). What the darks leave stays at its place on the sensor, while the stars drift over it from frame to frame. The sum follows the stars, and so it drags every
  such point along the drift: the whole sky is full of fine streaks. That pattern is in the lights themselves. They are taken as they are, not aligned; from each goes the sky, as the sky lay in that frame; the mean of
  what is left is the pattern, and goes from every frame like a second dark. Two things decide how good it is. No star may get into it, or there is a ghost of the star beside it: so whatever two sums of half the frames
  each have in common is light and goes first, and no mean around it knows of it. And the mean has noise of its own: how much is known from how far the early frames lie from the late ones, and only as much of the mean goes
  as is pattern. So with few frames or a clean sensor little is taken away. With fewer than four frames, or three of the same exposure, or stars that drifted by less than twice their width, nothing is: the sum is
  then, bit for bit, the one without all this, and the page says so.

  Three nights of one camera, with 9, 22 and 26 frames: no streaks left, and the noise of the sky 6 to 13% lower. The price: a star too faint for the two sums to know it is in the mean with its share of one frame, and
  loses that. False stars put into the frames of these nights lost 3 to 10% of their light at 5 sigma, where the noise lost as much or more, at most 4% at 20 sigma and 2% at 40; but 5 to 19% at 2 sigma.
- **The sky is judged without its stars** (`starless` in `service/recipe.py`). Siril's `subsky -rbf` looks at squares of 25 points and takes as sky those below one limit for the whole picture. Without a flat the corners
  are up to 25 sigmas darker than the middle; a star there is still below the limit, was taken for sky, and left a dark spot 400 points wide around itself: in M 53 1.9 times the noise deep in the red. Now Siril gets a copy
  in which whatever stands out of its cell by three sigmas is as dark as the cell, and what it takes away from the copy goes from the picture.

Who changes the recipe raises `RECIPE` in `service/decide.py`: all pictures are then made again at the next press.

## Where things are

| | |
|---|---|
| volume `state` | `books.sqlite`, all that Darkroom knows, and `pictures/<number>/`, see below. On a disk of this computer, not on a network folder: SQLite needs that |
| volume `work` | what is being made, then nothing: 9 GB for a picture of 9 frames, 23 GB for one of 26, with 20 megapixels each |
| volume `catalogs` | the stars: [Gaia DR3 for Siril](https://zenodo.org/records/14692304), and their colours, `colours.dat`, made by `service/catalogue.py` |
| `service/` | `books.py` the books and the archive, `look.py` what a file says of itself, `decide.py` what goes with what, `recipe.py` what Siril is told, `pattern.py` the pattern of the sensor, `white.py` what is white, `work.py` the worker, `main.py` the page's server |
| `service/objects.json` | names and places of the objects: `sky/catalog.json` of the app, made by `docker/sky/catalog.py` |
| `page/` | the page: no framework, no build. Every word is in `text.js` |
| `denoise/` | the denoise |

**What a picture costs on the disk**: some 0.5 GB. Six pictures of a camera with 20 megapixels took 394 to 555 MB each, however many raw files they were made of. A picture that is thrown away keeps its files, for the way back.

| `pictures/<number>/` | | |
|---|---|---|
| `sum.fit` | 190 to 240 MB | the sum, 32 bits, for who wants to go on by hand |
| `clean.fit` | 141 to 212 MB | the picture before the stretch, 32 bits: the sliders need it |
| `before.fit` | 70 to 106 MB | the raw frame before the stretch, 16 bits |
| `picture.jpg`, `before.jpg`, two small ones, `log.txt` | 11 MB | |

What a picture is, where it looks and what the object is called are facts with a source: `book`, `folder`, `look`, and the first one that says something wins. `book` is for what the telescope will write on the night; nobody writes it yet.

The first picture of a place that no folder names is looked for in the whole sky: up to two minutes with 16 threads, measured once; more on a smaller computer. The others of that night take a second each.

```sh
docker run --rm --network none -v "$PWD:/src:ro" --entrypoint python3 darkroom -B -m unittest discover -s /src/tests   # no GPU, no stars, five seconds
python3 -B tests/finished.py > tests/stretch.json; node --test tests/stretch.test.js   # a small picture that the recipe finishes, and the page's own stretch against it
python3 tests/page.py   # the page in a true browser, with 300 made-up pictures; what it needs is written there
```

Licence: AGPL-3.0, like the rest of this repository. Siril (GPL-3.0) is downloaded when the image is built.
