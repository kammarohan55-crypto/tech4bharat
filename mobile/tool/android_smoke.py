"""Exercise an installed pilot APK on a connected, unlocked Android test device.

Run with python tool/android_smoke.py --serial emulator-5562 after adb reverse
and APK installation. The test uses the on-screen accessibility labels.
"""
import argparse
import re
import subprocess
import time
import xml.etree.ElementTree as ET

PACKAGE = "org.tech4bharat.maaru_mitra"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--serial", required=True)
    parser.add_argument("--adb", default="adb")
    parser.add_argument("--check-offline", action="store_true",
                        help="Temporarily remove and restore the existing 8080-to-8080 USB tunnel")
    parser.add_argument("--check-missing-voice", action="store_true",
                        help="Check the web audio fallback on a device without an English TTS voice")
    args = parser.parse_args()

    def adb(*parts):
        return subprocess.run(
            [args.adb, "-s", args.serial, *parts],
            check=True, capture_output=True, encoding="utf-8", errors="replace",
            timeout=35,
        ).stdout

    def nodes():
        # A host resuming from sleep can interrupt a dump after adb has started it.
        for attempt in range(3):
            try:
                adb("shell", "uiautomator", "dump", "/sdcard/window_dump.xml")
                root = ET.fromstring(adb("exec-out", "cat", "/sdcard/window_dump.xml"))
                return [(n, (n.get("content-desc", "") + "\n" + n.get("text", "")).strip())
                        for n in root.iter("node")]
            except (ET.ParseError, subprocess.TimeoutExpired, subprocess.CalledProcessError):
                if attempt == 2:
                    raise

    def find(label, *, timeout=60):
        deadline = time.monotonic() + timeout
        observed = []
        while time.monotonic() < deadline:
            observed = nodes()
            for node, text in observed:
                if label in text:
                    return node
            time.sleep(0.3)
        raise AssertionError(f"Missing {label!r}. Visible: {[t for _, t in observed if t]}")

    def tap(label):
        node = find(label)
        x1, y1, x2, y2 = map(int, re.findall(r"\d+", node.attrib["bounds"]))
        adb("shell", "input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))

    adb("shell", "am", "force-stop", PACKAGE)
    adb("shell", "am", "start", "-W", "-n", PACKAGE + "/.MainActivity")
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        labels = [text for _, text in nodes()]
        if any("ಇಂದು ಏನು ತಿಳಿಯಬೇಕು?" in text for text in labels):
            kannada = True
            break
        if any("What do you need today?" in text for text in labels):
            kannada = False
            break
    else:
        raise AssertionError("Home screen did not appear in either language")
    if kannada:
        tap("English")
    find("What do you need today?")
    for screen, marker in [
        ("Where to sell", "Compare markets"),
        ("Market prices", "Modal price"),
        ("Store outlook", "Baseline week"),
        ("Farm Brief", "Brief dated"),
        ("Government schemes", "Official website"),
        ("Research evidence", "Decision test period"),
    ]:
        tap(screen)
        find(marker)
        print(f"PASS {screen}", flush=True)
        if screen == "Farm Brief" and args.check_missing_voice:
            tap("Listen in English")
            find("Listen on the Farm Brief website")
            print("PASS missing Android voice offers web audio", flush=True)
        adb("shell", "input", "keyevent", "4")
        find("What do you need today?")
    if args.check_offline:
        if "tcp:8080 tcp:8080" not in adb("reverse", "--list"):
            raise AssertionError("Offline test requires the existing 8080-to-8080 tunnel")
        adb("reverse", "--remove", "tcp:8080")
        try:
            tap("Farm Brief")
            find("Saved copy")
            find("Brief dated")
            print("PASS dated Farm Brief offline", flush=True)
            adb("shell", "input", "keyevent", "4")
        finally:
            adb("reverse", "tcp:8080", "tcp:8080")
    tap("ಕನ್ನಡ")
    tap("ಇಂದಿನ ಕೃಷಿ ಸುದ್ದಿ")
    find("ಸುದ್ದಿಯ ದಿನಾಂಕ")
    print("PASS Kannada Farm Brief", flush=True)
    adb("shell", "input", "keyevent", "4")
    if not kannada:
        tap("English")


if __name__ == "__main__":
    main()
