<h1 align="center"><img src="docs/logo.png" width="96" alt=""><br>Disk Space Map</h1>

<p align="center">See what's filling up your Windows PC.</p>

<p align="center">
  <a href="https://github.com/BrAIn-Camp/disk-space-map/releases/latest/download/DiskSpaceMap.exe"><img src="docs/download-button.png" width="380" alt="Download for Windows"></a>
</p>

1. **Click the button above.** The download starts right away.
2. **Open the downloaded file**, `DiskSpaceMap.exe`. If Windows says "Windows protected your PC", click **More info**, then **Run anyway**.
3. **Type `C:`** in the page that opens, and press Enter.

Windows and some browsers warn about apps they haven't seen much before, and this is a small project that isn't
code-signed. If your browser holds the download back, choose to keep it.

![A drive shown as colored blocks, with the largest folders listed beside it](docs/screenshot.png)

## What it does

- **Treemap**: bigger block = more space. Click a block to zoom in, Backspace or **Up** to go back.
- **Largest files**: your 100 biggest files.
- **Space by file type**: which kinds of files (.mp4, .zip, ...) use the most.
- **Previews**: click a photo, video, song or PDF to look at it without leaving the map.
- **Right-click** anything to show it in Explorer, open a terminal there, or copy its path.
- **Snapshots**: save a scan and open it again later.

The [Python version](#the-original-python-version) can also find identical files and suggest ways to save space.

## Tips

**To scan just one folder**, type its path instead of `C:`, such as `D:\Photos`.

**To scan with one click**, make a shortcut to the exe and add the drive after its path in the shortcut's
**Target** box, for example `C:\Tools\DiskSpaceMap.exe C:\`. Then pin the shortcut to your taskbar.

**To close it completely**, run `DiskSpaceMap.exe stop` in a terminal. Closing the browser tab leaves a small server
running in the background, which keeps your scans until you stop it or restart the computer.

**To update**, run `DiskSpaceMap.exe stop`, then replace the exe with the
[latest one](https://github.com/BrAIn-Camp/disk-space-map/releases/latest/download/DiskSpaceMap.exe). The app never checks for updates by itself;
its version is at the bottom of the page.

**For a more complete scan**, stop it, then right-click the exe and choose **Run as administrator**. Without that,
protected system folders (like System Restore points) show up as one hatched block.

Works on Windows 10 and 11, including ARM laptops on Windows 11 (through Windows' built-in
x64 emulation). It works offline.

Run `DiskSpaceMap.exe --help` for the command line options.

## Privacy

Everything stays on your computer, and the app doesn't connect to the internet. Its server only answers requests from the computer it runs on.
Snapshots and previews of iPhone (HEIC) photos are kept in `%LOCALAPPDATA%\DiskSpaceMap`. Snapshots contain your
folder and file names, so think before sharing one.

## Build it yourself

[![Build and test](https://github.com/BrAIn-Camp/disk-space-map/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/BrAIn-Camp/disk-space-map/actions/workflows/build.yml)

Needs the [.NET 10 SDK](https://dotnet.microsoft.com/download).

```
cd csharp
dotnet run -- C:\          # scan a drive or folder and open the map
dotnet run -- stop         # stop the background server
```

To make the single exe and test it (this needs Python 3.8+, stops a running Disk Space Map, and opens an Explorer window):

```
dotnet publish -r win-x64 -o ../dist
python ../tests/check_app.py ../dist/DiskSpaceMap.exe
```

GitHub Actions builds and tests every change. Pushing a version tag (`git tag v2.1.1`, then `git push origin v2.1.1`)
also publishes the exe as a new release.

## The original Python version

It scans whole drives and saves the map as a page you can reopen without rescanning. It can also find identical files
and suggest ways to save space.
Needs [Python 3.8+](https://www.python.org/downloads/), and an internet connection to draw the map.

```
python scan_disk.py        # your Windows drive
python scan_disk.py D:     # another drive
```

The map is saved as `disk-map-C.html` next to the script; use `--out FOLDER` to save it elsewhere.
Its last exe is in [v1.0.0](https://github.com/BrAIn-Camp/disk-space-map/releases/tag/v1.0.0), without the features below.

### Find identical files

Duplicate detection is opt-in because it reads file contents, unlike the normal
metadata-only disk map. To scan the whole accessible C: drive:

```powershell
python scan_disk.py C: --duplicates
```

The default minimum is **1 MiB per file**. To focus on bigger files for a faster pass:

```powershell
python scan_disk.py C: --duplicates --dupe-min-mb 25
```

To include all nonempty files, including those below 1 MiB:

```powershell
python scan_disk.py C: --duplicates --dupe-min-mb 0
```

Files with unique sizes are never opened for duplicate detection. Equal-size
candidates are checked using small samples from the beginning, middle, and end;
only matching samples proceed to full-file SHA-256 hashing. Samples alone are
never reported as proof of a match. Names and extensions need not match.

Whole-drive detection is feasible, but not instant: matching candidates must be
read completely. At 200 MiB/s, 100 GiB of full-file reads alone takes about 8.5
minutes, before directory traversal and sampling. HDDs, many small files, and
busy disks can take much longer. Including every small file also uses more memory.
Progress is printed during hashing; Ctrl+C cancels the run.

The report sorts by **potential extra space** by default: size per file multiplied
by the number of copies beyond one. Hard-linked aliases are counted once, not as
extra copies. Reparse-point files (including symbolic links), cloud-only/recall
placeholders, empty files, and inaccessible or detected-changing files are excluded.
Results cover the selected drive's accessible files at scan time, not other drives.

Above the individual list, **Copies grouped by location** adds identical files
together so that many small copies show their combined size. Choose how to group:

- **Mirrored folders** (default): copies are aligned by their shared trailing
  subfolders and file names, so `X:\Photos\2025\...` and
  `X:\Google Drive backup\Photos\2025\...` become one row for the whole tree.
- **Linked folder clusters**: mirrored folders that share any identical file are
  merged, showing every place a collection has spread to (Downloads, a backup, ...).
- **Top folders at depth**: each copy is rolled up to its folder 1-6 levels below
  the drive, for a coarse overview such as `C:\Users\name` versus `C:\Backup`.
- **Exact containing folders**: files whose copies sit in exactly the same folders.
- **File type**: identical files added up by extension.

Each row shows potential extra space, the total size of all copies, how much of
it sits in each location, and the individual identical sets inside it. Grouping
happens in the browser from the existing report, so no rescan is needed.

**Nothing is deleted or selected for deletion.** Equal contents do not mean a file
is safe to remove: applications and Windows may require separate copies. Estimates
use logical sizes, so compression, sparse files, or filesystem deduplication can
make actual recoverable storage smaller. Reports can become stale as files change.

The usual command without `--duplicates` remains metadata-only. Add `--no-open`
to generate either report without automatically opening the browser.

### Ways to save space

Every scan adds a read-only **Ways to save space** section built from names,
locations, sizes, dates and attributes (no file contents):

- **Opportunities**: one bar per kind of saving, linking to its details. They can
  overlap, so they are not added together.
- **Cleanup candidates**: well-known locations grouped by how safe they are:
  *can be rebuilt* (node_modules, bin/obj next to a project file, Unity
  `Library`, Rust/Maven `target`, virtual environments, npm/pip/NuGet/Gradle/Cargo
  caches, app and browser caches), *Windows cleanup* (temp folders, Windows Update
  downloads, `Windows.old`, Recycle Bin), *review first* (installers and disk images
  in Downloads, crash dumps, logs of 10 MB or more, virtual disks) and *managed by
  Windows* (hibernation and page files). Each lists its largest locations with the
  built-in way to clean it up.
- **Last modified, by kind of file**: a heatmap of videos, photos, documents,
  installers, build output and so on against how long ago they changed. Click a
  cell for its largest files; large old cells are good to archive elsewhere.
- **Archives next to their extracted folder**: `photos.zip` beside `photos\`.
- **Several versions side by side**: 25 MB+ siblings whose names differ only by
  version, such as SDKs, editors or installers, with the space used by all but the newest.
- **Compression**: how much is in formats that compress well versus formats that
  are already compressed, and how much NTFS compression already covers.

Any listed location has **Copy path** and **Show in map** buttons.

For a deeper look, add `--inspect`:

```powershell
python scan_disk.py C: --inspect
```

This reads (never extracts or writes) each zip's directory to count how many of
its files exist in the extracted folder with the same size, and compresses three
64 KB samples from the five largest files of each compressible type in memory to
estimate savings. NTFS compression is usually weaker than the zlib used for samples,
so estimates are an upper bound.

### Privacy of the Python version

The scanner processes metadata and, when requested, file contents locally. It
writes paths, names, sizes, modification dates, duplicate groups and space-saving
findings (not file contents) into the saved map, such as `disk-map-C.html`. Each run
replaces that drive's map. These files are in
`.gitignore`, but this does not protect them from cloud sync, shared folders, or
manual sharing. Keep the tool and report in a private, nonsynced folder.

The viewer downloads D3 from a third-party CDN. That request reveals connection
metadata such as your IP address, and downloaded JavaScript can access the report
in the page. For sensitive inventories, use a reviewed local copy of D3 before
opening the viewer. `--no-open` avoids automatically loading the viewer/CDN.

### Tests

Run `python -m unittest discover -s tests -v`. Tests use temporary synthetic files,
not a drive scan.

## Project status

This is a small hobby project, and it does what it set out to do. No new features are planned, and replies may be slow.
Bug reports and pull requests are still welcome. For security problems, see [SECURITY.md](.github/SECURITY.md).

## Notes

- Junctions and symlinks are skipped so nothing is counted twice.
- Online-only OneDrive files aren't counted, because they don't take up space on the disk.
- The app in [`csharp/`](csharp) was first written by [Rob Chambers](https://github.com/robch).

## License

[MIT](LICENSE). The libraries inside the exe have their own licenses, listed in `LICENSES.txt` with each release.
