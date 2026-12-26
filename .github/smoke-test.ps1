# Runs the built exe on its own, away from its build folder, and scans a small folder with it.
param([Parameter(Mandatory)] [string] $Exe)
$ErrorActionPreference = 'Stop'

$work = Join-Path ([IO.Path]::GetTempPath()) "dsm-smoke-$PID"
$folder = Join-Path $work 'files'
New-Item -ItemType Directory "$folder/sub" -Force | Out-Null
Copy-Item $Exe "$work/DiskSpaceMap.exe"
[IO.File]::WriteAllBytes("$folder/a.bin", [byte[]]::new(300000))
[IO.File]::WriteAllBytes("$folder/sub/b.bin", [byte[]]::new(200000))
[IO.File]::WriteAllText("$folder/broken.heic", 'not a photo')

function Assert($ok, $what) { if (-not $ok) { throw "FAILED: $what" }; "ok: $what" }

try {
  $out = & "$work/DiskSpaceMap.exe" $folder --min-size 0 --no-open
  $out
  $url = $out | Where-Object { $_ -match '^http.*scan=' } | Select-Object -Last 1
  Assert $url 'the server starts and accepts a scan'
  $base, $scan = $url -split '/\?scan='

  for ($i = 0; $i -lt 60; $i++) {
    $status = Invoke-RestMethod "$base/api/status?scan=$scan"
    if ($status.state -ne 'scanning') { break }
    Start-Sleep -Milliseconds 500
  }
  Assert ($status.state -eq 'complete') "the scan completes (state: $($status.state))"
  $data = Invoke-RestMethod "$base/api/data?scan=$scan"
  Assert ($data.tree.s -eq 500011) "the sizes add up ($($data.tree.s) bytes)"

  foreach ($page in '/', '/preview', '/loader.js', '/viewer.js', '/favicon.ico') {
    Assert ((Invoke-WebRequest "$base$page" -UseBasicParsing).StatusCode -eq 200) "$page is built in"
  }

  # A clear "couldn't decode" answer means the native image library inside the exe was loaded.
  $photo = [uri]::EscapeDataString("$folder/broken.heic")
  $answer = Invoke-RestMethod "$base/api/file?scan=$scan&path=$photo" -SkipHttpErrorCheck
  Assert ($answer.error -match 'decoded') "photo conversion loads ($($answer.error))"
}
finally {
  & "$work/DiskSpaceMap.exe" stop
}
