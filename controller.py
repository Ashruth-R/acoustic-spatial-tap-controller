import sys
import time
import argparse
from config import load_config
from detector import TapDetectorEngine

class TapDetector(TapDetectorEngine):
    """
    Backward-compatible wrapper around TapDetectorEngine.
    """
    def __init__(self, config=None, callbacks=None):
        super().__init__(config=config, callbacks=callbacks)

    def run(self):
        self.calibrate_noise()
        time.sleep(1.2)  # Wait briefly for calibration thread
        print(f"\nListening for desk taps (Left / Right)... Threshold: {self.config.get('threshold', 0.05):.4f}")
        print("Press Ctrl+C to stop.\n")
        self.start()
        try:
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            self.stop()
            print("\nExiting.")

def main():
    parser = argparse.ArgumentParser(description="Acoustic Spatial Tap Controller")
    parser.add_argument("--cli", action="store_true", help="Run in headless CLI mode instead of GUI")
    args = parser.parse_args()

    if args.cli:
        print("Starting in CLI mode...")
        detector = TapDetector(
            callbacks={
                "tap": lambda d: print(f"-> [TAP] {d['zone']} #{d['count']} (Score: {d['score']:+.2f}, RMS: {d['rms']:.4f})"),
                "action": lambda d: print(f"   => [TRIGGERED] {d['zone']} Tap x {d['count']} -> {d['result']}"),
                "status": lambda s: print(f"[STATUS] {s}"),
            }
        )
        detector.run()
    else:
        from gui import launch
        launch()

if __name__ == "__main__":
    main()
