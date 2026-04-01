from enum import Enum

from pydantic import BaseModel, Field


class TransformationType(str, Enum):
    ARPEGGIO_TO_CHORD = "arpeggio_to_chord"
    GROUP_TO_BLOCK_CHORD = "group_to_block_chord"
    SUSTAIN_TO_BAR = "sustain_to_bar"
    REMOVE_DUPLICATE_PITCHES = "remove_duplicate_pitches"
    SPLIT_TO_FOUR_VOICES = "split_to_four_voices"
    EXPLODE_TO_VOICES = "explode_to_voices"
    IMPLODE_TO_SINGLE_TRACK = "implode_to_single_track"


class TransformationRequest(BaseModel):
    transformation: TransformationType
    bars_per_group: int = Field(default=2, ge=1, le=16)
    beats_per_bar: int = Field(default=4, ge=1, le=12)
    voice_count: int = Field(default=4, ge=2, le=8)
    dedupe_window_ticks: int = Field(default=30, ge=0, le=960)


class TransformationOption(BaseModel):
    value: TransformationType
    label: str
    description: str
