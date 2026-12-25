# Her Eyes — True-Color ASCII Art & Video Player

Turn any photo, animated GIF, or video (including 10+ minute videos) into a real-time **True-Color ASCII art animation** with a swirling vortex particle intro and synced audio.

## Features
- **One-Click File Picker & Drag-and-Drop:** Double-click `Her_Eyes.bat` to pick any photo or video, or drag & drop a file onto `Her_Eyes.bat`.
- **Exact True-Color Matching:** Preserves the natural colors of your photo or video at 60 FPS, with `C` to cycle between `True Color`, `Warm Mono`, `Cyber Cyan`, and `Rose Gold`.
- **Vortex Particle Intro:** Scattered ASCII characters swirl and lock into the image/video (`R` to replay).
- **Universal Media & Audio Sync:** Supports `.jpg`, `.png`, `.webp`, `.gif`, `.bmp`, `.mp4`, `.mov`, `.avi`, `.mkv`, `.webm`, and more, with background `ffmpeg` audio extraction.

## Quick Start
1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Double-click **`Her_Eyes.bat`** (or run `python ascii_eyes.py`).

## Controls
| Key | Action |
|---|---|
| `C` | Switch color mode (`True Color`, `Warm Mono`, `Cyber Cyan`, `Rose Gold`) |
| `R` | Replay vortex particle animation |
| `Space` | Pause / resume video & audio |
| `Left` / `Right` | Seek ±5 seconds (videos) |
| `F` / `F11` | Toggle fullscreen |
| `H` | Show/hide controls hint |
| `Esc` / `Q` | Quit |
