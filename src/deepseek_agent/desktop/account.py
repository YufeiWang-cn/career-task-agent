"""桌面账户余额。网络线程只向队列写结果，窗口和语言切换都在主线程处理。"""

from datetime import datetime
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Thread

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox, QPushButton, QWidget

from ..i18n import tr
from ..models.balance import AccountBalance, BalanceError, BalanceErrorCode, fetch_balance
from ..models.base import UsageUpdate
from ..observability.usage import UsageStore


class DesktopUsage:
    """只持有统计数据库和状态标记。模型工作线程不持有任何控件。"""

    def __init__(self, directory: Path) -> None:
        self.store = UsageStore(directory)
        self.write_failed = Event()
        self.reported = Event()

    def record(self, model: str, usage: UsageUpdate) -> None:
        self.reported.set()
        try:
            self.store.record(model, usage)
        except Exception:
            self.write_failed.set()


def open_account(parent: QWidget) -> None:
    if not QDesktopServices.openUrl(QUrl("https://platform.deepseek.com/")):
        QMessageBox.warning(
            parent, tr("DeepSeek 账户"),
            tr("无法打开浏览器，请手动访问 https://platform.deepseek.com/"),
        )


def _fetch(key: str, results: SimpleQueue[AccountBalance | BalanceErrorCode]) -> None:
    try:
        results.put(fetch_balance(key))
    except BalanceError as error:
        results.put(error.code)
    except Exception:
        results.put("service")


_ERRORS = {
    "invalid_key": "密钥无效，请在设置中检查 API Key。",
    "forbidden": "当前密钥没有查询余额的权限。",
    "rate_limit": "查询过于频繁，请稍后刷新。",
    "timeout": "查询余额超时，请稍后刷新。",
    "network": "无法连接 DeepSeek，请检查网络。",
    "redirect": "余额接口发生跳转，已停止查询。",
    "service": "暂时无法查询余额，请稍后刷新。",
    "invalid_response": "无法识别余额信息，请到官网核对。",
}


class BalanceMonitor(QObject):
    changed = Signal()

    def __init__(self, parent: QWidget, key: str) -> None:
        super().__init__(parent)
        self._key = key
        self._results: SimpleQueue[AccountBalance | BalanceErrorCode] = SimpleQueue()
        self._poll = QTimer(self)
        self._poll.timeout.connect(self._receive)
        self._pending = False
        self.balance: AccountBalance | None = None
        self.updated = ""
        self.error: BalanceErrorCode | None = None

    @property
    def busy(self) -> bool:
        return self._poll.isActive()

    def refresh(self) -> None:
        if self.busy:
            return
        self.error = None
        self._poll.start(100)
        self.changed.emit()
        try:
            Thread(target=_fetch, args=(self._key, self._results), daemon=True).start()
        except RuntimeError:
            self._poll.stop()
            self.error = "service"
            self.changed.emit()

    def after_turn(self, usage: DesktopUsage) -> None:
        if usage.reported.is_set():
            usage.reported.clear()
            if self.busy:
                self._pending = True
            else:
                self.refresh()

    def _receive(self) -> None:
        try:
            result = self._results.get_nowait()
        except Empty:
            return
        self._poll.stop()
        if isinstance(result, AccountBalance):
            self.balance = result
            self.updated = datetime.now().strftime("%m-%d %H:%M")
        else:
            self.error = result
        self.changed.emit()
        if self._pending:
            self._pending = False
            self.refresh()

    def summary(self) -> str:
        if self.balance and self.balance.balances:
            amounts = [
                ("¥" if item.currency == "CNY" else "$") + format(item.total_balance, ",f")
                for item in self.balance.balances
            ]
            value = " / ".join(amounts)
            if len(value) > 24:
                value = tr("查看明细")
            if self.error:
                return tr("上次余额 {0}", value)
            if not self.balance.is_available:
                return tr("余额不足 {0}", value)
            return tr("余额 {0}", value)
        if self.busy:
            return tr("查询余额中…")
        if self.balance and not self.balance.is_available:
            return tr("余额不足")
        return tr("余额未获取") if self.error else tr("余额 —")

    def details(self) -> str:
        lines = []
        if self.balance:
            for item in self.balance.balances:
                lines.append(tr(
                    "{0}  合计 {1}  ·  充值 {2}  ·  赠金 {3}", item.currency,
                    item.total_balance, item.topped_up_balance, item.granted_balance,
                ))
            if not self.balance.balances:
                lines.append(tr("暂无余额明细。"))
            if not self.balance.is_available:
                lines.append(tr("账户余额不足，暂时无法调用 API。"))
            lines.append(tr("上次更新 {0}", self.updated))
        if self.busy:
            lines.append(tr("查询余额中…"))
        elif self.error:
            lines.append(tr(_ERRORS[self.error]))
        elif self.balance is None:
            lines.append(tr("点击刷新，查询当前密钥对应的 DeepSeek 余额。"))
        return "\n".join(lines)


class UsageButton(QPushButton):
    def __init__(self, monitor: BalanceMonitor) -> None:
        super().__init__()
        self.monitor = monitor
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setProperty("secondary", True)
        monitor.changed.connect(self._update_label)
        self._update_label()

    def _update_label(self) -> None:
        self.setText(tr("{0}  ·  用量", self.monitor.summary()))
        self.setToolTip(self.monitor.details() + "\n" + tr("查看 Token 用量与账户余额"))
