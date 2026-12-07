# Maaru-Mitra for Android

The Android pilot opens in Kannada. Tap **English** on the home screen to switch languages. The six screens use native Flutter widgets and the same FastAPI server as the website. The phone needs a connection to that server for a first visit.

## Install the pilot

Download the [pilot APK](mobile/distribution/maaru-mitra-pilot.apk) to an Android phone and open it. Android may ask for permission to install from the browser or file manager you used. This is a sideloadable test build signed with a development certificate.

Version 0.1.0 (build 1) supports Android 7.0 and later, with ARM64, ARMv7 and x86-64 in the same 50,341,091-byte APK. Its SHA-256 is `09e93f8cd4784fec409650f267194ce168ebd74b2b7b93eb368ef0fc489dc590`.

**With the development PC and a USB phone** — start the production backend in the repository root if it is not running. Enable USB debugging on the phone, connect it and approve the computer when Android asks. Run these commands in PowerShell from the repository root. The default app server address is `http://127.0.0.1:8080` and this tunnel makes it reach the PC.

```powershell
backend\.venv\Scripts\python -m maaru.cli api serve --prod --host 127.0.0.1 --port 8080
```

Then install from a second PowerShell window.

```powershell
adb devices
adb -s <device-serial> reverse tcp:8080 tcp:8080
adb -s <device-serial> install -r mobile\distribution\maaru-mitra-pilot.apk
```

**For a phone away from the PC** — the team must provide a reachable HTTPS deployment of the production backend with its data. On the home screen tap the settings gear, enter the origin (for example `https://your-team.example`) and tap **Test and save**. Enter the origin without an `/api` suffix. The app checks the Maaru-Mitra crop catalog before remembering the server. A local server can also be reached at `http://10.0.2.2:8080` in the standard Android emulator.

## Features

| Screen | What runs in the APK |
| --- | --- |
| Where to sell | Select a crop, search for a village, enter kg or quintals and optionally enter a total trip cost. The server returns comparable mandis, dated modal prices, variety and grade, distance, gross proceeds and proceeds after the entered cost. The app flags irregular market reporting. |
| Market prices | Select a crop to see mandi reports from Agmarknet and Karnataka KMV, each with its own date, variety, grade and price per quintal. A partial day is labelled. |
| Store outlook | Read the server's Kannada or English outlook for a covered crop, with the baseline week, reasons, uncertainty and research limitations supplied by the weekly release. |
| Farm Brief | Read the dated bilingual brief, select a village for local weather, and open the paired IMD PDFs when available. Separate buttons read Kannada or English using the phone's Android speech engine. Language availability depends on the installed voices. |
| Government schemes | Read the bilingual scheme directory, see when links were checked and open the official website. |
| Research evidence | See the decision-test period, the separate price-dataset coverage period and the tomato model's historical forecast error beside the unchanged-price baseline. |

The home screen also opens the existing website for voice intake, crop photos, trader Offer Check, route maps and the detailed personal storage calculator. These flows use the browser's existing controls and permissions. Forecast refresh, external providers, data and account credentials stay on the server.

When the phone lacks a requested speech voice, Farm Brief offers a link to the website's server-generated audio. The website opens in the phone's browser with its own crop and village selections.

## Offline behaviour

Market prices and the crop-only Farm Brief save the last successful response separately for each server, crop and feed. Revisiting the same selection without service shows **Saved copy** and the original dates. Expired official advisories are excluded from display and read-aloud. Village-specific briefs, farmer quantities and trip costs are used for the current request. Android stores the selected language and server in app-private preferences.

## Build and test

Use Flutter 3.50.2, Dart 3.14.2, JDK 17, and the Android SDK. The repository includes the Dart dependency lockfile. Run the following commands from `mobile`.

```powershell
flutter pub get
flutter analyze
flutter test
flutter test --dart-define=MAARU_TEST_SERVER=http://127.0.0.1:8080 test/live_api_test.dart
flutter build apk --release
```

The build writes `build/app/outputs/flutter-apk/app-release.apk`. To preset a deployed backend, append `--dart-define=MAARU_SERVER=https://your-team.example` to the build command. The user can change the server later. Before Play Store distribution, configure the team's release signing and a public HTTPS backend.

On the development PC, open a new PowerShell window and run `flutter emulators --launch maaru_pilot_35` to start the installed Android 15 test phone. Use `adb devices` to find its serial, then use the tunnel and installation commands above.

For the installed-APK smoke test, first route the connected test device to the populated backend. Run the following commands from `mobile`.

```powershell
python tool/android_smoke.py --serial <device-serial>
```

The smoke test opens each native screen on the named, unlocked Android test device and checks visible accessibility labels. The live API test requires real data and makes a one-quintal comparison request. The widget tests use labelled, test-only fixtures for connection loss, form validation, language switching and narrow layouts.

## Pilot verification on 7 December 2026

- Flutter analysis passed. All six tests passed, including a real Kolar mandi comparison, both languages of the storage outlook and a village-specific Farm Brief.
- Android's signing tool verified the APK. The same file installed on an Android 15 x86-64 emulator and opened all six native screens at a width of 360 dp. The Kannada home screen fit on one screen. A separate widget test exercised a 320-pixel layout. [Kannada home screen](mobile/screenshots/kannada-home.png)
- With the backend tunnel disconnected, Farm Brief reopened the saved copy with its original date. On an emulator with no English speech engine, tapping **Listen in English** offered the website audio fallback. The Kannada brief also loaded after switching languages.
- To repeat those two emulator scenarios, add `--check-offline --check-missing-voice` to the smoke test command. Physical-phone usability and listening to Kannada and English pronunciation remain field checks.

See the [Flutter Android build guide](https://docs.flutter.dev/deployment/android) for release packaging and signing.
