# -*- coding: utf-8 -*-
"""Bundle a portable runtime and relative ASCII Windows launchers.

Borrowed idea: double-click open-editor.cmd starts a project-local web
editor with no hardcoded user name, skill path or machine-specific Python.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent

POWERSHELL = r'''param([switch]$NoOpen)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$log = Join-Path $root 'launcher.log'
$starter = Join-Path $root 'runtime/scripts/start_editor.py'
$session = Join-Path $root 'session/session.json'
function Probe($exe, $prefix) {
    try {
        & $exe @prefix -c "import sys;sys.exit(0 if sys.version_info >= (3,9) else 1)" *> $null
        return $LASTEXITCODE -eq 0
    } catch { return $false }
}
try {
    $chosen = $null
    $prefix = @()
    $candidates = @()
    if ($env:HAIWELL_PYTHON) {
        $candidates += @($env:HAIWELL_PYTHON)
    }
    $pyRoot = Join-Path $env:LOCALAPPDATA 'Programs/Python'
    if (Test-Path -LiteralPath $pyRoot) {
        $candidates += @(Get-ChildItem -LiteralPath $pyRoot -Directory -Filter 'Python3*' | Sort-Object Name -Descending | ForEach-Object { Join-Path $_.FullName 'python.exe' })
    }
    foreach ($candidate in $candidates) {
        if ((Test-Path -LiteralPath $candidate) -and (Probe $candidate @())) { $chosen = $candidate; break }
    }
    if (-not $chosen) {
        $py = Get-Command py -ErrorAction SilentlyContinue
        if ($py -and (Probe $py.Source @('-3'))) { $chosen = $py.Source; $prefix = @('-3') }
    }
    if (-not $chosen) {
        $python = Get-Command python -ErrorAction SilentlyContinue
        if ($python -and (Probe $python.Source @())) { $chosen = $python.Source }
    }
    if (-not $chosen) {
        $buddy = Join-Path $env:USERPROFILE '.workbuddy/binaries/python/versions'
        if (Test-Path -LiteralPath $buddy) {
            foreach ($candidate in @(Get-ChildItem -LiteralPath $buddy -Directory | Sort-Object Name -Descending | ForEach-Object { Join-Path $_.FullName 'python.exe' })) {
                if ((Test-Path -LiteralPath $candidate) -and (Probe $candidate @())) { $chosen = $candidate; break }
            }
        }
    }
    if (-not $chosen) { throw 'Python 3.9+ is required. A Store alias is not a Python interpreter.' }
    $argv = @('-X', 'utf8', $starter, '--session', $session)
    if ($NoOpen) { $argv += '--no-open' }
    # Stream to the console and APPEND to the log without holding an exclusive
    # handle. Tee-Object kept launcher.log open for the entire lifetime of a
    # foreground server, so a second double-click failed with "file is being
    # used by another process" before Python was ever started.
    & $chosen @prefix @argv 2>&1 | ForEach-Object {
        Write-Output $_
        try { $_ | Add-Content -LiteralPath $log -Encoding UTF8 } catch { }
    }
    if ($LASTEXITCODE -ne 0) { throw "Editor exited with code $LASTEXITCODE." }
} catch {
    $msg = $_.Exception.Message
    try { $msg | Add-Content -LiteralPath $log -Encoding UTF8 } catch { }
    Write-Host $msg
    exit 1
}
'''

CMD = '''@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0open-editor.ps1"
if errorlevel 1 (
  echo See launcher.log for details.
  pause
)
endlocal
'''

RUNTIME_SCRIPTS = ("start_editor.py", "svgdata_codec.py", "control_factory.py",
                   "image_symbol.py", "project_source.py", "design_plan.py",
                   "payload_audit.py", "picture_library.py", "picture_autoplace.py",
                   "hpk_design_advisor.py",
                   # follow options: project_source imports follow_factory on every
                   # compile, and control_factory dispatches cursor9 to its own
                   # adapter, so a runtime without these two cannot open a page
                   # that contains a level bar.
                   "follow_factory.py", "cursor9_factory.py")
RUNTIME_PLATFORM = ("control-map.json", "style-tokens.json", "profile.json",
                    "asset-index.json")


def add_runtime(out, session_relative="session/session.json") -> Path:
    out = Path(out).resolve()
    if out.is_relative_to(SKILL.resolve()):
        raise ValueError("create runtime bundles outside the installed skill directory")
    session = (out / session_relative).resolve()
    if not session.is_relative_to(out) or session_relative != "session/session.json" \
            or not session.is_file():
        raise ValueError("portable runtime expects project-local session/session.json")
    runtime = out / "runtime"
    if runtime.exists() or (out / "open-editor.cmd").exists() or (out / "open-editor.ps1").exists():
        raise ValueError("portable runtime/launchers already exist; use a new batch")
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    (runtime / "scripts").mkdir(parents=True)
    for name in RUNTIME_SCRIPTS:
        shutil.copy2(SKILL / "scripts" / name, runtime / "scripts" / name)
    shutil.copytree(SKILL / "assets" / "editor-kit",
                    runtime / "assets" / "editor-kit", ignore=ignore)
    shutil.copytree(SKILL / "assets" / "templates",
                    runtime / "assets" / "templates", ignore=ignore)
    # Design assets travel with the runtime so an offline project can be
    # re-reviewed with the same version of the rules that produced it.
    shutil.copytree(SKILL / "assets" / "design",
                    runtime / "assets" / "design", ignore=ignore)
    # The runtime carries only the 21 distinct templates; the 37-capture
    # regression evidence stays in the skill. Rewrite the index accordingly.
    index_path = runtime / "assets" / "templates" / "template-index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    index.pop("captures", None)
    index["note"] = "21 SHA256-distinct real templates (portable runtime copy)"
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2),
                          encoding="utf-8")
    platform = runtime / "assets" / "platform"
    platform.mkdir(parents=True)
    for name in RUNTIME_PLATFORM:
        shutil.copy2(SKILL / "assets" / "platform" / name, platform / name)
    # Picture-library indexes travel with the runtime so an offline project can
    # look up and verify original-factory pictures without the installed skill.
    shutil.copytree(SKILL / "assets" / "platform" / "picture-library",
                    runtime / "assets" / "platform" / "picture-library", ignore=ignore)
    (out / "open-editor.ps1").write_text(POWERSHELL, encoding="ascii")
    (out / "open-editor.cmd").write_text(CMD, encoding="ascii")
    return out / "open-editor.cmd"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    try:
        print(add_runtime(a.out))
    except (ValueError, OSError) as error:
        p.exit(1, str(error) + "\n")
