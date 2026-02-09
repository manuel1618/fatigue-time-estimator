"""Fatigue Time Estimator - Estimate test duration from spectrum load case files."""

from __future__ import annotations

import tkinter as tk
from collections import Counter
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from pathlib import Path
from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# Spectrum file parser
# ---------------------------------------------------------------------------

def parse_spectrum(filepath: str) -> list[float]:
    """Parse a spectrum file and return a list of load case IDs (as floats).

    Rules:
    - Skip empty lines
    - Skip comment lines (starting with '#')
    - Skip any line that cannot be parsed as a number (text/header lines)
    - Each successfully parsed number is one load case occurrence
    """
    load_cases: list[float] = []
    path = Path(filepath)
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("#"):
                continue
            try:
                value = float(stripped)
                load_cases.append(value)
            except ValueError:
                continue
    return load_cases


def unique_load_cases(load_cases: list[float]) -> list[float]:
    """Return sorted unique load case IDs."""
    return sorted(set(load_cases))


def format_lc(lc_id: float) -> str:
    """Format a load case ID for display: show as int if possible."""
    return str(int(lc_id)) if lc_id == int(lc_id) else str(lc_id)


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class FileEntry:
    """Represents one spectrum file in the GUI."""

    filepath: str = ""
    occ_factor: float = 1.0
    default_time: float = 3.0
    load_cases: list[float] = field(default_factory=list)
    # Mapping: load_case_id -> assigned seconds for this file
    time_assignments: dict[float, float] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Scan Dialog  (with search / filter)
# ---------------------------------------------------------------------------

class ScanDialog(tk.Toplevel):
    """Dialog that shows a table of load case time assignments per file.

    Includes a search bar that filters visible load-case rows by ID substring.
    """

    def __init__(
        self,
        parent: tk.Tk,
        file_entries: list[FileEntry],
    ) -> None:
        super().__init__(parent)
        self.title("Load Case Time Assignments")
        self.file_entries = file_entries
        # (lc_id, file_idx) -> Entry widget
        self.entries: dict[tuple[float, int], ttk.Entry] = {}
        # lc_id -> the row frame that holds the label + entries for that lc
        self.row_frames: dict[float, ttk.Frame] = {}
        self.sorted_lc: list[float] = []
        self.confirmed = False

        self._build_ui()
        self.transient(parent)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._on_cancel)
        self.resizable(True, True)
        self.minsize(450, 400)

    # ---- UI construction ----------------------------------------------------

    def _build_ui(self) -> None:
        # Collect all unique load cases across all files
        all_lc: set[float] = set()
        for fe in self.file_entries:
            all_lc.update(unique_load_cases(fe.load_cases))
        self.sorted_lc = sorted(all_lc)

        if not self.sorted_lc:
            tk.Label(self, text="No load cases found in any file.").pack(padx=20, pady=20)
            ttk.Button(self, text="OK", command=self._on_ok).pack(pady=10)
            return

        # --- Search bar ---
        search_frame = ttk.Frame(self)
        search_frame.pack(fill=tk.X, padx=8, pady=(8, 2))
        ttk.Label(search_frame, text="Filter load cases:").pack(side=tk.LEFT, padx=(0, 5))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", self._on_filter_changed)
        search_entry = ttk.Entry(search_frame, textvariable=self.search_var, width=20)
        search_entry.pack(side=tk.LEFT, padx=2)
        ttk.Button(search_frame, text="Clear", command=lambda: self.search_var.set("")).pack(
            side=tk.LEFT, padx=4
        )

        # --- Scrollable table area ---
        container = ttk.Frame(self)
        container.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        canvas = tk.Canvas(container, highlightthickness=0)
        v_scroll = ttk.Scrollbar(container, orient=tk.VERTICAL, command=canvas.yview)
        h_scroll = ttk.Scrollbar(container, orient=tk.HORIZONTAL, command=canvas.xview)
        self.scrollable = ttk.Frame(canvas)

        self.scrollable.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.create_window((0, 0), window=self.scrollable, anchor="nw")
        canvas.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)

        h_scroll.pack(side=tk.BOTTOM, fill=tk.X)
        v_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Header row  (fixed, always visible)
        header = ttk.Frame(self.scrollable)
        header.pack(fill=tk.X, pady=(0, 2))
        ttk.Label(header, text="Load Case", font=("TkDefaultFont", 9, "bold"), width=12).pack(
            side=tk.LEFT, padx=4
        )
        for idx, fe in enumerate(self.file_entries):
            label = Path(fe.filepath).name if fe.filepath else f"File {idx + 1}"
            ttk.Label(header, text=label, font=("TkDefaultFont", 9, "bold"), width=12).pack(
                side=tk.LEFT, padx=4
            )

        ttk.Separator(self.scrollable, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=2)

        # Data rows  (one frame per load case so we can show/hide)
        for lc_id in self.sorted_lc:
            row_frame = ttk.Frame(self.scrollable)
            row_frame.pack(fill=tk.X)
            self.row_frames[lc_id] = row_frame

            lc_display = format_lc(lc_id)
            ttk.Label(row_frame, text=lc_display, width=12).pack(side=tk.LEFT, padx=4, pady=1)

            for file_idx, fe in enumerate(self.file_entries):
                existing = fe.time_assignments.get(lc_id, fe.default_time)
                entry = ttk.Entry(row_frame, width=12, justify="center")
                entry.insert(0, str(existing))
                entry.pack(side=tk.LEFT, padx=4, pady=1)
                self.entries[(lc_id, file_idx)] = entry

        # --- Buttons ---
        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill=tk.X, padx=5, pady=10)
        ttk.Button(btn_frame, text="OK", command=self._on_ok).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_frame, text="Cancel", command=self._on_cancel).pack(side=tk.RIGHT, padx=5)

    # ---- Filter logic -------------------------------------------------------

    def _on_filter_changed(self, *_args: object) -> None:
        """Show / hide load-case rows based on the search term."""
        query = self.search_var.get().strip().lower()
        for lc_id, frame in self.row_frames.items():
            lc_text = format_lc(lc_id).lower()
            if query == "" or query in lc_text:
                frame.pack(fill=tk.X)
            else:
                frame.pack_forget()

    # ---- OK / Cancel --------------------------------------------------------

    def _on_ok(self) -> None:
        """Read all entries and store back into file_entries."""
        for (lc_id, file_idx), entry in self.entries.items():
            try:
                value = float(entry.get())
            except ValueError:
                messagebox.showerror(
                    "Invalid Input",
                    f"Invalid time value for load case {format_lc(lc_id)} "
                    f"in file {file_idx + 1}.",
                    parent=self,
                )
                return
            self.file_entries[file_idx].time_assignments[lc_id] = value
        self.confirmed = True
        self.destroy()

    def _on_cancel(self) -> None:
        self.destroy()


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------

def generate_report(
    file_entries: list[FileEntry],
    hours_per_day: float,
    days_per_week: float,
    output_dir: Path,
) -> Path:
    """Generate a detailed calculation report and return the file path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = output_dir / f"report_{timestamp}.txt"

    lines: list[str] = []
    sep = "=" * 72
    thin = "-" * 72

    lines.append(sep)
    lines.append("FATIGUE TIME ESTIMATOR - CALCULATION REPORT")
    lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(sep)
    lines.append("")

    # Parameters
    lines.append("PARAMETERS")
    lines.append(thin)
    lines.append(f"  Test hours per day  : {hours_per_day}")
    lines.append(f"  Test days per week  : {days_per_week}")
    lines.append(f"  1 month             : 4 weeks")
    lines.append("")

    grand_total_seconds = 0.0

    for file_idx, fe in enumerate(file_entries):
        fname = Path(fe.filepath).name
        lines.append(sep)
        lines.append(f"SPECTRUM {file_idx + 1}: {fname}")
        lines.append(f"  Path         : {fe.filepath}")
        lines.append(f"  Occ factor   : {fe.occ_factor}")
        lines.append(f"  Default time : {fe.default_time} s")
        lines.append(thin)

        # Count occurrences per load case
        counter = Counter(fe.load_cases)
        sorted_ids = sorted(counter.keys())

        lines.append(f"  {'Load Case':>12}  {'Count':>8}  {'Time (s)':>10}  {'Subtotal (s)':>14}")
        lines.append(f"  {thin}")

        file_raw_seconds = 0.0
        for lc_id in sorted_ids:
            count = counter[lc_id]
            time_s = fe.time_assignments.get(lc_id, fe.default_time)
            subtotal = count * time_s
            file_raw_seconds += subtotal
            lines.append(
                f"  {format_lc(lc_id):>12}  {count:>8}  {time_s:>10.2f}  {subtotal:>14.2f}"
            )

        lines.append(f"  {thin}")
        lines.append(f"  {'Raw total':>12}  {len(fe.load_cases):>8}  {'':>10}  {file_raw_seconds:>14.2f}")
        file_total = file_raw_seconds * fe.occ_factor
        lines.append(f"  Raw total * occ factor ({fe.occ_factor}) = {file_total:,.2f} s")
        lines.append("")
        grand_total_seconds += file_total

    # Grand totals
    total_hours = grand_total_seconds / 3600.0
    total_days = total_hours / hours_per_day if hours_per_day > 0 else float("inf")
    total_weeks = total_days / days_per_week if days_per_week > 0 else float("inf")
    total_months = total_weeks / 4.0

    lines.append(sep)
    lines.append("GRAND TOTAL")
    lines.append(sep)
    lines.append("")
    # Show per-file contributions
    for file_idx, fe in enumerate(file_entries):
        fname = Path(fe.filepath).name
        counter = Counter(fe.load_cases)
        raw = sum(
            counter[lc] * fe.time_assignments.get(lc, fe.default_time)
            for lc in counter
        )
        total = raw * fe.occ_factor
        lines.append(f"  Spectrum {file_idx + 1} ({fname}): {raw:,.2f} s * {fe.occ_factor} = {total:,.2f} s")

    lines.append(thin)
    lines.append(f"  Total seconds : {grand_total_seconds:>16,.2f} s")
    lines.append(f"  Total hours   : {total_hours:>16,.4f} h   ({grand_total_seconds:,.2f} / 3600)")
    lines.append(
        f"  Total days    : {total_days:>16,.4f} d   ({total_hours:,.4f} / {hours_per_day})"
    )
    lines.append(
        f"  Total weeks   : {total_weeks:>16,.4f} w   ({total_days:,.4f} / {days_per_week})"
    )
    lines.append(
        f"  Total months  : {total_months:>16,.4f} m   ({total_weeks:,.4f} / 4)"
    )
    lines.append("")
    lines.append(sep)

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


# ---------------------------------------------------------------------------
# Main Application Window
# ---------------------------------------------------------------------------

class App(tk.Tk):
    """Main application window."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Fatigue Time Estimator")
        self.minsize(700, 600)

        self.file_rows: list[dict] = []  # Each dict holds the widgets for one file row
        self.file_entries: list[FileEntry] = []  # Data model, synced on scan/calculate

        self._build_ui()
        self._add_file_row()  # Start with one file row

    def _build_ui(self) -> None:
        # --- Global inputs ---
        global_frame = ttk.LabelFrame(self, text="Test Parameters")
        global_frame.pack(fill=tk.X, padx=10, pady=(10, 5))

        row = 0
        ttk.Label(global_frame, text="Test hours per day:").grid(
            row=row, column=0, padx=5, pady=3, sticky="w"
        )
        self.hours_per_day_var = tk.StringVar(value="16")
        ttk.Entry(global_frame, textvariable=self.hours_per_day_var, width=10).grid(
            row=row, column=1, padx=5, pady=3
        )

        ttk.Label(global_frame, text="Test days per week:").grid(
            row=row, column=2, padx=5, pady=3, sticky="w"
        )
        self.days_per_week_var = tk.StringVar(value="5")
        ttk.Entry(global_frame, textvariable=self.days_per_week_var, width=10).grid(
            row=row, column=3, padx=5, pady=3
        )

        row = 1
        ttk.Label(global_frame, text="Default test time (s):").grid(
            row=row, column=0, padx=5, pady=3, sticky="w"
        )
        self.default_time_var = tk.StringVar(value="3")
        ttk.Entry(global_frame, textvariable=self.default_time_var, width=10).grid(
            row=row, column=1, padx=5, pady=3
        )

        ttk.Label(global_frame, text="Output directory:").grid(
            row=row, column=2, padx=5, pady=3, sticky="w"
        )
        self.output_dir_var = tk.StringVar(value="out")
        out_entry = ttk.Entry(global_frame, textvariable=self.output_dir_var, width=20)
        out_entry.grid(row=row, column=3, padx=5, pady=3, sticky="we")

        def browse_outdir() -> None:
            d = filedialog.askdirectory(title="Select Output Directory")
            if d:
                self.output_dir_var.set(d)

        ttk.Button(global_frame, text="...", width=3, command=browse_outdir).grid(
            row=row, column=4, padx=(0, 5), pady=3
        )

        # --- File entries ---
        file_outer = ttk.LabelFrame(self, text="Spectrum Files")
        file_outer.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # Scrollable area for file rows
        file_canvas = tk.Canvas(file_outer, highlightthickness=0)
        file_scrollbar = ttk.Scrollbar(file_outer, orient=tk.VERTICAL, command=file_canvas.yview)
        self.file_frame = ttk.Frame(file_canvas)

        self.file_frame.bind(
            "<Configure>",
            lambda e: file_canvas.configure(scrollregion=file_canvas.bbox("all")),
        )
        file_canvas.create_window((0, 0), window=self.file_frame, anchor="nw")
        file_canvas.configure(yscrollcommand=file_scrollbar.set)

        file_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        file_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Add file button
        add_btn_frame = ttk.Frame(self)
        add_btn_frame.pack(fill=tk.X, padx=10)
        ttk.Button(add_btn_frame, text="+ Add File", command=self._add_file_row).pack(
            side=tk.LEFT, padx=5, pady=3
        )

        # --- Action buttons ---
        action_frame = ttk.Frame(self)
        action_frame.pack(fill=tk.X, padx=10, pady=5)
        ttk.Button(action_frame, text="SCAN", command=self._on_scan).pack(
            side=tk.LEFT, padx=5
        )
        ttk.Button(action_frame, text="CALCULATE", command=self._on_calculate).pack(
            side=tk.LEFT, padx=5
        )

        # --- Results (summary row) ---
        result_frame = ttk.LabelFrame(self, text="Results")
        result_frame.pack(fill=tk.X, padx=10, pady=(5, 0))

        self.result_vars: dict[str, tk.StringVar] = {}
        for col, (key, label) in enumerate(
            [
                ("seconds", "Total seconds:"),
                ("hours", "Total hours:"),
                ("days", "Total days:"),
                ("months", "Total months:"),
            ]
        ):
            ttk.Label(result_frame, text=label).grid(
                row=0, column=col * 2, padx=5, pady=5, sticky="w"
            )
            var = tk.StringVar(value="-")
            self.result_vars[key] = var
            ttk.Label(result_frame, textvariable=var, font=("TkDefaultFont", 10, "bold")).grid(
                row=0, column=col * 2 + 1, padx=(0, 15), pady=5, sticky="w"
            )

        # --- Detailed breakdown (text widget) ---
        detail_frame = ttk.LabelFrame(self, text="Breakdown")
        detail_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(5, 10))

        self.detail_text = tk.Text(detail_frame, height=10, wrap=tk.NONE, state=tk.DISABLED)
        detail_yscroll = ttk.Scrollbar(detail_frame, orient=tk.VERTICAL, command=self.detail_text.yview)
        detail_xscroll = ttk.Scrollbar(detail_frame, orient=tk.HORIZONTAL, command=self.detail_text.xview)
        self.detail_text.configure(yscrollcommand=detail_yscroll.set, xscrollcommand=detail_xscroll.set)
        detail_xscroll.pack(side=tk.BOTTOM, fill=tk.X)
        detail_yscroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.detail_text.pack(fill=tk.BOTH, expand=True)

    # --- File row management ---

    def _add_file_row(self) -> None:
        """Add a new file selector row."""
        row_frame = ttk.Frame(self.file_frame)
        row_idx = len(self.file_rows)
        row_frame.pack(fill=tk.X, padx=5, pady=2)

        filepath_var = tk.StringVar()
        occ_var = tk.StringVar(value="1")
        # Per-file default time, initialised from the current global default
        default_time_var = tk.StringVar(value=self.default_time_var.get())

        ttk.Label(row_frame, text=f"File {row_idx + 1}:").pack(side=tk.LEFT, padx=(0, 3))
        path_entry = ttk.Entry(row_frame, textvariable=filepath_var, width=40)
        path_entry.pack(side=tk.LEFT, padx=2)

        def browse() -> None:
            fp = filedialog.askopenfilename(
                title="Select Spectrum File",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
            )
            if fp:
                filepath_var.set(fp)

        ttk.Button(row_frame, text="Browse", command=browse).pack(side=tk.LEFT, padx=2)
        ttk.Label(row_frame, text="Occ factor:").pack(side=tk.LEFT, padx=(10, 2))
        ttk.Entry(row_frame, textvariable=occ_var, width=6).pack(side=tk.LEFT, padx=2)
        ttk.Label(row_frame, text="Default time (s):").pack(side=tk.LEFT, padx=(10, 2))
        ttk.Entry(row_frame, textvariable=default_time_var, width=6).pack(side=tk.LEFT, padx=2)

        def remove() -> None:
            self._remove_file_row(row_data)

        remove_btn = ttk.Button(row_frame, text="X", width=3, command=remove)
        remove_btn.pack(side=tk.LEFT, padx=(10, 0))

        row_data = {
            "frame": row_frame,
            "filepath_var": filepath_var,
            "occ_var": occ_var,
            "default_time_var": default_time_var,
        }
        self.file_rows.append(row_data)

    def _remove_file_row(self, row_data: dict) -> None:
        """Remove a file row from the GUI."""
        if len(self.file_rows) <= 1:
            messagebox.showinfo("Info", "At least one file entry is required.")
            return
        row_data["frame"].destroy()
        self.file_rows.remove(row_data)
        # Re-label remaining rows
        for idx, rd in enumerate(self.file_rows):
            for child in rd["frame"].winfo_children():
                if isinstance(child, ttk.Label):
                    text = child.cget("text")
                    if text.startswith("File "):
                        child.configure(text=f"File {idx + 1}:")
                    break

    # --- Sync GUI -> data model ---

    def _sync_file_entries(self) -> list[FileEntry] | None:
        """Read GUI state into FileEntry objects. Returns None on validation error."""
        try:
            global_default = float(self.default_time_var.get())
        except ValueError:
            messagebox.showerror("Error", "Invalid global 'Default test time'.")
            return None

        entries: list[FileEntry] = []
        for idx, rd in enumerate(self.file_rows):
            fp = rd["filepath_var"].get().strip()
            if not fp:
                messagebox.showerror("Error", f"File {idx + 1}: No file path specified.")
                return None
            if not Path(fp).is_file():
                messagebox.showerror("Error", f"File {idx + 1}: File not found:\n{fp}")
                return None
            try:
                occ = float(rd["occ_var"].get())
            except ValueError:
                messagebox.showerror(
                    "Error", f"File {idx + 1}: Invalid occurrence factor."
                )
                return None
            try:
                file_default = float(rd["default_time_var"].get())
            except ValueError:
                messagebox.showerror(
                    "Error", f"File {idx + 1}: Invalid default time."
                )
                return None

            # Reuse existing time assignments if the file path matches
            existing = next(
                (fe for fe in self.file_entries if fe.filepath == fp), None
            )

            load_cases = parse_spectrum(fp)
            fe = FileEntry(
                filepath=fp,
                occ_factor=occ,
                default_time=file_default,
                load_cases=load_cases,
                time_assignments=existing.time_assignments.copy() if existing else {},
            )
            entries.append(fe)
        return entries

    # --- Actions ---

    def _on_scan(self) -> None:
        """Parse files and open the scan dialog."""
        entries = self._sync_file_entries()
        if entries is None:
            return

        dialog = ScanDialog(self, entries)
        self.wait_window(dialog)

        if dialog.confirmed:
            self.file_entries = entries

    def _on_calculate(self) -> None:
        """Calculate total test time from the assignments and generate report."""
        # Validate global inputs
        try:
            hours_per_day = float(self.hours_per_day_var.get())
        except ValueError:
            messagebox.showerror("Error", "Invalid 'Test hours per day'.")
            return
        try:
            days_per_week = float(self.days_per_week_var.get())
        except ValueError:
            messagebox.showerror("Error", "Invalid 'Test days per week'.")
            return

        output_dir_str = self.output_dir_var.get().strip()
        if not output_dir_str:
            messagebox.showerror("Error", "Output directory is empty.")
            return
        output_dir = Path(output_dir_str)

        if not self.file_entries:
            # Try to sync if user hasn't scanned yet
            entries = self._sync_file_entries()
            if entries is None:
                return
            # Auto-assign per-file default times
            for fe in entries:
                for lc_id in unique_load_cases(fe.load_cases):
                    if lc_id not in fe.time_assignments:
                        fe.time_assignments[lc_id] = fe.default_time
            self.file_entries = entries

        # Re-sync occ factors and default times from GUI
        for idx, rd in enumerate(self.file_rows):
            if idx < len(self.file_entries):
                try:
                    self.file_entries[idx].occ_factor = float(rd["occ_var"].get())
                except ValueError:
                    pass
                try:
                    self.file_entries[idx].default_time = float(rd["default_time_var"].get())
                except ValueError:
                    pass

        # ----- Calculate -----
        grand_total_seconds = 0.0
        breakdown_lines: list[str] = []

        for file_idx, fe in enumerate(self.file_entries):
            fname = Path(fe.filepath).name
            counter = Counter(fe.load_cases)
            sorted_ids = sorted(counter.keys())

            file_raw_seconds = 0.0
            breakdown_lines.append(
                f"--- Spectrum {file_idx + 1}: {fname}  "
                f"(occ: {fe.occ_factor}, default: {fe.default_time}s) ---"
            )
            breakdown_lines.append(
                f"  {'Load Case':>12}  {'Count':>8}  {'Time(s)':>10}  {'Subtotal(s)':>14}"
            )
            for lc_id in sorted_ids:
                count = counter[lc_id]
                time_s = fe.time_assignments.get(lc_id, fe.default_time)
                subtotal = count * time_s
                file_raw_seconds += subtotal
                breakdown_lines.append(
                    f"  {format_lc(lc_id):>12}  {count:>8}  {time_s:>10.2f}  {subtotal:>14.2f}"
                )
            file_total = file_raw_seconds * fe.occ_factor
            breakdown_lines.append(f"  Raw: {file_raw_seconds:,.2f} s  *  occ {fe.occ_factor}  =  {file_total:,.2f} s")
            breakdown_lines.append("")
            grand_total_seconds += file_total

        # Convert
        total_hours = grand_total_seconds / 3600.0
        total_days = total_hours / hours_per_day if hours_per_day > 0 else float("inf")
        total_weeks = total_days / days_per_week if days_per_week > 0 else float("inf")
        total_months = total_weeks / 4.0

        breakdown_lines.append("=== GRAND TOTAL ===")
        breakdown_lines.append(f"  {grand_total_seconds:,.2f} s")
        breakdown_lines.append(f"  {total_hours:,.4f} h   = {grand_total_seconds:,.2f} / 3600")
        breakdown_lines.append(f"  {total_days:,.4f} d   = {total_hours:,.4f} / {hours_per_day}")
        breakdown_lines.append(f"  {total_weeks:,.4f} w   = {total_days:,.4f} / {days_per_week}")
        breakdown_lines.append(f"  {total_months:,.4f} m   = {total_weeks:,.4f} / 4")

        # Update summary labels
        self.result_vars["seconds"].set(f"{grand_total_seconds:,.1f}")
        self.result_vars["hours"].set(f"{total_hours:,.2f}")
        self.result_vars["days"].set(f"{total_days:,.2f}")
        self.result_vars["months"].set(f"{total_months:,.2f}")

        # Update breakdown text widget
        self.detail_text.configure(state=tk.NORMAL)
        self.detail_text.delete("1.0", tk.END)
        self.detail_text.insert(tk.END, "\n".join(breakdown_lines))
        self.detail_text.configure(state=tk.DISABLED)

        # Generate report file
        try:
            report_path = generate_report(
                self.file_entries, hours_per_day, days_per_week, output_dir
            )
            messagebox.showinfo("Report Saved", f"Report written to:\n{report_path}")
        except OSError as exc:
            messagebox.showerror("Report Error", f"Failed to write report:\n{exc}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
