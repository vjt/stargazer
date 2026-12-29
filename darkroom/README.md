# Darkroom: from the raw pictures of a night to finished ones

You put the raw pictures into a folder, open a page and press one button: *Process* (in Italian, *Elabora*). Darkroom finds out what each picture is and where the telescope
looked, takes darks and flats away, adds up, takes the light of the sky and the noise away, and puts a finished picture next to the raw ones. Nobody sits at the keyboard:
the work is done by [Siril](https://siril.org) and by the denoise network of [GraXpert](https://github.com/Steffenhir/GraXpert).

This is the first step of the plan in [#12](https://github.com/vjt/stargazer/issues/12). It runs on any computer with Docker, not on the telescope. **amd64 only**, for now: Siril publishes its program for nothing else.

**There is no password yet.** Who reaches the port sees the pictures and can press the button. It is meant for a home network: do not open the port to the internet.

## Start

```sh
cd darkroom
printf 'PICTURES=/where/the/pictures/are\nDARKROOM_USER=%s:%s\n' "$(id -u)" "$(id -g)" > .env
docker compose build                              # some 1.7 GB of images, without a GPU
docker compose run --rm darkroom catalogue        # once: the stars that Siril knows, 1.1 GB to download, 1.5 GB on disk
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

The night begins with its date, and may go on: `2020-08-08 in the garden`. The folder says what a picture is, and what the object is called. All else that you drop in, in any folder, is taken too: then the
kind comes from the look of the picture, and the object from the stars.

- Only `.cr2` files, and only of the cameras whose pixels are known: Canon EOS 6D and 7D (`CAMERAS` in `service/decide.py`). The page counts what it leaves out, and says why.
- **Raw files are never changed**: Darkroom gets the folder read only. It gets it a second time to write into `processed`, and does nothing else there. A finished picture that you changed or threw away stays as you left it.
- A picture is known by its content (SHA-256), not by its name. Move and rename as you like: nothing is made again. The same picture under two names counts once.
- Darks are a store for all nights: those of the same camera, exposure (within a tenth) and ISO that were as warm as the pictures, at least 3. Flats only of the same night, at least 8.
- At least 3 pictures of the same place, of 5 seconds or more.

**You can press the button too early, or twice.** A file that is being written, or that is only half there, stays out, and the page says so. Every finished picture remembers which files it was made from and
which version of the recipe made it. Press again: when the files are others than then, it is made again, otherwise nothing happens. New darks count too.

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
Darkroom begins nothing new: what Siril is doing at that moment ends first, some 30 seconds for a sum. The page says that it waits.

**The model** is GraXpert's denoise 3.0.2, by the GraXpert team, [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): not for commercial use. It is not in the image and not in this repository. GraXpert's
programs fetch it with a key of their own, so Darkroom takes a [copy](https://huggingface.co/jromanghf/graxpert-models) that comes with its licence, and checks it: SHA-256 `e61c880e7fb955917e91141660e66801c9de5c4f3d9946dc449e5a7dd7346563`.
Without a way out, put it by hand into the volume `model`, as `model.onnx`.

## What it does to a picture

It is the recipe of [astro.sindro.me](https://github.com/vjt/astro.sindro.me/tree/master/pipeline), where the reasons are. In short:

1. From the stars, where the telescope looked. Pictures of the same place, night and telescope are one object.
2. Darks and flats away, each frame's sky flattened, aligned on the stars, added up without what is in one frame only.
3. The edges cut, the light of the sky away, the colours from the catalogue of the stars; when the stars do not agree, those of the camera.
4. Black and middle of the stretch are measured, **before** the denoise: how bright a picture comes must not depend on how clean it is.
5. The denoise, while the picture is still linear.
6. The stretch, a little saturation, the JPEG.

One word is different from there: `seqsubsky` has `-nodither`. Siril otherwise adds a random dither to every frame, and the same files gave another sum every time (the noise up to 1.7% apart). Now the same files give the same
sum, bit for bit. Measured on two nights, 3 pictures with 82 flats and 9 with 5 darks: the sums are equal in every pixel to those of the recipe there with that word added, and the finished pictures in 99.99% of the values, by 3 of 255 at most.

Who changes the recipe raises `RECIPE` in `service/decide.py`: all pictures are then made again at the next press.

## Where things are

| | |
|---|---|
| volume `state` | `books.sqlite`, all that Darkroom knows; `pictures/<number>/` with `picture.jpg`, `sum.fit` (the sum, 32 bits, for who wants to go on by hand; some 230 MB each) and `log.txt`, what Siril said. On a disk of this computer, not on a network folder: SQLite needs that |
| volume `work` | what is being made: some 12 GB for 85 pictures, then nothing |
| volume `catalogs` | the stars: [Gaia DR3 for Siril](https://zenodo.org/records/14692304) |
| `service/` | `books.py` the books and the archive, `look.py` what a file says of itself, `decide.py` what goes with what, `recipe.py` what Siril is told, `work.py` the worker, `main.py` the page's server |
| `service/objects.json` | names and places of the objects: `sky/catalog.json` of the app, made by `docker/sky/catalog.py` |
| `page/` | the page: no framework, no build. Every word is in `text.js` |
| `denoise/` | the denoise |

What a picture is, where it looks and what the object is called are facts with a source: `book`, `folder`, `look`, and the first one that says something wins. `book` is for what the telescope will write on the night; nobody writes it yet.

The first picture of a place that no folder names is looked for in the whole sky: up to two minutes with 16 threads, measured once; more on a smaller computer. The others of that night take a second each.

```sh
docker run --rm --network none -v "$PWD:/src:ro" --entrypoint python3 darkroom -B -m unittest discover -s /src/tests   # no GPU, no stars, half a second
```

Licence: AGPL-3.0, like the rest of this repository. Siril (GPL-3.0) is downloaded when the image is built.
