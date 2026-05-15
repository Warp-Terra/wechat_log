"""聊天消息展示组件"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QScrollBar,
    QVBoxLayout,
    QWidget,
)

from ..chat_dao import ChatDAO, Contact, Message
from ..message_formatter import MessageFormatter


def _get_screen_width() -> int:
    """获取屏幕可用宽度，用于初始气泡最大宽度计算"""
    try:
        screen = QApplication.primaryScreen()
        if screen:
            w = screen.availableGeometry().width()
            if w > 0:
                return w
    except Exception:
        pass
    return 1920


class MessageBubble(QWidget):
    """消息气泡组件"""

    def __init__(self, message: Message, contact: Contact, parent=None):
        super().__init__(parent)
        self.message = message
        self.contact = contact
        self._setup_ui()

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 5)
        layout.setSpacing(10)

        is_me = self.message.is_from_me
        try:
            sender_name = "我" if is_me else (self.contact.display_name if self.contact else "对方")
        except Exception:
            sender_name = "对方"
        time_str = self.message.datetime.strftime("%H:%M")

        # 安全地格式化消息内容
        try:
            content = MessageFormatter.format_message_content(self.message)
        except Exception:
            content = f"[消息类型: {self.message.Type}]"

        # 头像占位
        avatar = QLabel("\U0001F464")
        avatar.setStyleSheet("font-size: 24px;")
        avatar.setFixedSize(36, 36)

        # 文本对齐方向
        h_align = Qt.AlignmentFlag.AlignRight if is_me else Qt.AlignmentFlag.AlignLeft

        # 消息内容标签 —— 填满 wrapper 宽度，文字内部对齐
        self.content_label = QLabel()
        self.content_label.setTextFormat(Qt.TextFormat.PlainText)
        self.content_label.setText(content)
        self.content_label.setWordWrap(True)
        self.content_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.content_label.setStyleSheet(f"""
            QLabel {{
                background-color: {'#95EC69' if is_me else '#FFFFFF'};
                border: 1px solid {'#95EC69' if is_me else '#E5E5E5'};
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 13px;
                color: #000;
            }}
        """)
        self.content_label.setMinimumWidth(40)
        self.content_label.setAlignment(h_align)

        # 发送者和时间
        self.info_label = QLabel(f"{sender_name}  {time_str}")
        self.info_label.setStyleSheet("font-size: 10px; color: #999;")
        self.info_label.setAlignment(h_align)

        # VBox 包裹 info + content
        vbox = QVBoxLayout()
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(2)
        vbox.addWidget(self.info_label)
        vbox.addWidget(self.content_label)

        # QWidget 容器承载 VBox，通过容器控制气泡最大宽度
        self.content_wrapper = QWidget()
        self.content_wrapper.setLayout(vbox)
        initial_max = max(300, int(_get_screen_width() * 0.45))
        self.content_wrapper.setMaximumWidth(initial_max)
        self.content_wrapper.setMinimumWidth(40)

        # 组装到外层 HBoxLayout
        if is_me:
            layout.addStretch()
            layout.addWidget(self.content_wrapper)
            layout.addWidget(avatar)
        else:
            layout.addWidget(avatar)
            layout.addWidget(self.content_wrapper)
            layout.addStretch()

    def update_content_width(self, max_width: int):
        """动态更新气泡内容最大宽度，响应窗口大小变化"""
        clamped = max(40, max_width)
        self.content_wrapper.setMaximumWidth(clamped)


class ChatView(QWidget):
    """聊天视图"""

    export_requested = pyqtSignal(str)  # 参数为 talker

    def __init__(self, chat_dao: ChatDAO):
        super().__init__()
        self.chat_dao = chat_dao
        self.current_talker: str = ""
        self.current_contact: Contact = None
        self.messages: list[Message] = []
        self.offset = 0
        self.limit = 50

        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 顶部工具栏
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(10, 10, 10, 10)

        self.title_label = QLabel("请选择联系人")
        self.title_label.setStyleSheet("font-size: 16px; font-weight: bold;")
        toolbar.addWidget(self.title_label)

        toolbar.addStretch()

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索聊天记录...")
        self.search_edit.setFixedWidth(200)
        self.search_edit.returnPressed.connect(self._on_search)
        toolbar.addWidget(self.search_edit)

        export_btn = QPushButton("导出")
        export_btn.clicked.connect(self._on_export)
        toolbar.addWidget(export_btn)

        toolbar_widget = QWidget()
        toolbar_widget.setLayout(toolbar)
        toolbar_widget.setStyleSheet("border-bottom: 1px solid #E5E5E5;")
        layout.addWidget(toolbar_widget)

        # 消息滚动区域
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("border: none; background: #F5F5F5;")

        self.messages_container = QWidget()
        self.messages_layout = QVBoxLayout(self.messages_container)
        self.messages_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.messages_layout.setSpacing(2)
        self.messages_layout.addStretch()

        self.scroll.setWidget(self.messages_container)
        layout.addWidget(self.scroll)

    def load_chat(self, talker: str):
        """加载聊天内容"""
        self.current_talker = talker
        try:
            self.current_contact = self.chat_dao.get_contact_by_username(talker)
        except Exception:
            self.current_contact = None
        self.offset = 0
        self.messages = []

        name = self.current_contact.display_name if self.current_contact else talker
        self.title_label.setText(name)

        self._clear_bubbles()
        self._load_more_messages()

    def _clear_bubbles(self):
        """清除所有消息气泡"""
        for i in range(self.messages_layout.count() - 1, -1, -1):
            item = self.messages_layout.takeAt(i)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        self.messages_layout.addStretch()

    def _load_more_messages(self):
        """加载更多消息"""
        if not self.current_talker:
            return

        try:
            new_messages = self.chat_dao.get_messages(
                self.current_talker,
                limit=self.limit,
                offset=self.offset
            )
        except Exception:
            return

        if not new_messages:
            return

        self.offset += len(new_messages)
        self.messages.extend(new_messages)

        for msg in new_messages:
            try:
                bubble = MessageBubble(msg, self.current_contact)
                self.messages_layout.insertWidget(
                    self.messages_layout.count() - 1,
                    bubble
                )
                bubble.show()
            except Exception:
                continue

        QApplication.processEvents()
        self._scroll_to_bottom()
        self._update_all_bubble_widths()

    def _scroll_to_bottom(self):
        """滚动到底部（最新消息）"""
        scrollbar = self.scroll.verticalScrollBar()
        if scrollbar:
            scrollbar.setValue(scrollbar.maximum())

    def _update_all_bubble_widths(self):
        """根据当前聊天面板宽度，动态更新所有消息气泡的最大宽度"""
        viewport_width = self.scroll.viewport().width()
        if viewport_width < 100:
            viewport_width = self.width()
        if viewport_width < 100 and self.parent():
            viewport_width = self.parent().width()
        if viewport_width < 100:
            return
        target_width = max(50, int(viewport_width * 0.68))
        for i in range(self.messages_layout.count()):
            item = self.messages_layout.itemAt(i)
            if item and item.widget() and isinstance(item.widget(), MessageBubble):
                item.widget().update_content_width(target_width)

    def resizeEvent(self, event):
        """窗口大小改变时重新计算气泡宽度"""
        super().resizeEvent(event)
        if hasattr(self, 'messages_layout'):
            self._update_all_bubble_widths()

    def _on_search(self):
        """搜索聊天记录"""
        keyword = self.search_edit.text().strip()
        if not keyword or not self.current_talker:
            return

        self._clear_bubbles()

        try:
            results = self.chat_dao.search_messages(keyword, self.current_talker)
        except Exception:
            return

        for msg in results:
            try:
                bubble = MessageBubble(msg, self.current_contact)
                self.messages_layout.insertWidget(
                    self.messages_layout.count() - 1,
                    bubble
                )
                bubble.show()
            except Exception:
                continue

        self._update_all_bubble_widths()

    def _on_export(self):
        """请求导出"""
        if self.current_talker:
            self.export_requested.emit(self.current_talker)

    def clear(self):
        """清空聊天视图"""
        self.current_talker = ""
        self.current_contact = None
        self.title_label.setText("请选择联系人")
        self._clear_bubbles()
