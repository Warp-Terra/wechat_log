"""聊天消息展示组件"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QTextOption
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

        # 消息内容 — 使用富文本 QLabel 更稳定
        content_label = QLabel()
        content_label.setTextFormat(Qt.TextFormat.PlainText)
        content_label.setText(content)
        content_label.setWordWrap(True)
        content_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        content_label.setStyleSheet(f"""
            QLabel {{
                background-color: {'#95EC69' if is_me else '#FFFFFF'};
                border: 1px solid {'#95EC69' if is_me else '#E5E5E5'};
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 13px;
                color: #000;
            }}
        """)
        content_label.setMaximumWidth(500)
        content_label.setMinimumWidth(40)
        content_label.adjustSize()

        # 时间和发送者
        info_label = QLabel(f"{sender_name}  {time_str}")
        info_label.setStyleSheet("font-size: 10px; color: #999;")

        # 组装
        if is_me:
            layout.addStretch()
            vbox = QVBoxLayout()
            vbox.setAlignment(Qt.AlignmentFlag.AlignRight)
            vbox.addWidget(info_label, alignment=Qt.AlignmentFlag.AlignRight)
            vbox.addWidget(content_label, alignment=Qt.AlignmentFlag.AlignRight)
            layout.addLayout(vbox)
            layout.addWidget(avatar)
        else:
            layout.addWidget(avatar)
            vbox = QVBoxLayout()
            vbox.setAlignment(Qt.AlignmentFlag.AlignLeft)
            vbox.addWidget(info_label)
            vbox.addWidget(content_label)
            layout.addLayout(vbox)
            layout.addStretch()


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

    def _scroll_to_bottom(self):
        """滚动到底部（最新消息）"""
        scrollbar = self.scroll.verticalScrollBar()
        if scrollbar:
            scrollbar.setValue(scrollbar.maximum())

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
