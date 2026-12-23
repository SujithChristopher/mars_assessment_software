# HOMER assessment software

One app for the three HOMER tools:

- **Forms**: print or download the assessment PDFs, stamped with the hospital number
- **MARS**: arm workspace assessment
- **PLUTO**: hand assessment (the guided GUI)

```bash
uv run python homer_app.py               # run
uv run pyinstaller homer_app.spec        # build dist/homer_app.exe
uv run python -m unittest tests.test_homer_app
```

Enter the patient once in the bar at the top; each tool is filled in from it.
Only one robot is connected at a time, so switching tools asks before
disconnecting. Each tool saves its data in the same folders as before.

MARS can still be run alone with `uv run python mars_assessment.py`.

## Updating PLUTO or the PDF forms

`homer_pluto/` and `homer_pdf/` are copies of the `pluto-assessment` and
`homerpdf` repositories. Change the original, then copy it in again:

```bash
uv run python tools/vendor_apps.py --pluto F:/homer/pluto-assessment --pdf F:/homer/homerpdf
```

## Cloud backup

MARS reads its S3 settings from `.env` in this folder. PLUTO uses
`homer_pluto/.env` if it exists, otherwise the same `.env`.
