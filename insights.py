"""Read-only space-saving insights from scan metadata, with optional sampled inspection."""

import heapq
import os
import re
import time
import zipfile
import zlib

from duplicates import readable_file

MiB = 1024 * 1024
TOP_ITEMS = 30
CELL_FILES = 15
SAMPLE_BYTES = 64 * 1024
SAMPLED_PER_TYPE = 5
ZIP_ENTRY_LIMIT = 20000
LARGE_LOG = 10 * MiB
FILE_ATTRIBUTE_SPARSE = 0x200
FILE_ATTRIBUTE_COMPRESSED = 0x800

AGE_BUCKETS = (("Last 30 days", 30), ("1-12 months", 365), ("1-2 years", 730), ("2-5 years", 1826), ("5+ years", None))
COLD_FROM = 3  # index of the first bucket counted as "not modified for 2+ years"

KIND_EXTS = {
    "Videos": "mp4 mkv mov avi wmv m4v webm mts m2ts flv mpg mpeg 3gp",
    "Photos & images": "jpg jpeg png gif bmp tif tiff heic heif webp cr2 cr3 nef arw dng orf rw2 raf psd svg ico",
    "Audio": "mp3 wav flac aac m4a ogg wma opus aiff",
    "Documents": "pdf doc docx xls xlsx ppt pptx txt rtf odt ods odp csv md epub",
    "Archives": "zip 7z rar tar gz tgz bz2 xz zst cab",
    "Installers & disk images": "msi msix msixbundle appx iso img dmg vhd vhdx avhdx vmdk vdi qcow2 wim esd",
    "Programs & libraries": "exe dll sys ocx so node",
    "Code & build output": "obj pdb lib o a class jar pyc ilk ipch pch idb tlog",
    "Data, logs & dumps": "db sqlite sqlite3 mdf ldf ndf bak json xml log etl dmp mdmp hdmp pst ost edb",
    "Games & 3D": "pak unity3d assets bundle fbx blend uasset umap ubulk vpk",
}
KINDS = list(KIND_EXTS) + ["Other"]
KIND_OF = {"." + ext: index for index, names in enumerate(KIND_EXTS.values()) for ext in names.split()}

COMPRESSIBLE = {"." + ext for ext in (
    "txt log csv tsv json xml sql md html htm js css svg bmp wav tif tiff psd dmp mdmp hdmp etl "
    "pdb obj lib ilk ipch pch idb tlog bak exe dll ttf").split()}
ALREADY_COMPRESSED = {"." + ext for ext in (
    "jpg jpeg png gif webp heic heif mp4 mkv mov avi m4v webm wmv mp3 aac m4a ogg opus flac wma zip 7z rar gz tgz "
    "bz2 xz zst cab docx xlsx pptx jar apk msi msix wim esd pdf").split()}
ARCHIVE_EXTS = {".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".zst"}
VIRTUAL_DISKS = {".vhd", ".vhdx", ".avhdx", ".vmdk", ".vdi", ".qcow2"}
DUMPS = {".dmp", ".mdmp", ".hdmp"}
LOGS = {".log", ".etl"}
DOWNLOADED = {".exe", ".msi", ".msix", ".msixbundle", ".iso", ".img", ".zip", ".7z", ".rar"}
MEMORY_FILES = {"hiberfil.sys", "pagefile.sys", "swapfile.sys"}
MARKER_SUFFIXES = ("proj", ".sln", "cargo.toml", "pom.xml", "build.gradle", "build.gradle.kts")

CATEGORIES = {
    "build": ("Build outputs and dependencies", "regenerable",
              "node_modules, bin/obj, Unity Library, Rust or Maven target, virtual environments and tool caches. "
              "Rebuilt by restoring or building the project, which takes time and may need network access."),
    "packages": ("Package manager caches", "regenerable",
                 "npm, pip, NuGet, Gradle, Maven, Cargo, Go, conda and model caches. Use each tool's own clean "
                 "command, for example npm cache clean --force, pip cache purge, dotnet nuget locals all --clear."),
    "cache": ("App and browser caches", "regenerable",
              "Clear from each app's settings while it is closed; apps rebuild what they need."),
    "temp": ("Temporary files", "windows",
             "Settings > System > Storage > Temporary files, or Storage Sense, removes these safely."),
    "update": ("Windows Update downloads", "windows",
               "Disk Cleanup > Clean up system files > Windows Update Cleanup."),
    "oldwindows": ("Previous Windows installation", "windows",
                   "Disk Cleanup > Clean up system files > Previous Windows installation(s). This removes the "
                   "option to roll back."),
    "recycle": ("Recycle Bin", "windows", "Empty the Recycle Bin after checking that nothing in it is needed."),
    "installers": ("Installers and disk images in Downloads", "review",
                   "Often unneeded after installing. Keep anything you cannot download again."),
    "dumps": ("Crash dumps", "review", "Diagnostic memory dumps, usually unneeded once a problem is solved."),
    "logs": ("Large log files", "review", "Log files of 10 MB or more. Check the app's log settings before removing."),
    "vdisks": ("Virtual disks", "review",
               "WSL, Docker, Hyper-V and VM disks grow but rarely shrink by themselves. Compact them with the "
               "tool that owns them, or remove unused distributions and images."),
    "memory": ("Hibernation and page files", "system",
               "Managed by Windows. Sizes are controlled through powercfg /h and the virtual memory settings; "
               "never delete these files directly."),
}
PACKAGE_CACHES = tuple(path.replace("/", "\\") for path in (
    "/appdata/local/npm-cache", "/appdata/roaming/npm-cache", "/appdata/local/pip/cache", "/.nuget/packages",
    "/appdata/local/nuget/v3-cache", "/.gradle/caches", "/.m2/repository", "/appdata/local/yarn/cache",
    "/appdata/local/pnpm/store", "/appdata/local/pnpm-cache", "/.cargo/registry", "/go/pkg/mod",
    "/.cache/huggingface", "/.cache/torch", "/.cache/pip", "/appdata/local/unity/cache", "/appdata/local/pub/cache",
    "/appdata/local/composer", "/.conda/pkgs", "/anaconda3/pkgs", "/miniconda3/pkgs"))
APP_CACHE_NAMES = {"cache", "cache2", "code cache", "gpucache", "cache_data", "shadercache", "grshadercache",
                   "dawncache", "dawngraphitecache", "dawnwebgpucache", "inetcache", "d3dscache", "dxcache", "glcache"}
BUILD_NAMES = {"node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".next", ".nuxt", ".parcel-cache",
               ".turbo", ".venv", "venv"}
VERSION = re.compile(r"\d+(?:\.\d+)+|(?<![a-z])v\d+")
DATE = re.compile(r"(?:19|20)\d\d[-._](?:0[1-9]|1[0-2])[-._](?:0[1-9]|[12]\d|3[01])")
COPY_SUFFIX = re.compile(r"\s*\(\d+\)$")


def clean(path):
    return path[4:] if path.startswith("\\\\?\\") else path


def archive_stem(lower_name):
    stem = lower_name
    while True:
        root, ext = os.path.splitext(stem)
        if ext not in ARCHIVE_EXTS or not root:
            return stem
        stem = root


def version_key(name):
    lower = name.lower()
    if not VERSION.search(lower) or DATE.search(lower):
        return None
    return re.sub(r"\d+", "#", lower)


def version_order(name):
    return tuple(int(part) for part in re.findall(r"\d+", name))


def project_outputs(folder_names, markers):
    outputs = set()
    if {"assets", "projectsettings"} <= folder_names:
        outputs |= {"library", "temp", "obj", "logs"}
    if any(name.endswith(("proj", ".sln")) for name in markers):
        outputs |= {"bin", "obj"}
    if "cargo.toml" in markers or "pom.xml" in markers:
        outputs.add("target")
    if "build.gradle" in markers or "build.gradle.kts" in markers:
        outputs |= {"build", ".gradle"}
    return outputs


def folder_category(parent, name, outputs):
    full = parent.rstrip("\\") + "\\" + name
    if len(parent) <= 3:
        if name in ("windows.old", "$windows.~bt", "$windows.~ws"):
            return "oldwindows"
        if name == "$recycle.bin":
            return "recycle"
    if name in ("temp", "tmp") and (parent.endswith("\\appdata\\local") or parent.endswith(":\\windows")):
        return "temp"
    if full.endswith("\\softwaredistribution\\download"):
        return "update"
    if name in ("crashdumps", "minidump", "livekernelreports"):
        return "dumps"
    if full.endswith(PACKAGE_CACHES):
        return "packages"
    if name in outputs or name in BUILD_NAMES:
        return "build"
    if name in APP_CACHE_NAMES and "\\appdata\\" in full:
        return "cache"
    return None


class Folder:
    __slots__ = ("subdirs", "archives", "markers")

    def __init__(self):
        self.subdirs = []
        self.archives = []
        self.markers = set()


class Insights:
    def __init__(self, now=None):
        self.now = time.time() if now is None else now
        self.items = []
        self.pairs = []
        self.versions = []
        self.age_bytes = [[0] * len(AGE_BUCKETS) for _ in KINDS]
        self.age_files = [[0] * len(AGE_BUCKETS) for _ in KINDS]
        self.age_top = [[[] for _ in AGE_BUCKETS] for _ in KINDS]
        self.compressible = {}
        self.already_compressed = 0
        self.ntfs_compressed = [0, 0]
        self.sparse = [0, 0]
        self.limits = [days * 86400 for _, days in AGE_BUCKETS[:-1]]

    def open_dir(self):
        return Folder()

    def subdir(self, folder, name, path, node):
        folder.subdirs.append((name, path, node["s"], node["f"]))

    def file(self, folder, path, name, ext, info):
        size = info.st_size
        attrs = getattr(info, "st_file_attributes", 0)
        if attrs & FILE_ATTRIBUTE_COMPRESSED:
            self.ntfs_compressed[0] += size
            self.ntfs_compressed[1] += 1
        if attrs & FILE_ATTRIBUTE_SPARSE:
            self.sparse[0] += size
            self.sparse[1] += 1

        age = self.now - info.st_mtime
        bucket = 0
        while bucket < len(self.limits) and age >= self.limits[bucket]:
            bucket += 1
        kind = KIND_OF.get(ext, len(KINDS) - 1)
        self.age_bytes[kind][bucket] += size
        self.age_files[kind][bucket] += 1
        top = self.age_top[kind][bucket]
        if len(top) < CELL_FILES:
            heapq.heappush(top, (size, path, info.st_mtime))
        elif size > top[0][0]:
            heapq.heapreplace(top, (size, path, info.st_mtime))

        if ext in COMPRESSIBLE:
            if not attrs & FILE_ATTRIBUTE_COMPRESSED:
                tally = self.compressible.get(ext)
                if tally is None:
                    tally = self.compressible[ext] = [0, 0, []]
                tally[0] += size
                tally[1] += 1
                if len(tally[2]) < SAMPLED_PER_TYPE:
                    heapq.heappush(tally[2], (size, path))
                elif size > tally[2][0][0]:
                    heapq.heapreplace(tally[2], (size, path))
        elif ext in ALREADY_COMPRESSED:
            self.already_compressed += size

        lower = name.lower()
        if lower.endswith(MARKER_SUFFIXES):
            folder.markers.add(lower)
        if ext in ARCHIVE_EXTS and size >= MiB:
            folder.archives.append((archive_stem(lower), path, size))

        category = None
        if ext in DUMPS:
            category = "dumps"
        elif ext in VIRTUAL_DISKS:
            category = "vdisks"
        elif ext in LOGS and size >= LARGE_LOG:
            category = "logs"
        elif lower in MEMORY_FILES:
            category = "memory"
        elif ext in DOWNLOADED and "\\downloads\\" in path.lower():
            category = "installers"
        if category:
            self.items.append((clean(path), size, 1, category))

    def close_dir(self, folder, path, kids):
        parent = clean(path).lower()
        names = {name.lower() for name, _, _, _ in folder.subdirs}
        outputs = project_outputs(names, folder.markers)
        by_name = {}
        for name, sub_path, size, files in folder.subdirs:
            lower = name.lower()
            by_name.setdefault(lower, (sub_path, size, files))
            if size:
                category = folder_category(parent, lower, outputs)
                if category:
                    self.items.append((clean(sub_path), size, files, category))

        for stem, archive_path, size in folder.archives:
            match = by_name.get(stem) or by_name.get(COPY_SUFFIX.sub("", stem))
            if match and match[1]:
                self.pairs.append(dict(_archive=archive_path, _folder=match[0], archive=clean(archive_path),
                                       archive_size=size, folder=clean(match[0]), folder_size=match[1],
                                       folder_files=match[2]))

        groups = {}
        for kid in kids:
            if kid.get("o") or kid.get("u"):
                continue
            key = version_key(kid["n"])
            if key:
                groups.setdefault(key, []).append(kid)
        for key, members in groups.items():
            if len(members) < 2:
                continue
            members.sort(key=lambda kid: version_order(kid["n"]), reverse=True)
            self.versions.append(dict(folder=clean(path), pattern=key.replace("#", "*"), newest=members[0]["n"],
                                      older_bytes=sum(kid["s"] for kid in members[1:]),
                                      items=[[kid["n"], kid["s"], 1 if kid.get("k") else 0] for kid in members]))

    def _categories(self):
        paths = {path.lower() for path, _, _, _ in self.items}
        totals = {}
        for path, size, files, category in self.items:
            probe = path.lower()
            nested = False
            while True:
                cut = probe.rfind("\\")
                if cut <= 2:
                    break
                probe = probe[:cut]
                if probe in paths:
                    nested = True
                    break
            if nested:
                continue
            entry = totals.setdefault(category, dict(bytes=0, count=0, files=0, items=[]))
            entry["bytes"] += size
            entry["count"] += 1
            entry["files"] += files
            entry["items"].append([path, size, files])
        result = []
        for category, entry in totals.items():
            label, safety, advice = CATEGORIES[category]
            entry["items"] = sorted(entry["items"], key=lambda item: -item[1])[:TOP_ITEMS]
            result.append(dict(id=category, label=label, safety=safety, advice=advice, **entry))
        result.sort(key=lambda entry: -entry["bytes"])
        return result

    @staticmethod
    def _check_zip(pair):
        try:
            if not readable_file(os.stat(pair["_archive"], follow_symlinks=False)):
                return
            with zipfile.ZipFile(pair["_archive"]) as archive:
                entries = [entry for entry in archive.infolist() if not entry.is_dir()]
        except (OSError, EOFError, ValueError, zipfile.BadZipFile, zipfile.LargeZipFile):
            return
        safe = []
        for entry in entries[:ZIP_ENTRY_LIMIT]:
            parts = entry.filename.replace("\\", "/").split("/")
            if parts and not any(part in ("", ".", "..") or ":" in part for part in parts):
                safe.append((parts, entry.file_size))
        strips = [0]
        if safe and all(len(parts) > 1 for parts, _ in safe) and len({parts[0].lower() for parts, _ in safe}) == 1:
            strips.append(1)
        best = (0, 0)
        for strip in strips:
            found = found_bytes = 0
            for parts, size in safe:
                try:
                    info = os.stat(os.path.join(pair["_folder"], *parts[strip:]), follow_symlinks=False)
                except OSError:
                    continue
                if info.st_size == size:
                    found += 1
                    found_bytes += size
            best = max(best, (found, found_bytes))
        pair.update(checked=True, entries=len(safe), matched=best[0], matched_bytes=best[1],
                    truncated=len(entries) > ZIP_ENTRY_LIMIT)

    @staticmethod
    def _sample(path):
        try:
            info = os.stat(path, follow_symlinks=False)
            if not readable_file(info):
                return None
            size = info.st_size
            raw = packed = 0
            with open(path, "rb") as handle:
                for offset in sorted({0, max(0, (size - SAMPLE_BYTES) // 2), max(0, size - SAMPLE_BYTES)}):
                    handle.seek(offset)
                    chunk = handle.read(SAMPLE_BYTES)
                    raw += len(chunk)
                    packed += len(zlib.compress(chunk, 6))
        except OSError:
            return None
        return (raw, packed) if raw else None

    def finish(self, inspect=False):
        started = time.monotonic()
        if inspect:
            for pair in self.pairs:
                if pair["_archive"].lower().endswith(".zip"):
                    self._check_zip(pair)
        pairs = sorted(self.pairs, key=lambda pair: -pair["archive_size"])
        for pair in pairs:
            del pair["_archive"], pair["_folder"]

        compression = []
        for ext, (size, files, largest) in sorted(self.compressible.items(), key=lambda item: -item[1][0])[:25]:
            ratio = estimate = None
            sampled = 0
            if inspect:
                raw = packed = 0
                for _, path in largest:
                    result = self._sample(path)
                    if result:
                        sampled += 1
                        raw += result[0]
                        packed += result[1]
                if raw:
                    ratio = round(min(1.0, packed / raw), 3)
                    estimate = int(size * (1 - ratio))
            compression.append([ext, size, files, ratio, estimate, sampled])

        versions = sorted(self.versions, key=lambda group: -group["older_bytes"])[:100]
        cell_top = [[[[clean(path), size, int(mtime)] for size, path, mtime in sorted(cell, reverse=True)]
                     for cell in row] for row in self.age_top]
        return dict(
            now=int(self.now),
            inspected=inspect,
            categories=self._categories(),
            archives=dict(pairs=pairs[:200], bytes=sum(pair["archive_size"] for pair in pairs), count=len(pairs)),
            versions=dict(groups=versions, bytes=sum(group["older_bytes"] for group in self.versions),
                          count=len(self.versions)),
            age=dict(buckets=[label for label, _ in AGE_BUCKETS], kinds=KINDS, cold_from=COLD_FROM,
                     bytes=self.age_bytes, files=self.age_files, top=cell_top),
            compression=dict(types=compression, already_bytes=self.already_compressed,
                             ntfs_compressed=self.ntfs_compressed, sparse=self.sparse,
                             estimate=sum(row[4] or 0 for row in compression) if inspect else None),
            seconds=round(time.monotonic() - started, 1),
        )
