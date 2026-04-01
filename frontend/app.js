const transformationSelect = document.getElementById("transformation");
const form = document.getElementById("transform-form");
const fileInput = document.getElementById("midi-file");
const description = document.getElementById("transformation-description");
const statusCard = document.getElementById("status-card");
const statusLabel = document.getElementById("status-label");
const downloadLink = document.getElementById("download-link");
const metadataGrid = document.getElementById("metadata-grid");
const instrumentList = document.getElementById("instrument-list");
const timelineCanvas = document.getElementById("timeline-canvas");
const keyboardCanvas = document.getElementById("keyboard-canvas");
const pianoRollCanvas = document.getElementById("piano-roll-canvas");

let transformations = [];
let currentAnalysis = null;

const NOTE_HEIGHT = 14;
const TICKS_PER_BEAT_WIDTH = 56;
const KEYBOARD_WIDTH = 72;
const NOTE_PALETTE = [
  "#ec6a5e",
  "#e0b94a",
  "#6dcc5f",
  "#49c8c2",
  "#5ea7ec",
  "#7a67ef",
  "#d76de2",
  "#e78c58",
];

async function loadTransformations() {
  const response = await fetch("/api/transformations");
  transformations = await response.json();

  transformations.forEach((item) => {
    const option = document.createElement("option");
    option.value = item.value;
    option.textContent = item.label;
    transformationSelect.appendChild(option);
  });

  updateTransformationDescription();
}

function updateTransformationDescription() {
  const selected = transformations.find((item) => item.value === transformationSelect.value);
  description.textContent = selected
    ? selected.description
    : "Select a transformation to see what it does.";
}

function setStatus(message, kind = "idle") {
  statusLabel.textContent = message;
  statusCard.classList.remove("processing", "error");
  if (kind === "processing") statusCard.classList.add("processing");
  if (kind === "error") statusCard.classList.add("error");
}

function midiPitchToName(pitch) {
  const names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
  const octave = Math.floor(pitch / 12) - 1;
  return `${names[pitch % 12]}${octave}`;
}

function formatTimeSignature(signature) {
  if (!signature) return "4/4";
  return `${signature.numerator}/${signature.denominator}`;
}

function setMetadataCards(analysis) {
  const primaryInstrument = analysis.instruments[0]?.name || "Unknown";
  const cards = [
    ["BPM", `${analysis.primary_bpm}`],
    ["Meter", formatTimeSignature(analysis.primary_time_signature)],
    ["Ticks / Beat", `${analysis.ticks_per_beat}`],
    ["Bars", `${analysis.estimated_bars}`],
    ["Notes", `${analysis.note_count}`],
    ["Tempo Changes", `${analysis.tempo_changes.length}`],
    ["Key Changes", `${analysis.key_signatures.length}`],
    ["Markers", `${analysis.markers.length}`],
    ["Lyrics", `${analysis.lyrics.length}`],
    ["Primary Instrument", primaryInstrument],
    ["Pitch Range", analysis.pitch_range.min === null ? "N/A" : `${midiPitchToName(analysis.pitch_range.min)} - ${midiPitchToName(analysis.pitch_range.max)}`],
    ["Duration", `${analysis.duration_beats} beats`],
  ];

  metadataGrid.innerHTML = cards
    .map(
      ([label, value]) => `
        <article class="metadata-card">
          <p class="metadata-label">${label}</p>
          <p class="metadata-value">${value}</p>
        </article>
      `,
    )
    .join("");
}

function setInstrumentRows(analysis) {
  if (!analysis.instruments.length) {
    instrumentList.innerHTML = `<div class="metadata-empty">No instruments found in this MIDI file.</div>`;
    return;
  }

  instrumentList.innerHTML = analysis.instruments
    .map(
      (instrument) => `
        <article class="instrument-row">
          <div class="instrument-name">${instrument.name}</div>
          <div class="instrument-detail">Program ${instrument.program}</div>
          <div class="instrument-detail">${instrument.note_count} notes</div>
          <div class="instrument-detail">
            ${instrument.is_drum ? "Drum track" : "Pitched track"} · CC ${instrument.control_change_count} · PB ${instrument.pitch_bend_count}
          </div>
        </article>
      `,
    )
    .join("");
}

function drawPianoRoll(analysis) {
  const notes = analysis.notes;
  const minPitch = analysis.pitch_range.min ?? 36;
  const maxPitch = analysis.pitch_range.max ?? 84;
  const pitchCount = Math.max(12, maxPitch - minPitch + 1);
  const width = Math.max(900, Math.ceil((analysis.max_tick / analysis.ticks_per_beat) * TICKS_PER_BEAT_WIDTH));
  const height = pitchCount * NOTE_HEIGHT;
  const timelineHeight = 40;

  pianoRollCanvas.width = width;
  pianoRollCanvas.height = height;
  timelineCanvas.width = width;
  timelineCanvas.height = timelineHeight;
  keyboardCanvas.width = KEYBOARD_WIDTH;
  keyboardCanvas.height = height;

  const rollCtx = pianoRollCanvas.getContext("2d");
  const timeCtx = timelineCanvas.getContext("2d");
  const keyCtx = keyboardCanvas.getContext("2d");

  rollCtx.clearRect(0, 0, width, height);
  timeCtx.clearRect(0, 0, width, timelineHeight);
  keyCtx.clearRect(0, 0, KEYBOARD_WIDTH, height);

  rollCtx.fillStyle = "#252424";
  rollCtx.fillRect(0, 0, width, height);
  timeCtx.fillStyle = "#bf9b34";
  timeCtx.fillRect(0, 0, width, timelineHeight);
  keyCtx.fillStyle = "#2f2e2e";
  keyCtx.fillRect(0, 0, KEYBOARD_WIDTH, height);

  for (let pitch = minPitch; pitch <= maxPitch; pitch += 1) {
    const y = (maxPitch - pitch) * NOTE_HEIGHT;
    const isBlack = [1, 3, 6, 8, 10].includes(pitch % 12);
    keyCtx.fillStyle = isBlack ? "#1b1a1a" : "#f0efea";
    keyCtx.fillRect(0, y, KEYBOARD_WIDTH, NOTE_HEIGHT);
    keyCtx.strokeStyle = "#474646";
    keyCtx.strokeRect(0, y, KEYBOARD_WIDTH, NOTE_HEIGHT);
    keyCtx.fillStyle = isBlack ? "#f5f1e7" : "#393734";
    keyCtx.font = "10px Avenir Next, sans-serif";
    keyCtx.fillText(midiPitchToName(pitch), 6, y + NOTE_HEIGHT - 4);

    rollCtx.strokeStyle = isBlack ? "rgba(255,255,255,0.05)" : "rgba(255,255,255,0.09)";
    rollCtx.beginPath();
    rollCtx.moveTo(0, y + 0.5);
    rollCtx.lineTo(width, y + 0.5);
    rollCtx.stroke();
  }

  const beats = Math.ceil(analysis.max_tick / analysis.ticks_per_beat);
  const beatsPerBar = analysis.primary_time_signature?.numerator || 4;

  for (let beat = 0; beat <= beats; beat += 1) {
    const x = Math.round(beat * TICKS_PER_BEAT_WIDTH) + 0.5;
    const isBar = beat % beatsPerBar === 0;
    rollCtx.strokeStyle = isBar ? "rgba(255,255,255,0.22)" : "rgba(255,255,255,0.08)";
    rollCtx.beginPath();
    rollCtx.moveTo(x, 0);
    rollCtx.lineTo(x, height);
    rollCtx.stroke();

    if (beat < beats) {
      timeCtx.fillStyle = isBar ? "#332604" : "#5f4a12";
      timeCtx.fillRect(Math.floor(beat * TICKS_PER_BEAT_WIDTH), 0, TICKS_PER_BEAT_WIDTH, timelineHeight);
      if (isBar) {
        timeCtx.fillStyle = "#1f1806";
        timeCtx.font = "bold 12px Avenir Next, sans-serif";
        timeCtx.fillText(`${Math.floor(beat / beatsPerBar) + 1}`, beat * TICKS_PER_BEAT_WIDTH + 8, 24);
      }
    }
  }

  notes.forEach((note) => {
    const x = (note.start / analysis.ticks_per_beat) * TICKS_PER_BEAT_WIDTH;
    const noteWidth = Math.max(3, (note.duration / analysis.ticks_per_beat) * TICKS_PER_BEAT_WIDTH);
    const y = (maxPitch - note.pitch) * NOTE_HEIGHT + 2;
    const color = NOTE_PALETTE[note.instrument_index % NOTE_PALETTE.length];

    rollCtx.fillStyle = color;
    rollCtx.fillRect(x, y, noteWidth, NOTE_HEIGHT - 4);
    rollCtx.strokeStyle = "rgba(22, 22, 22, 0.65)";
    rollCtx.strokeRect(x + 0.5, y + 0.5, Math.max(2, noteWidth - 1), NOTE_HEIGHT - 5);
  });
}

async function analyzeCurrentFile() {
  const [file] = fileInput.files || [];
  if (!file) {
    currentAnalysis = null;
    metadataGrid.innerHTML = `<div class="metadata-empty">Load a MIDI file to inspect tempo, meter, instruments, and note density.</div>`;
    instrumentList.innerHTML = `<div class="metadata-empty">No instruments loaded yet.</div>`;
    return;
  }

  setStatus("Reading MIDI file and building piano-roll preview...", "processing");

  try {
    const formData = new FormData();
    formData.append("midi_file", file);

    const response = await fetch("/api/analyze", {
      method: "POST",
      body: formData,
    });

    if (!response.ok) {
      const errorPayload = await response.json().catch(() => ({ detail: "Analysis failed." }));
      throw new Error(errorPayload.detail || "Analysis failed.");
    }

    currentAnalysis = await response.json();
    setMetadataCards(currentAnalysis);
    setInstrumentRows(currentAnalysis);
    drawPianoRoll(currentAnalysis);
    setStatus(`Loaded ${file.name}. MIDI overview is ready.`);
  } catch (error) {
    setStatus(error.message || "Could not analyze MIDI file.", "error");
  }
}

transformationSelect.addEventListener("change", updateTransformationDescription);
fileInput.addEventListener("change", analyzeCurrentFile);

form.addEventListener("submit", async (event) => {
  event.preventDefault();

  const formData = new FormData(form);
  const file = formData.get("midi_file");
  if (!(file instanceof File) || !file.name) {
    setStatus("Choose a MIDI file before applying a transformation.", "error");
    return;
  }

  setStatus("Transforming MIDI material...", "processing");
  downloadLink.classList.add("hidden");
  downloadLink.removeAttribute("href");

  try {
    const response = await fetch("/api/transform", {
      method: "POST",
      body: formData,
    });

    if (!response.ok) {
      const errorPayload = await response.json().catch(() => ({ detail: "Request failed." }));
      throw new Error(errorPayload.detail || "Request failed.");
    }

    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const selectedLabel =
      transformations.find((item) => item.value === transformationSelect.value)?.label ||
      "Transformation";

    downloadLink.href = url;
    downloadLink.download = `${file.name.replace(/\.(mid|midi)$/i, "")}-${formData.get("transformation")}.mid`;
    downloadLink.classList.remove("hidden");
    setStatus(`${selectedLabel} complete. Your transformed MIDI is ready.`);
  } catch (error) {
    setStatus(error.message || "Transformation failed.", "error");
  }
});

loadTransformations().catch(() => {
  setStatus("Could not load transformation options. Start the backend and refresh.", "error");
});
