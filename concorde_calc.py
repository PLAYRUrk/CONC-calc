"""
Concorde Pre-Flight Calculator for X-Plane 11 (FXP Colimata)
Calculates takeoff/landing performance, fuel planning, and cruise parameters.
"""

import tkinter as tk
from tkinter import ttk, messagebox
import math
import sys
import os

# =============================================================================
# Concorde Performance Data (FXP Colimata / Real-world approximations)
# =============================================================================

# Weights in kg
OEW = 78700          # Operating Empty Weight
MAX_FUEL = 95680     # Maximum fuel capacity
MTOW = 185070        # Maximum Takeoff Weight
MLW = 111130         # Maximum Landing Weight
MZFW = 92080         # Maximum Zero Fuel Weight
MAX_PAYLOAD = 13380  # Max payload (approx 100 pax + bags)

# Fuel tanks capacity (kg) — simplified
TANK_CAPACITY = {
    "Main (1-4)": 42200,
    "Main (5-8)": 30700,
    "Trim (9-10)": 10480,
    "Trim (11)": 12300,
}

# Fuel flow per phase (kg) — approximate for FXP Colimata model
PHASE_FUEL = {
    "taxi":            1000,
    "takeoff_climb":   10500,
    "subsonic_cruise": 8500,
    "transonic_accel": 8000,
    "supersonic_climb": 4500,
    "supersonic_cruise": 23500,
    "decel_descent":   3500,
    "approach":        1500,
    "taxi_in":         500,
}

# Reserve fuel
RESERVE_HOLD_RATE = 8500
RESERVE_ALTERNATE = 6000
FINAL_RESERVE_MIN = 30
CONTINGENCY_PCT = 0.05

# Speed references (IAS in knots) — linear interpolation tables
V1_TABLE = [
    (130000, 140), (140000, 148), (150000, 153), (160000, 160),
    (170000, 165), (175000, 170), (180000, 175), (185000, 180),
]
VR_TABLE = [
    (130000, 155), (140000, 163), (150000, 172), (160000, 180),
    (170000, 188), (175000, 193), (180000, 198), (185000, 205),
]
V2_TABLE = [
    (130000, 175), (140000, 183), (150000, 192), (160000, 200),
    (170000, 208), (175000, 213), (180000, 218), (185000, 225),
]
VREF_TABLE = [
    (80000, 145), (85000, 150), (90000, 152), (95000, 155),
    (100000, 160), (105000, 163), (110000, 168), (111130, 170),
]
VAPPR_TABLE = [
    (80000, 152), (85000, 157), (90000, 160), (95000, 163),
    (100000, 168), (105000, 171), (110000, 176), (111130, 178),
]

# CG targets
CG_TAKEOFF_TARGET = 53.5
CG_CRUISE_TARGET = 58.5
CG_LANDING_TARGET = 54.0

# Nose/visor positions
NOSE_POSITIONS = {
    "Takeoff": "Visor Up, Nose 5\u00b0",
    "Climb/Cruise": "Visor Up, Nose 0\u00b0",
    "Approach": "Visor Down, Nose 12.5\u00b0",
}

REHEAT_TAKEOFF_LIMIT_TEMP = 25

# Runway data (weight_kg -> meters)
MIN_TAKEOFF_RUNWAY = {
    135000: 1950, 145000: 2200, 155000: 2500,
    165000: 2800, 175000: 3100, 185000: 3440,
}
MIN_LANDING_RUNWAY = {
    80000: 1500, 85000: 1600, 90000: 1720, 95000: 1850,
    100000: 1980, 105000: 2100, 111000: 2220,
}

# Cruise profiles
CRUISE_PROFILES = {
    "Supersonic (Mach 2.02)": {"mach": 2.02, "alt_ft": 56000, "ff_kg_hr": 23500, "tas_kts": 1165},
    "Supersonic (Mach 1.70)": {"mach": 1.70, "alt_ft": 52000, "ff_kg_hr": 20000, "tas_kts": 980},
    "Subsonic (Mach 0.95)":   {"mach": 0.95, "alt_ft": 38000, "ff_kg_hr": 8500,  "tas_kts": 530},
    "Subsonic (Mach 0.85)":   {"mach": 0.85, "alt_ft": 35000, "ff_kg_hr": 7500,  "tas_kts": 475},
}

# Common routes
COMMON_ROUTES = {
    "Custom": 0,
    "KJFK \u2192 EGLL (New York - London)": 3010,
    "EGLL \u2192 KJFK (London - New York)": 3010,
    "LFPG \u2192 KJFK (Paris - New York)": 3160,
    "KJFK \u2192 LFPG (New York - Paris)": 3160,
    "EGLL \u2192 LFBD (London - Barbados)": 3700,
    "KJFK \u2192 EGLL via Shanwick": 3060,
    "EGLL \u2192 VABB (London - Mumbai)": 3950,
}

# =============================================================================
# Helper Functions
# =============================================================================

def interpolate(table, weight):
    if weight <= table[0][0]:
        return table[0][1]
    if weight >= table[-1][0]:
        return table[-1][1]
    for i in range(len(table) - 1):
        w0, v0 = table[i]
        w1, v1 = table[i + 1]
        if w0 <= weight <= w1:
            ratio = (weight - w0) / (w1 - w0)
            return v0 + ratio * (v1 - v0)
    return table[-1][1]


def interp_dict(d, key):
    keys = sorted(d.keys())
    if key <= keys[0]:
        return d[keys[0]]
    if key >= keys[-1]:
        return d[keys[-1]]
    for i in range(len(keys) - 1):
        k0, k1 = keys[i], keys[i + 1]
        if k0 <= key <= k1:
            ratio = (key - k0) / (k1 - k0)
            return d[k0] + ratio * (d[k1] - d[k0])
    return d[keys[-1]]


def kg_to_lbs(kg):
    return kg * 2.20462

def lbs_to_kg(lbs):
    return lbs / 2.20462

def m_to_ft(m):
    return m * 3.28084

def ft_to_m(ft):
    return ft / 3.28084


def fmt_weight(kg, unit="kg"):
    """Format a weight value with both units shown."""
    if unit == "lbs":
        return f"{kg_to_lbs(kg):,.0f} lbs  ({kg:,.0f} kg)"
    return f"{kg:,.0f} kg  ({kg_to_lbs(kg):,.0f} lbs)"


def fmt_weight_short(kg, unit="kg"):
    """Format weight in primary unit only."""
    if unit == "lbs":
        return f"{kg_to_lbs(kg):,.0f}"
    return f"{kg:,.0f}"


def fmt_rwy(m, unit="m"):
    """Format runway length with both units."""
    if unit == "ft":
        return f"{m_to_ft(m):,.0f} ft  ({m:,.0f} m)"
    return f"{m:,.0f} m  ({m_to_ft(m):,.0f} ft)"


def fmt_ff(kg_hr, unit="kg"):
    """Format fuel flow."""
    if unit == "lbs":
        return f"{kg_to_lbs(kg_hr):,.0f} lbs/hr"
    return f"{kg_hr:,.0f} kg/hr"


# =============================================================================
# Main Application
# =============================================================================

class ConcordeCalculator:
    def __init__(self, root):
        self.root = root
        self.root.title("Concorde Pre-Flight Calculator \u2014 FXP Colimata / X-Plane 11")
        self.root.geometry("1280x920")
        self.root.minsize(1100, 800)

        self._setup_dark_theme()
        self._create_widgets()

    def _setup_dark_theme(self):
        self.root.configure(bg="#1e1e1e")
        style = ttk.Style()
        style.theme_use("clam")

        bg = "#1e1e1e"
        fg = "#d4d4d4"
        field_bg = "#2d2d2d"
        select_bg = "#264f78"
        accent = "#569cd6"
        border = "#3e3e3e"

        style.configure(".", background=bg, foreground=fg, fieldbackground=field_bg,
                         bordercolor=border, insertcolor=fg, font=("Segoe UI", 10))
        style.configure("TFrame", background=bg)
        style.configure("TLabel", background=bg, foreground=fg, font=("Segoe UI", 10))
        style.configure("TButton", background="#3c3c3c", foreground=fg, bordercolor=border,
                         focuscolor=select_bg, font=("Segoe UI", 10, "bold"), padding=6)
        style.map("TButton",
                  background=[("active", "#505050"), ("pressed", "#264f78")],
                  foreground=[("active", fg)])
        style.configure("Accent.TButton", background="#0e639c", foreground="#ffffff",
                         font=("Segoe UI", 11, "bold"), padding=8)
        style.map("Accent.TButton",
                  background=[("active", "#1177bb"), ("pressed", "#264f78")])
        style.configure("TEntry", fieldbackground=field_bg, foreground=fg,
                         bordercolor=border, insertcolor=fg)
        style.configure("TCombobox", fieldbackground=field_bg, foreground=fg,
                         bordercolor=border, arrowcolor=fg)
        style.map("TCombobox", fieldbackground=[("readonly", field_bg)],
                  foreground=[("readonly", fg)])
        style.configure("TLabelframe", background=bg, foreground=accent,
                         bordercolor=border, font=("Segoe UI", 10, "bold"))
        style.configure("TLabelframe.Label", background=bg, foreground=accent,
                         font=("Segoe UI", 10, "bold"))
        style.configure("TNotebook", background=bg, bordercolor=border)
        style.configure("TNotebook.Tab", background="#2d2d2d", foreground=fg,
                         padding=[12, 4], font=("Segoe UI", 10))
        style.map("TNotebook.Tab",
                  background=[("selected", "#1e1e1e")],
                  foreground=[("selected", accent)])
        style.configure("Header.TLabel", background=bg, foreground=accent,
                         font=("Segoe UI", 13, "bold"))
        style.configure("SubHeader.TLabel", background=bg, foreground="#9cdcfe",
                         font=("Segoe UI", 11, "bold"))
        style.configure("Value.TLabel", background=bg, foreground="#ce9178",
                         font=("Consolas", 11))
        style.configure("Good.TLabel", background=bg, foreground="#4ec9b0",
                         font=("Consolas", 11))
        style.configure("Warn.TLabel", background=bg, foreground="#d7ba7d",
                         font=("Consolas", 11))
        style.configure("Bad.TLabel", background=bg, foreground="#f44747",
                         font=("Consolas", 11, "bold"))
        style.configure("Unit.TLabel", background=bg, foreground="#6a9955",
                         font=("Segoe UI", 9))
        style.configure("Separator.TFrame", background=border)

        self.root.option_add("*TCombobox*Listbox.background", field_bg)
        self.root.option_add("*TCombobox*Listbox.foreground", fg)
        self.root.option_add("*TCombobox*Listbox.selectBackground", select_bg)
        self.root.option_add("*TCombobox*Listbox.selectForeground", fg)

    def _create_widgets(self):
        title_frame = ttk.Frame(self.root)
        title_frame.pack(fill="x", padx=15, pady=(10, 5))
        ttk.Label(title_frame, text="CONCORDE PRE-FLIGHT CALCULATOR",
                  style="Header.TLabel").pack(side="left")
        ttk.Label(title_frame, text="FXP Colimata \u00b7 X-Plane 11",
                  style="Unit.TLabel").pack(side="left", padx=(12, 0), pady=(3, 0))

        sep = ttk.Frame(self.root, style="Separator.TFrame", height=1)
        sep.pack(fill="x", padx=15, pady=(0, 5))

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=5)

        self._create_input_tab()
        self._create_results_tab()
        self._create_fuel_tab()
        self._create_reference_tab()

    # ── Tab 1: Inputs ────────────────────────────────────────────────────
    def _create_input_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="  INPUT DATA  ")

        canvas = tk.Canvas(tab, bg="#1e1e1e", highlightthickness=0)
        scrollbar = ttk.Scrollbar(tab, orient="vertical", command=canvas.yview)
        scroll_frame = ttk.Frame(canvas)
        scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        main = scroll_frame
        pad = {"padx": 10, "pady": 5}

        # ── Route ──
        rf = ttk.LabelFrame(main, text="ROUTE", padding=10)
        rf.pack(fill="x", **pad)

        row = ttk.Frame(rf)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Preset Route:").pack(side="left")
        self.route_var = tk.StringVar(value="Custom")
        route_cb = ttk.Combobox(row, textvariable=self.route_var,
                                values=list(COMMON_ROUTES.keys()), state="readonly", width=40)
        route_cb.pack(side="left", padx=(10, 0))
        route_cb.bind("<<ComboboxSelected>>", self._on_route_select)

        row2 = ttk.Frame(rf)
        row2.pack(fill="x", pady=2)
        ttk.Label(row2, text="Distance (nm):").pack(side="left")
        self.distance_var = tk.StringVar(value="3010")
        ttk.Entry(row2, textvariable=self.distance_var, width=10).pack(side="left", padx=(10, 20))
        ttk.Label(row2, text="Cruise Profile:").pack(side="left")
        self.cruise_var = tk.StringVar(value="Supersonic (Mach 2.02)")
        ttk.Combobox(row2, textvariable=self.cruise_var,
                     values=list(CRUISE_PROFILES.keys()), state="readonly", width=28).pack(side="left", padx=(10, 0))

        # ── Weights ──
        wf = ttk.LabelFrame(main, text="WEIGHTS", padding=10)
        wf.pack(fill="x", **pad)

        self.unit_var = tk.StringVar(value="kg")
        self.rwy_unit_var = tk.StringVar(value="m")

        unit_row = ttk.Frame(wf)
        unit_row.pack(fill="x", pady=2)
        ttk.Label(unit_row, text="Weight Unit:").pack(side="left")
        for u in ("kg", "lbs"):
            ttk.Radiobutton(unit_row, text=u.upper(), variable=self.unit_var, value=u,
                            command=self._on_unit_change).pack(side="left", padx=5)
        ttk.Label(unit_row, text="      Runway Unit:").pack(side="left")
        for u in ("m", "ft"):
            ttk.Radiobutton(unit_row, text=u, variable=self.rwy_unit_var, value=u,
                            command=self._on_unit_change).pack(side="left", padx=5)

        grid = ttk.Frame(wf)
        grid.pack(fill="x", pady=5)

        self.pax_var = tk.StringVar(value="100")
        self.cargo_var = tk.StringVar(value="0")
        self.fuel_var = tk.StringVar(value="")
        self.fuel_manual_var = tk.BooleanVar(value=False)

        ttk.Label(grid, text="Passengers (max 128):").grid(row=0, column=0, sticky="w", pady=2)
        ttk.Entry(grid, textvariable=self.pax_var, width=8).grid(row=0, column=1, sticky="w", padx=10, pady=2)

        self.cargo_label = ttk.Label(grid, text="Cargo (kg):")
        self.cargo_label.grid(row=1, column=0, sticky="w", pady=2)
        ttk.Entry(grid, textvariable=self.cargo_var, width=10).grid(row=1, column=1, sticky="w", padx=10, pady=2)

        fuel_row = ttk.Frame(wf)
        fuel_row.pack(fill="x", pady=2)
        self.fuel_label = ttk.Label(fuel_row, text="Fuel Load (kg):")
        self.fuel_label.pack(side="left")
        self.fuel_entry = ttk.Entry(fuel_row, textvariable=self.fuel_var, width=12, state="disabled")
        self.fuel_entry.pack(side="left", padx=10)
        ttk.Checkbutton(fuel_row, text="Manual fuel override", variable=self.fuel_manual_var,
                         command=self._toggle_fuel_manual).pack(side="left", padx=10)
        self.fuel_hint = ttk.Label(fuel_row, text="(auto-calculated from route)", style="Unit.TLabel")
        self.fuel_hint.pack(side="left")

        limit_row = ttk.Frame(wf)
        limit_row.pack(fill="x", pady=5)
        self.limits_label = ttk.Label(limit_row, text="", style="Unit.TLabel")
        self.limits_label.pack(side="left")

        # ── Conditions ──
        cf = ttk.LabelFrame(main, text="CONDITIONS", padding=10)
        cf.pack(fill="x", **pad)

        cg = ttk.Frame(cf)
        cg.pack(fill="x", pady=2)

        self.oat_var = tk.StringVar(value="15")
        self.wind_var = tk.StringVar(value="0")
        self.rwy_len_var = tk.StringVar(value="3500")
        self.elev_var = tk.StringVar(value="0")
        self.qnh_var = tk.StringVar(value="1013")

        ttk.Label(cg, text="OAT (\u00b0C):").grid(row=0, column=0, sticky="w", padx=5, pady=2)
        ttk.Entry(cg, textvariable=self.oat_var, width=6).grid(row=0, column=1, sticky="w", padx=(0, 15), pady=2)
        ttk.Label(cg, text="Headwind (kts, neg=tail):").grid(row=0, column=2, sticky="w", padx=5, pady=2)
        ttk.Entry(cg, textvariable=self.wind_var, width=6).grid(row=0, column=3, sticky="w", padx=(0, 15), pady=2)
        self.rwy_len_label = ttk.Label(cg, text="Runway Length (m):")
        self.rwy_len_label.grid(row=0, column=4, sticky="w", padx=5, pady=2)
        ttk.Entry(cg, textvariable=self.rwy_len_var, width=8).grid(row=0, column=5, sticky="w", padx=(0, 15), pady=2)

        ttk.Label(cg, text="Airport Elevation (ft):").grid(row=1, column=0, sticky="w", padx=5, pady=2)
        ttk.Entry(cg, textvariable=self.elev_var, width=8).grid(row=1, column=1, sticky="w", padx=(0, 15), pady=2)
        ttk.Label(cg, text="QNH (hPa):").grid(row=1, column=2, sticky="w", padx=5, pady=2)
        ttk.Entry(cg, textvariable=self.qnh_var, width=8).grid(row=1, column=3, sticky="w", padx=(0, 15), pady=2)

        # ── Landing Target ──
        lf = ttk.LabelFrame(main, text="LANDING FUEL TARGET", padding=10)
        lf.pack(fill="x", **pad)

        lg = ttk.Frame(lf)
        lg.pack(fill="x", pady=2)
        self.reserve_time_var = tk.StringVar(value="30")
        self.alternate_fuel_var = tk.StringVar(value="6000")

        ttk.Label(lg, text="Hold Reserve (min):").grid(row=0, column=0, sticky="w", pady=2)
        ttk.Entry(lg, textvariable=self.reserve_time_var, width=6).grid(row=0, column=1, padx=10, pady=2)
        self.alt_fuel_label = ttk.Label(lg, text="Alternate Fuel (kg):")
        self.alt_fuel_label.grid(row=0, column=2, sticky="w", padx=(15, 0), pady=2)
        ttk.Entry(lg, textvariable=self.alternate_fuel_var, width=8).grid(row=0, column=3, padx=10, pady=2)

        ttk.Label(lg, text="Target Landing Fuel:").grid(row=1, column=0, sticky="w", pady=2)
        self.target_land_disp = ttk.Label(lg, text="\u2014 auto \u2014", style="Value.TLabel")
        self.target_land_disp.grid(row=1, column=1, columnspan=3, sticky="w", padx=10, pady=2)

        # ── Calculate Button ──
        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill="x", padx=10, pady=15)
        ttk.Button(btn_frame, text="\u25b6  CALCULATE ALL", style="Accent.TButton",
                   command=self._calculate).pack(fill="x")

        # Initial label update
        self._on_unit_change()

    # ── Tab 2: Results ───────────────────────────────────────────────────
    def _create_results_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="  RESULTS  ")

        canvas = tk.Canvas(tab, bg="#1e1e1e", highlightthickness=0)
        scrollbar = ttk.Scrollbar(tab, orient="vertical", command=canvas.yview)
        self.results_frame = ttk.Frame(canvas)
        self.results_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.results_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        ttk.Label(self.results_frame, text="Press CALCULATE ALL on the Input tab first.",
                  style="Warn.TLabel").pack(padx=20, pady=30)

    # ── Tab 3: Fuel Breakdown ────────────────────────────────────────────
    def _create_fuel_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="  FUEL PLAN  ")

        canvas = tk.Canvas(tab, bg="#1e1e1e", highlightthickness=0)
        scrollbar = ttk.Scrollbar(tab, orient="vertical", command=canvas.yview)
        self.fuel_frame = ttk.Frame(canvas)
        self.fuel_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.fuel_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        ttk.Label(self.fuel_frame, text="Press CALCULATE ALL on the Input tab first.",
                  style="Warn.TLabel").pack(padx=20, pady=30)

    # ── Tab 4: Reference ────────────────────────────────────────────────
    def _create_reference_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="  REFERENCE  ")

        canvas = tk.Canvas(tab, bg="#1e1e1e", highlightthickness=0)
        scrollbar = ttk.Scrollbar(tab, orient="vertical", command=canvas.yview)
        ref_frame = ttk.Frame(canvas)
        ref_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=ref_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        info = [
            ("WEIGHT LIMITS", [
                f"OEW:          {OEW:>8,} kg  /  {kg_to_lbs(OEW):>10,.0f} lbs",
                f"MZFW:         {MZFW:>8,} kg  /  {kg_to_lbs(MZFW):>10,.0f} lbs",
                f"MTOW:         {MTOW:>8,} kg  /  {kg_to_lbs(MTOW):>10,.0f} lbs",
                f"MLW:          {MLW:>8,} kg  /  {kg_to_lbs(MLW):>10,.0f} lbs",
                f"Max Fuel:     {MAX_FUEL:>8,} kg  /  {kg_to_lbs(MAX_FUEL):>10,.0f} lbs",
                f"Max Payload:  {MAX_PAYLOAD:>8,} kg  /  {kg_to_lbs(MAX_PAYLOAD):>10,.0f} lbs",
            ]),
            ("FUEL TANKS", [
                f"{name:<16}  {cap:>6,} kg  /  {kg_to_lbs(cap):>8,.0f} lbs"
                for name, cap in TANK_CAPACITY.items()
            ]),
            ("NOSE/VISOR POSITIONS", [
                f"{phase:<16}  {pos}" for phase, pos in NOSE_POSITIONS.items()
            ]),
            ("CG TARGETS (%MAC)", [
                f"Takeoff:   {CG_TAKEOFF_TARGET}%",
                f"Cruise:    {CG_CRUISE_TARGET}% (fuel transfer aft)",
                f"Landing:   {CG_LANDING_TARGET}%",
            ]),
            ("CRUISE PROFILES", [
                f"{name}: Mach {p['mach']}, FL{p['alt_ft']//100}, "
                f"TAS {p['tas_kts']} kts, FF {p['ff_kg_hr']:,} kg/hr ({kg_to_lbs(p['ff_kg_hr']):,.0f} lbs/hr)"
                for name, p in CRUISE_PROFILES.items()
            ]),
            ("TYPICAL PHASE FUEL BURN", [
                f"Taxi Out:              {PHASE_FUEL['taxi']:>6,} kg  /  {kg_to_lbs(PHASE_FUEL['taxi']):>8,.0f} lbs",
                f"Takeoff \u2192 FL280:       {PHASE_FUEL['takeoff_climb']:>6,} kg  /  {kg_to_lbs(PHASE_FUEL['takeoff_climb']):>8,.0f} lbs",
                f"Subsonic Cruise:       {PHASE_FUEL['subsonic_cruise']:>6,} kg/hr",
                f"Transonic Accel:       {PHASE_FUEL['transonic_accel']:>6,} kg  /  {kg_to_lbs(PHASE_FUEL['transonic_accel']):>8,.0f} lbs",
                f"Supersonic Climb:      {PHASE_FUEL['supersonic_climb']:>6,} kg  /  {kg_to_lbs(PHASE_FUEL['supersonic_climb']):>8,.0f} lbs",
                f"Supersonic Cruise:     {PHASE_FUEL['supersonic_cruise']:>6,} kg/hr",
                f"Decel + Descent:       {PHASE_FUEL['decel_descent']:>6,} kg  /  {kg_to_lbs(PHASE_FUEL['decel_descent']):>8,.0f} lbs",
                f"Approach/Landing:      {PHASE_FUEL['approach']:>6,} kg  /  {kg_to_lbs(PHASE_FUEL['approach']):>8,.0f} lbs",
            ]),
            ("KEY PROCEDURES", [
                "1. Load fuel, set CG to ~53.5% MAC for takeoff",
                "2. Reheat (afterburner) ON for takeoff",
                "3. Rotate at VR, positive climb \u2192 gear up",
                "4. Noise abatement: reduce to dry thrust, 250 kts below FL100",
                "5. Accelerate to Mach 0.93, climb to FL280",
                "6. Reheat ON for transonic acceleration (Mach 0.93 \u2192 2.02)",
                "7. Transfer fuel aft \u2192 CG ~58.5% for supersonic cruise",
                "8. Cruise climb FL500 \u2192 FL600 as fuel burns",
                "9. Begin descent ~150 nm from destination",
                "10. Decelerate subsonic, transfer fuel forward \u2192 CG ~54%",
                "11. Nose/visor 12.5\u00b0 for approach, Vref + 5-10 kts",
            ]),
        ]

        for section_title, lines in info:
            sf = ttk.LabelFrame(ref_frame, text=section_title, padding=10)
            sf.pack(fill="x", padx=10, pady=5)
            for line in lines:
                ttk.Label(sf, text=line, font=("Consolas", 10),
                          foreground="#d4d4d4", background="#1e1e1e").pack(anchor="w")

    # ── Callbacks ────────────────────────────────────────────────────────
    def _on_route_select(self, event=None):
        route = self.route_var.get()
        dist = COMMON_ROUTES.get(route, 0)
        if dist > 0:
            self.distance_var.set(str(dist))

    def _toggle_fuel_manual(self):
        if self.fuel_manual_var.get():
            self.fuel_entry.configure(state="normal")
            self.fuel_hint.configure(text="(manual override)")
        else:
            self.fuel_entry.configure(state="disabled")
            self.fuel_hint.configure(text="(auto-calculated from route)")

    def _on_unit_change(self):
        """Update all dynamic labels when unit changes."""
        wu = self.unit_var.get()
        ru = self.rwy_unit_var.get()

        # Weight input labels
        self.cargo_label.configure(text=f"Cargo ({wu}):")
        self.fuel_label.configure(text=f"Fuel Load ({wu}):")
        self.alt_fuel_label.configure(text=f"Alternate Fuel ({wu}):")
        self.rwy_len_label.configure(text=f"Runway Length ({ru}):")

        # Limits line
        if wu == "lbs":
            self.limits_label.configure(
                text=f"OEW: {kg_to_lbs(OEW):,.0f} lbs  |  MTOW: {kg_to_lbs(MTOW):,.0f} lbs  |  "
                     f"MLW: {kg_to_lbs(MLW):,.0f} lbs  |  Max Fuel: {kg_to_lbs(MAX_FUEL):,.0f} lbs")
        else:
            self.limits_label.configure(
                text=f"OEW: {OEW:,} kg  |  MTOW: {MTOW:,} kg  |  "
                     f"MLW: {MLW:,} kg  |  Max Fuel: {MAX_FUEL:,} kg")

    # ── Calculation ──────────────────────────────────────────────────────
    def _get_float(self, var, default=0.0):
        try:
            val = var.get().replace(",", "").strip()
            return float(val)
        except (ValueError, TypeError):
            return default

    def _calculate(self):
        try:
            self._do_calculate()
        except Exception as e:
            messagebox.showerror("Calculation Error", str(e))

    def _do_calculate(self):
        wu = self.unit_var.get()   # "kg" or "lbs"
        ru = self.rwy_unit_var.get()  # "m" or "ft"

        # --- Gather inputs (convert everything to kg / meters internally) ---
        pax = int(self._get_float(self.pax_var, 100))
        pax = max(0, min(128, pax))

        cargo_input = self._get_float(self.cargo_var, 0)
        cargo_kg = lbs_to_kg(cargo_input) if wu == "lbs" else cargo_input

        payload_kg = pax * 95 + cargo_kg
        zfw = OEW + payload_kg

        if zfw > MZFW:
            over = zfw - MZFW
            messagebox.showwarning("Weight Limit",
                f"ZFW {fmt_weight(zfw, wu)} exceeds MZFW {fmt_weight(MZFW, wu)}!\n"
                f"Reduce payload by {fmt_weight(over, wu)}.")
            return

        distance_nm = self._get_float(self.distance_var, 3010)
        cruise_name = self.cruise_var.get()
        profile = CRUISE_PROFILES[cruise_name]

        oat = self._get_float(self.oat_var, 15)
        headwind = self._get_float(self.wind_var, 0)

        rwy_input = self._get_float(self.rwy_len_var, 3500)
        rwy_len_m = ft_to_m(rwy_input) if ru == "ft" else rwy_input

        elev_ft = self._get_float(self.elev_var, 0)
        qnh = self._get_float(self.qnh_var, 1013)

        reserve_min = self._get_float(self.reserve_time_var, 30)

        alt_fuel_input = self._get_float(self.alternate_fuel_var, 6000)
        alternate_fuel_kg = lbs_to_kg(alt_fuel_input) if wu == "lbs" else alt_fuel_input

        # --- Fuel Planning ---
        climb_nm = 120
        descent_nm = 150
        cruise_nm = max(0, distance_nm - climb_nm - descent_nm)

        effective_tas = profile["tas_kts"] + headwind
        if effective_tas <= 0:
            messagebox.showerror("Error", "Wind exceeds cruise speed!")
            return
        cruise_time_hr = cruise_nm / effective_tas

        fuel_taxi = PHASE_FUEL["taxi"]
        fuel_climb = PHASE_FUEL["takeoff_climb"]
        fuel_transonic = PHASE_FUEL["transonic_accel"] if profile["mach"] > 1.0 else 0
        fuel_super_climb = PHASE_FUEL["supersonic_climb"] if profile["mach"] > 1.0 else 0
        fuel_cruise = profile["ff_kg_hr"] * cruise_time_hr
        fuel_descent = PHASE_FUEL["decel_descent"]
        fuel_approach = PHASE_FUEL["approach"]
        fuel_taxi_in = PHASE_FUEL["taxi_in"]

        trip_fuel = fuel_climb + fuel_transonic + fuel_super_climb + fuel_cruise + fuel_descent + fuel_approach
        contingency = trip_fuel * CONTINGENCY_PCT
        hold_fuel = RESERVE_HOLD_RATE * (reserve_min / 60.0)
        min_reserve = hold_fuel + alternate_fuel_kg + contingency

        total_fuel_required = fuel_taxi + trip_fuel + min_reserve
        optimal_landing_fuel = min_reserve

        # Auto or manual fuel
        if self.fuel_manual_var.get():
            fuel_input = self._get_float(self.fuel_var, 0)
            fuel_loaded = lbs_to_kg(fuel_input) if wu == "lbs" else fuel_input
        else:
            fuel_loaded = min(total_fuel_required, MAX_FUEL)
            self.fuel_var.set(f"{fmt_weight_short(fuel_loaded, wu)}")

        fuel_loaded = min(fuel_loaded, MAX_FUEL)

        # Target landing fuel display
        self.target_land_disp.configure(text=fmt_weight(optimal_landing_fuel, wu))

        # Weights
        tow = zfw + fuel_loaded
        landing_weight = tow - fuel_taxi - trip_fuel
        actual_landing_fuel = fuel_loaded - fuel_taxi - trip_fuel

        # --- Warnings ---
        warnings = []
        if tow > MTOW:
            over = tow - MTOW
            warnings.append(f"TOW {fmt_weight(tow, wu)} EXCEEDS MTOW {fmt_weight(MTOW, wu)}! "
                          f"Reduce by {fmt_weight(over, wu)}.")
        if landing_weight > MLW:
            warnings.append(f"Landing Weight {fmt_weight(landing_weight, wu)} EXCEEDS MLW {fmt_weight(MLW, wu)}!")
        if fuel_loaded < total_fuel_required:
            deficit = total_fuel_required - fuel_loaded
            warnings.append(f"Fuel insufficient! Need {fmt_weight(total_fuel_required, wu)}, "
                          f"loaded {fmt_weight(fuel_loaded, wu)}. Deficit: {fmt_weight(deficit, wu)}.")
        if actual_landing_fuel < min_reserve:
            warnings.append(f"Landing fuel {fmt_weight(actual_landing_fuel, wu)} below minimum "
                          f"reserve {fmt_weight(min_reserve, wu)}!")

        # Temperature / pressure corrections
        isa_temp = 15 - (elev_ft * 0.002)
        isa_dev = oat - isa_temp
        high_temp_penalty = max(0, isa_dev - 15) * 0.003
        pressure_alt = elev_ft + (1013 - qnh) * 30

        # V-speeds
        v1 = interpolate(V1_TABLE, tow)
        vr = interpolate(VR_TABLE, tow)
        v2 = interpolate(V2_TABLE, tow)
        vref = interpolate(VREF_TABLE, landing_weight)
        vappr = interpolate(VAPPR_TABLE, landing_weight)
        v1_corrected = v1 - headwind * 0.5

        # Runway required (meters)
        rwy_req_to = interp_dict(MIN_TAKEOFF_RUNWAY, tow)
        rwy_req_to *= (1 + high_temp_penalty)
        rwy_req_to *= (1 + pressure_alt * 0.00007)
        rwy_req_land = interp_dict(MIN_LANDING_RUNWAY, landing_weight)

        # Reheat
        if isa_dev > 15 or tow > 180000:
            reheat_note = "REHEAT REQUIRED \u2014 High TOW or ISA dev"
        else:
            reheat_note = "REHEAT \u2014 Standard takeoff"

        # Trim
        trim_to = 1.5 + (tow - 150000) * 0.01 / 1000
        trim_to = max(0.5, min(3.0, trim_to))

        # Flight time
        total_time_hr = climb_nm / 450 + cruise_time_hr + descent_nm / 350
        total_time_min = total_time_hr * 60

        fuel_excess = actual_landing_fuel - optimal_landing_fuel

        # ═══════════════════════════════════════════════════════════════
        # Populate Results Tab
        # ═══════════════════════════════════════════════════════════════
        for w in self.results_frame.winfo_children():
            w.destroy()

        def section(parent, title):
            f = ttk.LabelFrame(parent, text=title, padding=10)
            f.pack(fill="x", padx=10, pady=5)
            return f

        def row(parent, label, value, unit_txt="", style_name="Value.TLabel"):
            r = ttk.Frame(parent)
            r.pack(fill="x", pady=1)
            ttk.Label(r, text=label, width=32, anchor="w").pack(side="left")
            ttk.Label(r, text=str(value), style=style_name).pack(side="left")
            if unit_txt:
                ttk.Label(r, text=f"  {unit_txt}", style="Unit.TLabel").pack(side="left")

        # Warnings
        if warnings:
            wf_sec = section(self.results_frame, "WARNING")
            for w in warnings:
                ttk.Label(wf_sec, text=w, style="Bad.TLabel", wraplength=900).pack(anchor="w", pady=1)

        # Weight Summary
        ws = section(self.results_frame, "WEIGHT SUMMARY")
        row(ws, "Operating Empty Weight:", fmt_weight(OEW, wu))
        row(ws, "Payload:", fmt_weight(payload_kg, wu),
            f"({pax} pax + {fmt_weight_short(cargo_kg, wu)} {wu} cargo)")
        row(ws, "Zero Fuel Weight:", fmt_weight(zfw, wu))
        row(ws, "Fuel Loaded:", fmt_weight(fuel_loaded, wu))
        row(ws, "Takeoff Weight:", fmt_weight(tow, wu), "",
            "Good.TLabel" if tow <= MTOW else "Bad.TLabel")
        row(ws, "Est. Landing Weight:", fmt_weight(landing_weight, wu), "",
            "Good.TLabel" if landing_weight <= MLW else "Bad.TLabel")

        # Takeoff Performance
        tp = section(self.results_frame, "TAKEOFF PERFORMANCE")
        row(tp, "V1 (Decision):", f"{v1_corrected:.0f}", "kts IAS")
        row(tp, "VR (Rotate):", f"{vr:.0f}", "kts IAS")
        row(tp, "V2 (Safety):", f"{v2:.0f}", "kts IAS")
        row(tp, "Takeoff Runway Required:", fmt_rwy(rwy_req_to, ru))
        rwy_margin_m = rwy_len_m - rwy_req_to
        row(tp, "Runway Available:", fmt_rwy(rwy_len_m, ru))
        if ru == "ft":
            margin_str = f"{m_to_ft(rwy_margin_m):+,.0f} ft  ({rwy_margin_m:+,.0f} m)"
        else:
            margin_str = f"{rwy_margin_m:+,.0f} m  ({m_to_ft(rwy_margin_m):+,.0f} ft)"
        row(tp, "Runway Margin:", margin_str, "",
            "Good.TLabel" if rwy_margin_m >= 0 else "Bad.TLabel")
        row(tp, "Reheat:", reheat_note)
        row(tp, "Nose Position:", NOSE_POSITIONS["Takeoff"])
        row(tp, "Elevator Trim:", f"{trim_to:.1f}\u00b0", "nose up")
        row(tp, "Target CG:", f"{CG_TAKEOFF_TARGET}%", "MAC")
        row(tp, "Pressure Altitude:", f"{pressure_alt:,.0f}", "ft")
        row(tp, "ISA Deviation:", f"{isa_dev:+.1f}", "\u00b0C")

        # Cruise
        cr = section(self.results_frame, "CRUISE")
        row(cr, "Profile:", cruise_name)
        row(cr, "Mach:", f"{profile['mach']}")
        row(cr, "Cruise Altitude:", f"FL{profile['alt_ft'] // 100}")
        row(cr, "TAS:", f"{profile['tas_kts']}", "kts")
        row(cr, "Cruise Distance:", f"{cruise_nm:,.0f}", "nm")
        row(cr, "Cruise Time:", f"{cruise_time_hr:.1f} hr ({cruise_time_hr * 60:.0f} min)")
        row(cr, "Target CG:", f"{CG_CRUISE_TARGET}%", "MAC (transfer fuel aft)")
        row(cr, "Fuel Flow:", fmt_ff(profile['ff_kg_hr'], wu))

        # Landing
        lp = section(self.results_frame, "LANDING PERFORMANCE")
        row(lp, "Vref:", f"{vref:.0f}", "kts IAS")
        row(lp, "Vapproach:", f"{vappr:.0f}", "kts IAS (Vref + wind correction)")
        row(lp, "Landing Runway Required:", fmt_rwy(rwy_req_land, ru))
        row(lp, "Nose Position:", NOSE_POSITIONS["Approach"])
        row(lp, "Target CG:", f"{CG_LANDING_TARGET}%", "MAC (transfer fuel fwd)")

        # Flight Time
        ft_sec = section(self.results_frame, "FLIGHT TIME")
        row(ft_sec, "Climb Phase:", f"~{climb_nm / 450 * 60:.0f}", "min")
        row(ft_sec, "Cruise Phase:", f"~{cruise_time_hr * 60:.0f}", "min")
        row(ft_sec, "Descent Phase:", f"~{descent_nm / 350 * 60:.0f}", "min")
        hours = int(total_time_min // 60)
        mins = int(total_time_min % 60)
        row(ft_sec, "Total Flight Time:", f"~{hours}h {mins:02d}m")

        # ═══════════════════════════════════════════════════════════════
        # Populate Fuel Tab
        # ═══════════════════════════════════════════════════════════════
        for w in self.fuel_frame.winfo_children():
            w.destroy()

        def fuel_section(parent, title):
            f = ttk.LabelFrame(parent, text=title, padding=10)
            f.pack(fill="x", padx=10, pady=5)
            return f

        def fuel_row(parent, label, value_kg, cumulative_kg=None, style_name="Value.TLabel"):
            r = ttk.Frame(parent)
            r.pack(fill="x", pady=1)
            ttk.Label(r, text=label, width=32, anchor="w").pack(side="left")
            ttk.Label(r, text=fmt_weight(value_kg, wu), style=style_name, width=30).pack(side="left")
            if cumulative_kg is not None:
                ttk.Label(r, text=f"  Remaining: {fmt_weight(cumulative_kg, wu)}",
                          style="Unit.TLabel").pack(side="left")

        fb = fuel_section(self.fuel_frame, "FUEL BREAKDOWN BY PHASE")
        remaining = fuel_loaded

        phases = [("Taxi Out", fuel_taxi), ("Takeoff & Climb", fuel_climb)]
        if fuel_transonic > 0:
            phases.append(("Transonic Acceleration", fuel_transonic))
        if fuel_super_climb > 0:
            phases.append(("Supersonic Climb", fuel_super_climb))
        phases += [
            ("Cruise", fuel_cruise),
            ("Deceleration & Descent", fuel_descent),
            ("Approach & Landing", fuel_approach),
            ("Taxi In", fuel_taxi_in),
        ]

        for name, burn in phases:
            remaining -= burn
            fuel_row(fb, name, burn, remaining)

        ttk.Frame(fb, style="Separator.TFrame", height=1).pack(fill="x", pady=5)
        fuel_row(fb, "TOTAL TRIP FUEL", fuel_taxi + trip_fuel + fuel_taxi_in,
                 style_name="SubHeader.TLabel")

        # Reserves
        rv = fuel_section(self.fuel_frame, "RESERVE FUEL")
        fuel_row(rv, f"Contingency ({CONTINGENCY_PCT * 100:.0f}% trip)", contingency)
        fuel_row(rv, f"Holding ({reserve_min:.0f} min)", hold_fuel)
        fuel_row(rv, "Alternate", alternate_fuel_kg)
        ttk.Frame(rv, style="Separator.TFrame", height=1).pack(fill="x", pady=5)
        fuel_row(rv, "TOTAL MINIMUM RESERVE", min_reserve, style_name="SubHeader.TLabel")

        # Summary
        sm = fuel_section(self.fuel_frame, "FUEL SUMMARY")
        fuel_row(sm, "Fuel Loaded", fuel_loaded)
        fuel_row(sm, "Total Fuel Required", total_fuel_required,
                 style_name="Good.TLabel" if fuel_loaded >= total_fuel_required else "Bad.TLabel")
        fuel_row(sm, "Trip Fuel (excl. taxi)", trip_fuel)

        ttk.Frame(sm, style="Separator.TFrame", height=1).pack(fill="x", pady=5)

        fuel_row(sm, "Est. Landing Fuel", actual_landing_fuel,
                 style_name="Good.TLabel" if actual_landing_fuel >= min_reserve else "Bad.TLabel")
        fuel_row(sm, "Optimal Landing Fuel", optimal_landing_fuel, style_name="Value.TLabel")
        if fuel_excess >= 0:
            fuel_row(sm, "Excess Over Optimal", fuel_excess, style_name="Warn.TLabel")
        else:
            fuel_row(sm, "DEFICIT vs Optimal", fuel_excess, style_name="Bad.TLabel")

        status_frame = ttk.Frame(sm)
        status_frame.pack(fill="x", pady=5)
        if actual_landing_fuel < min_reserve:
            ttk.Label(status_frame,
                      text="X  INSUFFICIENT LANDING FUEL \u2014 Reduce payload or increase fuel load",
                      style="Bad.TLabel").pack(anchor="w")
        elif fuel_excess > 5000:
            ttk.Label(status_frame,
                      text=f"!  EXCESS FUEL \u2014 Consider reducing fuel by ~{fmt_weight(fuel_excess, wu)} for optimal landing weight",
                      style="Warn.TLabel").pack(anchor="w")
        else:
            ttk.Label(status_frame,
                      text="OK  LANDING FUEL OPTIMAL",
                      style="Good.TLabel").pack(anchor="w")

        max_fuel_for_mlw = MLW - zfw + fuel_taxi + trip_fuel
        if max_fuel_for_mlw < fuel_loaded:
            ttk.Label(sm,
                      text=f"Note: Max fuel for MLW compliance: {fmt_weight(max_fuel_for_mlw, wu)} "
                           f"(current: {fmt_weight(fuel_loaded, wu)})",
                      style="Warn.TLabel", wraplength=900).pack(anchor="w", pady=3)

        # Switch to results tab
        self.notebook.select(1)


# =============================================================================
# Entry Point
# =============================================================================

def main():
    root = tk.Tk()
    root.iconname("Concorde Calc")
    ConcordeCalculator(root)
    root.mainloop()


if __name__ == "__main__":
    main()
