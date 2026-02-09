# Fatigue Time Estimator

Estimate fatigue test duration from spectrum load case files.

Given one or more spectrum files containing load case IDs, assign a test time (in seconds) to each load case and calculate the total test duration in seconds, hours, days, and months.

## Requirements

- Python 3.13+
- [uv](https://docs.astral.sh/uv/)
- [Task](https://taskfile.dev/) (optional, for convenience commands)

## Setup

```sh
uv sync
```

## Usage

```sh
task run
```

Or directly:

```sh
uv run python src/main.py
```

### Workflow

1. Set **test parameters** (hours/day, days/week, default load case time, output directory).
2. Add one or more **spectrum files** using the file browser. Set an **occurrence factor** per file (multiplier on that file's total time).
3. Click **SCAN** to parse all files. A dialog appears listing every unique load case ID with editable time assignments per file. Use the **search bar** to filter load cases by ID.
4. Click **CALCULATE** to compute the total test time. Results are shown in the main window and a detailed report is written to the output directory.

### Spectrum file format

The parser reads each line of a text file and applies these rules:

- Empty lines are skipped.
- Lines starting with `#` are treated as comments and skipped.
- Lines that parse as a number are treated as load case ID occurrences.
- All other lines (headers, labels) are skipped.

Example (`data/spectrum.txt`):

```
F1:1
# this is a comment
1
2
3
4
5
6
```

This file contains 6 load case occurrences with IDs 1 through 6.

### Calculation

For each spectrum file:

```
file_seconds = sum(count(lc) * assigned_time(lc) for each load case lc)
file_total   = file_seconds * occurrence_factor
```

Grand total across all files:

```
total_seconds = sum(file_total for each file)
total_hours   = total_seconds / 3600
total_days    = total_hours / hours_per_day
total_weeks   = total_days / days_per_week
total_months  = total_weeks / 4
```

### Report

CALCULATE writes a timestamped report file (`report_YYYYMMDD_HHMMSS.txt`) to the output directory (default: `out/`). The report contains:

- Input parameters
- Per-spectrum breakdown: load case ID, occurrence count, assigned time, subtotal
- Per-spectrum total with occurrence factor applied
- Grand total with full unit conversion chain

## Project structure

```
fatigue-time-estimator/
  data/
    spectrum.txt       Example spectrum file
  src/
    main.py            Application source
  out/                 Default report output directory (gitignored)
  pyproject.toml
  Taskfile.yml
```

## License

MIT
