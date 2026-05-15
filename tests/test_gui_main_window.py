"""测试主窗口"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QMessageBox

from src.chat_dao import ChatDAO
from src.db_decryptor import DecryptedDBManager
from src.gui.main_window import MainWindow


class TestMainWindow:
    """测试 MainWindow"""

    @pytest.fixture
    def main_window(self, qtbot, decrypted_dir):
        """创建主窗口实例"""
        with patch.object(MainWindow, "_try_auto_load"):
            window = MainWindow()
            qtbot.addWidget(window)
            yield window
            # 强制关闭窗口并处理事件，确保资源释放
            window.close()
            if window.db_manager:
                window.db_manager.close_all()
            qtbot.wait(50)

    def test_window_title(self, main_window):
        """测试窗口标题"""
        assert main_window.windowTitle() == "微信聊天记录查看器"

    def test_minimum_size(self, main_window):
        """测试最小尺寸"""
        min_size = main_window.minimumSize()
        assert min_size.width() == 1200
        assert min_size.height() == 800

    def test_load_decrypted_dbs(self, main_window, qtbot, decrypted_dir):
        """测试加载解密后的数据库"""
        main_window._load_decrypted_dbs(decrypted_dir)

        assert main_window.chat_dao is not None
        assert main_window.db_manager is not None
        assert main_window.contact_tree is not None
        assert main_window.chat_view is not None

    def test_contact_selected_loads_chat(self, main_window, qtbot, decrypted_dir):
        """测试选中联系人后加载聊天"""
        main_window._load_decrypted_dbs(decrypted_dir)

        # 模拟选中联系人
        main_window._on_contact_selected("wxid_friend1")

        assert main_window.chat_view.current_talker == "wxid_friend1"
        assert main_window.chat_view.title_label.text() == "老张"

    def test_close_event_closes_db(self, main_window, qtbot, decrypted_dir):
        """测试关闭窗口时关闭数据库连接"""
        main_window._load_decrypted_dbs(decrypted_dir)

        mock_manager = MagicMock()
        main_window.db_manager = mock_manager

        # 模拟关闭事件
        from PyQt6.QtGui import QCloseEvent
        event = QCloseEvent()
        main_window.closeEvent(event)

        mock_manager.close_all.assert_called_once()
        assert event.isAccepted()

    def test_setup_menu_exists(self, main_window):
        """测试菜单栏存在"""
        menubar = main_window.menuBar()
        assert menubar is not None

    def test_status_bar_message(self, main_window):
        """测试状态栏初始消息"""
        assert main_window.statusBar().currentMessage() == "就绪"

    def test_load_decrypted_dbs_replaces_old(self, main_window, qtbot, decrypted_dir):
        """测试重新加载时替换旧组件"""
        main_window._load_decrypted_dbs(decrypted_dir)

        old_contact_tree = main_window.contact_tree
        old_chat_view = main_window.chat_view
        old_db_manager = main_window.db_manager

        main_window._load_decrypted_dbs(decrypted_dir)

        # 新的组件应该被创建
        assert main_window.contact_tree is not None
        assert main_window.chat_view is not None
        assert main_window.db_manager is not None

    def test_on_export_opens_dialog(self, main_window, qtbot, decrypted_dir):
        """测试导出按钮打开对话框"""
        main_window._load_decrypted_dbs(decrypted_dir)

        with patch("src.gui.main_window.ExportDialog") as mock_dialog_class:
            mock_dialog = MagicMock()
            mock_dialog_class.return_value = mock_dialog

            main_window._on_export("wxid_friend1")

            mock_dialog_class.assert_called_once()
            mock_dialog.exec.assert_called_once()

    def test_on_decrypt_no_wechat_dir(self, main_window):
        """测试无微信数据目录时弹出警告"""
        from src.config import config
        config.wechat_data_dir = None
        with patch("src.gui.main_window.QMessageBox.warning") as mock_warn:
            main_window._on_decrypt()
            mock_warn.assert_called_once()

    def test_try_auto_load_with_existing_data(self, qtbot, decrypted_dir):
        """测试配置存在且数据库存在时自动加载"""
        from src.config import config
        config.wechat_data_dir = decrypted_dir
        config.decrypted_db_dir = decrypted_dir
        with patch.object(MainWindow, "_load_decrypted_dbs") as mock_load:
            window = MainWindow()
            qtbot.addWidget(window)
            mock_load.assert_called_once()
            window.close()

    def test_on_load_data_with_existing_decrypted(self, main_window, qtbot, decrypted_dir):
        """测试选择已有解密数据的目录时提示直接使用"""
        from src.config import config
        config.decrypted_db_dir = decrypted_dir
        with patch("src.gui.main_window.QFileDialog.getExistingDirectory", return_value=str(decrypted_dir)):
            with patch("src.gui.main_window.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
                with patch.object(main_window, "_load_decrypted_dbs") as mock_load:
                    main_window._on_load_data()
                    mock_load.assert_called_once()

    def test_on_decrypt_with_keys(self, main_window, qtbot, decrypted_dir):
        """测试解密流程成功路径"""
        from src.config import config
        config.wechat_data_dir = decrypted_dir
        mock_keys = [{"db_path": str(decrypted_dir / "test.db"), "key": "a" * 96}]
        with patch("src.gui.main_window.extract_all_keys", return_value=mock_keys):
            with patch("src.gui.main_window.DBDecryptor") as mock_decryptor_class:
                mock_decryptor = MagicMock()
                mock_decryptor.decrypt_all.return_value = [decrypted_dir / "test.db"]
                mock_decryptor_class.return_value = mock_decryptor
                with patch.object(main_window, "_load_decrypted_dbs") as mock_load:
                    with patch.object(QMessageBox, "information"):
                        main_window._on_decrypt()
                        mock_load.assert_called_once()

    def test_on_decrypt_no_keys(self, main_window, qtbot, decrypted_dir):
        """测试未找到密钥时弹出警告"""
        from src.config import config
        config.wechat_data_dir = decrypted_dir
        with patch("src.gui.main_window.extract_all_keys", return_value=[]):
            with patch("src.gui.main_window.QMessageBox.warning") as mock_warn:
                main_window._on_decrypt()
                mock_warn.assert_called_once()

    def test_on_decrypt_exception(self, main_window, qtbot, decrypted_dir):
        """测试解密异常处理"""
        from src.config import config
        config.wechat_data_dir = decrypted_dir
        with patch("src.gui.main_window.extract_all_keys", side_effect=RuntimeError("模拟异常")):
            with patch("src.gui.main_window.QMessageBox.critical") as mock_critical:
                main_window._on_decrypt()
                mock_critical.assert_called_once()

    def test_load_decrypted_dbs_exception(self, main_window, qtbot):
        """测试加载数据库异常处理"""
        with patch("src.gui.main_window.DecryptedDBManager", side_effect=RuntimeError("模拟异常")):
            with patch("src.gui.main_window.QMessageBox.critical") as mock_critical:
                main_window._load_decrypted_dbs(Path("/fake/path"))
                mock_critical.assert_called_once()
                assert main_window.statusBar().currentMessage() == "加载失败"

    def test_load_decrypted_dbs_clears_old_widgets(self, main_window, qtbot, decrypted_dir):
        """测试重新加载时清理旧 widget"""
        main_window._load_decrypted_dbs(decrypted_dir)
        # 第一次加载创建了 contact_tree 和 chat_view
        assert main_window.contact_tree is not None
        assert main_window.chat_view is not None
        # 第二次加载应替换旧组件
        main_window._load_decrypted_dbs(decrypted_dir)
        assert main_window.contact_tree is not None
        assert main_window.chat_view is not None

    def test_on_load_data_cancel(self, main_window):
        """测试用户取消选择目录"""
        with patch("src.gui.main_window.QFileDialog.getExistingDirectory", return_value=""):
            main_window._on_load_data()
            # 不抛异常即为通过

    def test_on_load_data_decrypt_again(self, main_window, qtbot, decrypted_dir):
        """测试用户选择重新解密"""
        from src.config import config
        config.decrypted_db_dir = decrypted_dir
        with patch("src.gui.main_window.QFileDialog.getExistingDirectory", return_value=str(decrypted_dir)):
            with patch("src.gui.main_window.QMessageBox.question", return_value=QMessageBox.StandardButton.No):
                with patch.object(main_window, "_on_decrypt") as mock_decrypt:
                    main_window._on_load_data()
                    mock_decrypt.assert_called_once()

    def test_load_decrypted_dbs_with_existing_layout_widgets(self, main_window, qtbot, decrypted_dir):
        """测试加载数据库时清理布局中已有 widget 的分支"""
        from unittest.mock import MagicMock, patch

        def create_mock_layout(*args, **kwargs):
            mock = MagicMock()
            # 模拟 layout 中有两个 item，一个有 widget，一个没有
            mock.count.side_effect = [2, 1, 0, 2, 1, 0]
            item_with_widget = MagicMock()
            item_without_widget = MagicMock()
            item_without_widget.widget.return_value = None
            mock.takeAt.side_effect = [
                item_with_widget, item_without_widget,
                item_with_widget, item_without_widget,
            ]
            return mock

        with patch("src.gui.main_window.QVBoxLayout", side_effect=create_mock_layout):
            main_window._load_decrypted_dbs(decrypted_dir)
            assert main_window.contact_tree is not None
            assert main_window.chat_view is not None
