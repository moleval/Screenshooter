"""Tests for Windows Explorer integration helper scripts."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]
INSTALLER = REPO_ROOT / "windows_context_menu" / "Install-ModernMenu.ps1"


def test_modern_menu_installer_rejects_alternate_application_root(tmp_path):
    if os.name != "nt" or shutil.which("powershell.exe") is None:
        pytest.skip("PowerShell is only available on Windows")
    msix = tmp_path / "dummy.msix"
    msix.write_bytes(b"")
    payload = tmp_path / "Payload"
    payload.mkdir()

    result = subprocess.run(
        [
            "powershell.exe", "-NoProfile", "-NonInteractive",
            "-ExecutionPolicy", "Bypass",
            "-File", str(INSTALLER),
            "-MsixPath", str(msix),
            "-PayloadDirectory", str(payload),
            "-ApplicationRoot", r"D:\Screenshooter-Alternate",
            "-WhatIf",
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    combined = result.stdout + result.stderr
    assert result.returncode != 0
    assert "ExternalLocation is fixed" in combined
