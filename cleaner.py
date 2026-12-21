# -=-=-=-=-=-=-=-=-=-
# 
# Run this file with Python to open the GUI
# 
# -=-=-=-=-=-=-=-=-=-
# 
# Python 3.12+    Main programming language
# Pillow 13.0.0    Opening, processing, and converting images to JPEG
# pillow-heif 1.9.0    Support for HEIC and HEIF, including photos from the iPhone
# Tkinter 8.6	Minimalist graphical user interface
# 
# -=-=-=-=-=-=-=-=-=-
# 
# Commands for installing the desired library:
# python -m pip install Pillow pillow-heif
# 
# -=-=-=-=-=-=-=-=-=-



from datetime import datetime
import re
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageCms, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()
FORMATS = ("JPEG", "PNG", "WEBP", "HEIF")


def strip_jpeg(data):
    """Keep coding tables and scans, including all progressive scans."""
    if not data.startswith(b"\xff\xd8"):
        raise ValueError("Invalid JPEG start")
    out = bytearray(data[:2])
    pos = 2
    while pos < len(data) and data[pos] == 255:
        while pos < len(data) and data[pos] == 255:
            pos += 1
        if pos >= len(data):
            break
        marker = data[pos]
        pos += 1
        if marker == 0xD9:
            out.extend(b"\xff\xd9")
            return bytes(out)  # Discard any trailing data
        size = int.from_bytes(data[pos:pos+2], "big")
        end = pos + size
        if size < 2 or end > len(data):
            break
        if marker in (0xC0, 0xC1, 0xC2, 0xC4, 0xDB, 0xDD, 0xDA):
            out.extend((255, marker))
            out.extend(data[pos:end])
        elif not (0xE0 <= marker <= 0xEF or marker == 0xFE):
            raise ValueError("Non-standard JPEG marker")
        pos = end
        if marker == 0xDA:
            # Skip escaped FF bytes and restart markers inside entropy data.
            match = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]").search(data, pos)
            if not match:
                break
            out.extend(data[pos:match.start()])
            pos = match.start()
    raise ValueError("Damaged JPEG structure")


def prepare_rgb(im):
    pic = ImageOps.exif_transpose(im)
    profile = pic.info.get("icc_profile")
    alpha = None
    if "A" in pic.getbands() or "transparency" in pic.info:
        alpha = pic.convert("RGBA").getchannel("A")
    if pic.mode == "LA":
        pic = pic.getchannel("L")
    elif pic.mode == "I;16":
        pic = pic.convert("I").point(lambda x: x * (1 / 257)).convert("L")
    elif pic.mode not in ("CMYK", "L", "RGB"):
        pic = pic.convert("RGB")
    if profile:
        pic = ImageCms.profileToProfile(pic, BytesIO(profile),
                                        ImageCms.createProfile("sRGB"), outputMode="RGB")
    else:
        pic = pic.convert("RGB")
    fresh = Image.new("RGB", pic.size, "white")
    fresh.paste(pic, (0, 0), alpha)
    return fresh


def encode(pic, target, quality=None):
    def trial(q):
        buf = BytesIO()
        pic.save(buf, "JPEG", quality=q, subsampling=0, optimize=True)
        return strip_jpeg(buf.getvalue())

    if quality is not None:
        if not 1 <= quality <= 100:
            raise ValueError("Quality must be between 1 and 100")
        return trial(quality), quality

    # JPEG sizes are discrete. Prefer the highest tested quality within budget.
    lo, hi = 1, 100
    best = smallest = None
    while lo <= hi:
        q = (lo + hi) // 2
        data = trial(q)
        if smallest is None or len(data) < len(smallest[0]):
            smallest = data, q
        if len(data) <= target:
            best = data, q
            lo = q + 1
        else:
            hi = q - 1
    return best or smallest


def process(path, quality=None):
    path = Path(path)
    raw = path.read_bytes()
    with Image.open(BytesIO(raw), formats=FORMATS) as im:
        if getattr(im, "is_animated", False) and im.format != "HEIF":
            raise ValueError("Choose a static image.")
        im.load()
        pic = prepare_rgb(im)
    data, q = encode(pic, len(raw), quality)
    with Image.open(BytesIO(data)) as check:
        check.load()
        if check.format != "JPEG" or check.size != pic.size or check.getexif() or check.applist:
            raise ValueError("The result check failed")
    dest = save_copy(path, data)
    return dest, f"JPG · quality {q}", len(raw), len(data)


def save_copy(path, result):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    for n in range(10000):
        suffix = f"_{n}" if n else ""
        dest = path.with_name(f"IMG_{stamp}{suffix}_clean.jpg")
        try:
            stream = dest.open("xb")
        except FileExistsError:
            continue
        try:
            with stream:
                stream.write(result)
        except OSError:
            dest.unlink(missing_ok=True)
            raise
        return dest
    raise FileExistsError("No free filename available for the result")


def main():
    root = tk.Tk()
    root.title("JPG Cleaner")
    root.resizable(False, False)
    pool = ThreadPoolExecutor(max_workers=1)
    auto = tk.BooleanVar(value=True)
    quality = tk.IntVar(value=95)
    status = tk.StringVar()

    def finish(job):
        if not job.done():
            root.after(100, finish, job)
            return
        button.state(["!disabled"])
        try:
            dest, mode, before, after = job.result()
        except Exception as error:
            status.set("The file has not been saved")
            messagebox.showerror("Processing Error", str(error))
            return
        counts = f"{before:,} → {after:,} bytes".replace(",", " ")
        status.set(f"{mode}\n{counts} ({after/before-1:+.1%})\n{dest.name}")

    def choose():
        path = filedialog.askopenfilename(filetypes=[
            ("Images", "*.png *.jpg *.jpeg *.webp *.heic *.heif"),
            ("All Files", "*.*")])
        if path:
            button.state(["disabled"])
            status.set("Processing…")
            finish(pool.submit(process, path, None if auto.get() else quality.get()))

    def toggle():
        if auto.get():
            manual.pack_forget()
        else:
            manual.pack(fill="x", before=button)

    panel = ttk.Frame(root, padding=20)
    panel.pack()
    ttk.Label(panel, text="PNG   ·   JPG   ·   WEBP   ·   HEIC", anchor="center").pack(fill="x")
    ttk.Checkbutton(panel, text="Auto · Quality based on the source file size",
                    variable=auto, command=toggle).pack(anchor="w", pady=6)
    manual = ttk.Frame(panel)
    ttk.Label(manual, text="JPG Quality").pack(anchor="w")
    slider = tk.Scale(manual, from_=1, to=100, orient="horizontal", variable=quality,
                      highlightthickness=0, length=350)
    slider.pack(fill="x")
    button = ttk.Button(panel, text="Convert to JPG without metadata",
                        command=choose, padding=10)
    button.pack(fill="x", pady=10)
    ttk.Label(panel, textvariable=status, width=48, wraplength=350,
              anchor="center", justify="center").pack()
    root.mainloop()
    pool.shutdown()


if __name__ == "__main__":
    main()

