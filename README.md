# Disk Space Map

See what is filling up your Windows drive. A quick scan, then a clickable map
in your browser, a bit like WinDirStat.

- **Treemap**: bigger block = more space. Click a block to zoom in, Backspace or **Up** to go back.
- **Largest files**: your 100 biggest files, with a button to copy each path.
- **Space by file type**: which kinds of files (.mp4, .zip, ...) use the most.
- **Ways to save space**: caches and build outputs, Windows cleanup targets, archives
   sitting next to their extracted folder, old versions side by side, data by age, and
   compression potential. Suggestions only; nothing is changed.
- **Identical files (optional)**: groups of matching files, sorted by potential extra
   space, file size, or copy count. Filter paths, page through groups, and compare
   two locations side by side, including groups with more than two copies.
- **Copies grouped by location**: add up many small duplicates by where they live,
   such as a photo folder that is also inside a cloud backup, so whole collections show
   their combined size.

## Use it

You need [Python 3](https://www.python.org/downloads/) (3.8 or newer). Nothing else to install.

1. Download this repo (**Code → Download ZIP**) and unzip it.
2. Open a terminal in the folder and run:

   ```
   python scan_disk.py
   ```

   It scans your Windows drive (usually `C:`), which takes a minute or two, then opens the map.
   To scan another drive: `python scan_disk.py D:`

3. To refresh later, run the same command again and reload the page.

Start with a normal terminal, not administrator. Protected system folders (like
System Restore points) show up as one hatched block. Administrator access can
make the scan more complete, but is not required.

## Find Identical Files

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

## Ways To Save Space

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

## Privacy

The scanner processes metadata and, when requested, file contents locally. It
writes paths, names, sizes, modification dates, duplicate groups and space-saving
findings (not file contents) to
`disk-data.js` next to the page. Each run replaces that report. That file is in
`.gitignore`, but this does not protect it from cloud sync, shared folders, or
manual sharing. Keep the tool and report in a private, nonsynced folder.

The viewer downloads D3 from a third-party CDN. That request reveals connection
metadata such as your IP address, and downloaded JavaScript can access the report
in the page. For sensitive inventories, use a reviewed local copy of D3 before
opening the viewer. `--no-open` avoids automatically loading the viewer/CDN.

## Notes

- Junctions and symlinks are skipped so nothing is counted twice.
- Online-only OneDrive files aren't counted, because they don't take up space on the disk.
- The page loads [d3](https://d3js.org) from a CDN, so it needs an internet connection.

## Tests

Run `python -m unittest discover -s tests -v`. Tests use temporary synthetic files,
not a drive scan.
