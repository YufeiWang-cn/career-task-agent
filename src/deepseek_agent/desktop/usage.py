"""账户与本机 Token 用量。日期和模型过滤只读取本地汇总。"""

from collections import defaultdict
from datetime import date, timedelta
from sqlite3 import Error as DatabaseError

from PySide6.QtCore import QDate, QLocale, QSignalBlocker, Qt
from PySide6.QtGui import QPainter, QPaintEvent, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDateEdit, QDialog, QFrame, QHBoxLayout, QHeaderView,
    QLabel, QProgressBar, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..i18n import get_language, tr
from ..observability.usage import UsageRow
from .account import BalanceMonitor, DesktopUsage, open_account
from .widgets import button, label


def _arrow(field: QWidget) -> None:
    """主题隐藏了系统下拉箭头，在筛选框的右侧留白中标明可选项。"""
    painter = QPainter(field)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(field.palette().color(QPalette.ColorRole.ButtonText))
    x, y = field.width() - 13, field.height() // 2
    painter.drawLine(x - 4, y - 2, x, y + 2)
    painter.drawLine(x, y + 2, x + 4, y - 2)
    painter.end()


class _Filter(QComboBox):
    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        _arrow(self)


class _Calendar(QDateEdit):
    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        _arrow(self)


def _dates(index: int, today: date) -> tuple[date, date]:
    starts = [today, today - timedelta(days=today.weekday()), today.replace(day=1),
              today - timedelta(days=29)]
    return starts[index], today


def _date_edit(name: str, today: date) -> QDateEdit:
    field = _Calendar()
    field.setLocale(QLocale("en_US" if get_language() == "en" else "zh_CN"))
    field.setAccessibleName(name)
    field.setCalendarPopup(True)
    field.setDisplayFormat("yyyy-MM-dd")
    field.setMaximumDate(QDate(today.year, today.month, today.day))
    field.setMinimumWidth(max(128, field.fontMetrics().horizontalAdvance("2000-12-31") + 44))
    field.setKeyboardTracking(False)
    return field


def _selected(field: QDateEdit) -> date:
    value = field.date()
    return date(value.year(), value.month(), value.day())


def _totals(rows: list[UsageRow]) -> tuple[int, int, int, int]:
    return (
        sum(row.total_tokens for row in rows), sum(row.input_tokens for row in rows),
        sum(row.output_tokens for row in rows), sum(row.calls for row in rows),
    )


class UsageDialog(QDialog):
    def __init__(self, parent: QWidget, monitor: BalanceMonitor, usage: DesktopUsage) -> None:
        super().__init__(parent)
        self.monitor, self.usage = monitor, usage
        self.setWindowTitle(tr("账户与 Token 用量"))
        self.resize(900, 630)
        self.setSizeGripEnabled(True)
        self.setStyleSheet("""
            QFrame#metric { background: white; border: 1px solid #DCE8E2; border-radius: 12px; }
            QFrame#total { background: #106757; border-radius: 12px; }
            QFrame#total QLabel { color: white; }
            QLabel#value { font-size: 19px; font-weight: 600; }
            QDateEdit { background: white; border: 1px solid #D5E2DD; border-radius: 8px; padding: 6px; }
            QDateEdit::drop-down { border: none; width: 21px; }
            QComboBox::down-arrow { image: none; }
            QProgressBar { background: #E7F1EC; border: none; border-radius: 3px; }
            QProgressBar::chunk { background: #28927B; border-radius: 3px; }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(12)
        top = QHBoxLayout()
        top.addWidget(label(tr("DeepSeek 账户"), "title"))
        top.addStretch()
        self.refresh = button(tr("刷新余额"), self.monitor.refresh)
        top.addWidget(self.refresh)
        self.visit = button(tr("查看账户 ↗"), lambda: open_account(self), "secondary")
        top.addWidget(self.visit)
        layout.addLayout(top)
        self.balance = label("")
        self.balance.setWordWrap(True)
        layout.addWidget(self.balance)
        monitor.changed.connect(self._refresh_balance)
        self._refresh_balance()

        heading = QHBoxLayout()
        heading.addWidget(label(tr("本机 Token 用量"), "title"))
        heading.addStretch()
        self.model = _Filter()
        self.model.setAccessibleName(tr("筛选请求模型"))
        self.model.addItem(tr("全部模型"), None)
        heading.addWidget(self.model)
        layout.addLayout(heading)

        filters = QHBoxLayout()
        self.period = _Filter()
        self.period.setAccessibleName(tr("统计范围"))
        self.period.addItems([tr("今天"), tr("本周"), tr("本月"), tr("近 30 天"), tr("自定义")])
        self.period.setCurrentIndex(3)
        today = date.today()
        self.start = _date_edit(tr("开始日期"), today)
        self.end = _date_edit(tr("结束日期"), today)
        filters.addWidget(self.period)
        filters.addWidget(self.start)
        filters.addWidget(label(tr("至")))
        filters.addWidget(self.end)
        filters.addStretch()
        self.group = _Filter()
        self.group.setAccessibleName(tr("汇总方式"))
        self.group.addItems([tr("按日"), tr("按周"), tr("按模型")])
        filters.addWidget(self.group)
        layout.addLayout(filters)

        metrics = QHBoxLayout()
        self.numbers: list[QLabel] = []
        for title in (tr("总 Token"), tr("输入 Token"), tr("输出 Token"), tr("调用次数")):
            card = QFrame()
            card.setObjectName("metric" if self.numbers else "total")
            block = QVBoxLayout(card)
            block.setContentsMargins(14, 11, 14, 11)
            block.addWidget(label(title))
            number = label("—", "value")
            number.setAccessibleName(title)
            self.numbers.append(number)
            block.addWidget(number)
            metrics.addWidget(card, 1)
        layout.addLayout(metrics)

        self.table = QTableWidget(0, 6)
        self.table.setAccessibleName(tr("用量明细"))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(5, 116)
        layout.addWidget(self.table, 1)
        self.empty = label("")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        layout.addWidget(self.empty, 1)
        self.scope = label(tr(
            "仅统计本机标准版收到的实际用量，合并所有工作区和密钥。按本地日期统计，周一开始。旧记录和未返回用量的请求不计入。"
        ))
        self.scope.setWordWrap(True)
        layout.addWidget(self.scope)
        bottom = QHBoxLayout()
        self.warning = label("", "saveMessage")
        self.warning.setWordWrap(True)
        bottom.addWidget(self.warning, 1)
        bottom.addWidget(button(tr("关闭"), self.accept))
        layout.addLayout(bottom)

        try:
            for name in usage.store.models():
                self.model.addItem(name, name)
        except (DatabaseError, OSError, ValueError):
            self.warning.setText(tr("无法加载模型列表，请重新打开用量窗口。"))
        if usage.write_failed.is_set():
            self.warning.setText(tr("本次运行有用量未能保存，统计可能不完整。"))
        self.period.currentIndexChanged.connect(self._set_period)
        self.start.dateChanged.connect(self._custom)
        self.end.dateChanged.connect(self._custom)
        self.model.currentIndexChanged.connect(self._load)
        self.group.currentIndexChanged.connect(self._load)
        self._set_period(self.period.currentIndex())

    def _refresh_balance(self) -> None:
        self.refresh.setEnabled(not self.monitor.busy)
        self.balance.setText(self.monitor.details())

    def _set_period(self, index: int) -> None:
        if index < 4:
            start, end = _dates(index, date.today())
            for field, value in ((self.start, start), (self.end, end)):
                with QSignalBlocker(field):
                    field.setMaximumDate(QDate(end.year, end.month, end.day))
                    field.setDate(QDate(value.year, value.month, value.day))
        self._load()

    def _custom(self) -> None:
        with QSignalBlocker(self.period):
            self.period.setCurrentIndex(4)
        self._load()

    def _load(self) -> None:
        start, end = _selected(self.start), _selected(self.end)
        view = self.group.currentIndex()
        self.table.setRowCount(0)
        self.table.hide()
        self.empty.show()
        for number in self.numbers:
            number.setText("—")
        if start > end:
            self.empty.setText(tr("开始日期不能晚于结束日期。"))
            return
        try:
            rows = self.usage.store.query(
                start, end, weekly=view == 1, model=self.model.currentData(),
            )
        except (DatabaseError, OSError, ValueError, OverflowError):
            self.empty.setText(tr("无法读取本机用量，请检查数据目录或稍后重试。"))
            return
        if not rows:
            self.empty.setText(tr("所选范围内暂无用量记录。"))
            return
        self.empty.hide()
        self.table.show()
        total = _totals(rows)
        for number, value in zip(self.numbers, total):
            number.setText(f"{value:,}")
        self.table.setHorizontalHeaderLabels([
            (tr("日期"), tr("周区间"), tr("请求模型"))[view],
            tr("总 Token"), tr("输入 Token"), tr("输出 Token"), tr("调用次数"), tr("用量占比"),
        ])
        for column in range(1, 5):
            header = self.table.horizontalHeaderItem(column)
            if header is not None:
                header.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        groups: dict[str, list[UsageRow]] = defaultdict(list)
        for row in rows:
            key = row.day.isoformat()
            if view == 1:
                key = f"{max(start, row.day)} – {min(end, row.day + timedelta(days=6))}"
            elif view == 2:
                key = row.model
            groups[key].append(row)
        values = [(key, _totals(items)) for key, items in groups.items()]
        values.sort(key=lambda pair: pair[1][0] if view == 2 else pair[0], reverse=True)
        self.table.setRowCount(len(values))
        for index, (key, stats) in enumerate(values):
            head = QTableWidgetItem(key)
            head.setToolTip(key)
            self.table.setItem(index, 0, head)
            for column, count in enumerate(stats, 1):
                cell = QTableWidgetItem(f"{count:,}")
                cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(index, column, cell)
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setRange(0, 1000)
            fraction = stats[0] / total[0] if total[0] else 0
            bar.setValue(round(fraction * 1000))
            bar.setToolTip(f"{fraction:.1%}")
            bar.setAccessibleName(bar.toolTip())
            bar.setFixedHeight(7)
            holder = QWidget()
            QVBoxLayout(holder).addWidget(bar)
            self.table.setCellWidget(index, 5, holder)
        self.table.scrollToTop()
