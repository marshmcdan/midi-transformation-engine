from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from io import BytesIO
from itertools import combinations
from typing import Iterable

import miditoolkit

from .schemas import TransformationRequest, TransformationType


DEFAULT_VELOCITY = 80


@dataclass(slots=True)
class Window:
    start: int
    end: int
    note: miditoolkit.Note


def transform_midi_file(data: bytes, request: TransformationRequest) -> bytes:
    midi = miditoolkit.MidiFile(file=BytesIO(data))

    if request.transformation == TransformationType.ARPEGGIO_TO_CHORD:
        transformed = arpeggio_to_chord(midi)
    elif request.transformation == TransformationType.GROUP_TO_BLOCK_CHORD:
        transformed = group_to_block_chord(
            midi,
            bars_per_group=request.bars_per_group,
            beats_per_bar=request.beats_per_bar,
        )
    elif request.transformation == TransformationType.SUSTAIN_TO_BAR:
        transformed = sustain_chords_to_bar(midi, beats_per_bar=request.beats_per_bar)
    elif request.transformation == TransformationType.REMOVE_DUPLICATE_PITCHES:
        transformed = remove_duplicate_pitches(
            midi, dedupe_window_ticks=request.dedupe_window_ticks
        )
    elif request.transformation == TransformationType.SPLIT_TO_FOUR_VOICES:
        transformed = explode_to_voices(midi, voice_count=request.voice_count)
    elif request.transformation == TransformationType.EXPLODE_TO_VOICES:
        transformed = explode_to_voices(midi, voice_count=request.voice_count)
    elif request.transformation == TransformationType.IMPLODE_TO_SINGLE_TRACK:
        transformed = implode_to_single_track(midi)
    else:
        raise ValueError(f"Unsupported transformation: {request.transformation}")

    output = BytesIO()
    transformed.dump(file=output)
    return output.getvalue()


def arpeggio_to_chord(midi: miditoolkit.MidiFile) -> miditoolkit.MidiFile:
    cloned = clone_without_notes(midi)
    notes = sorted(gather_notes(midi), key=lambda note: (note.start, note.pitch))

    groups: list[list[miditoolkit.Note]] = []
    current_group: list[miditoolkit.Note] = []
    previous_start: int | None = None
    threshold = max(1, midi.ticks_per_beat // 2)

    for note in notes:
        if previous_start is None or note.start - previous_start <= threshold:
            current_group.append(note)
            previous_start = note.start
            continue

        groups.append(current_group)
        current_group = [note]
        previous_start = note.start

    if current_group:
        groups.append(current_group)

    instrument = miditoolkit.Instrument(program=0, name="Transformed Piano")
    for group in groups:
        start = min(note.start for note in group)
        end = max(note.end for note in group)
        for pitch in sorted({note.pitch for note in group}):
            instrument.notes.append(
                miditoolkit.Note(
                    velocity=average_velocity(group),
                    pitch=pitch,
                    start=start,
                    end=end,
                )
            )

    cloned.instruments = [instrument]
    return cloned


def group_to_block_chord(
    midi: miditoolkit.MidiFile, bars_per_group: int, beats_per_bar: int
) -> miditoolkit.MidiFile:
    ticks_per_group = midi.ticks_per_beat * beats_per_bar * bars_per_group
    cloned = clone_without_notes(midi)
    grouped_pitches: dict[int, list[miditoolkit.Note]] = defaultdict(list)

    for note in gather_notes(midi):
        grouped_pitches[note.start // ticks_per_group].append(note)

    instrument = miditoolkit.Instrument(program=0, name="Grouped Blocks")
    for group_index, notes in sorted(grouped_pitches.items()):
        start = group_index * ticks_per_group
        end = start + ticks_per_group
        velocity = average_velocity(notes)
        for pitch in sorted({note.pitch for note in notes}):
            instrument.notes.append(
                miditoolkit.Note(velocity=velocity, pitch=pitch, start=start, end=end)
            )

    cloned.instruments = [instrument]
    return cloned


def sustain_chords_to_bar(
    midi: miditoolkit.MidiFile, beats_per_bar: int
) -> miditoolkit.MidiFile:
    ticks_per_bar = midi.ticks_per_beat * beats_per_bar
    cloned = clone_without_notes(midi)
    bars: dict[int, list[miditoolkit.Note]] = defaultdict(list)

    for note in gather_notes(midi):
        bars[note.start // ticks_per_bar].append(note)

    instrument = miditoolkit.Instrument(program=0, name="Bar Sustain")
    for bar_index, notes in sorted(bars.items()):
        bar_start = bar_index * ticks_per_bar
        bar_end = bar_start + ticks_per_bar
        for pitch in sorted({note.pitch for note in notes}):
            instrument.notes.append(
                miditoolkit.Note(
                    velocity=average_velocity(notes),
                    pitch=pitch,
                    start=bar_start,
                    end=bar_end,
                )
            )

    cloned.instruments = [instrument]
    return cloned


def remove_duplicate_pitches(
    midi: miditoolkit.MidiFile, dedupe_window_ticks: int
) -> miditoolkit.MidiFile:
    cloned = clone_without_notes(midi)
    instrument = miditoolkit.Instrument(program=0, name="Deduplicated")
    notes = sorted(gather_notes(midi), key=lambda note: (note.start, note.pitch, note.end))
    last_seen: dict[int, Window] = {}

    for note in notes:
        seen = last_seen.get(note.pitch)
        if seen and abs(note.start - seen.start) <= dedupe_window_ticks:
            if note.end > seen.end:
                seen.end = note.end
                seen.note.end = note.end
            continue

        deduped_note = miditoolkit.Note(
            velocity=note.velocity,
            pitch=note.pitch,
            start=note.start,
            end=note.end,
        )
        window = Window(start=note.start, end=note.end, note=deduped_note)
        last_seen[note.pitch] = window
        instrument.notes.append(deduped_note)

    cloned.instruments = [instrument]
    return cloned


def explode_to_voices(
    midi: miditoolkit.MidiFile, voice_count: int
) -> miditoolkit.MidiFile:
    cloned = clone_without_notes(midi)
    notes = sorted(gather_notes(midi), key=lambda note: (note.start, note.pitch))
    voice_instruments = [
        miditoolkit.Instrument(program=0, name=f"Voice {index + 1}")
        for index in range(voice_count)
    ]
    last_pitch_by_voice: list[int | None] = [None] * voice_count

    start_groups: dict[int, list[miditoolkit.Note]] = defaultdict(list)
    for note in notes:
        start_groups[note.start].append(note)

    for start, group in sorted(start_groups.items()):
        ordered = sorted(group, key=lambda note: note.pitch)
        compacted = reduce_group_to_voice_capacity(ordered, voice_count)
        assignments = assign_notes_to_voices(compacted, last_pitch_by_voice, voice_count)

        for voice_index, note in assignments.items():
            voice_instruments[voice_index].notes.append(clone_note(note))
            last_pitch_by_voice[voice_index] = note.pitch

    cloned.instruments = voice_instruments
    return cloned


def implode_to_single_track(midi: miditoolkit.MidiFile) -> miditoolkit.MidiFile:
    cloned = clone_without_notes(midi)
    merged = miditoolkit.Instrument(program=0, name="Imploded Track")
    merged.notes = [clone_note(note) for note in sorted(gather_notes(midi), key=lambda note: (note.start, note.pitch, note.end))]
    cloned.instruments = [merged]
    return cloned


def reduce_group_to_voice_capacity(
    notes: list[miditoolkit.Note], voice_count: int
) -> list[miditoolkit.Note]:
    if len(notes) <= voice_count:
        return notes

    buckets: list[list[miditoolkit.Note]] = [[] for _ in range(voice_count)]
    for index, note in enumerate(notes):
        bucket_index = min(voice_count - 1, index * voice_count // len(notes))
        buckets[bucket_index].append(note)

    reduced: list[miditoolkit.Note] = []
    for bucket in buckets:
        if not bucket:
            continue
        reduced.append(
            miditoolkit.Note(
                velocity=round(sum(note.velocity for note in bucket) / len(bucket)),
                pitch=round(sum(note.pitch for note in bucket) / len(bucket)),
                start=min(note.start for note in bucket),
                end=max(note.end for note in bucket),
            )
        )
    return reduced


def assign_notes_to_voices(
    notes: list[miditoolkit.Note], last_pitch_by_voice: list[int | None], voice_count: int
) -> dict[int, miditoolkit.Note]:
    voice_choices = choose_voice_slots(last_pitch_by_voice, len(notes), voice_count)
    best_cost: int | None = None
    best_assignment: dict[int, miditoolkit.Note] = {}

    for chosen_voices in voice_choices:
        cost = 0
        assignment: dict[int, miditoolkit.Note] = {}
        valid = True
        for voice_index, note in zip(chosen_voices, notes, strict=True):
            previous_pitch = last_pitch_by_voice[voice_index]
            if previous_pitch is None:
                cost += 3
            else:
                cost += abs(note.pitch - previous_pitch)
            assignment[voice_index] = note

        if not valid:
            continue
        if best_cost is None or cost < best_cost:
            best_cost = cost
            best_assignment = assignment

    return best_assignment


def choose_voice_slots(
    last_pitch_by_voice: list[int | None], note_count: int, voice_count: int
) -> list[tuple[int, ...]]:
    available = list(range(voice_count))
    if note_count == voice_count:
        return [tuple(available)]

    ordered_choices = sorted(
        combinations(available, note_count),
        key=lambda combo: (
            sum(1 for index in combo if last_pitch_by_voice[index] is None),
            combo,
        ),
    )
    return ordered_choices


def clone_without_notes(midi: miditoolkit.MidiFile) -> miditoolkit.MidiFile:
    cloned = miditoolkit.MidiFile(ticks_per_beat=midi.ticks_per_beat)
    cloned.tempo_changes = [
        miditoolkit.TempoChange(tempo=item.tempo, time=item.time)
        for item in midi.tempo_changes
    ]
    cloned.time_signature_changes = [
        miditoolkit.TimeSignature(
            numerator=item.numerator,
            denominator=item.denominator,
            time=item.time,
        )
        for item in midi.time_signature_changes
    ]
    cloned.key_signature_changes = [
        miditoolkit.KeySignature(key_name=item.key_name, time=item.time)
        for item in midi.key_signature_changes
    ]
    cloned.markers = [miditoolkit.Marker(text=item.text, time=item.time) for item in midi.markers]
    cloned.lyrics = [miditoolkit.Lyric(text=item.text, time=item.time) for item in midi.lyrics]
    return cloned


def gather_notes(midi: miditoolkit.MidiFile) -> list[miditoolkit.Note]:
    notes: list[miditoolkit.Note] = []
    for instrument in midi.instruments:
        notes.extend(instrument.notes)
    return notes


def average_velocity(notes: Iterable[miditoolkit.Note]) -> int:
    collected = list(notes)
    if not collected:
        return DEFAULT_VELOCITY
    return round(sum(note.velocity for note in collected) / len(collected))


def clone_note(note: miditoolkit.Note) -> miditoolkit.Note:
    return miditoolkit.Note(
        velocity=note.velocity,
        pitch=note.pitch,
        start=note.start,
        end=note.end,
    )
