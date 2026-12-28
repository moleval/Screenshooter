"""
Модуль: main.py
Описание: Точка входа приложения Screenshooter.
Обрабатывает запуск в фоне, открытие изображений из Проводника
и передачу файлов уже запущенному экземпляру.
"""

import sys
import os
import ctypes
import tempfile
import platform

from PyQt5.QtCore import QLockFile
from PyQt5.QtNetwork import QLocalServer, QLocalSocket
from PyQt5.QtWidgets import QApplication, QMessageBox

if platform.system() == "Windows":
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Screenshooter.App.1.0")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from screenshooter.dpi import configure_windows_dpi_awareness
from screenshooter.window_manager import WindowManager
from screenshooter.hotkey_manager import HotkeyManager
from screenshooter.tray import TrayManager
from screenshooter.utils import load_app_icon
from screenshooter.settings import AppSettings
from screenshooter.integration_startup import IntegrationStartupAudit


LOCAL_SERVER_NAME = "Screenshooter.App.1.0"
MAX_IPC_PAYLOAD_BYTES = 16 * 1024
SUPPORTED_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".bmp")


def _is_supported_image_path(path):
    return os.path.splitext(path)[1].lower() in SUPPORTED_IMAGE_EXTENSIONS


def _consume_ipc_buffer(pending, chunk, max_payload=MAX_IPC_PAYLOAD_BYTES):
    """Накапливает байты до переводов строки и возвращает готовые пути.

    Возвращает tuple: (paths, remaining_buffer, overflow). Частично
    пришедшая UTF-8 строка остаётся в буфере до следующего readyRead.
    """
    pending = (pending or b"") + bytes(chunk or b"")
    paths = []
    overflow = False
    while b"\n" in pending:
        raw_line, pending = pending.split(b"\n", 1)
        if len(raw_line) > max_payload:
            overflow = True
            continue
        try:
            path = raw_line.decode("utf-8").strip()
        except UnicodeDecodeError:
            continue
        if path and _is_supported_image_path(path):
            paths.append(path)
    if len(pending) > max_payload:
        overflow = True
        pending = b""
    return paths, pending, overflow


def get_lock_file_path():
    """Возвращает путь к файлу блокировки приложения."""
    return os.path.join(tempfile.gettempdir(), "Screenshooter.lock")


def try_acquire_lock():
    """Пытается получить блокировку единственного экземпляра приложения."""
    lock_file = QLockFile(get_lock_file_path())
    lock_file.setStaleLockTime(60000)
    if lock_file.tryLock():
        return lock_file, True
    return None, False


def _image_argument():
    """Возвращает путь изображения из аргументов командной строки, если он есть."""
    return next(
        (arg for arg in sys.argv[1:] if not arg.startswith("--")),
        None,
    )


def _send_to_running_instance(image_path):
    """Передаёт путь уже работающему экземпляру через локальный сокет."""
    path = image_path or ""
    if "\n" in path or "\r" in path:
        return False
    payload = path.encode("utf-8") + b"\n"
    if len(payload) > MAX_IPC_PAYLOAD_BYTES:
        return False
    socket = QLocalSocket()
    socket.connectToServer(LOCAL_SERVER_NAME)
    if not socket.waitForConnected(1500):
        return False
    socket.write(payload)
    socket.flush()
    delivered = socket.waitForBytesWritten(1500)
    socket.disconnectFromServer()
    return delivered


def main():
    configure_windows_dpi_awareness()
    image_path = _image_argument()

    lock_file, success = try_acquire_lock()
    if not success:
        app = QApplication(sys.argv)
        app.setApplicationName("Screenshooter")
        if _send_to_running_instance(image_path):
            return
        QMessageBox.critical(
            None,
            "Ошибка запуска",
            "Другой экземпляр Screenshooter уже запущен, но связь с ним "
            "установить не удалось. Попробуйте повторить действие.",
        )
        sys.exit(1)

    app = QApplication(sys.argv)
    app.setApplicationName("Screenshooter")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(load_app_icon())

    settings = AppSettings()
    window_manager = WindowManager(app, settings=settings)
    tray_manager = TrayManager(window_manager, settings=settings)
    window_manager.tray_manager = tray_manager

    # Read-only audit is deferred until the application and tray are initialized.
    integration_audit = IntegrationStartupAudit(settings, parent=None)
    integration_audit.schedule()

    hotkey_manager = HotkeyManager(window_manager, app)
    window_manager.hotkey_manager = hotkey_manager
    app.aboutToQuit.connect(hotkey_manager.cleanup)

    def open_image(path):
        path = path.strip()
        if not path:
            return
        window = window_manager.create_editor_window(show=True)
        if not window.open_image_path(path):
            window.close()

    local_server = QLocalServer(app)
    QLocalServer.removeServer(LOCAL_SERVER_NAME)
    if not local_server.listen(LOCAL_SERVER_NAME):
        QMessageBox.warning(
            None,
            "Screenshooter",
            "Не удалось создать канал связи для открытия файлов.",
        )

    def receive_payload(socket):
        data = bytes(socket.readAll())
        if not data:
            return
        pending = getattr(socket, "_screenshooter_ipc_buffer", b"")
        paths, pending, overflow = _consume_ipc_buffer(pending, data)
        socket._screenshooter_ipc_buffer = pending
        for path in paths:
            open_image(path)
        if overflow:
            socket._screenshooter_ipc_buffer = b""
            socket.disconnectFromServer()

    def forget_socket(socket):
        socket._screenshooter_ipc_buffer = b""
        socket.deleteLater()

    def receive_connections():
        while local_server.hasPendingConnections():
            socket = local_server.nextPendingConnection()
            socket.setParent(local_server)
            socket._screenshooter_ipc_buffer = b""
            socket.readyRead.connect(
                lambda current_socket=socket: receive_payload(current_socket)
            )
            socket.disconnected.connect(
                lambda current_socket=socket: forget_socket(current_socket)
            )

    local_server.newConnection.connect(receive_connections)

    if image_path:
        open_image(image_path)

    app._lock_file = lock_file
    app._local_server = local_server
    app._integration_audit = integration_audit
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
