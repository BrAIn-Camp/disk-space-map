"""Runs a built DiskSpaceMap.exe and checks that it behaves. Needs only Python 3.8+ on Windows.

    python tests/check_app.py path/to/DiskSpaceMap.exe [expected version]

It stops a DiskSpaceMap that is already running, and one check opens an Explorer window.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

failures = 0


def check(name, ok, detail=""):
    global failures
    failures += not ok
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""), flush=True)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def run(*args, cwd=None):
    """Runs the exe as a script would, capturing what it prints."""
    r = subprocess.run([exe, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=cwd or work, timeout=60)
    return r.stdout.decode(errors="replace").strip()


def http(method, url, body=None, headers=None):
    headers, data = dict(headers or {}), None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers, method=method), timeout=30) as r:
            return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers


def scan(path, *options, cwd=None):
    """Scans a folder from the command line and waits for it. Returns the server's address, the scan's id and its status."""
    out = run(path, "--no-open", *options, cwd=cwd)
    found = re.search(r"(http://\S+)/\?scan=(\d+)", out)
    if not found:
        raise SystemExit(f"FAIL  could not start a scan of {path}:\n{out}")
    base, scan_id = found.groups()
    deadline = time.time() + 30
    while True:
        status = json.loads(http("GET", f"{base}/api/status?scan={scan_id}")[1])
        if status["state"] != "scanning" or time.time() > deadline or path == "C:":
            return base, scan_id, status
        time.sleep(0.1)


def main():
    files = os.path.join(work, "files")
    write(os.path.join(files, "a.bin"), b"x" * 300000)
    write(os.path.join(files, "sub", "b.txt"), b"y" * 200000)
    write(os.path.join(files, "picture.svg"), b"<svg xmlns='http://www.w3.org/2000/svg'><script>1</script></svg>")
    write(os.path.join(files, "broken.heic"), b"not a photo")
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample.heic"), os.path.join(files, "photo.heic"))
    ran = os.path.join(work, "ran.txt")
    write(os.path.join(files, "tool.py"), f"open({ran!r}, 'w').close()".encode())
    write(os.path.join(work, "outside.svg"), b"<svg/>")
    subprocess.run(["cmd", "/c", "mklink", "/J", os.path.join(files, "loop"), os.path.join(files, "sub")], stdout=subprocess.DEVNULL, check=True)
    expected = sum(e.stat().st_size for d in (files, os.path.join(files, "sub")) for e in os.scandir(d) if e.is_file())

    # Command line
    version = run("--version")
    check("--version prints the version", version == expected_version if expected_version else re.match(r"\d+\.\d+\.\d+", version), version)
    result = []
    starter = threading.Thread(target=lambda: result.append(run("start", "--no-open")), daemon=True)
    starter.start()
    starter.join(30)
    check("a script that reads the output isn't left hanging", bool(result))

    # Scanning
    base, scan_id, status = scan(files, "--min-size", "0")
    q = f"?scan={scan_id}"
    check("a scan completes", status["state"] == "complete", status)
    data = json.loads(http("GET", f"{base}/api/data{q}")[1])
    check("sizes add up, and a junction isn't counted twice", data["tree"]["s"] == expected and data["stats"]["links_skipped"] == 1, f"{data['tree']['s']}, expected {expected}")

    # Pages
    for page in "/", "/preview", "/d3.min.js", "/loader.js", "/viewer.js", "/favicon.ico":
        code, body, _ = http("GET", base + page)
        check(f"{page} is built in", code == 200 and body, code)
    code, page, headers = http("GET", base + "/")
    check("the page loads nothing from the internet", not re.search(rb"<(script|link|img)[^>]*https?://", page))
    check("other sites can't embed the page", headers.get("X-Frame-Options") == "DENY")
    check("the server reports its version", json.loads(http("GET", base + "/api/ping")[1])["version"] == version)

    # Only this computer's own pages may use the server
    check("requests under another host name are refused", http("GET", base + "/api/ping", headers={"Host": "example.com"})[0] == 403)
    check("requests from other sites are refused", http("POST", base + "/api/scan", {"path": files}, {"Origin": "http://example.com"})[0] == 403)

    # Previews
    def preview(*path):
        return http("GET", f"{base}/api/file{q}&path={urllib.parse.quote(os.path.join(files, *path))}")
    code, _, headers = preview("picture.svg")
    check("a picture can be previewed, with scripts blocked", code == 200 and "sandbox" in headers.get("Content-Security-Policy", ""), code)
    code, body, headers = preview("photo.heic")
    check("an iPhone (HEIC) photo is converted to JPEG", code == 200 and headers.get("Content-Type") == "image/jpeg" and body[:2] == b"\xff\xd8", (code, body[:150]))
    code, body, _ = preview("broken.heic")
    check("a damaged photo gets a clear message", code == 400 and b"decoded" in body, (code, body[:150]))
    check("files outside the scanned folder are refused", preview("..", "outside.svg")[0] == 400)
    check("other file types are refused", preview("a.bin")[0] == 400)

    # Opening files
    http("POST", f"{base}/api/open{q}", {"path": os.path.join(files, "tool.py")})
    time.sleep(3)
    check("clicking a script doesn't run it", not os.path.exists(ran))

    # Snapshots
    name = f"check-app-{os.getpid()}.json"
    code, body, _ = http("POST", f"{base}/api/save{q}", {"name": name})
    saved = os.path.join(json.loads(body)["directory"], name)
    try:
        code, body, _ = http("POST", base + "/api/load", {"name": name})
        again = json.loads(http("GET", f"{base}/api/data?scan={json.loads(body)['id']}")[1])
        check("a snapshot opens the same as it was saved", again == data)
    finally:
        os.remove(saved)

    # Awkward folders
    deep = "\\\\?\\" + os.path.join(work, "deep") + "\\d" * 45
    write(deep + "\\file.bin", b"z" * 200000)
    base, scan_id, status = scan(os.path.join(work, "deep"), "--min-size", "0")
    check("very deeply nested folders load", http("GET", f"{base}/api/data?scan={scan_id}")[0] == 200, status)
    base, scan_id, status = scan("C:", cwd=files)
    check("'C:' means the drive, not the current folder", status["root"] == "C:\\", status["root"])
    http("POST", f"{base}/api/cancel?scan={scan_id}")
    check("stop stops it", "Stopped" in run("stop") and "not running" in run("status"))

    # Being started from some other project's folder
    project = os.path.join(work, "project")
    write(os.path.join(project, "appsettings.json"), json.dumps({"Kestrel": {"Endpoints": {"X": {"Url": "http://127.0.0.1:59123"}}}}).encode())
    out = run("start", "--no-open", cwd=project)
    check("a project's appsettings.json can't change the address", "http://127.0.0.1:" in out and "59123" not in out, out)
    try:
        os.rename(project, project + "-renamed")
        locked = ""
    except OSError as e:
        locked = str(e)
    check("the folder it was started from isn't locked", not locked, locked)


if len(sys.argv) < 2:
    sys.exit(__doc__)
expected_version = sys.argv[2] if len(sys.argv) > 2 else None
work = os.path.realpath(tempfile.mkdtemp(prefix="dsm-check-"))
# A copy on its own, so a file missing from the exe can't be picked up from the build folder.
exe = shutil.copy(sys.argv[1], os.path.join(work, "DiskSpaceMap.exe"))
try:
    run("stop")
    main()
finally:
    run("stop")
    subprocess.run(["cmd", "/c", "rmdir", os.path.join(work, "files", "loop")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    shutil.rmtree("\\\\?\\" + work, ignore_errors=True)
print(f"\n{failures} failed" if failures else "\nAll passed")
sys.exit(1 if failures else 0)
