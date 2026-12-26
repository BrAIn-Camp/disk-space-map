"""Read-only duplicate detection with size, sample, and full-content filters."""

import hashlib
import os
import stat
import time
from collections import defaultdict

SAMPLE_BYTES = 64 * 1024
BLOCK_BYTES = 1024 * 1024
SKIP_ATTRIBUTES = 0x400 | 0x1000 | 0x40000 | 0x400000


def signature(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def readable_file(info):
    return stat.S_ISREG(info.st_mode) and not getattr(info, "st_file_attributes", 0) & SKIP_ATTRIBUTES


class DuplicateFinder:
    def __init__(self, min_size=1024 * 1024):
        self.min_size = max(1, min_size)
        self.by_size = defaultdict(list)
        self.identities = set()
        self.counts = dict(sampled_files=0, hashed_files=0, skipped_files=0,
                           hardlinks_skipped=0, bytes_read=0)
        self.last_report = time.monotonic()

    def add(self, path, info):
        if info.st_size < self.min_size or not readable_file(info):
            return
        if not info.st_ino:
            try:
                info = os.stat(path, follow_symlinks=False)
            except OSError:
                self.counts["skipped_files"] += 1
                return
            if info.st_size < self.min_size or not readable_file(info):
                return
        identity = (info.st_dev, info.st_ino)
        if info.st_ino and identity in self.identities:
            self.counts["hardlinks_skipped"] += 1
            return
        if info.st_ino:
            self.identities.add(identity)
        self.by_size[info.st_size].append((path, signature(info)))

    def _check(self, info, expected):
        if not readable_file(info) or signature(info) != expected:
            raise OSError("File changed during duplicate scan")

    def _read(self, handle, count):
        chunk = handle.read(count)
        self.counts["bytes_read"] += len(chunk)
        now = time.monotonic()
        if now - self.last_report >= 3:
            self.last_report = now
            print(f"Duplicate check: {self.counts['hashed_files']:,} files hashed, "
                  f"{self.counts['bytes_read'] / 1024**3:.1f} GB read", flush=True)
        return chunk

    def _digest(self, entry, sample):
        path, expected = entry
        try:
            self._check(os.stat(path, follow_symlinks=False), expected)
            digest = hashlib.sha256()
            with open(path, "rb") as handle:
                self._check(os.fstat(handle.fileno()), expected)
                if sample:
                    size = expected[2]
                    offsets = {0, max(0, (size - SAMPLE_BYTES) // 2), max(0, size - SAMPLE_BYTES)}
                    for offset in sorted(offsets):
                        handle.seek(offset)
                        digest.update(self._read(handle, SAMPLE_BYTES))
                else:
                    while True:
                        chunk = self._read(handle, BLOCK_BYTES)
                        if not chunk:
                            break
                        digest.update(chunk)
                self._check(os.fstat(handle.fileno()), expected)
            self._check(os.stat(path, follow_symlinks=False), expected)
        except OSError:
            self.counts["skipped_files"] += 1
            return None
        self.counts["sampled_files" if sample else "hashed_files"] += 1
        return digest.digest()

    def _partition(self, entries, sample):
        groups = defaultdict(list)
        for entry in entries:
            digest = self._digest(entry, sample)
            if digest is not None:
                groups[digest].append(entry)
        return [group for group in groups.values() if len(group) > 1]

    def _result(self, size, entries):
        paths = []
        for path, expected in entries:
            try:
                self._check(os.stat(path, follow_symlinks=False), expected)
            except OSError:
                self.counts["skipped_files"] += 1
                continue
            paths.append(path[4:] if path.startswith("\\\\?\\") else path)
        if len(paths) < 2:
            return None
        paths.sort(key=str.casefold)
        return dict(size=size, copies=len(paths), wasted=size * (len(paths) - 1), paths=paths)

    def finish(self):
        started = time.monotonic()
        results = []
        for size, entries in sorted(self.by_size.items(), reverse=True):
            if len(entries) < 2:
                continue
            for sampled in self._partition(entries, sample=True):
                for matched in self._partition(sampled, sample=False):
                    result = self._result(size, matched)
                    if result:
                        results.append(result)
        results.sort(key=lambda group: (-group["wasted"], -group["size"], group["paths"][0]))
        return dict(groups=results, min_size=self.min_size,
                    potential_savings=sum(group["wasted"] for group in results),
                    seconds=round(time.monotonic() - started, 1), **self.counts)