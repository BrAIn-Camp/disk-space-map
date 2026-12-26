"""Scan a drive and write disk-data.js, then open disk-usage.html to explore it.

Usage:  python scan_disk.py [DRIVE] [OUT_DIR] [--duplicates] [--inspect]
    e.g. python scan_disk.py D: --duplicates --inspect
"""
import argparse
import heapq
import json
import math
import os
import pathlib
import shutil
import sys
import time
import webbrowser

from duplicates import DuplicateFinder
from insights import Insights

FILE_ATTRIBUTE_DIRECTORY = 0x10
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
FILE_ATTRIBUTE_OFFLINE = 0x1000
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x400000  # cloud-only placeholder (OneDrive etc.)
LINK_TAGS = {0xA0000003, 0xA000000C}  # junctions and symlinks: following them double counts

KEEP = 25 * 1024**2  # folders/files smaller than this fold into "(smaller items)"
TOP_FILES = 300

stats = dict(files=0, dirs=0, cloud_files=0, cloud_bytes=0, links_skipped=0, bytes=0)
denied = []
exts = {}
biggest = []
last_report = time.time()


def clean(path):
    return path[4:] if path.startswith("\\\\?\\") else path


def report(path):
    global last_report
    now = time.time()
    if now - last_report >= 3:
        last_report = now
        print(f"{stats['dirs']:>9,} folders {stats['files']:>11,} files "
              f"{stats['bytes'] / 1024**3:8.1f} GB  {clean(path)[:90]}", flush=True)


def record_file(entry, info, node, kids, finder, insights=None, folder=None):
    size = info.st_size
    stats["files"] += 1
    stats["bytes"] += size
    node["s"] += size
    node["f"] += 1
    ext = os.path.splitext(entry.name)[1].lower() or "(no extension)"
    tally = exts.get(ext)
    if tally is None:
        exts[ext] = [size, 1]
    else:
        tally[0] += size
        tally[1] += 1
    if size >= KEEP:
        kids.append({"n": entry.name, "s": size, "f": 1, "k": 1})
    if len(biggest) < TOP_FILES:
        heapq.heappush(biggest, (size, entry.path))
    elif size > biggest[0][0]:
        heapq.heapreplace(biggest, (size, entry.path))
    if finder is not None:
        finder.add(entry.path, info)
    if insights is not None:
        insights.file(folder, entry.path, entry.name, ext, info)


def scan(path, name, finder=None, insights=None):
    stats["dirs"] += 1
    report(path)
    node = {"n": name, "s": 0, "f": 0}
    kids = []
    rest = rest_f = 0
    try:
        entries = os.scandir(path)
    except OSError:
        denied.append(path)
        node["d"] = 1
        return node
    folder = insights.open_dir() if insights is not None else None
    try:
        with entries:
            for e in entries:
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                attrs = st.st_file_attributes
                if attrs & FILE_ATTRIBUTE_DIRECTORY:
                    if attrs & FILE_ATTRIBUTE_REPARSE_POINT:
                        try:
                            tag = os.lstat(e.path).st_reparse_tag
                        except OSError:
                            tag = 0xA0000003
                        if tag in LINK_TAGS:
                            stats["links_skipped"] += 1
                            continue
                    child = scan(e.path, e.name, finder, insights)
                    if insights is not None:
                        insights.subdir(folder, e.name, e.path, child)
                    node["s"] += child["s"]
                    node["f"] += child["f"]
                    if child["s"] >= KEEP:
                        kids.append(child)
                    else:
                        rest += child["s"]
                        rest_f += child["f"]
                    continue

                size = st.st_size
                if attrs & (FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS | FILE_ATTRIBUTE_OFFLINE):
                    stats["cloud_files"] += 1
                    stats["cloud_bytes"] += size
                    continue
                record_file(e, st, node, kids, finder, insights, folder)
                if size < KEEP:
                    rest += size
                    rest_f += 1
    except OSError:
        denied.append(path)

    if insights is not None:
        insights.close_dir(folder, path, kids)
    if kids:
        if rest:
            kids.append({"n": "(smaller items)", "s": rest, "f": rest_f, "o": 1})
        kids.sort(key=lambda k: k["s"], reverse=True)
        node["c"] = kids
    return node


def minimum_megabytes(value):
    try:
        number = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Enter a nonnegative number of MiB") from None
    if not math.isfinite(number) or number < 0 or number > sys.maxsize / 1024**2:
        raise argparse.ArgumentTypeError("Enter a finite, nonnegative number of MiB within the supported size range")
    return number


def parse_args(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description="Read-only Windows disk map and optional duplicate report")
    parser.add_argument("drive", nargs="?", default=os.environ.get("SystemDrive", "C:"))
    parser.add_argument("out_dir", nargs="?", default=here)
    parser.add_argument("--duplicates", action="store_true", help="Read candidate contents to find identical files")
    parser.add_argument("--dupe-min-mb", type=minimum_megabytes, default=1.0,
                        help="Minimum duplicate size in MiB (default: 1; 0 includes all nonempty files)")
    parser.add_argument("--inspect", action="store_true",
                        help="Read zip directories and small samples to verify extracted archives and estimate compression")
    parser.add_argument("--no-open", action="store_true", help="Write the report without opening the browser")
    args = parser.parse_args(argv)
    drive = args.drive.rstrip("\\/").rstrip(":")
    if len(drive) != 1 or drive.upper() not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        parser.error("drive must be a drive letter such as C: or D:")
    args.drive = drive.upper() + ":"
    if not os.path.isdir(args.out_dir):
        parser.error("output directory must already exist")
    return args


def write_report(data, out_dir, open_page):
    out = os.path.join(out_dir, "disk-data.js")
    with open(out, "w", encoding="utf-8") as handle:
        handle.write("window.DISK_DATA = ")
        json.dump(data, handle, separators=(",", ":"))
        handle.write(";\n")
    print(f"Done in {data['seconds']}s: {stats['files']:,} files, "
          f"{stats['bytes'] / 1024**3:.1f} GB readable, {len(denied):,} folders denied -> {out}", flush=True)
    if data["duplicates"] is not None:
        result = data["duplicates"]
        print(f"Duplicates: {len(result['groups']):,} groups, "
              f"{result['potential_savings'] / 1024**3:.2f} GiB potential extra space; "
              f"{result['skipped_files']:,} changed/unreadable files skipped", flush=True)
    page = os.path.join(out_dir, "disk-usage.html")
    if open_page and os.path.exists(page):
        webbrowser.open(pathlib.Path(page).as_uri())


def main():
    sys.setrecursionlimit(20000)
    # Progress lines include paths that a legacy console code page may not be able to encode.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = parse_args()
    drive = args.drive
    finder = DuplicateFinder(int(args.dupe_min_mb * 1024**2)) if args.duplicates else None
    insights = Insights()
    started = time.time()
    print(f"Scanning {drive}\\ ...", flush=True)
    root = scan("\\\\?\\" + drive + "\\", drive, finder, insights)
    usage = shutil.disk_usage(drive + "\\")
    duplicate_data = None
    if finder is not None:
        print("Checking duplicate candidates (read-only; Ctrl+C to cancel) ...", flush=True)
        duplicate_data = finder.finish()
    if args.inspect:
        print("Inspecting zip directories and compression samples (read-only) ...", flush=True)
    insight_data = insights.finish(args.inspect)

    # Space Windows reports as used but we could not see (no admin rights:
    # restore points, other users' folders, system metadata). Hard links in
    # C:\Windows can push the scanned total above "used", hence the guard.
    hidden = usage.used - root["s"]
    if hidden > KEEP:
        root.setdefault("c", []).append(
            {"n": "(unreadable without admin: system / restore points)", "s": hidden, "f": 0, "u": 1})
        root["c"].sort(key=lambda k: k["s"], reverse=True)
        root["s"] += hidden

    data = {
        "drive": drive,
        "scanned_at": time.strftime("%Y-%m-%d %H:%M"),
        "seconds": round(time.time() - started),
        "total": usage.total,
        "used": usage.used,
        "free": usage.free,
        "stats": stats,
        "denied_count": len(denied),
        "denied": [clean(p) for p in denied[:300]],
        "exts": sorted(([k, v[0], v[1]] for k, v in exts.items()), key=lambda x: -x[1])[:40],
        "biggest": [[clean(p), s] for s, p in sorted(biggest, reverse=True)],
        "tree": root,
        "duplicates": duplicate_data,
        "insights": insight_data,
    }
    write_report(data, args.out_dir, not args.no_open)


if __name__ == "__main__":
    main()
