import json
import os
import subprocess
import webbrowser
from pynput.keyboard import Controller as KeyController, Key, HotKey

keyboard = KeyController()

CONFIG_FILE = os.path.join(os.path.dirname(__file__), "config.json")

# Preset actions available to users
MEDIA_ACTIONS = {
    "Volume Down": ("media", "media_volume_down"),
    "Volume Up": ("media", "media_volume_up"),
    "Mute / Unmute": ("media", "media_volume_mute"),
    "Play / Pause": ("media", "media_play_pause"),
    "Next Track": ("media", "media_next"),
    "Previous Track": ("media", "media_previous"),
}

SYSTEM_ACTIONS = {
    "Show Desktop (Win+D)": ("system", "desktop"),
    "Lock Screen (Win+L)": ("system", "lock"),
    "Take Screenshot (Win+Shift+S)": ("system", "screenshot"),
    "Task View (Win+Tab)": ("system", "task_view"),
    "Switch App (Alt+Tab)": ("system", "alt_tab"),
    "Escape": ("system", "escape"),
    "Spacebar": ("system", "space"),
    "Enter": ("system", "enter"),
}

# Sensitivity presets tailored for different physical setups
SENSITIVITY_PRESETS = {
    "Desk / Far (Screen Bezel Mics)": {
        "input_gain": 4.0,
        "threshold": 0.009,
        "bandpass_low": 80,
        "bandpass_high": 2400,
        "auto_calibrate_multiplier": 2.5,
        "debounce_sec": 0.12,
        "tap_timeout_sec": 0.38
    },
    "Laptop Palmrest / Keyboard Deck": {
        "input_gain": 2.2,
        "threshold": 0.016,
        "bandpass_low": 100,
        "bandpass_high": 3000,
        "auto_calibrate_multiplier": 3.2,
        "debounce_sec": 0.12,
        "tap_timeout_sec": 0.35
    },
    "Near Mic / Direct Screen Bezel": {
        "input_gain": 1.0,
        "threshold": 0.045,
        "bandpass_low": 200,
        "bandpass_high": 4000,
        "auto_calibrate_multiplier": 4.5,
        "debounce_sec": 0.12,
        "tap_timeout_sec": 0.35
    }
}

DEFAULT_CONFIG = {
    "device_index": None,
    "sample_rate": 44100,
    "channels": 2,
    "block_size": 512,
    "input_gain": 4.0,              # Boost faint desk vibrations
    "tap_window_ms": 18,            # Slightly wider window for desk travel time
    "tap_timeout_sec": 0.38,
    "debounce_sec": 0.12,
    "bandpass_low": 80,             # Desk vibration has strong energy down to 80Hz
    "bandpass_high": 2400,          # Avoid high-frequency ambient hiss
    "threshold": 0.009,             # Optimized for distant desk taps
    "auto_calibrate_multiplier": 2.5,
    "tdoa_weight": 0.9,
    "ild_weight": 1.8,
    "actions": {
        "Left": {
            "1": {"type": "none", "value": ""},
            "2": {"type": "media", "value": "media_volume_down"},
            "3": {"type": "media", "value": "media_volume_mute"},
            "4": {"type": "none", "value": ""}
        },
        "Right": {
            "1": {"type": "none", "value": ""},
            "2": {"type": "media", "value": "media_volume_up"},
            "3": {"type": "media", "value": "media_play_pause"},
            "4": {"type": "none", "value": ""}
        }
    }
}

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            config = dict(DEFAULT_CONFIG)
            config.update(data)
            actions = dict(DEFAULT_CONFIG["actions"])
            if "actions" in data:
                for zone in ("Left", "Right"):
                    if zone in data["actions"]:
                        actions[zone] = dict(DEFAULT_CONFIG["actions"][zone])
                        actions[zone].update(data["actions"][zone])
            config["actions"] = actions
            return config
        except Exception as e:
            print(f"Error loading {CONFIG_FILE}, using defaults: {e}")
    return json.loads(json.dumps(DEFAULT_CONFIG))

def save_config(config):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4)
        return True
    except Exception as e:
        print(f"Error saving {CONFIG_FILE}: {e}")
        return False

def normalize_hotkey(s):
    parts = [p.strip().lower() for p in s.split('+') if p.strip()]
    norm = []
    for p in parts:
        if p in ('ctrl', 'control'): norm.append('<ctrl>')
        elif p in ('alt',): norm.append('<alt>')
        elif p in ('shift',): norm.append('<shift>')
        elif p in ('win', 'windows', 'cmd', 'super'): norm.append('<cmd>')
        elif p in ('enter', 'return'): norm.append('<enter>')
        elif p in ('esc', 'escape'): norm.append('<esc>')
        elif p in ('space',): norm.append('<space>')
        elif p in ('tab',): norm.append('<tab>')
        elif p.startswith('f') and p[1:].isdigit(): norm.append(f'<{p}>')
        else: norm.append(p)
    return '+'.join(norm)

def execute_action(action_info):
    if not action_info:
        return "No action configured"
    
    act_type = action_info.get("type", "none")
    value = action_info.get("value", "")

    if act_type == "none" or not value:
        return "No action (ignored)"

    if act_type == "media":
        key_attr = getattr(Key, value, None)
        if key_attr is not None:
            keyboard.tap(key_attr)
            return f"Media Key: {value}"
        return f"Unknown media key: {value}"

    elif act_type == "system":
        if value == "desktop":
            with keyboard.pressed(Key.cmd):
                keyboard.tap('d')
            return "System: Show Desktop (Win+D)"
        elif value == "lock":
            try:
                import ctypes
                ctypes.windll.user32.LockWorkStation()
                return "System: Locked Workstation"
            except Exception:
                subprocess.Popen("rundll32.exe user32.dll,LockWorkStation", shell=True)
                return "System: Locked Workstation (rundll32)"
        elif value == "screenshot":
            try:
                subprocess.Popen("start ms-screenclip:", shell=True)
                return "System: Snipping Tool (ms-screenclip)"
            except Exception:
                with keyboard.pressed(Key.cmd, Key.shift):
                    keyboard.tap('s')
                return "System: Snipping Tool (Win+Shift+S)"
        elif value == "task_view":
            with keyboard.pressed(Key.cmd):
                keyboard.tap(Key.tab)
            return "System: Task View (Win+Tab)"
        elif value == "alt_tab":
            with keyboard.pressed(Key.alt):
                keyboard.tap(Key.tab)
            return "System: Switch App (Alt+Tab)"
        elif value == "escape":
            keyboard.tap(Key.esc)
            return "System: Escape"
        elif value == "space":
            keyboard.tap(Key.space)
            return "System: Spacebar"
        elif value == "enter":
            keyboard.tap(Key.enter)
            return "System: Enter"
        return f"Unknown system action: {value}"

    elif act_type == "hotkey":
        try:
            norm = normalize_hotkey(value)
            keys = HotKey.parse(norm)
            for k in keys:
                keyboard.press(k)
            for k in reversed(keys):
                keyboard.release(k)
            return f"Hotkey: {value}"
        except Exception as e:
            return f"Hotkey error ({value}): {e}"

    elif act_type == "command":
        try:
            if value.startswith("http://") or value.startswith("https://"):
                webbrowser.open(value)
                return f"Opened URL: {value}"
            else:
                subprocess.Popen(value, shell=True)
                return f"Executed command: {value}"
        except Exception as e:
            return f"Command error ({value}): {e}"

    return f"Unhandled action type: {act_type}"
