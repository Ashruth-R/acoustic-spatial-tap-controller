import time
import threading
import numpy as np
import sounddevice as sd
from scipy.signal import correlate, butter, sosfilt, sosfilt_zi
from config import load_config, execute_action

class TapDetectorEngine:
    def __init__(self, config=None, callbacks=None):
        self.config = config or load_config()
        self.callbacks = callbacks or {}
        self.lock = threading.Lock()

        # Engine state
        self.is_running = False
        self.stream = None
        self.timer = None
        self.tap_count = 0
        self.current_zone = None
        self.last_tap_time = 0.0
        self.noise_floor = 0.003

        # Audio stream parameters
        self.sample_rate = self.config.get("sample_rate", 44100)
        self.channels = self.config.get("channels", 2)
        self.block_size = self.config.get("block_size", 512)

        # Ring buffer for transients (holds ~46ms of filtered audio)
        self.buffer = np.zeros((self.block_size * 4, self.channels), dtype=np.float32)

        self._rebuild_filter()

    def _rebuild_filter(self):
        low = max(40, self.config.get("bandpass_low", 80))
        high = min(self.sample_rate // 2 - 100, self.config.get("bandpass_high", 2400))
        if low >= high:
            low, high = 80, 2400
        self.sos = butter(4, [low, high], btype='bandpass', fs=self.sample_rate, output='sos')
        zi_single = sosfilt_zi(self.sos)
        # Replicate for stereo channels: shape (4, 2, 2)
        self.zi = np.repeat(zi_single[:, :, np.newaxis], self.channels, axis=2)

    def update_config(self, new_config):
        with self.lock:
            need_filter_rebuild = (
                new_config.get("bandpass_low") != self.config.get("bandpass_low") or
                new_config.get("bandpass_high") != self.config.get("bandpass_high") or
                new_config.get("sample_rate") != self.config.get("sample_rate")
            )
            need_stream_restart = (
                new_config.get("device_index") != self.config.get("device_index") or
                new_config.get("sample_rate") != self.config.get("sample_rate") or
                new_config.get("channels") != self.config.get("channels")
            )
            self.config = new_config
            self.sample_rate = self.config.get("sample_rate", 44100)
            self.channels = self.config.get("channels", 2)
            self.block_size = self.config.get("block_size", 512)

            if need_filter_rebuild:
                self._rebuild_filter()

        if need_stream_restart and self.is_running:
            self.restart()

    def calibrate_noise(self, duration=1.0):
        def _calibrate():
            self._notify("status", "Calibrating room noise floor... stay quiet!")
            dev = self.config.get("device_index")
            try:
                rec = sd.rec(
                    int(duration * self.sample_rate),
                    samplerate=self.sample_rate,
                    channels=self.channels,
                    device=dev,
                    dtype='float32'
                )
                sd.wait()

                # Filter recorded sample with current gain & bandpass
                gain = self.config.get("input_gain", 4.0)
                boosted = rec * gain
                filtered = sosfilt(self.sos, boosted, axis=0)

                # Baseline stats
                rms = float(np.sqrt(np.mean(filtered**2)))
                peak = float(np.max(np.abs(filtered)))
                self.noise_floor = peak

                multiplier = self.config.get("auto_calibrate_multiplier", 2.5)
                # Adaptive threshold: slightly above ambient peaks, with a sensitive floor of 0.005
                new_thresh = max(peak * multiplier, 0.005)
                self.config["threshold"] = round(new_thresh, 4)

                self._notify("calibrated", {
                    "rms": rms,
                    "peak": peak,
                    "threshold": self.config["threshold"]
                })
                self._notify("status", f"Calibrated: Ambient Peak={peak:.4f}, Threshold set to {self.config['threshold']:.4f}")
            except Exception as e:
                self._notify("status", f"Calibration error: {e}")

        t = threading.Thread(target=_calibrate, daemon=True)
        t.start()

    def classify_side(self, filtered_chunk):
        """
        Calculates TDOA & ILD on the already filtered transient chunk.
        """
        left = filtered_chunk[:, 0]
        right = filtered_chunk[:, 1]

        combined = np.maximum(np.abs(left), np.abs(right))
        peak_idx = int(np.argmax(combined))

        # 1.5ms pre-peak to 4.5ms post-peak
        start = max(0, peak_idx - int(self.sample_rate * 0.0015))
        end = min(len(filtered_chunk), start + int(self.sample_rate * 0.0055))

        l_seg = left[start:end]
        r_seg = right[start:end]

        if len(l_seg) < 8:
            return "Left", 0.0, 0.0, 0.0

        # TDOA via Cross-Correlation
        corr = correlate(l_seg, r_seg, mode='full')
        lag = float(np.argmax(corr) - (len(l_seg) - 1))

        # ILD
        rms_l = float(np.sqrt(np.mean(l_seg**2) + 1e-9))
        rms_r = float(np.sqrt(np.mean(r_seg**2) + 1e-9))
        ild = float(np.log(rms_l / rms_r))

        tdoa_w = self.config.get("tdoa_weight", 0.9)
        ild_w = self.config.get("ild_weight", 1.8)

        # lag < 0 means left leads right -> constructive with positive score
        score = (-lag * tdoa_w) + (ild * ild_w)
        side = "Left" if score > 0 else "Right"
        return side, lag, ild, score

    def _execute(self, zone, count):
        actions = self.config.get("actions", {})
        zone_actions = actions.get(zone, {})
        action_info = zone_actions.get(str(count), {"type": "none", "value": ""})
        
        result_desc = execute_action(action_info)
        self._notify("action", {
            "zone": zone,
            "count": count,
            "action": action_info,
            "result": result_desc
        })

    def _flush_sequence(self):
        with self.lock:
            if self.tap_count >= 1:
                self._execute(self.current_zone, self.tap_count)
            self.tap_count = 0
            self.current_zone = None

    def audio_callback(self, indata, frames, time_info, status):
        now = time.time()

        # 1. Apply software input gain
        gain = self.config.get("input_gain", 4.0)
        boosted = indata * gain

        # 2. Continuous real-time bandpass filtering with persistent state
        filtered, self.zi = sosfilt(self.sos, boosted, axis=0, zi=self.zi)

        # 3. Update rolling transient buffer with clean filtered data
        self.buffer = np.roll(self.buffer, -frames, axis=0)
        self.buffer[-frames:] = filtered

        # 4. Measure peak transient and RMS
        peak_val = float(np.max(np.abs(filtered)))
        rms_val = float(np.sqrt(np.mean(filtered**2)))

        # Notify UI of level (level, peak)
        self._notify("level", {"rms": rms_val, "peak": peak_val})

        thresh = self.config.get("threshold", 0.009)
        debounce = self.config.get("debounce_sec", 0.12)
        tap_timeout = self.config.get("tap_timeout_sec", 0.38)
        tap_window_samples = int(self.sample_rate * (self.config.get("tap_window_ms", 18) / 1000.0))

        # Smoothly track ambient noise floor during quiet periods
        if peak_val < thresh:
            self.noise_floor = (0.97 * self.noise_floor) + (0.03 * peak_val)

        # 5. Onset Trigger: Peak exceeds threshold AND is significantly above noise floor
        is_transient = (peak_val > thresh) and (peak_val > self.noise_floor * 1.6)

        if is_transient and (now - self.last_tap_time) > debounce:
            self.last_tap_time = now
            transient = self.buffer[-tap_window_samples:].copy()
            zone, lag, ild, score = self.classify_side(transient)

            with self.lock:
                if self.timer is not None:
                    self.timer.cancel()

                if self.tap_count == 0 or zone == self.current_zone:
                    self.current_zone = zone
                    self.tap_count += 1
                else:
                    # Side switch mid-sequence
                    if self.tap_count >= 1:
                        self._execute(self.current_zone, self.tap_count)
                    self.current_zone = zone
                    self.tap_count = 1

                self._notify("tap", {
                    "zone": zone,
                    "count": self.tap_count,
                    "lag": lag,
                    "ild": ild,
                    "score": score,
                    "peak": peak_val,
                    "rms": rms_val
                })

                self.timer = threading.Timer(tap_timeout, self._flush_sequence)
                self.timer.start()

    def start(self):
        with self.lock:
            if self.is_running:
                return
            dev = self.config.get("device_index")
            try:
                self.stream = sd.InputStream(
                    device=dev,
                    samplerate=self.sample_rate,
                    channels=self.channels,
                    blocksize=self.block_size,
                    callback=self.audio_callback
                )
                self.stream.start()
                self.is_running = True
                dev_name = dev if dev is not None else "Default"
                self._notify("status", f"Listening on device [{dev_name}] (Gain: {self.config.get('input_gain', 4.0):.1f}x)...")
            except Exception as e:
                self.is_running = False
                self._notify("status", f"Stream error: {e}")
                raise e

    def stop(self):
        with self.lock:
            if not self.is_running:
                return
            if self.timer is not None:
                self.timer.cancel()
            if self.stream is not None:
                try:
                    self.stream.stop()
                    self.stream.close()
                except Exception:
                    pass
                self.stream = None
            self.is_running = False
            self.tap_count = 0
            self.current_zone = None
            self._notify("status", "Stopped / Paused.")

    def restart(self):
        self.stop()
        time.sleep(0.05)
        self.start()

    def simulate_tap(self, zone, count):
        def _sim():
            self._notify("tap", {
                "zone": zone,
                "count": count,
                "lag": -2.0 if zone == "Left" else 2.0,
                "ild": 1.2 if zone == "Left" else -1.2,
                "score": 4.0 if zone == "Left" else -4.0,
                "peak": self.config.get("threshold", 0.009) * 2.5,
                "rms": self.config.get("threshold", 0.009) * 1.5
            })
            time.sleep(0.05)
            self._execute(zone, count)
        threading.Thread(target=_sim, daemon=True).start()

    def _notify(self, event_type, data):
        cb = self.callbacks.get(event_type)
        if cb:
            try:
                cb(data)
            except Exception:
                pass
