"""
Her Eyes — High-FPS, High-Resolution True-Color ASCII Art & Video Player
- 180-column HD ASCII resolution with adaptive CLAHE eye-detail enhancement
- O(1) packed-key glyph cache + precomputed grid coordinates for smooth 60+ FPS
- Reference-style particle convergence intro (scattered characters swirl into the photo/video)
- Threaded video streaming (10+ min videos) + background ffmpeg audio sync
"""

from __future__ import annotations

import math
import os
import queue
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import cv2
import numpy as np
import pygame
from PIL import Image, ImageSequence

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
ASCII_CHARS = " .':-=+*#%@"
COLS = 180
BASE_CELL_W = 7
BASE_CELL_H = 12
BASE_FONT_SIZE = 12

CELL_W = BASE_CELL_W
CELL_H = BASE_CELL_H
FONT_SIZE = BASE_FONT_SIZE

BG_COLOR = (8, 8, 10)
CONVERGE_DURATION = 2.8
DEFAULT_FPS = 30.0

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".jfif", ".png", ".webp", ".bmp", ".tiff", ".tif", ".ico"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".wmv", ".flv", ".3gp", ".mpeg", ".mpg", ".ts"}
COLOR_MODES = ["True Color", "Warm Mono", "Cyber Cyan", "Rose Gold"]

_CLAHE = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))


def pick_media_file(cli_arg: str | None = None) -> Path | None:
    """Use CLI argument if provided (drag-and-drop), otherwise open Windows file picker."""
    if cli_arg:
        p = Path(cli_arg).expanduser().resolve()
        if p.is_file():
            return p

    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        selected = filedialog.askopenfilename(
            title="Select a Photo or Video — Her Eyes",
            initialdir=str(Path(__file__).resolve().parent),
            filetypes=[
                (
                    "All Photos & Videos",
                    "*.jpg *.jpeg *.jfif *.png *.webp *.gif *.bmp *.tif *.tiff "
                    "*.mp4 *.mov *.avi *.mkv *.webm *.m4v *.wmv *.flv *.3gp *.mpeg *.mpg *.ts",
                ),
                ("Images", "*.jpg *.jpeg *.jfif *.png *.webp *.gif *.bmp *.tif *.tiff"),
                ("Videos", "*.mp4 *.mov *.avi *.mkv *.webm *.m4v *.wmv *.flv *.3gp *.mpeg *.mpg *.ts"),
                ("All files", "*.*"),
            ],
        )
        root.destroy()
        if selected:
            return Path(selected)
    except Exception as exc:
        print(f"Could not open file picker: {exc}")

    return None


def load_image_universal(path: Path) -> tuple[list[np.ndarray], float]:
    """Load any image (including animated GIFs and Unicode paths) as BGR frame(s)."""
    if path.suffix.lower() == ".gif":
        frames: list[np.ndarray] = []
        durations: list[int] = []
        with Image.open(path) as im:
            for frame in ImageSequence.Iterator(im):
                rgb = np.array(frame.convert("RGB"))
                frames.append(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
                durations.append(int(frame.info.get("duration", 80)))
        if frames:
            avg_ms = max(20, sum(durations) // len(durations))
            return frames, min(60.0, 1000.0 / avg_ms)

    try:
        data = np.fromfile(str(path), dtype=np.uint8)
        bgr = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if bgr is not None:
            return [bgr], DEFAULT_FPS
    except Exception:
        pass

    with Image.open(path) as im:
        rgb = np.array(im.convert("RGB"))
        return [cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)], DEFAULT_FPS


def enhance_and_convert(bgr_frame: np.ndarray, cols: int, rows: int) -> tuple[list[int], list[int]]:
    """Resize BGR frame to (cols, rows) and return flattened (packed_tc_keys, char_indices)."""
    small_bgr = cv2.resize(bgr_frame, (cols, rows), interpolation=cv2.INTER_LINEAR)
    rgb = cv2.cvtColor(small_bgr, cv2.COLOR_BGR2RGB)
    gray_u8 = cv2.cvtColor(small_bgr, cv2.COLOR_BGR2GRAY)

    clahe_u8 = _CLAHE.apply(gray_u8)
    gray = (0.60 * gray_u8.astype(np.float32)) + (0.40 * clahe_u8.astype(np.float32))

    # Fast subsampled percentile
    sample = gray[::2, ::2]
    lo = float(np.percentile(sample, 2))
    hi = float(np.percentile(sample, 98))
    if hi - lo < 1e-5:
        hi = lo + 1.0

    norm = np.clip((gray - lo) / (hi - lo), 0.0, 1.0)
    norm = np.power(norm, 0.90)

    num_chars = len(ASCII_CHARS) - 1
    indices = (norm * num_chars).astype(np.int32)
    rgb_q = (rgb >> 4).astype(np.int32)

    packed = ((indices << 12) | (rgb_q[:, :, 0] << 8) | (rgb_q[:, :, 1] << 4) | rgb_q[:, :, 2]).ravel().tolist()
    idx_flat = indices.ravel().tolist()
    return packed, idx_flat


class GlyphCache:
    """O(1) array-indexed true-color & themed glyph cache (zero dict hashing)."""

    def __init__(self, font: pygame.font.Font) -> None:
        self.font = font
        self.tc_cache: list[pygame.Surface | None] = [None] * (len(ASCII_CHARS) * 4096)
        self.mono_cache: list[list[pygame.Surface | None]] = []
        self._build_mono_themes()

    def _build_mono_themes(self) -> None:
        n = len(ASCII_CHARS) - 1
        themes = [
            (244, 236, 222),  # Warm Mono
            (80, 235, 255),   # Cyber Cyan
            (255, 165, 175),  # Rose Gold
        ]
        for base in themes:
            row: list[pygame.Surface | None] = [None]
            for idx in range(1, len(ASCII_CHARS)):
                bright = 0.25 + 0.75 * ((idx / n) ** 0.85)
                color = (int(base[0] * bright), int(base[1] * bright), int(base[2] * bright))
                row.append(self.font.render(ASCII_CHARS[idx], True, color))
            self.mono_cache.append(row)

    def render_tc(self, key: int) -> pygame.Surface:
        c_idx = key >> 12
        rq = (key >> 8) & 15
        gq = (key >> 4) & 15
        bq = key & 15
        color = (min(255, rq * 16 + 8), min(255, gq * 16 + 8), min(255, bq * 16 + 8))
        surf = self.font.render(ASCII_CHARS[c_idx], True, color)
        self.tc_cache[key] = surf
        return surf


class VideoStreamer:
    """Streams any video in a background thread with 48-frame buffer and wall-clock sync."""

    def __init__(self, path: Path, cols: int) -> None:
        self.path = path
        self.cols = cols
        self.cap = cv2.VideoCapture(str(path))
        if not self.cap.isOpened():
            raise RuntimeError(f"Could not open video: {path}")

        self.fps = float(self.cap.get(cv2.CAP_PROP_FPS) or DEFAULT_FPS)
        if self.fps <= 1.0 or self.fps > 120.0:
            self.fps = DEFAULT_FPS

        self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        ret, first = self.cap.read()
        if not ret or first is None:
            self.cap.release()
            raise RuntimeError(f"No frames found in video: {path}")

        h, w = first.shape[:2]
        self.rows = max(1, int((h / w) * cols * (BASE_CELL_W / BASE_CELL_H)))
        self.first_frame = enhance_and_convert(first, cols, self.rows)

        self._queue: queue.Queue[tuple[list[int], list[int]]] = queue.Queue(maxsize=48)
        self._stop = threading.Event()
        self._seek_req: int | None = None
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._reader_loop, daemon=True)
        self._thread.start()

    def _reader_loop(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                if self._seek_req is not None:
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, self._seek_req)
                    self._seek_req = None

            ret, frame = self.cap.read()
            if not ret or frame is None:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ret, frame = self.cap.read()
                if not ret or frame is None:
                    break

            processed = enhance_and_convert(frame, self.cols, self.rows)
            while not self._stop.is_set():
                try:
                    self._queue.put(processed, timeout=0.05)
                    break
                except queue.Full:
                    continue

    def pop_frames(self, count: int) -> tuple[list[int], list[int]] | None:
        latest = None
        for _ in range(max(1, count)):
            try:
                latest = self._queue.get_nowait()
            except queue.Empty:
                break
        return latest

    def seek_relative(self, delta_seconds: float) -> None:
        cur = int(self.cap.get(cv2.CAP_PROP_POS_FRAMES) or 0)
        target = max(0, cur + int(delta_seconds * self.fps))
        if self.total_frames > 0:
            target = target % self.total_frames
        with self._lock:
            self._seek_req = target
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    def close(self) -> None:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self.cap.release()


class ParticleSystem:
    """Scattered ASCII particles that swirl and attach into the target photo/video grid."""

    def __init__(self, rows: int, cols: int, win_w: int, win_h: int) -> None:
        self.rows = rows
        self.cols = cols
        self.win_w = win_w
        self.win_h = win_h
        self.count = rows * cols

        xs = np.arange(cols, dtype=np.float32) * CELL_W
        ys = np.arange(rows, dtype=np.float32) * CELL_H
        grid_x, grid_y = np.meshgrid(xs, ys)
        self.target_x = grid_x.ravel()
        self.target_y = grid_y.ravel()
        self.reset()

    def reset(self) -> None:
        rng = np.random.default_rng()
        self.start_x = rng.uniform(0, self.win_w, size=self.count).astype(np.float32)
        self.start_y = rng.uniform(0, self.win_h, size=self.count).astype(np.float32)
        self.swirl_amp = rng.uniform(-110.0, 110.0, size=self.count).astype(np.float32)
        self.swirl_phase = rng.uniform(0, 2 * math.pi, size=self.count).astype(np.float32)
        self.delay = rng.uniform(0.0, 0.35, size=self.count).astype(np.float32)
        self.rand_chars = rng.integers(1, len(ASCII_CHARS), size=self.count, dtype=np.int32)

    def draw(
        self,
        surface: pygame.Surface,
        glyphs: GlyphCache,
        frame_data: tuple[list[int], list[int]],
        elapsed: float,
        color_mode: int,
    ) -> bool:
        if elapsed >= CONVERGE_DURATION:
            return True

        packed_keys, idx_flat = frame_data
        span = max(0.2, CONVERGE_DURATION - 0.35)
        t = np.clip((elapsed - self.delay) / span, 0.0, 1.0)
        ease = 1.0 - (1.0 - t) ** 3

        swirl = np.sin(ease * math.pi) * (1.0 - ease) * self.swirl_amp
        cur_x = (self.start_x + (self.target_x - self.start_x) * ease + swirl * np.cos(self.swirl_phase)).astype(np.int32).tolist()
        cur_y = (self.start_y + (self.target_y - self.start_y) * ease + swirl * np.sin(self.swirl_phase)).astype(np.int32).tolist()

        use_target = (t > 0.42).tolist()
        rand_list = self.rand_chars.tolist()
        tc_cache = glyphs.tc_cache
        render_tc = glyphs.render_tc

        if color_mode == 0:
            blits = []
            for x, y, ut, k, rc in zip(cur_x, cur_y, use_target, packed_keys, rand_list):
                if ut:
                    if k >= 4096:
                        blits.append((tc_cache[k] or render_tc(k), (x, y)))
                else:
                    rk = (rc << 12) | 0xEEE
                    blits.append((tc_cache[rk] or render_tc(rk), (x, y)))
        else:
            theme = glyphs.mono_cache[color_mode - 1]
            blits = [
                (theme[c if ut else rc], (x, y))
                for x, y, ut, c, rc in zip(cur_x, cur_y, use_target, idx_flat, rand_list)
                if (c if ut else rc) > 0
            ]
        surface.blits(blits, doreturn=False)
        return False


def draw_ascii_frame(
    surface: pygame.Surface,
    glyphs: GlyphCache,
    frame_data: tuple[list[int], list[int]],
    pos_flat: list[tuple[int, int]],
    color_mode: int,
) -> None:
    """Ultra-fast O(1) ASCII frame renderer using precomputed positions."""
    packed_keys, idx_flat = frame_data
    if color_mode == 0:
        tc_cache = glyphs.tc_cache
        render_tc = glyphs.render_tc
        blits = [
            (tc_cache[k] or render_tc(k), pos)
            for k, pos in zip(packed_keys, pos_flat)
            if k >= 4096
        ]
    else:
        theme = glyphs.mono_cache[color_mode - 1]
        blits = [
            (theme[c], pos)
            for c, pos in zip(idx_flat, pos_flat)
            if c > 0
        ]
    surface.blits(blits, doreturn=False)


class BackgroundAudio:
    """Extracts and plays video audio in the background so startup is instant."""

    def __init__(self, media_path: Path) -> None:
        self.media_path = media_path
        self.temp_audio: Path | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def _worker(self) -> None:
        if self.media_path.suffix.lower() in VIDEO_EXTENSIONS:
            try:
                import imageio_ffmpeg

                ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
                tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
                tmp_path = Path(tmp.name)
                tmp.close()

                cmd = [
                    ffmpeg_exe,
                    "-y",
                    "-i",
                    str(self.media_path),
                    "-vn",
                    "-acodec",
                    "pcm_s16le",
                    "-ar",
                    "44100",
                    "-ac",
                    "2",
                    str(tmp_path),
                ]
                res = subprocess.run(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=45,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if not self._stop.is_set() and res.returncode == 0 and tmp_path.stat().st_size > 1024:
                    self.temp_audio = tmp_path
                    pygame.mixer.init(frequency=44100)
                    pygame.mixer.music.load(str(tmp_path))
                    pygame.mixer.music.play(-1)
                    return
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass

        if self._stop.is_set():
            return

        folder = self.media_path.parent
        for name in ("music.mp3", "audio.mp3", "music.wav", "audio.wav", "music.ogg"):
            audio_path = folder / name
            if audio_path.is_file():
                try:
                    pygame.mixer.init()
                    pygame.mixer.music.load(str(audio_path))
                    pygame.mixer.music.play(-1)
                except Exception:
                    pass
                return

    def cleanup(self) -> None:
        self._stop.set()
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()
            pygame.mixer.quit()
        if self.temp_audio is not None:
            self.temp_audio.unlink(missing_ok=True)


def get_export_path(media_path: Path, suffix: str) -> Path:
    """Return a non-clobbering path inside ./exports/."""
    export_dir = Path(__file__).resolve().parent / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    stem = media_path.stem
    candidate = export_dir / f"{stem}_ascii{suffix}"
    counter = 1
    while candidate.exists():
        candidate = export_dir / f"{stem}_ascii_{counter}{suffix}"
        counter += 1
    return candidate


def export_png(
    media_path: Path,
    glyphs: GlyphCache,
    frame_data: tuple[list[int], list[int]],
    pos_flat: list[tuple[int, int]],
    color_mode: int,
    win_w: int,
    win_h: int,
) -> Path:
    """Render the current ASCII frame cleanly (no HUD) and save as PNG."""
    surf = pygame.Surface((win_w, win_h))
    surf.fill(BG_COLOR)
    draw_ascii_frame(surf, glyphs, frame_data, pos_flat, color_mode)
    out_path = get_export_path(media_path, ".png")
    pygame.image.save(surf, str(out_path))
    return out_path


def export_mp4(
    media_path: Path,
    cols: int,
    rows: int,
    fps: float,
    glyphs: GlyphCache,
    pos_flat: list[tuple[int, int]],
    color_mode: int,
    win_w: int,
    win_h: int,
    gif_frames: list[tuple[list[int], list[int]]],
    first_frame: tuple[list[int], list[int]],
    screen: pygame.Surface | None = None,
    hud_font: pygame.font.Font | None = None,
) -> Path:
    """Export the ASCII particle intro + full photo/video as an MP4 file (with audio if video)."""
    import imageio_ffmpeg

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    out_path = get_export_path(media_path, ".mp4")
    ext = media_path.suffix.lower()
    is_video = ext not in IMAGE_EXTENSIONS and ext != ".gif"
    out_fps = fps if is_video else 30.0

    cmd = [
        ffmpeg_exe,
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{win_w}x{win_h}",
        "-r",
        f"{out_fps:.3f}",
        "-i",
        "-",
    ]
    if is_video:
        cmd.extend(["-i", str(media_path), "-map", "0:v:0", "-map", "1:a:0?"])

    cmd.extend([
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-vf",
        "pad=ceil(iw/2)*2:ceil(ih/2)*2",
        "-crf",
        "18",
        "-preset",
        "fast",
        "-shortest",
        str(out_path),
    ])

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )

    offscreen = pygame.Surface((win_w, win_h))
    exp_particles = ParticleSystem(rows, cols, win_w, win_h)
    intro_frames = max(1, int(CONVERGE_DURATION * out_fps))

    def write_surface(s: pygame.Surface, progress_text: str) -> None:
        if proc.stdin is not None:
            proc.stdin.write(pygame.image.tobytes(s, "RGB"))
        if screen is not None and hud_font is not None:
            pygame.event.pump()
            screen.blit(s, (0, 0))
            msg = hud_font.render(progress_text, True, (240, 240, 245))
            screen.blit(msg, (12, win_h - 24))
            pygame.display.flip()

    try:
        # 1. Render particle convergence intro
        for i in range(intro_frames):
            t_sec = i / out_fps
            offscreen.fill(BG_COLOR)
            exp_particles.draw(offscreen, glyphs, first_frame, t_sec, color_mode)
            write_surface(offscreen, f"Exporting MP4... Intro {int((i + 1) / intro_frames * 100)}%")

        # 2. Render main photo / GIF / video
        if is_video:
            cap = cv2.VideoCapture(str(media_path))
            total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            idx = 0
            while True:
                ret, bgr = cap.read()
                if not ret or bgr is None:
                    break
                fdata = enhance_and_convert(bgr, cols, rows)
                offscreen.fill(BG_COLOR)
                draw_ascii_frame(offscreen, glyphs, fdata, pos_flat, color_mode)
                idx += 1
                pct = f"{int(idx / total * 100)}%" if total > 0 else f"frame {idx}"
                write_surface(offscreen, f"Exporting MP4... {pct}")
            cap.release()
        elif len(gif_frames) > 1:
            loops = max(2, int((4.0 * out_fps) / len(gif_frames)) + 1)
            for _ in range(loops):
                for gf in gif_frames:
                    offscreen.fill(BG_COLOR)
                    draw_ascii_frame(offscreen, glyphs, gf, pos_flat, color_mode)
                    write_surface(offscreen, "Exporting GIF to MP4...")
        else:
            hold_frames = int(3.2 * out_fps)
            offscreen.fill(BG_COLOR)
            draw_ascii_frame(offscreen, glyphs, first_frame, pos_flat, color_mode)
            for i in range(hold_frames):
                write_surface(offscreen, f"Exporting MP4... {int((i + 1) / hold_frames * 100)}%")
    finally:
        if proc.stdin is not None:
            proc.stdin.close()
        proc.wait()

    if proc.returncode != 0:
        raise RuntimeError("ffmpeg failed while exporting MP4")
    return out_path


def main() -> None:
    cli_arg = sys.argv[1] if len(sys.argv) > 1 else None
    media_path = pick_media_file(cli_arg)
    if media_path is None:
        return

    ext = media_path.suffix.lower()
    streamer: VideoStreamer | None = None
    gif_frames: list[tuple[list[int], list[int]]] = []
    gif_idx = 0

    if ext in IMAGE_EXTENSIONS or ext == ".gif":
        raw_bgrs, fps = load_image_universal(media_path)
        h, w = raw_bgrs[0].shape[:2]
        rows = max(1, int((h / w) * COLS * (BASE_CELL_W / BASE_CELL_H)))
        cols = COLS
        gif_frames = [enhance_and_convert(f, cols, rows) for f in raw_bgrs]
        cur_frame = gif_frames[0]
    else:
        streamer = VideoStreamer(media_path, COLS)
        rows = streamer.rows
        cols = streamer.cols
        cur_frame = streamer.first_frame
        fps = streamer.fps

    os.environ.setdefault("SDL_VIDEO_CENTERED", "1")
    pygame.init()

    info = pygame.display.Info()
    max_w = int(info.current_w * 0.90) if info.current_w > 0 else 1600
    max_h = int(info.current_h * 0.88) if info.current_h > 0 else 900
    scale = min(1.0, max_w / (cols * BASE_CELL_W), max_h / (rows * BASE_CELL_H))

    global CELL_W, CELL_H, FONT_SIZE
    CELL_W = max(4, int(BASE_CELL_W * scale))
    CELL_H = max(7, int(BASE_CELL_H * scale))
    FONT_SIZE = max(7, int(BASE_FONT_SIZE * scale))

    win_w = cols * CELL_W
    win_h = rows * CELL_H
    pos_flat = [(c * CELL_W, r * CELL_H) for r in range(rows) for c in range(cols)]

    screen = pygame.display.set_mode((win_w, win_h))
    pygame.display.set_caption(f"Her Eyes — {media_path.name}")
    clock = pygame.time.Clock()

    font = pygame.font.SysFont("consolas", FONT_SIZE, bold=True)
    hud_font = pygame.font.SysFont("consolas", 13)
    glyphs = GlyphCache(font)
    particles = ParticleSystem(rows, cols, win_w, win_h)
    audio = BackgroundAudio(media_path)

    start_ticks = pygame.time.get_ticks()
    frame_accum = 0.0
    paused = False
    fullscreen = False
    color_mode = 0
    show_hud_until = 5.0
    hud_message = ""
    running = True

    try:
        while running:
            dt = clock.tick(120) / 1000.0
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_ESCAPE, pygame.K_q):
                        running = False
                    elif event.key == pygame.K_r:
                        particles.reset()
                        start_ticks = pygame.time.get_ticks()
                    elif event.key == pygame.K_s:
                        saved = export_png(media_path, glyphs, cur_frame, pos_flat, color_mode, win_w, win_h)
                        hud_message = f"Saved PNG: exports/{saved.name}"
                        show_hud_until = (pygame.time.get_ticks() - start_ticks) / 1000.0 + 4.0
                    elif event.key == pygame.K_d:
                        was_paused = paused
                        paused = True
                        if pygame.mixer.get_init():
                            pygame.mixer.music.pause()
                        try:
                            saved = export_mp4(
                                media_path,
                                cols,
                                rows,
                                fps,
                                glyphs,
                                pos_flat,
                                color_mode,
                                win_w,
                                win_h,
                                gif_frames,
                                cur_frame,
                                screen=screen,
                                hud_font=hud_font,
                            )
                            hud_message = f"Saved MP4: exports/{saved.name}"
                        except Exception as exc:
                            hud_message = f"Export failed: {exc}"
                        paused = was_paused
                        if not paused and pygame.mixer.get_init():
                            pygame.mixer.music.unpause()
                        show_hud_until = (pygame.time.get_ticks() - start_ticks) / 1000.0 + 4.5
                    elif event.key == pygame.K_SPACE:
                        paused = not paused
                        if pygame.mixer.get_init():
                            if paused:
                                pygame.mixer.music.pause()
                            else:
                                pygame.mixer.music.unpause()
                    elif event.key == pygame.K_c:
                        color_mode = (color_mode + 1) % len(COLOR_MODES)
                        hud_message = ""
                        show_hud_until = (pygame.time.get_ticks() - start_ticks) / 1000.0 + 2.5
                    elif event.key in (pygame.K_f, pygame.K_F11):
                        fullscreen = not fullscreen
                        flags = pygame.FULLSCREEN if fullscreen else 0
                        screen = pygame.display.set_mode((win_w, win_h), flags)
                    elif event.key == pygame.K_RIGHT and streamer is not None:
                        streamer.seek_relative(5.0)
                    elif event.key == pygame.K_LEFT and streamer is not None:
                        streamer.seek_relative(-5.0)
                    elif event.key == pygame.K_h:
                        hud_message = ""
                        show_hud_until = (pygame.time.get_ticks() - start_ticks) / 1000.0 + 4.0

            elapsed = (pygame.time.get_ticks() - start_ticks) / 1000.0
            screen.fill(BG_COLOR)

            converged = particles.draw(screen, glyphs, cur_frame, elapsed, color_mode)
            if converged:
                draw_ascii_frame(screen, glyphs, cur_frame, pos_flat, color_mode)

                if not paused:
                    if streamer is not None:
                        frame_accum += dt
                        frame_time = 1.0 / fps
                        steps = int(frame_accum // frame_time)
                        if steps > 0:
                            frame_accum -= steps * frame_time
                            nxt = streamer.pop_frames(steps)
                            if nxt is not None:
                                cur_frame = nxt
                    elif len(gif_frames) > 1:
                        frame_accum += dt
                        frame_time = 1.0 / fps
                        steps = int(frame_accum // frame_time)
                        if steps > 0:
                            frame_accum -= steps * frame_time
                            gif_idx = (gif_idx + steps) % len(gif_frames)
                            cur_frame = gif_frames[gif_idx]

            if elapsed < show_hud_until:
                mode_name = COLOR_MODES[color_mode]
                hint = hud_message or (
                    f"[{mode_name}]  S: Save PNG  |  D: Download MP4  |  C: Color  |  R: Replay  |  Esc: Quit"
                )
                hud_surf = hud_font.render(hint, True, (175, 175, 185))
                screen.blit(hud_surf, (12, win_h - 22))

            pygame.display.flip()
    finally:
        if streamer is not None:
            streamer.close()
        audio.cleanup()
        pygame.quit()


if __name__ == "__main__":
    main()
