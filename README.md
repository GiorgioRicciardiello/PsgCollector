# PsgCollector

Lossless concatenation of segmented Compumedics PSG video files into a single AVI.

Compumedics systems split overnight PSG recordings into numbered AVI segments
(`CMVideo00001.avi`, `CMVideo00002.avi`, …).  This tool re-joins them in
numeric order using the **ffmpeg concat demuxer** (`-c copy`), which muxes
streams without re-encoding, preserving quality and minimising processing time.

---

## Input Format

| Parameter | Details |
|-----------|---------|
| Source format | AVI segments from Compumedics PSG systems |
| Naming convention | Any filename containing a zero-padded integer (e.g. `CMVideo00001.avi`) |
| Codec requirement | AVI natively supports all input codecs (H.264 video, pcm_mulaw audio).  Stream-copy is lossless; no re-encoding. |

---

## Dependencies

- **Python ≥ 3.10** — standard library only; no `pip install` required.
- **ffmpeg 8.0.1** — bundled under `library/ffmpeg/bin/`.  No system installation needed.


---

## Usage

### Single subject

1. Open `config/config.py` and set the input directory and subject ID:

```python
_INPUT_DIR: Path = Path(r"S:\A_DATA\CompumedicsVideoTest_AP")
_SUBJECT_ID: str = "CompumedicsVideoTest_AP"
# output_dir is auto-derived: <project_root>/output/<subject_id>
```

2. Run:

```bash
python main.py
```

3. Outputs written to `OUTPUT_DIR`:

| File | Description |
|------|-------------|
| `{subject_id}.avi` | Full-night concatenated video |
| `{subject_id}.log` | Timestamped run log |
| `concat_list.txt` | ffmpeg concat manifest (audit trail) |

---

### Batch (parallel) processing

1. Open `batch_main.py` and populate `SUBJECTS`:

```python
MAX_WORKERS = 4  # simultaneous ffmpeg processes

SUBJECTS = [
    make_config(
        input_dir=Path(r"S:\A_DATA\Subject001"),
        subject_id="Subject001",
    ),
    make_config(
        input_dir=Path(r"S:\A_DATA\Subject002"),
        subject_id="Subject002",
    ),
]
# output_dir is auto-derived for each: <project_root>/output/<subject_id>
```

2. Run:

```bash
python batch_main.py
```

Each subject runs in a separate OS process.  Logs are written
independently to each subject's `output_dir`.

---

## Output Structure

```
output/
└── {subject_id}/
    ├── {subject_id}.avi        ← concatenated video
    ├── {subject_id}.log        ← full run log
    └── concat_list.txt         ← ffmpeg manifest
```

---

## Segment Warnings

### Gap Handling

If a segment index is absent (e.g. `CMVideo00047.avi` missing),
a `WARNING` is emitted to the log and the gap is skipped.
Concatenation continues with the remaining segments.

### Frame Rate Variations

Compumedics systems dynamically adjust frame rate during low-motion periods
to reduce file size. Segments may report 15 fps vs 30 fps baseline. These
`fps mismatch` warnings are informational; both rates coexist in a valid AVI
container and play back correctly.

---

## Reproducibility

- No randomness; no seeds required.
- ffmpeg binaries are pinned at version 8.0.1 (bundled).
- Segment order is determined solely by the numeric index embedded in filenames.
- The `concat_list.txt` manifest provides a full audit trail of which
  files were included in the output.

---

## Project Structure

```
PsgCollector/
├── config/
│   └── config.py              # PsgCollectorConfig dataclass
├── library/
│   ├── errors.py              # ToolError / FfmpegError / SegmentError
│   ├── logger.py              # setup_logger()
│   ├── ffmpeg/bin/            # Bundled ffmpeg + ffprobe executables
│   └── reader/
│       ├── video_probe.py     # ffprobe wrapper + VideoMetadata
│       └── video_concat.py    # VideoConcatenator
├── main.py                    # Single-subject entrypoint
├── batch_main.py              # Parallel-batch entrypoint
├── requirements.txt
└── pyproject.toml
```
