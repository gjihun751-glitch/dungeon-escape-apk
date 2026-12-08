# dungeon-escape-apk

The game uses the bundled Korean UI font at `assets/GowunDodum-Regular.ttf`.
Keep the `assets` directory alongside the Python game files when running the
game or packaging the APK so the same font is available on desktop and Android.
The font is distributed under the SIL Open Font License in `assets/OFL.txt`.
The Android build uses a fullscreen landscape display, a lower-resolution
internal rendering surface, and touch controls that adapt to the screen size.
The title screen shows `Dungeon Escape`.

## Install on an Android phone

Download the [Dungeon Escape APK](https://github.com/JOOHYEOKWOO/dungeon-escape-apk/raw/refs/heads/joohyeokwoo-polish-game-screen-text/release/Dungeon-Escape.apk)
to your phone. Then open it from **Downloads** and tap **Install**. If Android
asks, allow your browser or file manager to install unknown apps.

The single APK includes the game, pygame-ce runtime, and bundled Korean font;
no separate Python or pygame installation is needed. It targets Android 7+
on 64-bit ARM devices.

To build the optimized APK, select the `optimized/mobile-performance-landscape`
branch under **Actions** → **Build Android APK** → **Run workflow**. Download
the `Dungeon-Escape-Optimized-APK` artifact and extract
`Dungeon-Escape-Optimized.apk` from its ZIP.

## Run in GitHub Codespaces

Create a Codespace from the `joohyeokwoo-polish-game-screen-text` branch and
rebuild its container when prompted. The dev container installs pygame-ce and
starts a private noVNC display on port 6080. Open port 6080 from the Ports tab,
then visit `/vnc.html?autoconnect=true&resize=scale` on its forwarded URL.

Run the game in the Codespaces terminal with:

```bash
python main.py
```