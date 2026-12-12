# Acoustic Spatial Tap Controller

A real-time acoustic gesture controller that turns surface shockwaves (desk or laptop chassis taps) into virtual media keys, system shortcuts, custom hotkeys, or application launchers.

---

## Quick Start

### 0. Install Dependencies
```bash
pip install -r requirements.txt
```

### 1. Launch the Control Center (GUI)
Run without flags to open the interactive desktop interface:
```bash
python controller.py
# or
python gui.py
```

### 2. Run in Headless CLI Mode
```bash
python controller.py --cli
```

---

## Features

### 🎮 Gestures & Action Management
* **Dual-Zone Mapping**: Configure actions independently for the **Left Zone** (Left Mic) and **Right Zone** (Right Mic).
* **Multi-Tap Counts**: Assign distinct actions for **1x (Single)**, **2x (Double)**, **3x (Triple)**, and **4x (Quad)** taps.
* **Supported Action Types**:
  * **Media Controls**: Volume Up, Volume Down, Mute/Unmute, Play/Pause, Next Track, Previous Track.
  * **System Shortcuts**: Show Desktop (`Win+D`), Lock Screen (`Win+L`), Screenshot (`Win+Shift+S`), Task View (`Win+Tab`), App Switcher (`Alt+Tab`), Escape, Space, Enter.
  * **Custom Hotkeys**: Any key combination (e.g. `ctrl+shift+m`, `ctrl+c`, `f11`).
  * **Command / URL Execution**: Launch applications or open URLs (e.g. `https://spotify.com`, `calc.exe`).
* **Test Action Buttons**: Test any configured action instantly with a single click before physical tapping.

---

### 🎛️ Audio & Sensitivity Settings
* **Audio Device Selector**: Dropdown to select any input microphone device (with channel count and stereo indicator).
* **Auto-Calibrate Noise Floor**: 1-second background acoustic measurement that dynamically computes the ideal threshold for your room.
* **Sensitivity / Threshold Slider**: Fine-tune RMS trigger threshold and calibration multiplier.
* **DSP Bandpass Filter**: Adjust low cutoff (default 200 Hz) and high cutoff (default 4000 Hz) to eliminate fan rumble and high-frequency hiss.
* **Debounce & Timeout Timing**: Adjust debounce interval (ms) and multi-tap sequence timeout (ms).
* **Spatial Direction Weights**: Tune Time Difference of Arrival (TDOA) vs. Interaural Level Difference (ILD) balance.

---

### 📊 Live Spatial Radar & Visualizer
* **Real-Time VU Meter**: Canvas audio meter displaying live microphone RMS input with a threshold marker line.
* **Dual-Pad Spatial HUD**: Visual indicator that pulses and animates when a tap is registered on either side, displaying tap count and the executed action.
* **Tap Simulator**: Buttons to simulate Left and Right multi-taps for testing without physical desk vibration.
* **Activity & Detection Log**: Timestamped event log with detailed signal metrics (Lag, ILD, Score, RMS).

---

## Configuration File

All configurations are persisted in `config.json`. You can modify settings via the GUI (`💾 Save Config`) or edit `config.json` directly.

