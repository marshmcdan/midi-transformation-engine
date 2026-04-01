from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .analysis import analyze_midi_file
from .schemas import TransformationOption, TransformationRequest, TransformationType
from .transformations import transform_midi_file


BASE_DIR = Path(__file__).resolve().parents[2]
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(
    title="MIDI Transformation Engine",
    description="Composer-first MIDI transformation tool",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


TRANSFORMATION_OPTIONS = [
    TransformationOption(
        value=TransformationType.ARPEGGIO_TO_CHORD,
        label="Arpeggio -> Chord",
        description="Collapses near-simultaneous arpeggiated notes into chord blocks.",
    ),
    TransformationOption(
        value=TransformationType.GROUP_TO_BLOCK_CHORD,
        label="Group Bars -> Block Chord",
        description="Collects all pitches across N bars and sustains them for the full window.",
    ),
    TransformationOption(
        value=TransformationType.SUSTAIN_TO_BAR,
        label="Sustain Chords To Bar",
        description="Extracts the pitch collection in each bar and stretches it to the bar length.",
    ),
    TransformationOption(
        value=TransformationType.REMOVE_DUPLICATE_PITCHES,
        label="Remove Duplicate Pitches",
        description="Deduplicates repeated pitches that appear within a small timing window.",
    ),
    TransformationOption(
        value=TransformationType.SPLIT_TO_FOUR_VOICES,
        label="Split Into Voices",
        description="Separates notes into independent voice tracks based on register.",
    ),
    TransformationOption(
        value=TransformationType.EXPLODE_TO_VOICES,
        label="Explode To Voices",
        description="Explodes dense chords into separate voice tracks while trying to preserve voice leading.",
    ),
    TransformationOption(
        value=TransformationType.IMPLODE_TO_SINGLE_TRACK,
        label="Implode To Single Track",
        description="Merges notes from all tracks into one piano-style track while preserving timing.",
    ),
]


@app.get("/api/health")
def healthcheck() -> JSONResponse:
    return JSONResponse({"status": "ok"})


@app.get("/api/transformations")
def list_transformations() -> list[TransformationOption]:
    return TRANSFORMATION_OPTIONS


@app.post("/api/analyze")
async def analyze(midi_file: UploadFile = File(...)) -> JSONResponse:
    filename = midi_file.filename or "input.mid"
    if not filename.lower().endswith((".mid", ".midi")):
        raise HTTPException(status_code=400, detail="Please upload a MIDI file.")

    payload = await midi_file.read()
    if not payload:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        analysis = analyze_midi_file(payload)
    except Exception as exc:  # pragma: no cover - defensive API boundary
        raise HTTPException(status_code=500, detail=f"Analysis failed: {exc}") from exc

    return JSONResponse(analysis)


@app.post("/api/transform")
async def transform(
    midi_file: UploadFile = File(...),
    transformation: TransformationType = Form(...),
    bars_per_group: int = Form(2),
    beats_per_bar: int = Form(4),
    voice_count: int = Form(4),
    dedupe_window_ticks: int = Form(30),
) -> FileResponse:
    filename = midi_file.filename or "input.mid"
    if not filename.lower().endswith((".mid", ".midi")):
        raise HTTPException(status_code=400, detail="Please upload a MIDI file.")

    payload = await midi_file.read()
    if not payload:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    request = TransformationRequest(
        transformation=transformation,
        bars_per_group=bars_per_group,
        beats_per_bar=beats_per_bar,
        voice_count=voice_count,
        dedupe_window_ticks=dedupe_window_ticks,
    )

    try:
        transformed = transform_midi_file(payload, request)
    except Exception as exc:  # pragma: no cover - defensive API boundary
        raise HTTPException(status_code=500, detail=f"Transformation failed: {exc}") from exc

    output_dir = BASE_DIR / "tmp"
    output_dir.mkdir(exist_ok=True)
    output_name = f"{Path(filename).stem}-{request.transformation.value}.mid"
    output_path = output_dir / output_name
    output_path.write_bytes(transformed)

    return FileResponse(
        path=output_path,
        media_type="audio/midi",
        filename=output_name,
    )


if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
