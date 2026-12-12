import os
import sys
import time
import queue
import subprocess
import tkinter as tk
from tkinter import ttk, messagebox
import sounddevice as sd

from config import (
    load_config, save_config, execute_action,
    MEDIA_ACTIONS, SYSTEM_ACTIONS, SENSITIVITY_PRESETS, DEFAULT_CONFIG
)
from detector import TapDetectorEngine

class AcousticTapGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Acoustic Spatial Tap Controller - Control Center")
        self.root.geometry("1000x800")
        self.root.minsize(880, 720)

        # Theme Colors
        self.c_bg = "#0d1017"
        self.c_card = "#141824"
        self.c_card_border = "#222a3d"
        self.c_row = "#1c2232"
        self.c_row_border = "#2d3752"
        self.c_text = "#e6edf3"
        self.c_text_muted = "#8690a2"
        self.c_cyan = "#00d2ff"
        self.c_green = "#00e676"
        self.c_pink = "#ff3366"
        self.c_orange = "#ff9100"
        self.c_yellow = "#ffd600"

        self.root.configure(bg=self.c_bg)

        # Load configuration
        self.config = load_config()

        # Thread-safe event queue
        self.event_queue = queue.Queue()

        # Audio Level smoothing
        self.current_rms = 0.0
        self.current_peak = 0.0
        self.peak_hold = 0.0

        # Animation states
        self.left_flash_alpha = 0.0
        self.right_flash_alpha = 0.0
        self.last_tap_info = {"zone": "--", "count": 0, "action": "Idle", "score": 0.0, "lag": 0, "ild": 0.0}

        # Initialize detector engine
        self.detector = TapDetectorEngine(
            config=self.config,
            callbacks={
                "level": lambda data: self.event_queue.put(("level", data)),
                "tap": lambda data: self.event_queue.put(("tap", data)),
                "action": lambda data: self.event_queue.put(("action", data)),
                "status": lambda msg: self.event_queue.put(("status", msg)),
                "calibrated": lambda data: self.event_queue.put(("calibrated", data)),
            }
        )

        self._setup_styles()
        self._build_header()
        self._build_tabs()
        self._build_footer()

        # Periodic polling
        self.root.after(30, self._poll_events)
        self.root.after(40, self._update_animations)

        # Start listening automatically
        self._start_listening()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_styles(self):
        # High contrast dropdown popup styling (Tk popdown listbox)
        self.root.option_add("*TCombobox*Listbox.background", "#1e2638")
        self.root.option_add("*TCombobox*Listbox.foreground", "#ffffff")
        self.root.option_add("*TCombobox*Listbox.selectBackground", "#00d2ff")
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#000000")
        self.root.option_add("*TCombobox*Listbox.font", ("Segoe UI", 9, "bold"))

        style = ttk.Style()
        style.theme_use('clam')

        style.configure("TNotebook", background=self.c_bg, borderwidth=0)
        style.configure("TNotebook.Tab", background=self.c_card, foreground=self.c_text_muted,
                        padding=[18, 9], font=("Segoe UI", 10, "bold"), borderwidth=0)
        style.map("TNotebook.Tab",
                  background=[("selected", self.c_cyan)],
                  foreground=[("selected", "#000000")])

        # High-contrast Combobox configuration
        style.configure(
            "TCombobox",
            fieldbackground="#2b344c",    # High-contrast field against container
            background="#3d4968",         # Arrow button
            foreground="#ffffff",         # Crisp white text
            selectbackground="#2b344c",
            selectforeground="#00d2ff",
            arrowcolor="#00d2ff",
            bordercolor="#4a597e",
            darkcolor="#2b344c",
            lightcolor="#4a597e",
            arrowsize=13,
            padding=[8, 4]
        )
        style.map(
            "TCombobox",
            fieldbackground=[
                ("readonly", "#2b344c"),
                ("hover", "#343f5c"),
                ("focus", "#364261")
            ],
            foreground=[
                ("readonly", "#ffffff"),
                ("hover", "#ffffff"),
                ("focus", "#00e5ff")
            ],
            selectbackground=[("readonly", "#2b344c")],
            selectforeground=[("readonly", "#00e5ff")],
            arrowcolor=[("readonly", "#00d2ff"), ("hover", "#ffffff")],
            bordercolor=[("focus", "#00d2ff"), ("readonly", "#4a597e")]
        )

    def _build_header(self):
        header = tk.Frame(self.root, bg=self.c_bg, height=75)
        header.pack(fill=tk.X, padx=20, pady=(15, 10))

        # Title & Subtitle
        title_box = tk.Frame(header, bg=self.c_bg)
        title_box.pack(side=tk.LEFT)

        lbl_title = tk.Label(
            title_box,
            text="ACOUSTIC SPATIAL TAP CONTROLLER",
            font=("Segoe UI", 16, "bold"),
            fg=self.c_cyan,
            bg=self.c_bg
        )
        lbl_title.pack(anchor=tk.W)

        lbl_sub = tk.Label(
            title_box,
            text="High-Sensitivity Acoustic Transient Sensing & Gesture Center",
            font=("Segoe UI", 9),
            fg=self.c_text_muted,
            bg=self.c_bg
        )
        lbl_sub.pack(anchor=tk.W)

        # Header Controls
        btn_box = tk.Frame(header, bg=self.c_bg)
        btn_box.pack(side=tk.RIGHT, pady=4)

        self.status_badge = tk.Label(
            btn_box,
            text="● LISTENING",
            font=("Segoe UI", 10, "bold"),
            fg=self.c_green,
            bg="#132a22",
            padx=12,
            pady=4,
            relief=tk.FLAT
        )
        self.status_badge.pack(side=tk.LEFT, padx=6)

        self.btn_toggle = tk.Button(
            btn_box,
            text="Pause Detection",
            font=("Segoe UI", 9, "bold"),
            bg="#242c3d",
            fg=self.c_text,
            activebackground=self.c_cyan,
            activeforeground="#000000",
            relief=tk.FLAT,
            padx=12,
            pady=4,
            command=self._toggle_listening
        )
        self.btn_toggle.pack(side=tk.LEFT, padx=6)

        btn_save = tk.Button(
            btn_box,
            text="💾 Save Config",
            font=("Segoe UI", 9, "bold"),
            bg="#00b4d8",
            fg="#000000",
            activebackground="#0096c7",
            relief=tk.FLAT,
            padx=12,
            pady=4,
            command=self._save_settings
        )
        btn_save.pack(side=tk.LEFT, padx=6)

    def _build_tabs(self):
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=20, pady=5)

        self.tab_controls = tk.Frame(self.notebook, bg=self.c_bg)
        self.tab_audio = tk.Frame(self.notebook, bg=self.c_bg)
        self.tab_monitor = tk.Frame(self.notebook, bg=self.c_bg)

        self.notebook.add(self.tab_controls, text="  🎮 Gestures & Actions  ")
        self.notebook.add(self.tab_audio, text="  🎛️ Audio & Sensitivity  ")
        self.notebook.add(self.tab_monitor, text="  📊 Live Spatial Radar  ")

        self._build_tab_controls()
        self._build_tab_audio()
        self._build_tab_monitor()

    # -------------------------------------------------------------
    # TAB 1: GESTURES & ACTION MAPPINGS
    # -------------------------------------------------------------
    def _build_tab_controls(self):
        container = tk.Frame(self.tab_controls, bg=self.c_bg)
        container.pack(fill=tk.BOTH, expand=True, padx=5, pady=10)

        left_card = self._create_zone_card(container, "Left", self.c_pink)
        left_card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))

        right_card = self._create_zone_card(container, "Right", self.c_green)
        right_card.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(10, 0))

    def _create_zone_card(self, parent, zone_name, accent_color):
        card = tk.Frame(parent, bg=self.c_card, highlightbackground=self.c_card_border, highlightthickness=1)

        hdr = tk.Frame(card, bg=self.c_card)
        hdr.pack(fill=tk.X, padx=16, pady=(16, 10))

        lbl_zone = tk.Label(
            hdr,
            text=f"ZONE: {zone_name.upper()}",
            font=("Segoe UI", 12, "bold"),
            fg=accent_color,
            bg=self.c_card
        )
        lbl_zone.pack(side=tk.LEFT)

        sub_desc = "Channel 0 (Left Mic)" if zone_name == "Left" else "Channel 1 (Right Mic)"
        lbl_ch = tk.Label(hdr, text=sub_desc, font=("Segoe UI", 8), fg=self.c_text_muted, bg=self.c_card)
        lbl_ch.pack(side=tk.RIGHT)

        self.mapping_widgets = getattr(self, "mapping_widgets", {})
        self.mapping_widgets[zone_name] = {}

        for count in (1, 2, 3, 4):
            self._create_tap_row(card, zone_name, count, accent_color)

        return card

    def _create_tap_row(self, card, zone, count, accent_color):
        row_frame = tk.Frame(card, bg=self.c_row, highlightbackground=self.c_row_border, highlightthickness=1)
        row_frame.pack(fill=tk.X, padx=14, pady=6)

        top_line = tk.Frame(row_frame, bg=self.c_row)
        top_line.pack(fill=tk.X, padx=12, pady=(10, 4))

        count_str = {1: "Single Tap (1x)", 2: "Double Tap (2x)", 3: "Triple Tap (3x)", 4: "Quad Tap (4x)"}[count]
        lbl_tap = tk.Label(
            top_line,
            text=count_str,
            font=("Segoe UI", 10, "bold"),
            fg=self.c_text,
            bg=self.c_row
        )
        lbl_tap.pack(side=tk.LEFT)

        # High-contrast action pill badge showing current active selection
        lbl_badge = tk.Label(
            top_line,
            text="",
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=2,
            relief=tk.FLAT
        )
        lbl_badge.pack(side=tk.RIGHT)

        actions_cfg = self.config.get("actions", {}).get(zone, {})
        current_action = actions_cfg.get(str(count), {"type": "none", "value": ""})

        action_names = ["None (Disabled)"]
        action_names.extend([f"Media: {k}" for k in MEDIA_ACTIONS.keys()])
        action_names.extend([f"System: {k}" for k in SYSTEM_ACTIONS.keys()])
        action_names.append("Custom Hotkey")
        action_names.append("Run Command / URL")

        cur_type = current_action.get("type", "none")
        cur_val = current_action.get("value", "")
        initial_choice = "None (Disabled)"

        if cur_type == "media":
            for k, v in MEDIA_ACTIONS.items():
                if v[1] == cur_val:
                    initial_choice = f"Media: {k}"
                    break
        elif cur_type == "system":
            for k, v in SYSTEM_ACTIONS.items():
                if v[1] == cur_val:
                    initial_choice = f"System: {k}"
                    break
        elif cur_type == "hotkey":
            initial_choice = "Custom Hotkey"
        elif cur_type == "command":
            initial_choice = "Run Command / URL"

        selected_var = tk.StringVar(value=initial_choice)
        custom_val_var = tk.StringVar(value=cur_val if cur_type in ("hotkey", "command") else "")

        ctrl_line = tk.Frame(row_frame, bg=self.c_row)
        ctrl_line.pack(fill=tk.X, padx=12, pady=(4, 10))

        cb = ttk.Combobox(
            ctrl_line,
            textvariable=selected_var,
            values=action_names,
            state="readonly",
            width=25,
            font=("Segoe UI", 9, "bold")
        )
        cb.pack(side=tk.LEFT, padx=(0, 8))

        ent_custom = tk.Entry(
            ctrl_line,
            textvariable=custom_val_var,
            font=("Segoe UI", 9, "bold"),
            bg="#2b344c",
            fg="#00e5ff",
            insertbackground="#00d2ff",
            relief=tk.FLAT,
            highlightbackground="#4a597e",
            highlightcolor="#00d2ff",
            highlightthickness=1
        )

        def _update_entry_visibility(*_):
            choice = selected_var.get()
            custom = custom_val_var.get().strip()

            # Dynamically update the high-visibility active pill badge
            if choice.startswith("Media: "):
                name = choice[len("Media: "):]
                lbl_badge.config(text=f"▶ {name}", bg="#093d30", fg="#00e676")
            elif choice.startswith("System: "):
                name = choice[len("System: "):]
                lbl_badge.config(text=f"⚡ {name}", bg="#281a42", fg="#c084fc")
            elif choice == "Custom Hotkey":
                val_disp = custom if custom else "Type hotkey..."
                lbl_badge.config(text=f"⌨ {val_disp}", bg="#422c06", fg="#fbbf24")
            elif choice == "Run Command / URL":
                val_disp = (custom[:18] + "..") if len(custom) > 18 else (custom if custom else "Type URL/app...")
                lbl_badge.config(text=f"🚀 {val_disp}", bg="#092d47", fg="#38bdf8")
            else:
                lbl_badge.config(text="○ Disabled", bg="#252b3b", fg="#7d8799")

            if choice == "Custom Hotkey":
                ent_custom.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
                if not custom_val_var.get():
                    custom_val_var.set("ctrl+shift+m")
            elif choice == "Run Command / URL":
                ent_custom.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
                if not custom_val_var.get():
                    custom_val_var.set("https://youtube.com")
            else:
                ent_custom.pack_forget()

        selected_var.trace_add("write", _update_entry_visibility)
        custom_val_var.trace_add("write", _update_entry_visibility)
        _update_entry_visibility()

        btn_test = tk.Button(
            ctrl_line,
            text="⚡ Test",
            font=("Segoe UI", 9, "bold"),
            bg="#2b344c",
            fg=accent_color,
            activebackground=accent_color,
            activeforeground="#000000",
            relief=tk.FLAT,
            highlightbackground="#4a597e",
            highlightthickness=1,
            padx=12,
            pady=3,
            command=lambda: self._test_single_action(zone, count)
        )
        btn_test.pack(side=tk.RIGHT, padx=(4, 0))

        self.mapping_widgets[zone][str(count)] = {
            "selected_var": selected_var,
            "custom_var": custom_val_var
        }

    def _test_single_action(self, zone, count):
        action_dict = self._get_action_dict_from_widgets(zone, str(count))
        result = execute_action(action_dict)
        self._log_event(f"[TEST TRIGGER] {zone} {count}x -> {result}")

    def _get_action_dict_from_widgets(self, zone, count_str):
        widgets = self.mapping_widgets[zone][count_str]
        choice = widgets["selected_var"].get()
        custom = widgets["custom_var"].get().strip()

        if choice.startswith("Media: "):
            key_name = choice[len("Media: "):]
            return {"type": "media", "value": MEDIA_ACTIONS[key_name][1]}
        elif choice.startswith("System: "):
            key_name = choice[len("System: "):]
            return {"type": "system", "value": SYSTEM_ACTIONS[key_name][1]}
        elif choice == "Custom Hotkey":
            return {"type": "hotkey", "value": custom}
        elif choice == "Run Command / URL":
            return {"type": "command", "value": custom}
        else:
            return {"type": "none", "value": ""}

    # -------------------------------------------------------------
    # TAB 2: AUDIO & SENSITIVITY SETTINGS
    # -------------------------------------------------------------
    def _build_tab_audio(self):
        scroll_canvas = tk.Canvas(self.tab_audio, bg=self.c_bg, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self.tab_audio, orient="vertical", command=scroll_canvas.yview)
        frame = tk.Frame(scroll_canvas, bg=self.c_bg)

        frame.bind("<Configure>", lambda e: scroll_canvas.configure(scrollregion=scroll_canvas.bbox("all")))
        scroll_canvas.create_window((0, 0), window=frame, anchor="nw")
        scroll_canvas.configure(yscrollcommand=scrollbar.set)

        scroll_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # 0. Sensitivity Presets Card (Crucial for screen bezel mics)
        preset_card = tk.Frame(frame, bg="#1a2030", highlightbackground=self.c_cyan, highlightthickness=1)
        preset_card.pack(fill=tk.X, padx=10, pady=10)

        lbl_pre_hdr = tk.Label(
            preset_card,
            text="🎯 TAP SENSITIVITY PRESETS (Quick Setup)",
            font=("Segoe UI", 11, "bold"),
            fg=self.c_cyan,
            bg="#1a2030"
        )
        lbl_pre_hdr.pack(anchor=tk.W, padx=16, pady=(12, 4))

        lbl_pre_desc = tk.Label(
            preset_card,
            text="If your microphones are at the top of your laptop screen (near the webcam), select 'Desk / Far' to amplify desk shockwaves.",
            font=("Segoe UI", 9),
            fg=self.c_text,
            bg="#1a2030"
        )
        lbl_pre_desc.pack(anchor=tk.W, padx=16, pady=(0, 10))

        btn_row = tk.Frame(preset_card, bg="#1a2030")
        btn_row.pack(fill=tk.X, padx=16, pady=(0, 14))

        for preset_name, col in [
            ("Desk / Far (Screen Bezel Mics)", self.c_green),
            ("Laptop Palmrest / Keyboard Deck", self.c_cyan),
            ("Near Mic / Direct Screen Bezel", self.c_orange)
        ]:
            btn = tk.Button(
                btn_row,
                text=f"👉 {preset_name}",
                font=("Segoe UI", 9, "bold"),
                bg="#252d42",
                fg=col,
                activebackground=col,
                activeforeground="#000000",
                relief=tk.FLAT,
                padx=12,
                pady=6,
                command=lambda p=preset_name: self._apply_preset(p)
            )
            btn.pack(side=tk.LEFT, padx=(0, 10))

        # 1. Device Selection Box & Windows Sound Settings shortcut
        dev_card = tk.Frame(frame, bg=self.c_card, highlightbackground=self.c_card_border, highlightthickness=1)
        dev_card.pack(fill=tk.X, padx=10, pady=10)

        lbl_dev_hdr = tk.Label(dev_card, text="AUDIO INPUT DEVICE & WINDOWS ENHANCEMENTS", font=("Segoe UI", 11, "bold"), fg=self.c_cyan, bg=self.c_card)
        lbl_dev_hdr.pack(anchor=tk.W, padx=16, pady=(14, 6))

        dev_line = tk.Frame(dev_card, bg=self.c_card)
        dev_line.pack(fill=tk.X, padx=16, pady=(0, 6))

        self.device_var = tk.StringVar()
        self.device_choices = self._get_input_devices()
        dev_combo = ttk.Combobox(dev_line, textvariable=self.device_var, values=[d["label"] for d in self.device_choices], state="readonly", width=52)
        dev_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))

        saved_idx = self.config.get("device_index")
        matched = False
        if saved_idx is not None:
            for item in self.device_choices:
                if item["index"] == saved_idx:
                    self.device_var.set(item["label"])
                    matched = True
                    break
        if not matched and self.device_choices:
            self.device_var.set(self.device_choices[0]["label"])

        btn_apply_dev = tk.Button(
            dev_line,
            text="Switch Device",
            font=("Segoe UI", 9, "bold"),
            bg="#242c3d",
            fg=self.c_cyan,
            activebackground=self.c_cyan,
            activeforeground="#000000",
            relief=tk.FLAT,
            padx=10,
            command=self._apply_audio_device
        )
        btn_apply_dev.pack(side=tk.LEFT, padx=(0, 8))

        btn_win_sound = tk.Button(
            dev_line,
            text="⚙️ Windows Sound Settings",
            font=("Segoe UI", 9, "bold"),
            bg="#2d2238",
            fg="#e085ff",
            activebackground="#e085ff",
            activeforeground="#000000",
            relief=tk.FLAT,
            padx=10,
            command=self._open_windows_sound_settings
        )
        btn_win_sound.pack(side=tk.RIGHT)

        tip_mic = tk.Label(
            dev_card,
            text="Tip: In Windows Sound Settings -> Recording -> Properties -> Advanced, uncheck 'Audio Enhancements' / 'Noise Suppression' if your laptop is filtering out desk taps.",
            font=("Segoe UI", 8),
            fg=self.c_text_muted,
            bg=self.c_card,
            justify=tk.LEFT
        )
        tip_mic.pack(anchor=tk.W, padx=16, pady=(0, 12))

        # 2. Calibration & Sensitivity Booster Card
        cal_card = tk.Frame(frame, bg=self.c_card, highlightbackground=self.c_card_border, highlightthickness=1)
        cal_card.pack(fill=tk.X, padx=10, pady=10)

        lbl_cal_hdr = tk.Label(cal_card, text="SENSITIVITY & NOISE THRESHOLD", font=("Segoe UI", 11, "bold"), fg=self.c_cyan, bg=self.c_card)
        lbl_cal_hdr.pack(anchor=tk.W, padx=16, pady=(14, 4))

        cal_box = tk.Frame(cal_card, bg=self.c_card)
        cal_box.pack(fill=tk.X, padx=16, pady=8)

        self.btn_cal = tk.Button(
            cal_box,
            text="🎯 Auto-Calibrate Noise Floor (1 sec)",
            font=("Segoe UI", 10, "bold"),
            bg="#00b4d8",
            fg="#000000",
            activebackground="#0096c7",
            relief=tk.FLAT,
            padx=14,
            pady=6,
            command=self._start_calibration
        )
        self.btn_cal.pack(side=tk.LEFT, padx=(0, 15))

        self.lbl_cal_result = tk.Label(
            cal_box,
            text=f"Current Threshold: {self.config.get('threshold', 0.009):.4f}",
            font=("Segoe UI", 10),
            fg=self.c_text,
            bg=self.c_card
        )
        self.lbl_cal_result.pack(side=tk.LEFT)

        # Software Input Gain Booster
        self.scale_gain = self._create_slider_row(
            cal_card,
            "Software Input Gain (Booster):",
            min_val=1.0,
            max_val=10.0,
            init_val=self.config.get("input_gain", 4.0),
            resolution=0.5,
            fmt="{:.1f}x"
        )

        # Threshold Slider
        self.scale_thresh = self._create_slider_row(
            cal_card,
            "Trigger Threshold (Peak):",
            min_val=0.002,
            max_val=0.080,
            init_val=self.config.get("threshold", 0.009),
            resolution=0.001,
            fmt="{:.4f}"
        )

        # Calibrate Multiplier
        self.scale_mult = self._create_slider_row(
            cal_card,
            "Auto-Calibrate Multiplier:",
            min_val=1.5,
            max_val=6.0,
            init_val=self.config.get("auto_calibrate_multiplier", 2.5),
            resolution=0.2,
            fmt="{:.1f}x"
        )

        # 3. DSP Filter Card
        dsp_card = tk.Frame(frame, bg=self.c_card, highlightbackground=self.c_card_border, highlightthickness=1)
        dsp_card.pack(fill=tk.X, padx=10, pady=10)

        lbl_dsp_hdr = tk.Label(dsp_card, text="BANDPASS FILTER & TIMING DSP", font=("Segoe UI", 11, "bold"), fg=self.c_cyan, bg=self.c_card)
        lbl_dsp_hdr.pack(anchor=tk.W, padx=16, pady=(14, 4))

        self.scale_low = self._create_slider_row(
            dsp_card, "Bandpass Low Cutoff (Hz):", min_val=40, max_val=500,
            init_val=self.config.get("bandpass_low", 80), resolution=10, fmt="{:.0f} Hz"
        )
        self.scale_high = self._create_slider_row(
            dsp_card, "Bandpass High Cutoff (Hz):", min_val=1000, max_val=6000,
            init_val=self.config.get("bandpass_high", 2400), resolution=100, fmt="{:.0f} Hz"
        )
        self.scale_debounce = self._create_slider_row(
            dsp_card, "Tap Debounce Time (ms):", min_val=40, max_val=300,
            init_val=int(self.config.get("debounce_sec", 0.12) * 1000), resolution=10, fmt="{:.0f} ms"
        )
        self.scale_timeout = self._create_slider_row(
            dsp_card, "Multi-Tap Timeout Window (ms):", min_val=150, max_val=700,
            init_val=int(self.config.get("tap_timeout_sec", 0.38) * 1000), resolution=25, fmt="{:.0f} ms"
        )

        # 4. Weights
        w_card = tk.Frame(frame, bg=self.c_card, highlightbackground=self.c_card_border, highlightthickness=1)
        w_card.pack(fill=tk.X, padx=10, pady=10)

        lbl_w_hdr = tk.Label(w_card, text="SPATIAL DIRECTION WEIGHTS (TDOA vs ILD)", font=("Segoe UI", 11, "bold"), fg=self.c_cyan, bg=self.c_card)
        lbl_w_hdr.pack(anchor=tk.W, padx=16, pady=(14, 4))

        self.scale_tdoa = self._create_slider_row(
            w_card, "TDOA Weight (Time Arrival Lag):", min_val=0.1, max_val=3.0,
            init_val=self.config.get("tdoa_weight", 0.9), resolution=0.1, fmt="{:.2f}"
        )
        self.scale_ild = self._create_slider_row(
            w_card, "ILD Weight (Energy Level Ratio):", min_val=0.5, max_val=5.0,
            init_val=self.config.get("ild_weight", 1.8), resolution=0.2, fmt="{:.2f}"
        )

    def _apply_preset(self, preset_name):
        p = SENSITIVITY_PRESETS.get(preset_name)
        if not p:
            return
        self.scale_gain.set(p["input_gain"])
        self.scale_thresh.set(p["threshold"])
        self.scale_low.set(p["bandpass_low"])
        self.scale_high.set(p["bandpass_high"])
        self.scale_mult.set(p["auto_calibrate_multiplier"])
        self.scale_debounce.set(int(p["debounce_sec"] * 1000))
        self.scale_timeout.set(int(p["tap_timeout_sec"] * 1000))

        self._save_settings(show_popup=False)
        self._log_event(f"[PRESET APPLIED] {preset_name} (Gain: {p['input_gain']}x, Thresh: {p['threshold']})")

    def _open_windows_sound_settings(self):
        try:
            subprocess.Popen("control mmsys.cpl sounds", shell=True)
            self._log_event("[SYSTEM] Opened Windows Sound Control Panel.")
        except Exception as e:
            messagebox.showerror("Error", f"Could not launch sound settings: {e}")

    def _create_slider_row(self, parent, label_text, min_val, max_val, init_val, resolution, fmt):
        row = tk.Frame(parent, bg=self.c_card)
        row.pack(fill=tk.X, padx=16, pady=5)

        lbl_name = tk.Label(row, text=label_text, font=("Segoe UI", 9), fg=self.c_text, bg=self.c_card, width=28, anchor=tk.W)
        lbl_name.pack(side=tk.LEFT)

        val_var = tk.DoubleVar(value=init_val)
        lbl_val = tk.Label(row, text=fmt.format(init_val), font=("Segoe UI", 9, "bold"), fg=self.c_cyan, bg=self.c_card, width=9, anchor=tk.E)

        def _on_move(val):
            v = float(val)
            lbl_val.config(text=fmt.format(v))
            # Dynamically update config in detector for real-time responsiveness
            self._sync_dynamic_params()

        slider = tk.Scale(
            row,
            from_=min_val,
            to=max_val,
            resolution=resolution,
            orient=tk.HORIZONTAL,
            variable=val_var,
            command=_on_move,
            showvalue=0,
            bg=self.c_card,
            troughcolor="#252a3b",
            activebackground=self.c_cyan,
            highlightthickness=0,
            relief=tk.FLAT,
            bd=0
        )
        slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=10)
        lbl_val.pack(side=tk.RIGHT)

        return val_var

    def _sync_dynamic_params(self):
        try:
            self.config["input_gain"] = float(self.scale_gain.get())
            self.config["threshold"] = float(self.scale_thresh.get())
            self.config["bandpass_low"] = int(self.scale_low.get())
            self.config["bandpass_high"] = int(self.scale_high.get())
            self.config["debounce_sec"] = float(self.scale_debounce.get()) / 1000.0
            self.config["tap_timeout_sec"] = float(self.scale_timeout.get()) / 1000.0
            self.config["tdoa_weight"] = float(self.scale_tdoa.get())
            self.config["ild_weight"] = float(self.scale_ild.get())
            self.detector.update_config(self.config)
        except Exception:
            pass

    def _get_input_devices(self):
        devices = sd.query_devices()
        out = [{"index": None, "label": "Default System Microphone"}]
        for idx, d in enumerate(devices):
            if d.get("max_input_channels", 0) > 0:
                ch = d['max_input_channels']
                tag = "[STEREO]" if ch >= 2 else "[MONO]"
                hostapi = sd.query_hostapis(d['hostapi'])['name']
                label = f"#{idx}: {d['name']} ({ch} in, {hostapi}) {tag}"
                out.append({"index": idx, "label": label, "channels": ch})
        return out

    # -------------------------------------------------------------
    # TAB 3: LIVE SPATIAL RADAR & ACTIVITY LOG
    # -------------------------------------------------------------
    def _build_tab_monitor(self):
        top_pane = tk.Frame(self.tab_monitor, bg=self.c_card, highlightbackground=self.c_card_border, highlightthickness=1)
        top_pane.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 5))

        # Real-time VU Meter (Peak + RMS Dual Meter)
        meter_box = tk.Frame(top_pane, bg=self.c_card)
        meter_box.pack(fill=tk.X, padx=16, pady=(12, 6))

        hdr_meter = tk.Frame(meter_box, bg=self.c_card)
        hdr_meter.pack(fill=tk.X, pady=(0, 4))

        lbl_vu = tk.Label(hdr_meter, text="REAL-TIME ACOUSTIC LEVEL (TRANSIENT PEAK & RMS)", font=("Segoe UI", 9, "bold"), fg=self.c_text_muted, bg=self.c_card)
        lbl_vu.pack(side=tk.LEFT)

        self.lbl_meter_stat = tk.Label(hdr_meter, text="Peak: 0.0000 | RMS: 0.0000", font=("Consolas", 8), fg=self.c_cyan, bg=self.c_card)
        self.lbl_meter_stat.pack(side=tk.RIGHT)

        self.canvas_vu = tk.Canvas(meter_box, height=26, bg="#10121a", highlightthickness=1, highlightbackground=self.c_card_border)
        self.canvas_vu.pack(fill=tk.X)

        # Spatial Graphic (Canvas)
        self.canvas_pads = tk.Canvas(top_pane, height=200, bg="#121520", highlightthickness=1, highlightbackground=self.c_card_border)
        self.canvas_pads.pack(fill=tk.BOTH, expand=True, padx=16, pady=10)

        # Simulation Buttons Line
        sim_line = tk.Frame(top_pane, bg=self.c_card)
        sim_line.pack(fill=tk.X, padx=16, pady=(0, 12))

        lbl_sim = tk.Label(sim_line, text="Simulate Taps:", font=("Segoe UI", 9, "bold"), fg=self.c_text_muted, bg=self.c_card)
        lbl_sim.pack(side=tk.LEFT, padx=(0, 10))

        for (z, c, col) in [("Left", 2, self.c_pink), ("Left", 3, self.c_pink),
                            ("Right", 2, self.c_green), ("Right", 3, self.c_green)]:
            btn = tk.Button(
                sim_line,
                text=f"{z} {c}x",
                font=("Segoe UI", 8, "bold"),
                bg="#22283a",
                fg=col,
                activebackground=col,
                activeforeground="#000000",
                relief=tk.FLAT,
                padx=10,
                pady=2,
                command=lambda zone=z, count=c: self.detector.simulate_tap(zone, count)
            )
            btn.pack(side=tk.LEFT, padx=4)

        # Lower pane: Activity Feed Log
        log_pane = tk.Frame(self.tab_monitor, bg=self.c_card, highlightbackground=self.c_card_border, highlightthickness=1)
        log_pane.pack(fill=tk.BOTH, expand=True, padx=10, pady=(5, 10))

        log_hdr = tk.Frame(log_pane, bg=self.c_card)
        log_hdr.pack(fill=tk.X, padx=14, pady=(8, 4))

        lbl_log = tk.Label(log_hdr, text="ACTIVITY & DETECTION LOG", font=("Segoe UI", 9, "bold"), fg=self.c_text_muted, bg=self.c_card)
        lbl_log.pack(side=tk.LEFT)

        btn_clr = tk.Button(log_hdr, text="Clear Log", font=("Segoe UI", 8), bg=self.c_card, fg=self.c_text_muted, relief=tk.FLAT, command=self._clear_log)
        btn_clr.pack(side=tk.RIGHT)

        self.txt_log = tk.Text(log_pane, height=8, bg="#0d0f17", fg=self.c_text, font=("Consolas", 9), relief=tk.FLAT, padx=10, pady=6)
        self.txt_log.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 10))

    def _build_footer(self):
        footer = tk.Frame(self.root, bg="#0d0f17", height=28)
        footer.pack(fill=tk.X, side=tk.BOTTOM)

        self.lbl_status = tk.Label(footer, text="Ready", font=("Segoe UI", 9), fg=self.c_text_muted, bg="#0d0f17")
        self.lbl_status.pack(side=tk.LEFT, padx=16, pady=4)

        lbl_shortcut_hint = tk.Label(footer, text="Press Ctrl+C in terminal or close window to exit", font=("Segoe UI", 8), fg=self.c_text_muted, bg="#0d0f17")
        lbl_shortcut_hint.pack(side=tk.RIGHT, padx=16, pady=4)

    # -------------------------------------------------------------
    # EVENT LOOP & ANIMATIONS
    # -------------------------------------------------------------
    def _poll_events(self):
        try:
            while not self.event_queue.empty():
                evt_type, data = self.event_queue.get_nowait()
                if evt_type == "level":
                    self.current_rms = data["rms"]
                    self.current_peak = data["peak"]
                    if data["peak"] > self.peak_hold:
                        self.peak_hold = data["peak"]
                    self.lbl_meter_stat.config(text=f"Peak: {self.current_peak:.4f} | RMS: {self.current_rms:.4f}")
                elif evt_type == "tap":
                    zone = data["zone"]
                    count = data["count"]
                    if zone == "Left":
                        self.left_flash_alpha = 1.0
                    else:
                        self.right_flash_alpha = 1.0
                    self.last_tap_info = data
                    self._log_event(
                        f"[TAP DETECTED] {zone} #{count} | Score: {data['score']:+.2f} (Lag: {data['lag']:+.0f}, ILD: {data['ild']:+.2f}) Peak: {data.get('peak', 0):.4f}"
                    )
                elif evt_type == "action":
                    self.last_tap_info["action"] = data["result"]
                    self._log_event(f"-> [ACTION EXECUTED] {data['zone']} {data['count']}x => {data['result']}")
                elif evt_type == "status":
                    self.lbl_status.config(text=data)
                    self._log_event(f"[SYSTEM] {data}")
                elif evt_type == "calibrated":
                    new_th = data["threshold"]
                    self.scale_thresh.set(new_th)
                    self.lbl_cal_result.config(text=f"Calibrated Threshold: {new_th:.4f}")
        except Exception as e:
            print("Poll error:", e)

        self.root.after(30, self._poll_events)

    def _update_animations(self):
        # Draw Dual VU Meter (Peak + RMS)
        w = self.canvas_vu.winfo_width()
        h = self.canvas_vu.winfo_height()
        if w > 10 and h > 5:
            self.canvas_vu.delete("all")

            self.peak_hold = max(0.0, self.peak_hold * 0.92)
            thresh = float(self.scale_thresh.get()) if hasattr(self, 'scale_thresh') else 0.009
            max_meter = max(0.05, thresh * 3.0)

            # Bar widths
            peak_w = min(w, int((self.current_peak / max_meter) * w))
            hold_x = min(w - 2, int((self.peak_hold / max_meter) * w))
            thresh_x = min(w - 2, int((thresh / max_meter) * w))

            # Peak transient bar
            peak_color = self.c_cyan if self.current_peak < thresh else self.c_green
            self.canvas_vu.create_rectangle(0, 0, peak_w, h, fill=peak_color, width=0)

            # Peak hold line
            self.canvas_vu.create_line(hold_x, 0, hold_x, h, fill="#ffffff", width=2)

            # Red Threshold trigger line
            self.canvas_vu.create_line(thresh_x, 0, thresh_x, h, fill="#ff1744", width=3)
            self.canvas_vu.create_text(
                thresh_x + 5, 12,
                text=f"Threshold ({thresh:.4f})",
                anchor=tk.W,
                fill="#ff8a80",
                font=("Segoe UI", 8, "bold")
            )

        # Draw Spatial Pads
        pw = self.canvas_pads.winfo_width()
        ph = self.canvas_pads.winfo_height()
        if pw > 20 and ph > 20:
            self.canvas_pads.delete("all")
            mid_x = pw / 2
            pad_margin = 15
            pad_h = ph - 30

            # Left Pad
            l_box = (pad_margin, 15, mid_x - 10, 15 + pad_h)
            l_bg = self._interpolate_color("#161924", self.c_pink, self.left_flash_alpha)
            self.canvas_pads.create_rectangle(*l_box, fill=l_bg, outline=self.c_pink if self.left_flash_alpha > 0.1 else self.c_card_border, width=2)
            self.canvas_pads.create_text((l_box[0] + l_box[2]) / 2, 45, text="LEFT ZONE", font=("Segoe UI", 14, "bold"), fill=self.c_pink)

            # Right Pad
            r_box = (mid_x + 10, 15, pw - pad_margin, 15 + pad_h)
            r_bg = self._interpolate_color("#161924", self.c_green, self.right_flash_alpha)
            self.canvas_pads.create_rectangle(*r_box, fill=r_bg, outline=self.c_green if self.right_flash_alpha > 0.1 else self.c_card_border, width=2)
            self.canvas_pads.create_text((r_box[0] + r_box[2]) / 2, 45, text="RIGHT ZONE", font=("Segoe UI", 14, "bold"), fill=self.c_green)

            # Center divider / Laptop representation
            self.canvas_pads.create_line(mid_x, 20, mid_x, ph - 20, fill="#2c3347", dash=(4, 4))
            self.canvas_pads.create_text(mid_x, ph / 2, text="💻\nDESK / LAPTOP", font=("Segoe UI", 8), fill=self.c_text_muted, justify=tk.CENTER)

            # Active tap metrics on pads
            if self.last_tap_info.get("zone") == "Left":
                self.canvas_pads.create_text(
                    (l_box[0] + l_box[2]) / 2, 90,
                    text=f"TAPS: × {self.last_tap_info.get('count', 0)}",
                    font=("Segoe UI", 16, "bold"),
                    fill="#ffffff"
                )
                self.canvas_pads.create_text(
                    (l_box[0] + l_box[2]) / 2, 125,
                    text=f"{self.last_tap_info.get('action', '')}",
                    font=("Segoe UI", 10),
                    fill=self.c_cyan
                )
            elif self.last_tap_info.get("zone") == "Right":
                self.canvas_pads.create_text(
                    (r_box[0] + r_box[2]) / 2, 90,
                    text=f"TAPS: × {self.last_tap_info.get('count', 0)}",
                    font=("Segoe UI", 16, "bold"),
                    fill="#ffffff"
                )
                self.canvas_pads.create_text(
                    (r_box[0] + r_box[2]) / 2, 125,
                    text=f"{self.last_tap_info.get('action', '')}",
                    font=("Segoe UI", 10),
                    fill=self.c_cyan
                )

            self.left_flash_alpha = max(0.0, self.left_flash_alpha - 0.08)
            self.right_flash_alpha = max(0.0, self.right_flash_alpha - 0.08)

        self.root.after(40, self._update_animations)

    def _interpolate_color(self, hex1, hex2, alpha):
        if alpha <= 0.0:
            return hex1
        if alpha >= 1.0:
            return hex2
        r1, g1, b1 = int(hex1[1:3], 16), int(hex1[3:5], 16), int(hex1[5:7], 16)
        r2, g2, b2 = int(hex2[1:3], 16), int(hex2[3:5], 16), int(hex2[5:7], 16)
        r = int(r1 + (r2 - r1) * alpha)
        g = int(g1 + (g2 - g1) * alpha)
        b = int(b1 + (b2 - b1) * alpha)
        return f"#{r:02x}{g:02x}{b:02x}"

    def _log_event(self, text):
        now_str = time.strftime("%H:%M:%S")
        self.txt_log.insert(tk.END, f"[{now_str}] {text}\n")
        self.txt_log.see(tk.END)

    def _clear_log(self):
        self.txt_log.delete("1.0", tk.END)

    # -------------------------------------------------------------
    # ACTIONS & CONTROLS
    # -------------------------------------------------------------
    def _toggle_listening(self):
        if self.detector.is_running:
            self.detector.stop()
            self.status_badge.config(text="● PAUSED", fg=self.c_yellow, bg="#332a12")
            self.btn_toggle.config(text="Resume Detection")
        else:
            self._start_listening()

    def _start_listening(self):
        try:
            self.detector.start()
            self.status_badge.config(text="● LISTENING", fg=self.c_green, bg="#132a22")
            self.btn_toggle.config(text="Pause Detection")
        except Exception as e:
            messagebox.showerror("Audio Stream Error", f"Could not start audio stream:\n{e}\n\nPlease check microphone settings.")
            self.status_badge.config(text="● ERROR", fg=self.c_pink, bg="#33141e")

    def _start_calibration(self):
        self.lbl_cal_result.config(text="Calibrating... stay silent!")
        self.detector.calibrate_noise(duration=1.0)

    def _apply_audio_device(self):
        selected_label = self.device_var.get()
        dev_idx = None
        for item in self.device_choices:
            if item["label"] == selected_label:
                dev_idx = item["index"]
                break

        self.config["device_index"] = dev_idx
        self.detector.update_config(self.config)
        self._log_event(f"Switched device to: {selected_label}")

    def _save_settings(self, show_popup=True):
        for zone in ("Left", "Right"):
            for count in (1, 2, 3, 4):
                action_info = self._get_action_dict_from_widgets(zone, str(count))
                self.config["actions"][zone][str(count)] = action_info

        self.config["input_gain"] = round(float(self.scale_gain.get()), 2)
        self.config["threshold"] = round(float(self.scale_thresh.get()), 4)
        self.config["auto_calibrate_multiplier"] = round(float(self.scale_mult.get()), 2)
        self.config["bandpass_low"] = int(self.scale_low.get())
        self.config["bandpass_high"] = int(self.scale_high.get())
        self.config["debounce_sec"] = round(float(self.scale_debounce.get()) / 1000.0, 3)
        self.config["tap_timeout_sec"] = round(float(self.scale_timeout.get()) / 1000.0, 3)
        self.config["tdoa_weight"] = round(float(self.scale_tdoa.get()), 2)
        self.config["ild_weight"] = round(float(self.scale_ild.get()), 2)

        self.detector.update_config(self.config)
        ok = save_config(self.config)
        if ok:
            if show_popup:
                messagebox.showinfo("Configuration Saved", "Your controls and sensitivity settings have been saved to config.json!")
            self._log_event("[CONFIG] Saved configuration to config.json.")
        else:
            if show_popup:
                messagebox.showerror("Save Error", "Could not write to config.json.")

    def _on_close(self):
        self.detector.stop()
        self.root.destroy()

def launch():
    root = tk.Tk()
    app = AcousticTapGUI(root)
    root.mainloop()

if __name__ == "__main__":
    launch()
