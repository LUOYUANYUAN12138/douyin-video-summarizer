from __future__ import annotations

import urllib.request
from pathlib import Path

from PyQt6.QtCore import QObject, QRunnable, Qt, QThread, QThreadPool, pyqtSignal
from PyQt6.QtGui import QColor, QCloseEvent, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .config import AppConfig, load_config, save_config
from .douyin_client import DouyinClient
from .download_service import CancellationToken, DownloadService, ParsedWorkItem
from .exceptions import CancelledError, CookieInvalidError, DouyinError

COVER_SIZE = (168, 96)


class CardWidget(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet(
            "QFrame {"
            "background: white;"
            "border: 1px solid #e5e7eb;"
            "border-radius: 12px;"
            "}"
        )


class SubtitleLabel(QLabel):
    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setStyleSheet("font-size: 18px; font-weight: 600;")


class StrongBodyLabel(QLabel):
    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setWordWrap(True)
        self.setStyleSheet("font-size: 14px; font-weight: 600;")


class BodyLabel(QLabel):
    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setWordWrap(True)
        self.setStyleSheet("font-size: 13px;")


LineEdit = QLineEdit
PlainTextEdit = QPlainTextEdit
PrimaryPushButton = QPushButton
PushButton = QPushButton
ScrollArea = QScrollArea
CheckBox = QCheckBox


class Theme:
    LIGHT = "light"


def setTheme(_theme: str) -> None:
    return None


def setThemeColor(_color: QColor) -> None:
    return None


class CookieDialog(QMainWindow):
    cookie_saved = pyqtSignal(str)

    def __init__(self, cookie: str = "") -> None:
        super().__init__()
        self.setWindowTitle("Cookie 设置")
        root = QWidget(self)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.addWidget(SubtitleLabel("Cookie"))
        self.editor = PlainTextEdit(self)
        self.editor.setPlainText(cookie)
        self.editor.setPlaceholderText("粘贴浏览器中的 Cookie")
        self.editor.setFixedHeight(220)
        layout.addWidget(self.editor)
        button = PrimaryPushButton("保存")
        button.clicked.connect(self._save)
        layout.addWidget(button)
        self.setCentralWidget(root)
        self.resize(640, 360)

    def _save(self) -> None:
        self.cookie_saved.emit(self.editor.toPlainText().strip())
        self.close()


class ResultCard(CardWidget):
    selection_changed = pyqtSignal()

    def __init__(self, item: ParsedWorkItem, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.item = item
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        self.cover_label = QLabel(self)
        self.cover_label.setFixedSize(*COVER_SIZE)
        self.cover_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover_label.setStyleSheet("background: #f1f5f9; border-radius: 8px; color: #94a3b8;")
        self.cover_label.setText("封面")
        layout.addWidget(self.cover_label)

        info_layout = QVBoxLayout()
        info_layout.addWidget(StrongBodyLabel(item.title))
        info_layout.addWidget(BodyLabel(f"作者：{item.author_name or '未知作者'}"))
        info_layout.addWidget(BodyLabel(f"类型：{item.target_label}"))
        info_layout.addWidget(BodyLabel(f"ID：{item.item_id or '-'}"))
        layout.addLayout(info_layout, 1)

        self.checkbox = CheckBox("下载", self)
        self.checkbox.setChecked(item.selected)
        self.checkbox.stateChanged.connect(lambda *_: self.selection_changed.emit())
        layout.addWidget(self.checkbox, 0, Qt.AlignmentFlag.AlignTop)

    def set_cover(self, pixmap: QPixmap) -> None:
        self.cover_label.setPixmap(pixmap.scaled(*COVER_SIZE, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation))
        self.cover_label.setText("")

    def is_checked(self) -> bool:
        return self.checkbox.isChecked()

    def set_checked(self, checked: bool) -> None:
        self.checkbox.setChecked(checked)


class ImageLoaderSignals(QObject):
    loaded = pyqtSignal(str, object)
    failed = pyqtSignal(str)


class ImageLoaderTask(QRunnable):
    def __init__(self, url: str) -> None:
        super().__init__()
        self.url = url
        self.signals = ImageLoaderSignals()

    def run(self) -> None:
        try:
            request = urllib.request.Request(
                self.url,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36"
                    ),
                    "Referer": "https://www.douyin.com/",
                },
            )
            with urllib.request.urlopen(request) as response:
                data = response.read()
            pixmap = QPixmap()
            if not pixmap.loadFromData(data):
                raise ValueError("invalid image")
            self.signals.loaded.emit(self.url, pixmap)
        except Exception:
            self.signals.failed.emit(self.url)


class ParseWorker(QThread):
    parsed = pyqtSignal(object)
    error = pyqtSignal(str)
    log = pyqtSignal(str)

    def __init__(self, cookie: str, save_dir: str, raw_text: str, token: CancellationToken) -> None:
        super().__init__()
        self.cookie = cookie
        self.save_dir = save_dir
        self.raw_text = raw_text
        self.token = token

    def run(self) -> None:
        try:
            service = DownloadService(DouyinClient(self.cookie), Path(self.save_dir))
            service.logger = self.log.emit
            self.log.emit("开始解析...")
            items = service.parse_inputs_to_items(self.raw_text, self.token)
            self.log.emit(f"解析完成：{len(items)} 个结果")
            self.parsed.emit(items)
        except CancelledError:
            self.error.emit("操作已停止")
        except (CookieInvalidError, DouyinError) as exc:
            self.error.emit(f"解析失败：{exc}")
        except Exception as exc:
            self.error.emit(f"解析失败：{exc}")


class DownloadWorker(QThread):
    completed = pyqtSignal(object)
    error = pyqtSignal(str)
    log = pyqtSignal(str)

    def __init__(self, cookie: str, save_dir: str, items: list[ParsedWorkItem], token: CancellationToken) -> None:
        super().__init__()
        self.cookie = cookie
        self.save_dir = save_dir
        self.items = items
        self.token = token

    def run(self) -> None:
        try:
            service = DownloadService(DouyinClient(self.cookie), Path(self.save_dir))
            service.logger = self.log.emit
            result = service.download_items(self.items, self.token)
            self.completed.emit(result)
        except CancelledError:
            self.error.emit("操作已停止")
        except (CookieInvalidError, DouyinError) as exc:
            self.error.emit(f"下载失败：{exc}")
        except Exception as exc:
            self.error.emit(f"下载失败：{exc}")


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.config = load_config()
        self.parsed_items: list[ParsedWorkItem] = []
        self.result_cards: list[ResultCard] = []
        self.current_worker: QThread | None = None
        self.current_token: CancellationToken | None = None
        self.cover_cache: dict[str, QPixmap] = {}
        self.cover_waiters: dict[str, list[ResultCard]] = {}
        self.thread_pool = QThreadPool.globalInstance()
        self.cookie_dialog: CookieDialog | None = None
        self._build_ui()
        self._restore_window_size()
        self._log("已加载配置")

    def _build_ui(self) -> None:
        self.setWindowTitle("抖音无水印下载器")
        root = QWidget(self)
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(18)

        left = QVBoxLayout()
        left.setSpacing(16)
        outer.addLayout(left, 5)
        left.addWidget(self._build_input_card())
        left.addWidget(self._build_log_card(), 1)

        right = QVBoxLayout()
        right.setSpacing(16)
        outer.addLayout(right, 6)
        right.addWidget(self._build_result_toolbar())
        right.addWidget(self._build_result_area(), 1)

    def _build_input_card(self) -> CardWidget:
        card = CardWidget(self)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        layout.addWidget(SubtitleLabel("输入链接"))
        tip = BodyLabel("支持短链接、主页 URL 、分享文本，先解析再选择下载")
        tip.setWordWrap(True)
        tip.setStyleSheet("color: #6b7280;")
        layout.addWidget(tip)

        self.input_edit = PlainTextEdit(card)
        self.input_edit.setPlaceholderText("在这里粘贴链接或分享文本...")
        self.input_edit.setFixedHeight(180)
        layout.addWidget(self.input_edit)

        row = QHBoxLayout()
        self.save_dir_edit = LineEdit(card)
        self.save_dir_edit.setText(self.config.save_dir)
        self.save_dir_edit.setPlaceholderText("保存目录")
        row.addWidget(self.save_dir_edit, 1)
        choose_button = PushButton("选择目录")
        choose_button.clicked.connect(self.choose_save_dir)
        row.addWidget(choose_button)
        layout.addLayout(row)

        button_row = QHBoxLayout()
        self.parse_button = PrimaryPushButton("解析")
        self.parse_button.clicked.connect(self.start_parse)
        button_row.addWidget(self.parse_button)
        self.download_button = PushButton("下载选中")
        self.download_button.clicked.connect(self.start_download)
        button_row.addWidget(self.download_button)
        self.stop_button = PushButton("停止")
        self.stop_button.clicked.connect(self.stop_current_task)
        button_row.addWidget(self.stop_button)
        self.cookie_button = PushButton("设置 Cookie")
        self.cookie_button.clicked.connect(self.open_cookie_dialog)
        button_row.addWidget(self.cookie_button)
        layout.addLayout(button_row)
        return card

    def _build_log_card(self) -> CardWidget:
        card = CardWidget(self)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        layout.addWidget(SubtitleLabel("输出日志"))
        self.log_edit = PlainTextEdit(card)
        self.log_edit.setReadOnly(True)
        layout.addWidget(self.log_edit, 1)
        return card

    def _build_result_toolbar(self) -> CardWidget:
        card = CardWidget(self)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)
        head = QHBoxLayout()
        head.addWidget(SubtitleLabel("解析结果"))
        head.addStretch(1)
        self.summary_label = BodyLabel("暂无结果")
        self.summary_label.setStyleSheet("color: #6b7280;")
        head.addWidget(self.summary_label)
        layout.addLayout(head)
        buttons = QHBoxLayout()
        self.select_all_button = PushButton("全选")
        self.select_all_button.clicked.connect(lambda: self.set_all_cards_checked(True))
        buttons.addWidget(self.select_all_button)
        self.clear_selection_button = PushButton("取消全选")
        self.clear_selection_button.clicked.connect(lambda: self.set_all_cards_checked(False))
        buttons.addWidget(self.clear_selection_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        return card

    def _build_result_area(self) -> CardWidget:
        card = CardWidget(self)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(8, 8, 8, 8)
        self.scroll_area = ScrollArea(card)
        self.scroll_area.setWidgetResizable(True)
        self.result_container = QWidget()
        self.result_layout = QVBoxLayout(self.result_container)
        self.result_layout.setSpacing(10)
        self.result_layout.addStretch(1)
        self.scroll_area.setWidget(self.result_container)
        layout.addWidget(self.scroll_area)
        return card

    def _restore_window_size(self) -> None:
        size = self.config.window_size or "1280x860"
        try:
            width, height = size.lower().split("x", 1)
            self.resize(int(width), int(height))
        except Exception:
            self.resize(1280, 860)

    def _log(self, message: str) -> None:
        self.log_edit.appendPlainText(message)

    def _clear_results(self) -> None:
        self.parsed_items.clear()
        self.cover_waiters.clear()
        while self.result_layout.count():
            item = self.result_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.result_layout.addStretch(1)
        self.result_cards.clear()
        self.summary_label.setText("暂无结果")

    def _populate_results(self, items: list[ParsedWorkItem]) -> None:
        self._clear_results()
        self.parsed_items = list(items)
        if not items:
            self.summary_label.setText("未解析到结果")
            return
        while self.result_layout.count():
            item = self.result_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        for item in items:
            card = ResultCard(item, self.result_container)
            card.selection_changed.connect(self._update_summary)
            self.result_layout.addWidget(card)
            self.result_cards.append(card)
            self._request_cover(item.cover_url, card)
        self.result_layout.addStretch(1)
        self._update_summary()

    def _request_cover(self, url: str | None, card: ResultCard) -> None:
        if not url:
            return
        if url in self.cover_cache:
            card.set_cover(self.cover_cache[url])
            return
        waiters = self.cover_waiters.setdefault(url, [])
        waiters.append(card)
        if len(waiters) > 1:
            return
        task = ImageLoaderTask(url)
        task.signals.loaded.connect(self._on_cover_loaded)
        task.signals.failed.connect(self._on_cover_failed)
        self.thread_pool.start(task)

    def _on_cover_loaded(self, url: str, pixmap: QPixmap) -> None:
        self.cover_cache[url] = pixmap
        for card in self.cover_waiters.pop(url, []):
            card.set_cover(pixmap)

    def _on_cover_failed(self, url: str) -> None:
        self.cover_waiters.pop(url, None)

    def _update_summary(self) -> None:
        total = len(self.result_cards)
        selected = sum(card.is_checked() for card in self.result_cards)
        self.summary_label.setText(f"已解析 {total} 项，已选中 {selected} 项")

    def set_all_cards_checked(self, checked: bool) -> None:
        for card in self.result_cards:
            card.set_checked(checked)
        self._update_summary()

    def open_cookie_dialog(self) -> None:
        dialog = CookieDialog(self.config.cookie)
        dialog.cookie_saved.connect(self._save_cookie)
        self.cookie_dialog = dialog
        dialog.show()

    def _save_cookie(self, cookie: str) -> None:
        self.config.cookie = cookie
        save_config(self.config)
        self._log("Cookie 已保存")

    def choose_save_dir(self) -> None:
        start = self.config.save_dir or str(Path.cwd())
        path = QFileDialog.getExistingDirectory(self, "选择保存目录", start)
        if not path:
            return
        self.config.save_dir = path
        save_config(self.config)
        self.save_dir_edit.setText(path)
        self._log(f"保存目录已更新：{path}")

    def start_parse(self) -> None:
        if self.current_worker and self.current_worker.isRunning():
            return
        raw_text = self.input_edit.toPlainText().strip()
        if not raw_text:
            self._log("请输入链接")
            return
        if not self.config.cookie:
            self._log("请先设置 Cookie")
            return
        self.current_token = CancellationToken()
        self._set_busy(True)
        self._clear_results()
        save_dir = self.save_dir_edit.text().strip() or str(Path.cwd())
        self.config.save_dir = save_dir
        save_config(self.config)
        worker = ParseWorker(self.config.cookie, save_dir, raw_text, self.current_token)
        worker.parsed.connect(self._on_parsed)
        worker.log.connect(self._log)
        worker.error.connect(self._on_worker_error)
        worker.finished.connect(lambda: self._on_worker_finished(worker))
        self.current_worker = worker
        worker.start()

    def start_download(self) -> None:
        if self.current_worker and self.current_worker.isRunning():
            return
        selected: list[ParsedWorkItem] = []
        for card in self.result_cards:
            if card.is_checked():
                card.item.selected = True
                selected.append(card.item)
        if not selected:
            self._log("请先解析并选择要下载的作品")
            return
        self.current_token = CancellationToken()
        self._set_busy(True)
        save_dir = self.save_dir_edit.text().strip() or str(Path.cwd())
        worker = DownloadWorker(self.config.cookie, save_dir, selected, self.current_token)
        worker.log.connect(self._log)
        worker.completed.connect(lambda *_: self._log("所选作品下载完成"))
        worker.error.connect(self._on_worker_error)
        worker.finished.connect(lambda: self._on_worker_finished(worker))
        self.current_worker = worker
        worker.start()

    def stop_current_task(self) -> None:
        if self.current_token:
            self.current_token.cancel()

    def _on_parsed(self, items: list[ParsedWorkItem]) -> None:
        self._populate_results(items)

    def _on_worker_error(self, message: str) -> None:
        self._log(message)

    def _on_worker_finished(self, worker: QThread) -> None:
        if self.current_worker is worker:
            self.current_worker = None
            self.current_token = None
            self._set_busy(False)

    def _set_busy(self, busy: bool) -> None:
        self.parse_button.setEnabled(not busy)
        self.download_button.setEnabled(not busy)
        self.select_all_button.setEnabled(not busy)
        self.clear_selection_button.setEnabled(not busy)
        self.cookie_button.setEnabled(not busy)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.current_token:
            self.current_token.cancel()
        size = self.size()
        self.config.window_size = f"{size.width()}x{size.height()}"
        self.config.save_dir = self.save_dir_edit.text().strip()
        save_config(self.config)
        super().closeEvent(event)


def run() -> None:
    app = QApplication.instance() or QApplication([])
    setTheme(Theme.LIGHT)
    setThemeColor(QColor("#2563EB"))
    window = MainWindow()
    window.show()
    app.exec()
