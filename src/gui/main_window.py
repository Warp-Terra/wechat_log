"""主窗口"""

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ..chat_dao import ChatDAO
from ..config import config
from ..db_decryptor import DBDecryptor, DecryptedDBManager
from ..key_extractor import extract_all_keys
from .chat_view import ChatView
from .contact_tree import ContactTree
from .export_dialog import ExportDialog


class MainWindow(QMainWindow):
    """应用主窗口"""

    def __init__(self):
        super().__init__()
        self.chat_dao: ChatDAO = None
        self.db_manager: DecryptedDBManager = None

        self._setup_ui()
        self._setup_menu()
        self._try_auto_load()

    def _setup_ui(self):
        self.setWindowTitle("微信聊天记录查看器")
        self.setMinimumSize(1200, 800)

        # 设置样式
        self.setStyleSheet("""
            QMainWindow {
                background: #F5F5F5;
            }
            QLineEdit {
                border: 1px solid #D9D9D9;
                border-radius: 4px;
                padding: 6px 10px;
                font-size: 13px;
            }
            QLineEdit:focus {
                border-color: #07C160;
            }
            QPushButton {
                border: 1px solid #D9D9D9;
                border-radius: 4px;
                padding: 6px 16px;
                background: white;
            }
            QPushButton:hover {
                background: #F5F5F5;
            }
        """)

        # 中央部件
        central = QWidget()
        self.setCentralWidget(central)
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 分割器
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # 左侧联系人列表
        self.contact_tree = None  # 延迟初始化
        self.contact_panel = QWidget()
        self.contact_panel.setMinimumWidth(250)
        self.contact_panel.setMaximumWidth(350)
        self.contact_panel.setStyleSheet("background: white; border-right: 1px solid #E5E5E5;")
        splitter.addWidget(self.contact_panel)

        # 右侧聊天视图
        self.chat_view = None  # 延迟初始化
        self.chat_panel = QWidget()
        self.chat_panel.setStyleSheet("background: #F5F5F5;")
        splitter.addWidget(self.chat_panel)

        splitter.setSizes([300, 900])
        layout.addWidget(splitter)

        # 状态栏
        self.statusBar().showMessage("就绪")

    def _setup_menu(self):
        menubar = self.menuBar()

        # 文件菜单
        file_menu = menubar.addMenu("文件")

        load_action = QAction("加载微信数据...", self)
        load_action.setShortcut("Ctrl+O")
        load_action.triggered.connect(self._on_load_data)
        file_menu.addAction(load_action)

        file_menu.addSeparator()

        exit_action = QAction("退出", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        # 工具菜单
        tools_menu = menubar.addMenu("工具")

        decrypt_action = QAction("解密数据库", self)
        decrypt_action.triggered.connect(self._on_decrypt)
        tools_menu.addAction(decrypt_action)

    def _try_auto_load(self):
        """尝试自动加载"""
        if config.wechat_data_dir and config.decrypted_db_dir:
            decrypted_path = config.get_decrypted_db_path()
            if decrypted_path.exists() and list(decrypted_path.glob("**/*.db")):
                self._load_decrypted_dbs(decrypted_path)

    def _on_load_data(self):
        """加载微信数据目录"""
        path = QFileDialog.getExistingDirectory(
            self,
            "选择微信数据目录",
            str(Path.home() / "Documents"),
        )
        if not path:
            return

        wechat_dir = Path(path)
        config.wechat_data_dir = wechat_dir
        config.save()

        # 检查是否已解密
        decrypted_path = config.get_decrypted_db_path()
        if decrypted_path.exists() and list(decrypted_path.glob("**/*.db")):
            reply = QMessageBox.question(
                self,
                "数据已存在",
                "检测到已解密的数据库，是否直接使用？\n选择 '否' 将重新解密。",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self._load_decrypted_dbs(decrypted_path)
                return

        self._on_decrypt()

    def _on_decrypt(self):
        """解密数据库"""
        try:
            self.statusBar().showMessage("正在提取密钥...")
            QApplication.processEvents()

            # 提取密钥
            wechat_dir = config.wechat_data_dir or config.detect_wechat_data_dir()
            if not wechat_dir:
                QMessageBox.warning(self, "未找到微信数据", "请先在 文件 -> 加载微信数据 中选择微信数据目录。")
                return

            config.wechat_data_dir = wechat_dir
            keys = extract_all_keys(wechat_dir)

            if not keys:
                QMessageBox.warning(
                    self,
                    "未找到密钥",
                    "无法从微信进程内存中提取密钥。\n请确保:\n1. 微信正在运行\n2. 使用管理员权限运行本程序"
                )
                return

            self.statusBar().showMessage(f"找到 {len(keys)} 个密钥，正在解密...")
            QApplication.processEvents()

            # 解密
            decrypted_path = config.get_decrypted_db_path()
            decryptor = DBDecryptor(keys, decrypted_path)
            decrypted = decryptor.decrypt_all()

            config.decrypted_db_dir = decrypted_path
            config.save()

            self.statusBar().showMessage(f"解密完成，共 {len(decrypted)} 个数据库")
            QMessageBox.information(self, "解密完成", f"成功解密 {len(decrypted)} 个数据库！")

            # 加载数据
            self._load_decrypted_dbs(decrypted_path)

        except Exception as e:
            QMessageBox.critical(self, "解密失败", f"解密过程中发生错误:\n{str(e)}")
            self.statusBar().showMessage("解密失败")

    def _load_decrypted_dbs(self, decrypted_path: Path):
        """加载解密后的数据库"""
        try:
            self.statusBar().showMessage("正在加载数据库...")

            # 关闭旧连接
            if self.db_manager:
                self.db_manager.close_all()

            self.db_manager = DecryptedDBManager(decrypted_path)
            self.chat_dao = ChatDAO(self.db_manager)

            # 初始化联系人列表
            if self.contact_tree:
                self.contact_tree.deleteLater()

            self.contact_tree = ContactTree(self.chat_dao)
            self.contact_tree.contact_selected.connect(self._on_contact_selected)

            # 清空并重新设置联系人面板布局
            layout = QVBoxLayout(self.contact_panel)
            layout.setContentsMargins(0, 0, 0, 0)
            while layout.count():
                item = layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            layout.addWidget(self.contact_tree)

            # 初始化聊天视图
            if self.chat_view:
                self.chat_view.deleteLater()

            self.chat_view = ChatView(self.chat_dao)
            self.chat_view.export_requested.connect(self._on_export)

            chat_layout = QVBoxLayout(self.chat_panel)
            chat_layout.setContentsMargins(0, 0, 0, 0)
            while chat_layout.count():
                item = chat_layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            chat_layout.addWidget(self.chat_view)

            self.statusBar().showMessage("加载完成")

        except Exception as e:
            QMessageBox.critical(self, "加载失败", f"加载数据库时发生错误:\n{str(e)}")
            self.statusBar().showMessage("加载失败")

    def _on_contact_selected(self, talker: str):
        """选中联系人"""
        if self.chat_view:
            self.chat_view.load_chat(talker)

    def _on_export(self, talker: str):
        """导出聊天记录"""
        dialog = ExportDialog(self.chat_dao, talker, self)
        dialog.exec()

    def closeEvent(self, event):
        """关闭事件"""
        if self.db_manager:
            self.db_manager.close_all()
        event.accept()

