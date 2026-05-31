from __future__ import annotations

import queue
import json
import tkinter as tk
from collections import Counter
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from excel_exporter import export_lge_payload_to_excel, export_session_to_excel
from regions import ClickRegion
from tracker import (
    ActivityEvent,
    ClickEvent,
    ClickTracker,
    TARGET_CATEGORY_WINDOW_TITLE,
    WindowTitleEvent,
    get_active_window_title,
)


try:
    from pynput import mouse
except ImportError:  # pragma: no cover - manual startup path
    mouse = None


OUTPUT_FILE = Path("click_tracking_results.xlsx")


class ClickTrackerApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Click Tracker")
        self.geometry("980x680")
        self.minsize(880, 620)

        self.events: list[ActivityEvent] = []
        self.regions: list[ClickRegion] = []
        self.event_queue: queue.Queue[ClickEvent] = queue.Queue()
        self.started_at: datetime | None = None
        self.last_window_title: str | None = None
        self.capture_listener = None
        self.tracker = ClickTracker(self.event_queue.put)

        self._build_variables()
        self._build_ui()
        self._set_tracking_state(False)
        self.after(100, self._drain_event_queue)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_variables(self) -> None:
        self.session_var = tk.StringVar(value=f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        self.variant_var = tk.StringVar(value="A")
        self.region_name_var = tk.StringVar()
        self.x1_var = tk.StringVar()
        self.y1_var = tk.StringVar()
        self.x2_var = tk.StringVar()
        self.y2_var = tk.StringVar()
        self.back_region_var = tk.BooleanVar(value=False)
        self.total_clicks_var = tk.StringVar(value="0")
        self.back_clicks_var = tk.StringVar(value="0")
        self.status_var = tk.StringVar(value="Ready")

    def _build_ui(self) -> None:
        root = ttk.Frame(self, padding=16)
        root.pack(fill=tk.BOTH, expand=True)
        root.columnconfigure(0, weight=2)
        root.columnconfigure(1, weight=3)
        root.rowconfigure(2, weight=1)

        session_frame = ttk.LabelFrame(root, text="Session", padding=12)
        session_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        session_frame.columnconfigure(1, weight=1)
        session_frame.columnconfigure(3, weight=1)

        ttk.Label(session_frame, text="Session Name").grid(row=0, column=0, sticky="w")
        ttk.Entry(session_frame, textvariable=self.session_var).grid(row=0, column=1, sticky="ew", padx=(8, 16))
        ttk.Label(session_frame, text="Variant").grid(row=0, column=2, sticky="w")
        ttk.Entry(session_frame, textvariable=self.variant_var, width=16).grid(row=0, column=3, sticky="ew", padx=(8, 0))

        region_frame = ttk.LabelFrame(root, text="Click Regions", padding=12)
        region_frame.grid(row=1, column=0, rowspan=2, sticky="nsew", padx=(0, 12))
        region_frame.columnconfigure(1, weight=1)
        region_frame.rowconfigure(6, weight=1)

        ttk.Label(region_frame, text="Element Name").grid(row=0, column=0, sticky="w")
        ttk.Entry(region_frame, textvariable=self.region_name_var).grid(row=0, column=1, columnspan=3, sticky="ew", pady=(0, 8))

        self._coordinate_entry(region_frame, "X1", self.x1_var, 1, 0)
        self._coordinate_entry(region_frame, "Y1", self.y1_var, 1, 2)
        self._coordinate_entry(region_frame, "X2", self.x2_var, 2, 0)
        self._coordinate_entry(region_frame, "Y2", self.y2_var, 2, 2)

        ttk.Button(region_frame, text="Capture Top-Left", command=lambda: self._capture_point("x1y1")).grid(row=3, column=0, columnspan=2, sticky="ew", pady=(4, 8), padx=(0, 4))
        ttk.Button(region_frame, text="Capture Bottom-Right", command=lambda: self._capture_point("x2y2")).grid(row=3, column=2, columnspan=2, sticky="ew", pady=(4, 8), padx=(4, 0))
        ttk.Checkbutton(region_frame, text="Back button region", variable=self.back_region_var).grid(row=4, column=0, columnspan=4, sticky="w")

        region_buttons = ttk.Frame(region_frame)
        region_buttons.grid(row=5, column=0, columnspan=4, sticky="ew", pady=(8, 8))
        region_buttons.columnconfigure((0, 1, 2), weight=1)
        ttk.Button(region_buttons, text="Add", command=self._add_region).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        ttk.Button(region_buttons, text="Update", command=self._update_region).grid(row=0, column=1, sticky="ew", padx=4)
        ttk.Button(region_buttons, text="Delete", command=self._delete_region).grid(row=0, column=2, sticky="ew", padx=(4, 0))

        columns = ("name", "bounds", "back")
        self.region_tree = ttk.Treeview(region_frame, columns=columns, show="headings", height=10)
        self.region_tree.heading("name", text="Element")
        self.region_tree.heading("bounds", text="Bounds")
        self.region_tree.heading("back", text="Back")
        self.region_tree.column("name", width=150)
        self.region_tree.column("bounds", width=180)
        self.region_tree.column("back", width=60, anchor=tk.CENTER)
        self.region_tree.grid(row=6, column=0, columnspan=4, sticky="nsew")
        self.region_tree.bind("<<TreeviewSelect>>", self._load_selected_region)

        control_frame = ttk.LabelFrame(root, text="Tracking", padding=12)
        control_frame.grid(row=1, column=1, sticky="ew", pady=(0, 12))
        control_frame.columnconfigure((0, 1, 2), weight=1)
        ttk.Button(control_frame, text="Start", command=self._start_tracking).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.pause_button = ttk.Button(control_frame, text="Pause", command=self._toggle_pause)
        self.pause_button.grid(row=0, column=1, sticky="ew", padx=4)
        ttk.Button(control_frame, text="Finish & Save", command=self._finish_and_save).grid(row=0, column=2, sticky="ew", padx=(4, 0))

        stats_frame = ttk.LabelFrame(root, text="Live Stats", padding=12)
        stats_frame.grid(row=2, column=1, sticky="nsew")
        stats_frame.columnconfigure(1, weight=1)
        stats_frame.rowconfigure(3, weight=1)

        ttk.Label(stats_frame, text="Total Clicks").grid(row=0, column=0, sticky="w")
        ttk.Label(stats_frame, textvariable=self.total_clicks_var, font=("Segoe UI", 16, "bold")).grid(row=0, column=1, sticky="w", padx=(12, 0))
        ttk.Label(stats_frame, text="Back Clicks").grid(row=1, column=0, sticky="w")
        ttk.Label(stats_frame, textvariable=self.back_clicks_var, font=("Segoe UI", 16, "bold")).grid(row=1, column=1, sticky="w", padx=(12, 0))
        ttk.Label(stats_frame, textvariable=self.status_var).grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 12))

        self.stats_tree = ttk.Treeview(stats_frame, columns=("element", "count"), show="headings")
        self.stats_tree.heading("element", text="Element")
        self.stats_tree.heading("count", text="Clicks")
        self.stats_tree.column("element", width=260)
        self.stats_tree.column("count", width=100, anchor=tk.E)
        self.stats_tree.grid(row=3, column=0, columnspan=2, sticky="nsew")

        lge_frame = ttk.LabelFrame(root, text="LG LGE.COM Analysis", padding=12)
        lge_frame.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        lge_frame.columnconfigure(1, weight=1)
        ttk.Label(lge_frame, text="Use lge_site_tracker.js on https://www.lge.co.kr/category/refrigerators, then import the saved JSON.").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Button(lge_frame, text="Import LG JSON & Save Excel", command=self._import_lge_json).grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Label(lge_frame, text="Metrics: selection time, clicks, detail visits, back count, condition edits, confidence, condition fulfillment.").grid(row=1, column=1, sticky="w", padx=(12, 0), pady=(8, 0))

    def _coordinate_entry(self, parent, label: str, variable: tk.StringVar, row: int, column: int) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=column, sticky="w", pady=(0, 4))
        ttk.Entry(parent, textvariable=variable, width=8).grid(row=row, column=column + 1, sticky="ew", padx=(4, 8), pady=(0, 4))

    def _capture_point(self, target: str) -> None:
        if mouse is None:
            messagebox.showerror("Missing dependency", "pynput is not installed. Run: pip install -r requirements.txt")
            return
        if self.capture_listener is not None:
            self.capture_listener.stop()
        self.status_var.set("Click anywhere to capture the coordinate.")

        def on_click(x, y, button, pressed):
            if not pressed:
                return
            self.after(0, lambda: self._set_captured_point(target, int(x), int(y)))
            return False

        self.capture_listener = mouse.Listener(on_click=on_click)
        self.capture_listener.start()

    def _set_captured_point(self, target: str, x: int, y: int) -> None:
        if target == "x1y1":
            self.x1_var.set(str(x))
            self.y1_var.set(str(y))
        else:
            self.x2_var.set(str(x))
            self.y2_var.set(str(y))
        self.status_var.set(f"Captured ({x}, {y}).")
        self.capture_listener = None

    def _add_region(self) -> None:
        region = self._read_region_from_form()
        if region is None:
            return
        self.regions.append(region)
        self._refresh_regions()
        self._clear_region_form()

    def _update_region(self) -> None:
        selected = self.region_tree.selection()
        if not selected:
            messagebox.showwarning("No selection", "Select a region to update.")
            return
        region = self._read_region_from_form()
        if region is None:
            return
        index = int(selected[0])
        self.regions[index] = region
        self._refresh_regions()

    def _delete_region(self) -> None:
        selected = self.region_tree.selection()
        if not selected:
            messagebox.showwarning("No selection", "Select a region to delete.")
            return
        index = int(selected[0])
        del self.regions[index]
        self._refresh_regions()
        self._clear_region_form()

    def _read_region_from_form(self) -> ClickRegion | None:
        name = self.region_name_var.get().strip()
        if not name:
            messagebox.showwarning("Missing name", "Enter an element name.")
            return None
        try:
            x1 = int(self.x1_var.get())
            y1 = int(self.y1_var.get())
            x2 = int(self.x2_var.get())
            y2 = int(self.y2_var.get())
        except ValueError:
            messagebox.showwarning("Invalid coordinate", "Coordinates must be integers.")
            return None
        return ClickRegion(name=name, x1=x1, y1=y1, x2=x2, y2=y2, is_back_region=self.back_region_var.get())

    def _refresh_regions(self) -> None:
        self.region_tree.delete(*self.region_tree.get_children())
        for index, region in enumerate(self.regions):
            bounds = f"({region.left}, {region.top}) - ({region.right}, {region.bottom})"
            self.region_tree.insert("", tk.END, iid=str(index), values=(region.name, bounds, "Yes" if region.is_back_region else "No"))
        self.tracker.set_regions(self.regions)

    def _load_selected_region(self, _event=None) -> None:
        selected = self.region_tree.selection()
        if not selected:
            return
        region = self.regions[int(selected[0])]
        self.region_name_var.set(region.name)
        self.x1_var.set(str(region.x1))
        self.y1_var.set(str(region.y1))
        self.x2_var.set(str(region.x2))
        self.y2_var.set(str(region.y2))
        self.back_region_var.set(region.is_back_region)

    def _clear_region_form(self) -> None:
        self.region_name_var.set("")
        self.x1_var.set("")
        self.y1_var.set("")
        self.x2_var.set("")
        self.y2_var.set("")
        self.back_region_var.set(False)

    def _start_tracking(self) -> None:
        session_name = self.session_var.get().strip()
        variant = self.variant_var.get().strip()
        if not session_name or not variant:
            messagebox.showwarning("Missing session", "Enter both session name and variant.")
            return
        if not self.tracker.running:
            self.events.clear()
            self.started_at = datetime.now()
            self.last_window_title = get_active_window_title()
            self.tracker.set_regions(self.regions)
            try:
                self.tracker.start(session_name=session_name, variant=variant)
            except RuntimeError as exc:
                messagebox.showerror("Cannot start tracker", str(exc))
                return
            self._set_tracking_state(True)
            self.status_var.set("Tracking started.")
            self._refresh_stats()
            self.after(500, self._poll_window_title)

    def _toggle_pause(self) -> None:
        if not self.tracker.running:
            return
        if self.tracker.paused:
            self.tracker.resume()
            self.pause_button.configure(text="Pause")
            self.status_var.set("Tracking resumed.")
        else:
            self.tracker.pause()
            self.pause_button.configure(text="Resume")
            self.status_var.set("Tracking paused.")

    def _finish_and_save(self) -> None:
        if self.tracker.running:
            self.tracker.stop()
        ended_at = datetime.now()
        self._set_tracking_state(False)
        try:
            output = export_session_to_excel(
                events=self.events,
                output_path=OUTPUT_FILE,
                session_name=self.session_var.get().strip() or "session",
                variant=self.variant_var.get().strip() or "-",
                started_at=self.started_at,
                ended_at=ended_at,
            )
        except Exception as exc:
            messagebox.showerror("Save failed", str(exc))
            self.status_var.set("Save failed.")
            return
        self.status_var.set(f"Saved to {output.resolve()}")
        messagebox.showinfo("Saved", f"Tracking data saved to:\n{output.resolve()}")

    def _import_lge_json(self) -> None:
        json_path = filedialog.askopenfilename(
            title="Select LG tracker JSON",
            filetypes=(("JSON files", "*.json"), ("All files", "*.*")),
        )
        if not json_path:
            return
        try:
            with open(json_path, "r", encoding="utf-8") as file:
                payload = json.load(file)
            output = export_lge_payload_to_excel(payload, OUTPUT_FILE)
        except Exception as exc:
            messagebox.showerror("LG import failed", str(exc))
            self.status_var.set("LG import failed.")
            return
        self.status_var.set(f"LG analysis saved to {output.resolve()}")
        messagebox.showinfo("Saved", f"LG analysis saved to:\n{output.resolve()}")

    def _poll_window_title(self) -> None:
        if not self.tracker.running:
            return
        if self.tracker.paused:
            self.after(500, self._poll_window_title)
            return

        current_title = get_active_window_title()
        previous_title = self.last_window_title
        if current_title and previous_title is not None and current_title != previous_title:
            is_back_navigation = (
                current_title == TARGET_CATEGORY_WINDOW_TITLE
                and previous_title != TARGET_CATEGORY_WINDOW_TITLE
            )
            self.events.append(
                WindowTitleEvent(
                    timestamp=datetime.now(),
                    previous_window_title=previous_title,
                    window_title=current_title,
                    is_back_navigation=is_back_navigation,
                    variant=self.variant_var.get().strip(),
                    session_name=self.session_var.get().strip(),
                )
            )
            self._refresh_stats()
        if current_title:
            self.last_window_title = current_title
        self.after(500, self._poll_window_title)

    def _drain_event_queue(self) -> None:
        while True:
            try:
                event = self.event_queue.get_nowait()
            except queue.Empty:
                break
            self.events.append(event)
        self._refresh_stats()
        self.after(100, self._drain_event_queue)

    def _refresh_stats(self) -> None:
        click_events = [event for event in self.events if isinstance(event, ClickEvent)]
        total = len(click_events)
        back = sum(
            1
            for event in self.events
            if isinstance(event, WindowTitleEvent) and event.is_back_navigation
        )
        self.total_clicks_var.set(str(total))
        self.back_clicks_var.set(str(back))

        counts = Counter(event.element_name for event in click_events)
        self.stats_tree.delete(*self.stats_tree.get_children())
        for element, count in counts.most_common():
            self.stats_tree.insert("", tk.END, values=(element, count))

    def _set_tracking_state(self, is_tracking: bool) -> None:
        self.pause_button.configure(state=tk.NORMAL if is_tracking else tk.DISABLED, text="Pause")

    def _on_close(self) -> None:
        if self.tracker.running:
            if not messagebox.askyesno("Tracking is running", "Stop tracking and save before closing?"):
                return
            self._finish_and_save()
        if self.capture_listener is not None:
            self.capture_listener.stop()
        self.destroy()


if __name__ == "__main__":
    app = ClickTrackerApp()
    app.mainloop()
