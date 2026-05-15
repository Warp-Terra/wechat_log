"""导出向导对话框"""

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from ..chat_dao import ChatDAO
from ..export_engine import ExportEngine


class ExportDialog(QDialog):
    """导出对话框"""

    def __init__(self, chat_dao: ChatDAO, talker: str, parent=None):
        super().__init__(parent)
        self.chat_dao = chat_dao
        self.talker = talker
        self.export_engine = ExportEngine(chat_dao)
        self._setup_ui()

    def _setup_ui(self):
        self.setWindowTitle("导出聊天记录")
        self.setMinimumWidth(450)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        # 联系人信息
        contact = self.chat_dao.get_contact_by_username(self.talker)
        name = contact.display_name if contact else self.talker
        layout.addWidget(QLabel(f"导出对象: <b>{name}</b>"))

        # 导出格式
        format_layout = QHBoxLayout()
        format_layout.addWidget(QLabel("导出格式:"))
        self.format_combo = QComboBox()
        import platform
        if platform.system() == "Windows":
            self.format_combo.addItems(["Markdown (.md)", "TXT (.txt)"])
        else:
            self.format_combo.addItems(["Markdown (.md)", "TXT (.txt)", "PDF (.pdf)"])
        format_layout.addWidget(self.format_combo)
        layout.addLayout(format_layout)

        # 保存路径
        path_layout = QHBoxLayout()
        path_layout.addWidget(QLabel("保存路径:"))
        self.path_edit = QLineEdit()
        self.path_edit.setReadOnly(True)
        path_layout.addWidget(self.path_edit)

        browse_btn = QPushButton("浏览...")
        browse_btn.clicked.connect(self._on_browse)
        path_layout.addWidget(browse_btn)
        layout.addLayout(path_layout)

        # 默认路径
        default_path = Path.home() / "Documents" / f"{name}_聊天记录.md"
        self.path_edit.setText(str(default_path))

        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        export_btn = QPushButton("导出")
        export_btn.setStyleSheet("""
            QPushButton {
                background: #07C160;
                color: white;
                border: none;
                padding: 8px 24px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: #06AD56;
            }
        """)
        export_btn.clicked.connect(self._on_export)
        btn_layout.addWidget(export_btn)

        layout.addLayout(btn_layout)

    def _on_browse(self):
        """选择保存路径"""
        fmt = self.format_combo.currentText()
        if "PDF" in fmt:
            filter_str = "PDF files (*.pdf)"
            suffix = ".pdf"
        elif "TXT" in fmt:
            filter_str = "Text files (*.txt)"
            suffix = ".txt"
        else:
            filter_str = "Markdown files (*.md)"
            suffix = ".md"

        path, _ = QFileDialog.getSaveFileName(
            self, "保存聊天记录", self.path_edit.text(), filter_str
        )
        if path:
            if not path.endswith(suffix):
                path += suffix
            self.path_edit.setText(path)

    def _on_export(self):
        """执行导出"""
        out_path = Path(self.path_edit.text())
        fmt = self.format_combo.currentText()
        contact = self.chat_dao.get_contact_by_username(self.talker)

        try:
            if "PDF" in fmt:
                self.export_engine.export_pdf(self.talker, out_path, contact)
            elif "TXT" in fmt:
                self.export_engine.export_txt(self.talker, out_path, contact)
            else:
                self.export_engine.export_markdown(self.talker, out_path, contact)

            QMessageBox.information(
                self,
                "导出成功",
                f"聊天记录已保存到:\n{out_path}"
            )
            self.accept()
        except Exception as e:
            QMessageBox.critical(
                self,
                "导出失败",
                f"导出过程中发生错误:\n{str(e)}"
            )
