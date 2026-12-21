from tempfile import TemporaryDirectory
from unittest.mock import patch
from datetime import datetime
from cleaner import Image, ImageCms, Path, process, encode, tk, main

with TemporaryDirectory(dir=".") as folder, patch("cleaner.datetime") as clock:
    clock.now.return_value = datetime(2026, 12, 15, 10, 20, 30)
    for fmt in ["PNG", "WEBP", "HEIF", "JPEG"]:
        path = Path(folder) / ("тест." + fmt.lower())
        im = Image.new("RGBA" if fmt == "PNG" else "RGB", (64, 32))
        ex = Image.Exif()
        ex[271] = "secret"
        im.save(path, fmt, exif=ex.tobytes(), progressive=True)
        raw = path.read_bytes()
        out, mode, _, _ = process(path, quality=89)
        assert mode.endswith("89") and raw == path.read_bytes()
        assert b"secret" not in out.read_bytes()
        with Image.open(out) as result:
            assert result.format == "JPEG" and not result.applist and result.size == im.size
            if fmt == "PNG":
                assert result.getpixel((0,0)) == (255,255,255)
        second = process(path)[0]
        assert second != out and out.exists()
        if fmt == "PNG":
            assert out.name == "IMG_20261215_102030_clean.jpg"
            assert second.name == "IMG_20261215_102030_1_clean.jpg"
        print(fmt, "OK")
    ex[274] = 6
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    im.save(path, "JPEG", exif=ex.tobytes(), icc_profile=profile)
    with Image.open(process(path)[0]) as result:
        assert result.size == (32,64) and not result.applist
    pic = Image.effect_noise((400,400), 60).convert("RGB")
    target = len(encode(pic, 0, 83)[0])
    assert len(encode(pic, target)[0]) == target
    print("ICC, orientation, size, filenames OK")

def check_gui(root):
    root.withdraw()
    panel, = root.winfo_children()
    auto = next(w for w in panel.winfo_children() if w.winfo_class() == "TCheckbutton")
    manual = next(w for w in panel.winfo_children() if w.winfo_class() == "TFrame")
    slider = next(w for w in manual.winfo_children() if isinstance(w, tk.Scale))
    assert not manual.winfo_manager()
    auto.invoke()
    assert manual.winfo_manager() == "pack"
    slider.set(83)
    auto.invoke()
    assert not manual.winfo_manager()
    auto.invoke()
    assert slider.get() == 83 and manual.winfo_manager() == "pack"
    root.update_idletasks()
    root.destroy()

tk.Tk.mainloop = check_gui
main()
print("GUI OK")
