# Disk Space Map

<img src="csharp/app.ico" width="96" align="right" alt="">

See what is filling up your Windows drive. A quick scan, then a clickable map
in your browser, a bit like WinDirStat.

- **Treemap**: bigger block = more space. Click a block to zoom in, Backspace or **Up** to go back.
- **Largest files**: your 100 biggest files.
- **Space by file type**: which kinds of files (.mp4, .zip, ...) use the most.
- **Previews**: click a photo, video, song or PDF to look at it without leaving the map.
- **Right-click** anything to show it in Explorer, open a terminal there, or copy its path.
- **Snapshots**: save a scan and open it again later.

## Download and run

1. Download **DiskSpaceMap.exe** from the [latest release](https://github.com/BrAIn-Camp/disk-space-map/releases/latest).
   There's nothing to install.
2. Double-click it. It opens in your browser.
3. Type a drive or folder, such as `C:` or `D:\Photos`, and press Enter.

Windows may say **"Windows protected your PC"** because the exe isn't code-signed.
Click **More info**, then **Run anyway**. If you'd rather not, build it yourself or use Python instead (below).

**To scan with one click**, make a shortcut to the exe and add the drive after its path in the shortcut's
**Target** box, for example `C:\Tools\DiskSpaceMap.exe C:\`. Then pin the shortcut to your taskbar.

**To close it completely**, run `DiskSpaceMap.exe stop` in a terminal. Closing the browser tab leaves a small server
running in the background, which keeps your scans until you stop it or restart the computer. Stop it before you
replace the exe with a newer one.

**For a more complete scan**, stop it, then right-click the exe and choose **Run as administrator**. Without that,
protected system folders (like System Restore points) show up as one hatched block.

Works on Windows 10 and 11, including ARM laptops on Windows 11 (through Windows' built-in
x64 emulation). Drawing the map needs an internet connection, because the page loads
[d3](https://d3js.org) from a CDN.

Run `DiskSpaceMap.exe --help` for the command line options.

## Privacy

Everything stays on your computer. The app's server only answers requests from the computer it runs on.
Snapshots and previews of iPhone (HEIC) photos are kept in `%LOCALAPPDATA%\DiskSpaceMap`. Snapshots contain your
folder and file names, so think before sharing one.

## Build it yourself

Needs the [.NET 10 SDK](https://dotnet.microsoft.com/download).

```
cd csharp
dotnet run -- C:\          # scan a drive or folder and open the map
dotnet run -- stop         # stop the background server
```

Pushing a version tag (`git tag v2.0.1`, then `git push origin v2.0.1`) makes GitHub Actions build the exe, test it
and attach it to a new release.

## The original Python version

A simpler version in one script. It scans whole drives and saves the map as a page you can reopen without rescanning.
Needs [Python 3.8+](https://www.python.org/downloads/), nothing else.

```
python scan_disk.py        # your Windows drive
python scan_disk.py D:     # another drive
```

The map it saves (`disk-map-C.html`) contains your folder and file names, so think before sharing it. These files are
in `.gitignore`. Its last exe is in [v1.0.0](https://github.com/BrAIn-Camp/disk-space-map/releases/tag/v1.0.0).

## Notes

- Junctions and symlinks are skipped so nothing is counted twice.
- Online-only OneDrive files aren't counted, because they don't take up space on the disk.
- The app in [`csharp/`](csharp) was first written by [Rob Chambers](https://github.com/robch).
