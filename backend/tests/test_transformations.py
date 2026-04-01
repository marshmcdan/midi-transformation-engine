from io import BytesIO

import miditoolkit

from backend.app.analysis import analyze_midi_file
from backend.app.schemas import TransformationRequest, TransformationType
from backend.app.transformations import transform_midi_file


def build_test_midi() -> bytes:
    midi = miditoolkit.MidiFile(ticks_per_beat=480)
    instrument = miditoolkit.Instrument(program=0, name="Piano")
    instrument.notes.extend(
        [
            miditoolkit.Note(velocity=80, pitch=60, start=0, end=120),
            miditoolkit.Note(velocity=85, pitch=64, start=120, end=240),
            miditoolkit.Note(velocity=90, pitch=67, start=240, end=360),
            miditoolkit.Note(velocity=88, pitch=72, start=1920, end=2040),
        ]
    )
    midi.instruments.append(instrument)

    buf = BytesIO()
    midi.dump(file=buf)
    return buf.getvalue()


def build_chordal_test_midi() -> bytes:
    midi = miditoolkit.MidiFile(ticks_per_beat=480)
    instrument = miditoolkit.Instrument(program=0, name="Piano")
    instrument.notes.extend(
        [
            miditoolkit.Note(velocity=80, pitch=48, start=0, end=480),
            miditoolkit.Note(velocity=82, pitch=55, start=0, end=480),
            miditoolkit.Note(velocity=85, pitch=60, start=0, end=480),
            miditoolkit.Note(velocity=88, pitch=67, start=0, end=480),
            miditoolkit.Note(velocity=90, pitch=50, start=480, end=960),
            miditoolkit.Note(velocity=84, pitch=57, start=480, end=960),
            miditoolkit.Note(velocity=86, pitch=62, start=480, end=960),
            miditoolkit.Note(velocity=89, pitch=69, start=480, end=960),
        ]
    )
    midi.instruments.append(instrument)

    buf = BytesIO()
    midi.dump(file=buf)
    return buf.getvalue()


def parse_notes(data: bytes) -> list[miditoolkit.Note]:
    midi = miditoolkit.MidiFile(file=BytesIO(data))
    notes: list[miditoolkit.Note] = []
    for instrument in midi.instruments:
        notes.extend(instrument.notes)
    return sorted(notes, key=lambda note: (note.start, note.pitch))


def test_group_to_block_chord_extends_window():
    output = transform_midi_file(
        build_test_midi(),
        TransformationRequest(
            transformation=TransformationType.GROUP_TO_BLOCK_CHORD,
            bars_per_group=1,
            beats_per_bar=4,
        ),
    )

    notes = parse_notes(output)
    assert [note.pitch for note in notes[:3]] == [60, 64, 67]
    assert all(note.start == 0 for note in notes[:3])
    assert all(note.end == 1920 for note in notes[:3])


def test_arpeggio_to_chord_collapses_broken_chord_into_one_block():
    output = transform_midi_file(
        build_test_midi(),
        TransformationRequest(transformation=TransformationType.ARPEGGIO_TO_CHORD),
    )

    notes = parse_notes(output)
    assert [note.pitch for note in notes[:3]] == [60, 64, 67]
    assert all(note.start == 0 for note in notes[:3])
    assert all(note.end == 360 for note in notes[:3])
    assert notes[3].pitch == 72
    assert notes[3].start == 1920


def test_remove_duplicate_pitches_preserves_single_pitch():
    midi = miditoolkit.MidiFile(ticks_per_beat=480)
    instrument = miditoolkit.Instrument(program=0)
    instrument.notes.extend(
        [
            miditoolkit.Note(velocity=80, pitch=60, start=0, end=120),
            miditoolkit.Note(velocity=85, pitch=60, start=10, end=130),
            miditoolkit.Note(velocity=70, pitch=67, start=240, end=360),
        ]
    )
    midi.instruments.append(instrument)
    buf = BytesIO()
    midi.dump(file=buf)

    output = transform_midi_file(
        buf.getvalue(),
        TransformationRequest(
            transformation=TransformationType.REMOVE_DUPLICATE_PITCHES,
            dedupe_window_ticks=20,
        ),
    )

    notes = parse_notes(output)
    assert [note.pitch for note in notes] == [60, 67]


def test_split_into_voices_creates_multiple_instruments():
    output = transform_midi_file(
        build_chordal_test_midi(),
        TransformationRequest(
            transformation=TransformationType.SPLIT_TO_FOUR_VOICES,
            voice_count=4,
        ),
    )
    midi = miditoolkit.MidiFile(file=BytesIO(output))
    assert len(midi.instruments) == 4


def test_explode_to_voices_preserves_basic_voice_leading():
    midi = miditoolkit.MidiFile(ticks_per_beat=480)
    instrument = miditoolkit.Instrument(program=0, name="Piano")
    instrument.notes.extend(
        [
            miditoolkit.Note(velocity=80, pitch=48, start=0, end=480),
            miditoolkit.Note(velocity=82, pitch=55, start=0, end=480),
            miditoolkit.Note(velocity=85, pitch=60, start=0, end=480),
            miditoolkit.Note(velocity=88, pitch=64, start=0, end=480),
            miditoolkit.Note(velocity=80, pitch=50, start=480, end=960),
            miditoolkit.Note(velocity=82, pitch=57, start=480, end=960),
            miditoolkit.Note(velocity=85, pitch=62, start=480, end=960),
            miditoolkit.Note(velocity=88, pitch=65, start=480, end=960),
        ]
    )
    midi.instruments.append(instrument)
    buf = BytesIO()
    midi.dump(file=buf)

    output = transform_midi_file(
        buf.getvalue(),
        TransformationRequest(
            transformation=TransformationType.EXPLODE_TO_VOICES,
            voice_count=4,
        ),
    )
    parsed = miditoolkit.MidiFile(file=BytesIO(output))
    pitches_by_voice = [[note.pitch for note in inst.notes] for inst in parsed.instruments]
    assert pitches_by_voice == [[48, 50], [55, 57], [60, 62], [64, 65]]


def test_implode_to_single_track_merges_instruments():
    midi = miditoolkit.MidiFile(ticks_per_beat=480)
    bass = miditoolkit.Instrument(program=32, name="Bass")
    lead = miditoolkit.Instrument(program=40, name="Lead")
    bass.notes.append(miditoolkit.Note(velocity=80, pitch=48, start=0, end=480))
    lead.notes.append(miditoolkit.Note(velocity=90, pitch=72, start=120, end=600))
    midi.instruments.extend([bass, lead])
    buf = BytesIO()
    midi.dump(file=buf)

    output = transform_midi_file(
        buf.getvalue(),
        TransformationRequest(transformation=TransformationType.IMPLODE_TO_SINGLE_TRACK),
    )
    parsed = miditoolkit.MidiFile(file=BytesIO(output))
    assert len(parsed.instruments) == 1
    assert [(note.pitch, note.start) for note in parsed.instruments[0].notes] == [(48, 0), (72, 120)]


def test_analyze_midi_returns_metadata_and_notes():
    analysis = analyze_midi_file(build_chordal_test_midi())

    assert analysis["ticks_per_beat"] == 480
    assert analysis["instrument_count"] == 1
    assert analysis["note_count"] == 8
    assert analysis["primary_bpm"] == 120
    assert analysis["pitch_range"] == {"min": 48, "max": 69}
    assert len(analysis["notes"]) == 8
