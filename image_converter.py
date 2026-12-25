"""
Universal Image Converter Dashboard — Local Web App
Convert any photo/image (JPG, WEBP, PNG, GIF, BMP, TIFF, ICO, etc.) to PNG
or any other format with live preview and 1-click download.
"""

from __future__ import annotations

import base64
import io
import json
import socket
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import cv2
import numpy as np
from PIL import Image

SUPPORTED_FORMATS = {
    "PNG": {"ext": "png", "mime": "image/png", "pil": "PNG"},
    "JPG": {"ext": "jpg", "mime": "image/jpeg", "pil": "JPEG"},
    "WEBP": {"ext": "webp", "mime": "image/webp", "pil": "WEBP"},
    "BMP": {"ext": "bmp", "mime": "image/bmp", "pil": "BMP"},
    "TIFF": {"ext": "tiff", "mime": "image/tiff", "pil": "TIFF"},
    "GIF": {"ext": "gif", "mime": "image/gif", "pil": "GIF"},
    "ICO": {"ext": "ico", "mime": "image/x-icon", "pil": "ICO"},
    "PDF": {"ext": "pdf", "mime": "application/pdf", "pil": "PDF"},
}

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Universal Image Converter Dashboard</title>
  <style>
    :root {
      --bg: #090b10;
      --card: rgba(20, 24, 34, 0.86);
      --border: rgba(255, 255, 255, 0.10);
      --accent: #6366f1;
      --accent2: #22d3ee;
      --text: #f3f4f6;
      --muted: #9ca3af;
      --ok: #10b981;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
      background: radial-gradient(circle at 15% 15%, rgba(99, 102, 241, 0.18), transparent 40%),
                  radial-gradient(circle at 85% 80%, rgba(34, 211, 238, 0.15), transparent 45%),
                  var(--bg);
      color: var(--text);
      min-height: 100vh;
      padding: 28px 18px 48px;
    }
    .wrap { max-width: 980px; margin: 0 auto; }
    header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
      margin-bottom: 22px;
    }
    h1 {
      margin: 0;
      font-size: 1.65rem;
      background: linear-gradient(90deg, #fff, #a5b4fc, #67e8f9);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
    }
    .badge {
      font-size: 0.8rem;
      padding: 6px 12px;
      border-radius: 999px;
      background: rgba(99, 102, 241, 0.16);
      border: 1px solid rgba(99, 102, 241, 0.35);
      color: #c7d2fe;
    }
    .panel {
      background: var(--card);
      backdrop-filter: blur(14px);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 22px;
      margin-bottom: 18px;
      box-shadow: 0 20px 45px rgba(0, 0, 0, 0.45);
    }
    .dropzone {
      border: 2px dashed rgba(165, 180, 252, 0.38);
      border-radius: 14px;
      padding: 36px 20px;
      text-align: center;
      cursor: pointer;
      transition: 0.2s ease;
      background: rgba(255, 255, 255, 0.02);
    }
    .dropzone.dragover {
      border-color: var(--accent2);
      background: rgba(34, 211, 238, 0.08);
      transform: scale(1.01);
    }
    .dropzone h2 { margin: 0 0 6px; font-size: 1.15rem; }
    .dropzone p { margin: 0; color: var(--muted); font-size: 0.9rem; }
    .controls {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
      gap: 14px;
      margin-top: 18px;
      align-items: end;
    }
    label { display: block; font-size: 0.82rem; color: var(--muted); margin-bottom: 6px; }
    select, input[type="range"] {
      width: 100%;
      background: #111520;
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 10px 12px;
      font-size: 0.95rem;
    }
    .btn {
      border: none;
      border-radius: 10px;
      padding: 11px 18px;
      font-size: 0.95rem;
      font-weight: 600;
      cursor: pointer;
      color: #fff;
      background: linear-gradient(135deg, var(--accent), #4f46e5);
      transition: 0.15s ease;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
    }
    .btn:hover { filter: brightness(1.12); transform: translateY(-1px); }
    .btn:disabled { opacity: 0.45; cursor: not-allowed; transform: none; }
    .btn-dl {
      background: linear-gradient(135deg, var(--ok), #059669);
    }
    .results {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 16px;
    }
    .item {
      background: rgba(255, 255, 255, 0.03);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 14px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .thumb {
      width: 100%;
      height: 200px;
      object-fit: contain;
      background: #05070b;
      border-radius: 10px;
    }
    .meta { font-size: 0.82rem; color: var(--muted); display: flex; justify-content: space-between; }
    .title { font-weight: 600; font-size: 0.95rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .hidden { display: none; }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>Universal Image Converter</h1>
        <div style="color: var(--muted); font-size: 0.9rem;">Convert any photo to PNG, JPG, WEBP, ICO, PDF & more — 1-click download</div>
      </div>
      <div class="badge">Local & Private • Instant Convert</div>
    </header>

    <div class="panel">
      <div id="dropzone" class="dropzone">
        <h2>Drop any image(s) here or click to browse</h2>
        <p>Supports JPG, PNG, WEBP, GIF, BMP, TIFF, ICO, JFIF & more</p>
        <input id="fileInput" type="file" accept="image/*" multiple class="hidden" />
      </div>

      <div class="controls">
        <div>
          <label for="fmt">Convert To Format</label>
          <select id="fmt">
            <option value="PNG" selected>PNG (Lossless / Transparent)</option>
            <option value="JPG">JPG / JPEG</option>
            <option value="WEBP">WEBP (Small & Crisp)</option>
            <option value="ICO">ICO (Windows Icon)</option>
            <option value="BMP">BMP</option>
            <option value="TIFF">TIFF</option>
            <option value="GIF">GIF</option>
            <option value="PDF">PDF Document</option>
          </select>
        </div>

        <div>
          <label for="maxWidth">Resize Width</label>
          <select id="maxWidth">
            <option value="0" selected>Original Size</option>
            <option value="1920">1920 px (Full HD)</option>
            <option value="1280">1280 px (HD)</option>
            <option value="720">720 px (Web)</option>
            <option value="512">512 px (Icon / Avatar)</option>
          </select>
        </div>

        <div>
          <label for="quality">Quality (<span id="qVal">95</span>%)</label>
          <input id="quality" type="range" min="20" max="100" value="95" />
        </div>

        <div>
          <button id="convertBtn" class="btn" disabled>Convert Now</button>
        </div>
      </div>
    </div>

    <div id="resultsPanel" class="panel hidden">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:14px;">
        <strong id="statusText">Ready</strong>
      </div>
      <div id="results" class="results"></div>
    </div>
  </div>

  <script>
    const dropzone = document.getElementById("dropzone");
    const fileInput = document.getElementById("fileInput");
    const fmtEl = document.getElementById("fmt");
    const maxWEl = document.getElementById("maxWidth");
    const qualEl = document.getElementById("quality");
    const qVal = document.getElementById("qVal");
    const convertBtn = document.getElementById("convertBtn");
    const resultsPanel = document.getElementById("resultsPanel");
    const resultsEl = document.getElementById("results");
    const statusText = document.getElementById("statusText");

    let selectedFiles = [];

    qualEl.addEventListener("input", () => qVal.textContent = qualEl.value);
    dropzone.addEventListener("click", () => fileInput.click());
    dropzone.addEventListener("dragover", (e) => { e.preventDefault(); dropzone.classList.add("dragover"); });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
      handleFiles(e.dataTransfer.files);
    });
    fileInput.addEventListener("change", () => handleFiles(fileInput.files));

    function handleFiles(fileList) {
      selectedFiles = Array.from(fileList);
      if (selectedFiles.length > 0) {
        convertBtn.disabled = false;
        dropzone.querySelector("h2").textContent = `${selectedFiles.length} file(s) ready`;
        convertAll();
      }
    }

    convertBtn.addEventListener("click", convertAll);

    async function convertAll() {
      if (!selectedFiles.length) return;
      convertBtn.disabled = true;
      resultsPanel.classList.remove("hidden");
      resultsEl.innerHTML = "";
      statusText.textContent = `Converting ${selectedFiles.length} file(s) to ${fmtEl.value}...`;

      let done = 0;
      for (const file of selectedFiles) {
        const b64 = await toBase64(file);
        const resp = await fetch("/api/convert", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            filename: file.name,
            data: b64,
            format: fmtEl.value,
            quality: parseInt(qualEl.value, 10),
            max_width: parseInt(maxWEl.value, 10)
          })
        });
        const res = await resp.json();
        done++;
        const card = document.createElement("div");
        card.className = "item";
        if (res.error) {
          card.innerHTML = `<div class="title">${file.name}</div><div style="color:#f87171;">Error: ${res.error}</div>`;
        } else {
          const previewSrc = res.preview_url || res.download_url;
          card.innerHTML = `
            <img class="thumb" src="${previewSrc}" alt="${res.out_name}" />
            <div class="title" title="${res.out_name}">${res.out_name}</div>
            <div class="meta">
              <span>${res.width} × ${res.height}</span>
              <span>${(res.size_bytes / 1024).toFixed(1)} KB</span>
            </div>
            <a class="btn btn-dl" href="${res.download_url}" download="${res.out_name}">1-Click Download (${fmtEl.value})</a>
          `;
        }
        resultsEl.appendChild(card);
      }
      statusText.textContent = `Converted ${done} file(s) to ${fmtEl.value}`;
      convertBtn.disabled = false;
    }

    function toBase64(file) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
    }
  </script>
</body>
</html>
"""


def convert_image_bytes(
    raw_bytes: bytes,
    filename: str,
    target_format: str,
    quality: int = 95,
    max_width: int = 0,
) -> dict:
    """Convert raw image bytes into target_format and return data URLs + metadata."""
    fmt_key = target_format.upper()
    if fmt_key not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported format: {target_format}")

    info = SUPPORTED_FORMATS[fmt_key]
    try:
        im = Image.open(io.BytesIO(raw_bytes))
    except Exception:
        arr = np.frombuffer(raw_bytes, dtype=np.uint8)
        bgr = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
        if bgr is None:
            raise ValueError("Could not decode image file.")
        if bgr.ndim == 3 and bgr.shape[2] == 4:
            im = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGRA2RGBA))
        elif bgr.ndim == 3:
            im = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        else:
            im = Image.fromarray(bgr)

    if max_width > 0 and im.width > max_width:
        new_h = max(1, int(im.height * (max_width / im.width)))
        im = im.resize((max_width, new_h), Image.Resampling.LANCZOS)

    # Ensure compatible color mode for formats without alpha
    if fmt_key in {"JPG", "BMP", "PDF"} and im.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", im.size, (255, 255, 255))
        rgba = im.convert("RGBA")
        bg.paste(rgba, mask=rgba.split()[3])
        im = bg
    elif fmt_key == "ICO":
        im = im.convert("RGBA")
        if im.width > 256 or im.height > 256:
            im.thumbnail((256, 256), Image.Resampling.LANCZOS)
    elif im.mode == "P" and fmt_key != "GIF":
        im = im.convert("RGBA")

    out_buf = io.BytesIO()
    save_kwargs: dict = {}
    if fmt_key in {"JPG", "WEBP"}:
        save_kwargs["quality"] = max(20, min(100, quality))
    if fmt_key == "PNG":
        save_kwargs["optimize"] = True

    im.save(out_buf, format=info["pil"], **save_kwargs)
    out_bytes = out_buf.getvalue()

    stem = Path(filename).stem or "converted"
    out_name = f"{stem}.{info['ext']}"
    b64_out = base64.b64encode(out_bytes).decode("ascii")
    download_url = f"data:{info['mime']};base64,{b64_out}"

    # Provide PNG preview URL when target is PDF or ICO
    preview_url = download_url
    if fmt_key == "PDF":
        prev_buf = io.BytesIO()
        im.save(prev_buf, format="PNG")
        preview_url = "data:image/png;base64," + base64.b64encode(prev_buf.getvalue()).decode("ascii")

    return {
        "out_name": out_name,
        "width": im.width,
        "height": im.height,
        "size_bytes": len(out_bytes),
        "download_url": download_url,
        "preview_url": preview_url,
    }


class ConverterHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        return

    def _send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            body = HTML_PAGE.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/api/convert":
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            req = json.loads(raw.decode("utf-8"))
            data_url = req["data"]
            if "," in data_url:
                data_url = data_url.split(",", 1)[1]
            img_bytes = base64.b64decode(data_url)

            result = convert_image_bytes(
                img_bytes,
                req.get("filename", "image"),
                req.get("format", "PNG"),
                int(req.get("quality", 95)),
                int(req.get("max_width", 0)),
            )
            self._send_json(result)
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=400)


def find_free_port(start: int = 8765) -> int:
    for port in range(start, start + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return 0


def main() -> None:
    port = find_free_port()
    server = ThreadingHTTPServer(("127.0.0.1", port), ConverterHandler)
    actual_port = server.server_address[1]
    url = f"http://127.0.0.1:{actual_port}"
    print(f"Universal Image Converter Dashboard running at {url}")
    print("Close this window to stop the server.")
    threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
