from __future__ import annotations

from io import BytesIO

import miditoolkit


def analyze_midi_file(data: bytes) -> dict:
    midi = miditoolkit.MidiFile(file=BytesIO(data))
    notes_payload: list[dict] = []
    instruments_payload: list[dict] = []

    min_pitch: int | None = None
    max_pitch: int | None = None
    note_count = 0

    for instrument_index, instrument in enumerate(midi.instruments):
        sorted_notes = sorted(instrument.notes, key=lambda note: (note.start, note.pitch, note.end))
        instruments_payload.append(
            {
                "index": int(instrument_index),
                "name": instrument.name or f"Instrument {instrument_index + 1}",
                "program": int(instrument.program),
                "is_drum": instrument.is_drum,
                "note_count": len(sorted_notes),
                "control_change_count": len(instrument.control_changes),
                "pitch_bend_count": len(instrument.pitch_bends),
            }
        )

        for note in sorted_notes:
            note_count += 1
            min_pitch = note.pitch if min_pitch is None else min(min_pitch, note.pitch)
            max_pitch = note.pitch if max_pitch is None else max(max_pitch, note.pitch)
            notes_payload.append(
                {
                    "instrument_index": int(instrument_index),
                    "instrument_name": instrument.name or f"Instrument {instrument_index + 1}",
                    "program": int(instrument.program),
                    "is_drum": instrument.is_drum,
                    "pitch": int(note.pitch),
                    "velocity": int(note.velocity),
                    "start": int(note.start),
                    "end": int(note.end),
                    "duration": int(note.end - note.start),
                }
            )

    tempos = [
        {"time": int(item.time), "bpm": round(float(item.tempo), 2)} for item in midi.tempo_changes
    ]
    time_signatures = [
        {
            "time": int(item.time),
            "numerator": int(item.numerator),
            "denominator": int(item.denominator),
        }
        for item in midi.time_signature_changes
    ]
    key_signatures = [
        {"time": int(item.time), "key": item.key_name} for item in midi.key_signature_changes
    ]
    markers = [{"time": int(item.time), "text": item.text} for item in midi.markers]
    lyrics = [{"time": int(item.time), "text": item.text} for item in midi.lyrics]

    primary_tempo = tempos[0]["bpm"] if tempos else 120
    primary_time_signature = time_signatures[0] if time_signatures else {"numerator": 4, "denominator": 4}
    beats_per_bar = primary_time_signature["numerator"]
    bar_count = max(1, -(-midi.max_tick // max(1, midi.ticks_per_beat * beats_per_bar)))

    return {
        "ticks_per_beat": int(midi.ticks_per_beat),
        "max_tick": int(midi.max_tick),
        "duration_beats": round(midi.max_tick / midi.ticks_per_beat, 2) if midi.ticks_per_beat else 0,
        "estimated_bars": int(bar_count),
        "primary_bpm": primary_tempo,
        "primary_time_signature": primary_time_signature,
        "tempo_changes": tempos,
        "time_signatures": time_signatures,
        "key_signatures": key_signatures,
        "markers": markers,
        "lyrics": lyrics,
        "instrument_count": int(len(midi.instruments)),
        "note_count": int(note_count),
        "pitch_range": {
            "min": None if min_pitch is None else int(min_pitch),
            "max": None if max_pitch is None else int(max_pitch),
        },
        "instruments": instruments_payload,
        "notes": notes_payload,
    }
