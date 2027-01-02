#!/usr/bin/env python3
"""Render presets on two BeatDrop renderers with fixed input and compare the frames.

    python render_compare.py --beatdrop <folder> --presets <folder or list file> --out <folder>

For every preset BeatDrop is started once per renderer with BEATDROP_FIXED_INPUT set, so
time, sound and random numbers are the same on every run, and the frames named with
--frames are saved. The two pictures of each frame are then compared pixel by pixel.
Results go to <out>/result.csv, the frames to <out>/frames and contact sheets to <out>.

Use a copy of the BeatDrop folder: the tool rewrites beatdrop.ini while a preset runs
(the original is put back afterwards). Needs Python 3.8+ and Pillow, on Windows.
"""
import argparse, csv, ctypes, os, re, shutil, sys, time
from ctypes import wintypes as W
from PIL import Image, ImageChops, ImageDraw, ImageStat

RENDERER_ARGS = {"dx9": "-dx9", "dx11": "-dx11"}
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)


class STARTUPINFO(ctypes.Structure):
    _fields_ = [("cb", W.DWORD), ("lpReserved", W.LPWSTR), ("lpDesktop", W.LPWSTR), ("lpTitle", W.LPWSTR),
                ("dwX", W.DWORD), ("dwY", W.DWORD), ("dwXSize", W.DWORD), ("dwYSize", W.DWORD),
                ("dwXCountChars", W.DWORD), ("dwYCountChars", W.DWORD), ("dwFillAttribute", W.DWORD),
                ("dwFlags", W.DWORD), ("wShowWindow", W.WORD), ("cbReserved2", W.WORD),
                ("lpReserved2", ctypes.c_void_p), ("hStdInput", W.HANDLE), ("hStdOutput", W.HANDLE), ("hStdError", W.HANDLE)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", W.HANDLE), ("hThread", W.HANDLE), ("dwProcessId", W.DWORD), ("dwThreadId", W.DWORD)]


user32.CreateDesktopW.restype = W.HANDLE
user32.CreateDesktopW.argtypes = [W.LPCWSTR, W.LPCWSTR, ctypes.c_void_p, W.DWORD, W.DWORD, ctypes.c_void_p]
user32.CloseDesktop.argtypes = [W.HANDLE]
kernel32.CreateProcessW.argtypes = [W.LPCWSTR, W.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, W.BOOL, W.DWORD,
                                    ctypes.c_void_p, W.LPCWSTR, ctypes.POINTER(STARTUPINFO), ctypes.POINTER(PROCESS_INFORMATION)]
kernel32.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
kernel32.TerminateProcess.argtypes = [W.HANDLE, W.UINT]
kernel32.CloseHandle.argtypes = [W.HANDLE]


def start(exe, arguments, folder, extra_environment, desktop):
    """Starts the program, on the named desktop if one is given, and returns its handles."""
    environment = dict(os.environ, **extra_environment)
    block = ctypes.create_unicode_buffer("".join("%s=%s\0" % item for item in environment.items()) + "\0")
    startup = STARTUPINFO()
    startup.cb = ctypes.sizeof(startup)
    if desktop:
        startup.lpDesktop = desktop
    process = PROCESS_INFORMATION()
    command = ctypes.create_unicode_buffer('"%s" %s' % (exe, arguments))
    if not kernel32.CreateProcessW(exe, command, None, None, False, 0x400, block, folder, ctypes.byref(startup), ctypes.byref(process)):
        raise ctypes.WinError(ctypes.get_last_error())
    return process


def render(args, renderer, preset, out_folder, desktop):
    """Runs one preset on one renderer; returns {frame number: file}."""
    root = args.beatdrop
    ini = os.path.join(root, "beatdrop.ini")
    raw = open(ini, "rb").read()
    encoding = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "latin-1"
    text = raw.decode(encoding)
    startup_folder = os.path.join(root, "BeatDrop Resources", "startuppreset")
    os.makedirs(startup_folder, exist_ok=True)
    shutil.copyfile(preset, os.path.join(startup_folder, "render-compare.milk"))
    changed = re.sub(r"szPresetStartup=.*", lambda m: r"szPresetStartup=BeatDrop Resources\startuppreset\render-compare.milk", text)
    changed = re.sub(r"bPresetLockOnAtStartup=\d", "bPresetLockOnAtStartup=1", changed)
    changed = re.sub(r"bNeedsShaderReprecacheAtStartup=\d", "bNeedsShaderReprecacheAtStartup=0", changed)
    os.makedirs(out_folder, exist_ok=True)
    for old in os.listdir(out_folder):
        if old.startswith("frame-"):
            os.remove(os.path.join(out_folder, old))
    wanted = {n: os.path.join(out_folder, "frame-%06d.png" % n) for n in args.frame_list}
    process = None
    try:
        open(ini, "wb").write(changed.encode(encoding))
        process = start(os.path.join(root, args.exe), RENDERER_ARGS[renderer], root,
                        {"BEATDROP_FIXED_INPUT": "1", "BEATDROP_DX11_DUMP": out_folder,
                         "BEATDROP_DX11_DUMP_FRAMES": ",".join(map(str, args.frame_list))}, desktop)
        deadline = time.time() + args.timeout
        last = wanted[max(wanted)]
        while time.time() < deadline and not os.path.exists(last):
            if kernel32.WaitForSingleObject(process.hProcess, 250) == 0:
                break  # it ended by itself
        time.sleep(0.5)  # let the last file be written completely
    finally:
        if process:
            kernel32.TerminateProcess(process.hProcess, 0)
            kernel32.WaitForSingleObject(process.hProcess, 5000)
            kernel32.CloseHandle(process.hThread)
            kernel32.CloseHandle(process.hProcess)
        open(ini, "wb").write(raw)
    return {n: f for n, f in wanted.items() if os.path.exists(f)}


def difference(a, b):
    """(average, largest) difference per colour channel, 0..255, or None when the sizes differ."""
    one, two = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    if one.size != two.size:
        return None
    delta = ImageChops.difference(one, two)
    return round(sum(ImageStat.Stat(delta).mean) / 3, 2), max(high for _, high in delta.getextrema())


def sheets(rows, args, frames_folder):
    """Contact sheets: one row per preset, one column per renderer, for the last frame."""
    width, height, per_page, frame = 320, 180, 16, max(args.frame_list)
    for page in range((len(rows) + per_page - 1) // per_page):
        part = rows[page * per_page:(page + 1) * per_page]
        sheet = Image.new("RGB", ((width + 4) * len(args.renderer_list), 22 + len(part) * (height + 16)), (0, 0, 0))
        draw = ImageDraw.Draw(sheet)
        for column, renderer in enumerate(args.renderer_list):
            draw.text((column * (width + 4) + 6, 5), "%s, frame %d" % (renderer, frame), fill=(255, 255, 0))
        for line, row in enumerate(part):
            y = 22 + line * (height + 16)
            numbers = "  ".join("f%d %s" % (n, row.get("mean%d" % n, "-")) for n in args.frame_list)
            draw.text((4, y), "%03d  %s   %s" % (row["index"], numbers, row["preset"][:70]), fill=(200, 200, 200))
            for column, renderer in enumerate(args.renderer_list):
                name = os.path.join(frames_folder, "%03d-f%d-%s.png" % (row["index"], frame, renderer))
                if os.path.exists(name):
                    picture = Image.open(name).convert("RGB")
                    picture.thumbnail((width, height))
                    sheet.paste(picture, (column * (width + 4), y + 14))
        sheet.save(os.path.join(args.out, "sheet-%d.png" % (page + 1)))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--beatdrop", required=True, help="a copy of the BeatDrop folder (with the exe and BeatDrop Resources)")
    parser.add_argument("--exe", default="BeatDrop_x64.exe")
    parser.add_argument("--presets", required=True, help="a folder of .milk files, or a text file with one preset path per line")
    parser.add_argument("--out", required=True)
    parser.add_argument("--frames", default="6,60,300", help="frame numbers to save; 60 frames are one second (default 6,60,300)")
    parser.add_argument("--renderers", default="dx9,dx11", help="two of: " + ", ".join(RENDERER_ARGS))
    parser.add_argument("--limit", type=int, default=0, help="only the first N presets")
    parser.add_argument("--timeout", type=float, default=90, help="seconds to wait for one run")
    parser.add_argument("--visible", action="store_true", help="show the windows instead of using a hidden desktop")
    args = parser.parse_args()
    args.beatdrop = os.path.abspath(args.beatdrop)
    args.out = os.path.abspath(args.out)
    args.frame_list = sorted(int(n) for n in args.frames.split(","))
    args.renderer_list = args.renderers.split(",")
    if len(args.renderer_list) != 2 or any(r not in RENDERER_ARGS for r in args.renderer_list):
        parser.error("--renderers takes two of: " + ", ".join(RENDERER_ARGS))
    if os.path.isdir(args.presets):
        presets = sorted((os.path.join(args.presets, f) for f in os.listdir(args.presets) if f.lower().endswith(".milk")), key=str.lower)
    else:
        presets = [line.strip() for line in open(args.presets, encoding="utf-8") if line.strip()]
    if args.limit:
        presets = presets[:args.limit]
    frames_folder = os.path.join(args.out, "frames")
    os.makedirs(frames_folder, exist_ok=True)
    desktop_name, desktop = None, None
    if not args.visible:
        desktop_name = "render-compare-%d" % os.getpid()
        desktop = user32.CreateDesktopW(desktop_name, None, None, 0, 0x10000000, None)
        if not desktop:
            raise ctypes.WinError(ctypes.get_last_error())
    rows = []
    try:
        for index, preset in enumerate(presets):
            row = {"index": index, "preset": os.path.basename(preset)}
            got = {}
            for renderer in args.renderer_list:
                got[renderer] = render(args, renderer, preset, os.path.join(args.out, "run-" + renderer), desktop_name)
                for n, name in got[renderer].items():
                    shutil.copyfile(name, os.path.join(frames_folder, "%03d-f%d-%s.png" % (index, n, renderer)))
            first, second = args.renderer_list
            for n in args.frame_list:
                if n in got[first] and n in got[second]:
                    result = difference(got[first][n], got[second][n])
                    if result:
                        row["mean%d" % n], row["max%d" % n] = result
                    else:
                        row["note"] = "frame sizes differ"
                else:
                    row["note"] = "frame %d missing on %s" % (n, " and ".join(r for r in args.renderer_list if n not in got[r]))
            rows.append(row)
            print("%3d/%d  %s  %s" % (index + 1, len(presets), "  ".join("f%d=%s" % (n, row.get("mean%d" % n, "-")) for n in args.frame_list), row["preset"][:60]), flush=True)
    finally:
        if desktop:
            user32.CloseDesktop(desktop)
    columns = ["index", "preset"] + [key % n for n in args.frame_list for key in ("mean%d", "max%d")] + ["note"]
    with open(os.path.join(args.out, "result.csv"), "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, columns)
        writer.writeheader()
        writer.writerows(rows)
    sheets(rows, args, frames_folder)
    last = "mean%d" % max(args.frame_list)
    worst = sorted((r for r in rows if last in r), key=lambda r: -r[last])[:10]
    print("\nLargest differences at frame %d:" % max(args.frame_list))
    for row in worst:
        print("  %6.2f  %s" % (row[last], row["preset"]))
    missing = [r["preset"] for r in rows if "note" in r]
    if missing:
        print("\nNot compared (%d): %s" % (len(missing), "; ".join(missing[:5])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
