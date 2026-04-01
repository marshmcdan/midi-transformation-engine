# MIDI Transformation Engine

Composer-first MIDI transformation MVP built from the product spec in this workspace.

## What It Does

- Upload a MIDI file
- Apply a rule-based transformation
- Download the transformed MIDI

Included MVP transformations:

- Arpeggio -> chord
- Group bars into block chords
- Sustain pitch sets to bar length
- Remove duplicate pitches
- Split into voices by register

## Stack

- Frontend: static HTML, CSS, and JavaScript
- Backend: FastAPI
- MIDI processing: `miditoolkit`

## Run Locally

1. Create a virtual environment and install backend dependencies.
2. Start the FastAPI server from the project root:

```bash
python3 -m venv backend/.venv
source backend/.venv/bin/activate
pip install -r backend/requirements.txt
uvicorn backend.app.main:app --reload
```

3. Open [http://127.0.0.1:8000](http://127.0.0.1:8000)

## API

- `GET /api/health`
- `GET /api/transformations`
- `POST /api/transform`

`POST /api/transform` accepts multipart form-data:

- `midi_file`
- `transformation`
- `bars_per_group`
- `beats_per_bar`
- `voice_count`
- `dedupe_window_ticks`

## Suggested Next Steps

- Add MIDI piano-roll preview in the UI
- Preserve input instruments for orchestration-aware output
- Add melody-preservation and harmonic-reduction rules
- Package frontend separately for TeleportHQ or Vercel workflows
