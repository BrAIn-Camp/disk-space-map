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

A simpler version in one script. It scans whole drives and saves the map as a page you can reopen without rescanning.
Needs [Python 3.8+](https://www.python.org/downloads/), and an internet connection to draw the map.

```
python scan_disk.py        # your Windows drive
python scan_disk.py D:     # another drive
```

The map it saves (`disk-map-C.html`) contains your folder and file names, so think before sharing it. These files are
in `.gitignore`. Its last exe is in [v1.0.0](https://github.com/BrAIn-Camp/disk-space-map/releases/tag/v1.0.0).

## Project status

This is a small hobby project, and it does what it set out to do. No new features are planned, and replies may be slow.
Bug reports and pull requests are still welcome. For security problems, see [SECURITY.md](.github/SECURITY.md).

## Notes

- Junctions and symlinks are skipped so nothing is counted twice.
- Online-only OneDrive files aren't counted, because they don't take up space on the disk.
- The app in [`csharp/`](csharp) was first written by [Rob Chambers](https://github.com/robch).

## License

[MIT](LICENSE). The libraries inside the exe have their own licenses, listed in `LICENSES.txt` with each release.
