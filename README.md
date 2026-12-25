# Her Eyes — True-Color ASCII Art Player & Universal Image Converter

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-4.10+-5C3EE8?style=flat-square&logo=opencv&logoColor=white)
![Pygame](https://img.shields.io/badge/Pygame-2.6+-2B5B84?style=flat-square&logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-green?style=flat-square)

Turn any photo, animated GIF, or video (including 10+ minute videos) into an instant **True-Color ASCII art display** with enhanced eye detail and synced audio—plus a built-in **Universal Image Converter Dashboard** to convert any photo to PNG (or JPG, WEBP, ICO, PDF, etc.) with 1-click download.

## Tools Included
1. **`Her_Eyes.bat`** (`ascii_eyes.py`) — **Instant ASCII Art & Video Player**
   - Double-click to pick any photo/video, or drag & drop a file onto `Her_Eyes.bat`.
   - Uses adaptive CLAHE contrast enhancement so eyes, lashes, and highlights look sharp immediately (no startup delay).
   - Preserves exact true colors at ~60 FPS (`C` to cycle `True Color`, `Warm Mono`, `Cyber Cyan`, `Rose Gold`).
   - Streams long videos (10+ min) in a background thread with bundled `ffmpeg` audio playback.

2. **`Image_Converter.bat`** (`image_converter.py`) — **Universal Image Converter Dashboard**
   - Double-click to open a local dark-glass web dashboard in your browser.
   - Drag & drop any image(s) and convert to **PNG**, **JPG**, **WEBP**, **ICO**, **BMP**, **TIFF**, **GIF**, or **PDF**.
   - Includes resize & quality controls, live preview, and **1-click download**.

## Quick Start
1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Double-click **`Image_Converter.bat`** to convert any photo to PNG (or other formats), or double-click **`Her_Eyes.bat`** to view any photo/video in True-Color ASCII.

## Player Controls (`Her_Eyes.bat`)
| Key | Action |
|---|---|
| `S` | Save current ASCII frame as **PNG** (`exports/`) |
| `D` | Download/Export ASCII **MP4 video** with intro & audio (`exports/`) |
| `C` | Switch color mode (`True Color`, `Warm Mono`, `Cyber Cyan`, `Rose Gold`) |
| `R` | Replay particle convergence intro |
| `Space` | Pause / resume video & audio |
| `Left` / `Right` | Seek ±5 seconds (videos) |
| `F` / `F11` | Toggle fullscreen |
| `H` | Show/hide controls hint |
| `Esc` / `Q` | Quit |

## License
This project is licensed under the [MIT License](LICENSE).
