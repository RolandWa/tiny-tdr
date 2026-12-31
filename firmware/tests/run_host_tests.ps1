<#
.SYNOPSIS
  Builds and runs the host-side unit tests of the Tiny TDR firmware (pure-C modules only).

.DESCRIPTION
  Compiles tests\test_host.c together with main\cmd_parser.c, main\awake_logic.c and
  main\pulse_calc.c using gcc (-std=c99 -Wall -Wextra -Werror), then runs the test binary.
  No ESP-IDF, no hardware. Writes only tests\build\test_host.exe (build artefact).

.PARAMETER Gcc
  Path of gcc.exe. Default: gcc from PATH, else C:\msys64\ucrt64\bin\gcc.exe (MSYS2 UCRT64,
  the compiler found on this workstation, 2026-12-31).

.EXAMPLE
  powershell -NoProfile -File "...\tiny-tdr\firmware\tests\run_host_tests.ps1"
  # expected last line: "<N> checks, 0 failed", script exit code 0

.NOTES
  Status: verified on this workstation (see firmware\README.md). Exit codes: 0 pass,
  1 compile error, 2 test failure, 3 gcc not found.
#>
param(
  [string]$Gcc = ""
)
$ErrorActionPreference = "Stop"
$fw = Split-Path -Parent $PSScriptRoot
if (-not $Gcc) {
  $cmd = Get-Command gcc -ErrorAction SilentlyContinue
  if ($cmd) { $Gcc = $cmd.Source } else { $Gcc = "C:\msys64\ucrt64\bin\gcc.exe" }
}
if (-not (Test-Path $Gcc)) { Write-Host "gcc not found: $Gcc"; exit 3 }

$build = Join-Path $PSScriptRoot "build"
New-Item -ItemType Directory -Force $build | Out-Null
$exe = Join-Path $build "test_host.exe"
$src = @(
  (Join-Path $PSScriptRoot "test_host.c"),
  (Join-Path $fw "main\cmd_parser.c"),
  (Join-Path $fw "main\awake_logic.c"),
  (Join-Path $fw "main\pulse_calc.c"),
  (Join-Path $fw "main\genmode.c")
)
# MSYS2 gcc needs its own bin directory on PATH (cc1, DLLs) - for compiler and test binary.
$env:PATH = (Split-Path -Parent $Gcc) + ";" + $env:PATH
& $Gcc -std=c99 -Wall -Wextra -Werror "-I$(Join-Path $fw 'main')" @src -o $exe
if ($LASTEXITCODE -ne 0) { Write-Host "compile failed"; exit 1 }

& $exe
if ($LASTEXITCODE -ne 0) { Write-Host "tests FAILED (exit $LASTEXITCODE)"; exit 2 }
exit 0
