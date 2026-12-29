# The list of darks

The raw files stay on the computer that processes them. The telescope only has a list of the darks that there are, at home and on itself, so that it can say in the field what a night still lacks, and which exposures have their darks already.

## Where, and who writes

Small text files behind the gate, on disk in `/var/lib/stargazer/darks/`. nginx writes them by itself (`PUT`, `DELETE`).

| Where | Who writes | What |
|---|---|---|
| `/darks/archive.txt` | Darkroom, one program, all of the file each time | the darks at home |
| `/darks/made/<name>.txt` | the app: a new file each time | darks that were made with the telescope |
| `/darks/wanted/<name>.txt` | the app: a new file for each wish, deleted when it is fulfilled | darks to be made at home |

- **Nobody writes into the file of another.** "The app" is every phone that has the page open, perhaps since an hour ago, and nginx can only take a whole file: two phones that add a line to the same file lose one of the two. So who has
  something to say writes a new file, `<moment>-<random number>.txt`, letters, digits and `-` only, and it stays as it is: nginx answers a second `PUT` to a name in `made` or `wanted` with 409.
- `GET /darks/made/` and `GET /darks/wanted/` list the names, as JSON of nginx: `[{"name": "20261229221403123-3141592653.txt", …}]`. 204 where there is nothing yet, also for a file.
- **To write `archive.txt`** nobody has to look into the other files: only what lies in the archive goes in.

## The format

UTF-8. The first line has the names of the columns, each other line is one lot; one tab between two fields.

    camera	iso	seconds	celsius	count	night
    Canon EOS 6D	1600	300	21	12	2026-12-29

| Column | |
|---|---|
| `camera` | as the raw file says it: `Model` in a CR2, `INSTRUME` in a FITS |
| `iso` | ISO, or the gain of a camera that has none |
| `seconds` | whole seconds from 10 on, one decimal below. The file says 120.1 for 120 |
| `celsius` | of the sensor, whole degrees: `CameraTemperature`, `CCD-TEMP`. Empty when the file does not say it |
| `count` | how many darks; in `wanted`, how many are to be made |
| `night` | the date of the evening, also after midnight |

- **A lot** is what is equal in camera, iso, seconds, celsius and night. The sensor of a Canon warms up and cools down while it works, so one series makes several lines.
- **Who reads joins the files: the same lot in two of them is one lot, with the larger `count`, never the sum.** What is made with the telescope is copied home and then stands in `archive.txt` too, and two phones may have written down the same series.
- In `wanted`, `celsius` and `night` are those of the pictures that need the darks: their temperature in the middle.
- Columns may be added: who reads looks for the names in the first line.

## What the app does with it

- When no picture is being taken it compares the names of the darks on the telescope with the list (`dark_300s_ISO1600_2026-12-29_001`), reads the beginning of those that the list does not know, and writes them down. A phone that slept at the
  end of a series loses nothing: the next page that looks does it.
- It shows how far the darks are from the pictures, in degrees, and does not judge it: how far is too far has not been measured.
- A wish goes away by itself when there are as many darks as were wanted, of just that temperature. Any other is taken off by hand.
