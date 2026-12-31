# The book of the night

Next to the pictures lies one text file for each night, `book/<night>.txt`, below the folder of the pictures (`/var/lib/stargazer/indigo_image_cache` in the package). The keeper (`keeper/book.js`) writes one line when INDIGO has written
a picture. It holds what only the telescope knows: where it looked. **The pictures themselves are never opened for writing, moved or renamed.**

`GET /book/` lists the files (JSON of nginx), `GET /book/2026-12-29.txt` gives one. Read only, for the app and later for Darkroom.

UTF-8, one line for each picture, fields separated by one tab, a first line with the names of the fields:

    path	start	seconds	kind	object	ra	dec	celsius	focal
    M31/2026-12-29/light/M31_2026-12-29_001.cr2	2026-12-29T18:02:11Z	120	light	M31	10.68471	41.26875	21	480

| Field | What | Where it comes from |
|---|---|---|
| `path` | below the folder of the pictures; the name of the line | INDIGO, `CCD_IMAGE_FILE` |
| `start` | when the exposure began, UTC | the clock of the machine at INDIGO's first word about the exposure |
| `seconds` | how long | the series, `AGENT_IMAGER_BATCH.EXPOSURE` |
| `kind` | `light`, `dark`, `flat`, `bias`, `darkflat`; or `alert`, see below | `CCD_FRAME_TYPE` |
| `object` | the first folder, for a light that has one | the path |
| `ra`, `dec` | degrees, J2000: where the mount said that it looked **when the exposure began** | the mount |
| `celsius` | the sensor | the raw file of a Canon, else `CCD_TEMPERATURE` |
| `focal` | mm | `CCD_LENS.FOCAL_LENGTH`, as he has written it |

- **`alert`** is no picture: the keeper or INDIGO was gone ([keeper.md](keeper.md#the-alert)). `start` and `seconds` say when and for how long, `object` who (`keeper`, `indigo`) and then what was stopped, in words: `go`, `park`, `hand`, `follow`, `guide`, `pictures`. The other fields are empty.
- A field that nobody knows is empty. A reader goes by the names in the first line, not by the order: fields may be added.
- `<night>` is the date of the evening, also after midnight, as in the folders ([app.md](app.md)).
- A trial, which leaves no file, has no line. Neither has a picture that was taken while the keeper did not run.
- The mount's place is not the place of the picture: it is as good as the last "it is in the middle". It is a hint for the program that asks the stars.
- A picture that is deleted keeps its line.

Tried on the simulators only, and in `tests/book.test.js`. The temperature out of a Canon's file comes from `app/raw.js`: of a true picture the same number as exiftool's.
