"""Tests for consent-based startup integration auditing."""

import json
import threading
import time

from screenshooter import integration_startup


def _powershell_result(payload, returncode=0, stderr=""):
    class Result:
        pass
    result = Result()
    result.returncode = returncode
    result.stdout = json.dumps(payload)
    result.stderr = stderr
    return result


def test_modern_menu_status_reports_installed(monkeypatch):
    monkeypatch.setattr(integration_startup.os, "name", "nt")
    monkeypatch.setattr(
        integration_startup.subprocess, "run",
        lambda *a, **k: _powershell_result({"status": "INSTALLED", "issues": [], "package_count": 1}),
    )
    report = integration_startup.get_modern_menu_status()
    assert report["status"] == "INSTALLED"
    assert report["package_count"] == 1


def test_modern_menu_status_reports_unavailable_on_command_error(monkeypatch):
    class Result:
        returncode = 1
        stdout = ""
        stderr = "access denied"

    monkeypatch.setattr(integration_startup.os, "name", "nt")
    monkeypatch.setattr(integration_startup.subprocess, "run", lambda *a, **k: Result())
    report = integration_startup.get_modern_menu_status()
    assert report["status"] == "UNAVAILABLE"
    assert "access denied" in report["issues"][0]


def test_modern_menu_status_reports_broken_registration(monkeypatch):
    monkeypatch.setattr(integration_startup.os, "name", "nt")
    monkeypatch.setattr(
        integration_startup.subprocess, "run",
        lambda *a, **k: _powershell_result({
            "status": "BROKEN",
            "issues": ["Не найдена DLL."],
            "package_count": 1,
        }),
    )
    report = integration_startup.get_modern_menu_status()
    assert report["status"] == "BROKEN"
    assert "Не найдена DLL." in report["issues"]


def test_modern_menu_status_rejects_invalid_json(monkeypatch):
    class Result:
        returncode = 0
        stdout = "not-json"
        stderr = ""

    monkeypatch.setattr(integration_startup.os, "name", "nt")
    monkeypatch.setattr(integration_startup.subprocess, "run", lambda *a, **k: Result())
    assert integration_startup.get_modern_menu_status()["status"] == "UNAVAILABLE"


def test_startup_audit_skips_integrations_not_enabled(monkeypatch):
    class Settings:
        classic_menu_enabled = False
        modern_menu_enabled = False

    audit = integration_startup.IntegrationStartupAudit(Settings())
    monkeypatch.setattr(audit, "_audit_classic", lambda: (_ for _ in ()).throw(AssertionError()))
    monkeypatch.setattr(audit, "_audit_modern", lambda: (_ for _ in ()).throw(AssertionError()))
    audit.run()


def test_modern_menu_status_hides_powershell_console(monkeypatch):
    class Result:
        returncode = 0
        stdout = json.dumps({"status": "INSTALLED", "issues": []})
        stderr = ""

    captured = {}

    def fake_run(*args, **kwargs):
        captured.update(kwargs)
        return Result()

    monkeypatch.setattr(integration_startup.os, "name", "nt")
    monkeypatch.setattr(integration_startup.subprocess, "run", fake_run)
    report = integration_startup.get_modern_menu_status()
    assert report["status"] == "INSTALLED"
    assert captured["creationflags"] & 0x08000000


def test_startup_audit_runs_modern_check_off_gui_thread(qapp, monkeypatch):
    class Settings:
        classic_menu_enabled = False
        modern_menu_enabled = True

    started = threading.Event()
    release = threading.Event()
    handled = []
    worker_threads = []
    main_thread = threading.current_thread()

    def fake_status():
        worker_threads.append(threading.current_thread())
        started.set()
        release.wait(5)
        return {"status": "UNAVAILABLE", "issues": ["delayed"]}

    monkeypatch.setattr(integration_startup, "get_modern_menu_status", fake_status)
    monkeypatch.setattr(
        integration_startup.QMessageBox,
        "warning",
        lambda *args, **kwargs: handled.append(args[2]),
    )
    audit = integration_startup.IntegrationStartupAudit(Settings())

    begin = time.monotonic()
    audit.run()
    assert time.monotonic() - begin < 0.5
    assert started.wait(2)
    assert worker_threads[0] is not main_thread

    qapp.processEvents()
    assert not handled
    release.set()
    deadline = time.monotonic() + 3
    while not handled and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert handled
    assert "delayed" in handled[0]


def test_startup_audit_does_not_repair_when_user_declines(monkeypatch):
    class Settings:
        classic_menu_enabled = True
        modern_menu_enabled = False

    monkeypatch.setattr(
        integration_startup, "get_classic_menu_status",
        lambda: {"status": "BROKEN", "issues": ["test issue"]},
    )
    monkeypatch.setattr(
        integration_startup.QMessageBox, "question",
        lambda *args, **kwargs: integration_startup.QMessageBox.No,
    )
    monkeypatch.setattr(
        integration_startup, "set_context_menu_enabled",
        lambda enabled: (_ for _ in ()).throw(AssertionError("must not write")),
    )
    integration_startup.IntegrationStartupAudit(Settings()).run()
