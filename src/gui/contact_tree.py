"""联系人/群聊树形列表组件"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
    QLineEdit,
    QLabel,
)

from ..chat_dao import ChatDAO, Contact, Session


class ContactTree(QWidget):
    """联系人树形列表"""

    contact_selected = pyqtSignal(str)  # 参数为 talker (UserName)

    def __init__(self, chat_dao: ChatDAO):
        super().__init__()
        self.chat_dao = chat_dao
        self.contacts: dict[str, Contact] = {}
        self.sessions: list[Session] = []

        self._setup_ui()
        self.load_sessions()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        # 搜索框
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索联系人...")
        self.search_edit.textChanged.connect(self._on_search)
        layout.addWidget(self.search_edit)

        # 标题
        self.title_label = QLabel("最近聊天")
        self.title_label.setStyleSheet("font-weight: bold; padding: 4px;")
        layout.addWidget(self.title_label)

        # 树形列表
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(1)
        self.tree.setIndentation(0)
        self.tree.itemClicked.connect(self._on_item_clicked)
        self.tree.setStyleSheet("""
            QTreeWidget {
                border: none;
                outline: none;
            }
            QTreeWidget::item {
                padding: 8px 4px;
                border-bottom: 1px solid #f0f0f0;
            }
            QTreeWidget::item:selected {
                background: #E6F2FF;
                color: #000;
            }
            QTreeWidget::item:hover {
                background: #F5F5F5;
            }
        """)
        layout.addWidget(self.tree)

    def load_sessions(self):
        """加载会话列表"""
        self.tree.clear()
        self.sessions = self.chat_dao.get_sessions()

        for session in self.sessions:
            contact = self.chat_dao.get_contact_by_username(session.strTalker)
            display_name = contact.display_name if contact else session.strTalker

            item = QTreeWidgetItem()
            item.setText(0, display_name)
            item.setData(0, Qt.ItemDataRole.UserRole, session.strTalker)
            item.setToolTip(0, session.strContent or "")

            # 未读数
            if session.nUnReadCount > 0:
                item.setText(0, f"{display_name} ({session.nUnReadCount})")
                font = item.font(0)
                font.setBold(True)
                item.setFont(0, font)

            self.tree.addTopLevelItem(item)
            self.contacts[session.strTalker] = contact

    def _on_search(self, text: str):
        """搜索过滤"""
        text = text.lower()
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            talker = item.data(0, Qt.ItemDataRole.UserRole)
            contact = self.contacts.get(talker)

            match = text in item.text(0).lower()
            if contact:
                match = match or (contact.Alias and text in contact.Alias.lower())
                match = match or (contact.NickName and text in contact.NickName.lower())

            item.setHidden(not match)

    def _on_item_clicked(self, item: QTreeWidgetItem, column: int):
        """点击联系人"""
        talker = item.data(0, Qt.ItemDataRole.UserRole)
        if talker:
            self.contact_selected.emit(talker)

    def refresh(self):
        """刷新列表"""
        self.load_sessions()
