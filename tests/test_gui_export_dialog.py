"""测试导出对话框"""

from unittest.mock import MagicMock, patch

import pytest
from PyQt6.QtWidgets import QMessageBox

from src.chat_dao import ChatDAO
from src.db_decryptor import DecryptedDBManager
from src.gui.export_dialog import ExportDialog


class TestExportDialog:
    """测试 ExportDialog"""

    @pytest.fixture
    def dialog(self, qtbot, decrypted_dir):
        db_manager = DecryptedDBManager(decrypted_dir)
        chat_dao = ChatDAO(db_manager)
        widget = ExportDialog(chat_dao, "wxid_friend1")
        qtbot.addWidget(widget)
        yield widget
        widget.close()
        db_manager.close_all()
        qtbot.wait(50)

    def test_window_title(self, dialog):
        """测试窗口标题"""
        assert dialog.windowTitle() == "导出聊天记录"

    def test_shows_contact_name(self, dialog):
        """测试显示联系人名称"""
        # 检查 QLabel 文本中包含联系人名称
        labels = [child for child in dialog.children() if hasattr(child, 'text')]
        texts = [l.text() for l in labels]
        assert any("老张" in t for t in texts)

    def test_format_options(self, dialog):
        """测试导出格式选项"""
        assert dialog.format_combo.count() == 3
        assert "Markdown" in dialog.format_combo.itemText(0)
        assert "TXT" in dialog.format_combo.itemText(1)
        assert "PDF" in dialog.format_combo.itemText(2)

    def test_format_options_windows(self, qtbot, decrypted_dir):
        """测试 Windows 下不显示 PDF 选项"""
        with patch("platform.system", return_value="Windows"):
            db_manager = DecryptedDBManager(decrypted_dir)
            chat_dao = ChatDAO(db_manager)
            dialog = ExportDialog(chat_dao, "wxid_friend1")
            qtbot.addWidget(dialog)
            try:
                assert dialog.format_combo.count() == 2
                assert "Markdown" in dialog.format_combo.itemText(0)
                assert "TXT" in dialog.format_combo.itemText(1)
                assert "PDF" not in dialog.format_combo.itemText(0)
                assert "PDF" not in dialog.format_combo.itemText(1)
            finally:
                dialog.close()
                db_manager.close_all()
                qtbot.wait(50)

    def test_default_path(self, dialog, temp_dir):
        """测试默认保存路径"""
        assert "老张_聊天记录" in dialog.path_edit.text()

    def test_browse_changes_path(self, dialog, qtbot, temp_dir):
        """测试浏览按钮可以更改路径"""
        from unittest.mock import patch
        new_path = str(temp_dir / "output.md")

        with patch('PyQt6.QtWidgets.QFileDialog.getSaveFileName', return_value=(new_path, '')):
            dialog._on_browse()

        assert dialog.path_edit.text() == new_path

    def test_export_markdown(self, dialog, qtbot, temp_dir):
        """测试导出 Markdown"""
        from unittest.mock import patch

        out_path = temp_dir / "test_export.md"
        dialog.path_edit.setText(str(out_path))
        dialog.format_combo.setCurrentIndex(0)  # Markdown

        with patch.object(QMessageBox, 'information'):
            dialog._on_export()

        assert out_path.exists()
        content = out_path.read_text(encoding="utf-8")
        assert "老张" in content
        assert "你好" in content

    def test_export_txt(self, dialog, qtbot, temp_dir):
        """测试导出 TXT"""
        from unittest.mock import patch

        out_path = temp_dir / "test_export.txt"
        dialog.path_edit.setText(str(out_path))
        dialog.format_combo.setCurrentIndex(1)  # TXT

        with patch.object(QMessageBox, 'information'):
            dialog._on_export()

        assert out_path.exists()
        content = out_path.read_text(encoding="utf-8")
        assert "老张" in content

    def test_export_creates_parent_dirs(self, dialog, qtbot, temp_dir):
        """测试导出创建父目录"""
        from unittest.mock import patch

        out_path = temp_dir / "nested" / "deep" / "test.md"
        dialog.path_edit.setText(str(out_path))
        dialog.format_combo.setCurrentIndex(0)

        with patch.object(QMessageBox, 'information'):
            dialog._on_export()

        assert out_path.exists()

    def test_browse_pdf(self, dialog, qtbot):
        """测试浏览按钮选择 PDF 格式"""
        from unittest.mock import patch
        dialog.format_combo.setCurrentIndex(2)  # PDF
        with patch('PyQt6.QtWidgets.QFileDialog.getSaveFileName', return_value=("/tmp/test", '')):
            dialog._on_browse()
        assert dialog.path_edit.text().endswith(".pdf")

    def test_browse_txt(self, dialog, qtbot):
        """测试浏览按钮选择 TXT 格式"""
        from unittest.mock import patch
        dialog.format_combo.setCurrentIndex(1)  # TXT
        with patch('PyQt6.QtWidgets.QFileDialog.getSaveFileName', return_value=("/tmp/test", '')):
            dialog._on_browse()
        assert dialog.path_edit.text().endswith(".txt")

    def test_browse_suffix_append(self, dialog, qtbot):
        """测试浏览时自动追加后缀"""
        from unittest.mock import patch
        dialog.format_combo.setCurrentIndex(0)  # Markdown
        with patch('PyQt6.QtWidgets.QFileDialog.getSaveFileName', return_value=("/tmp/test", '')):
            dialog._on_browse()
        assert dialog.path_edit.text().endswith(".md")

    def test_export_pdf_branch(self, dialog, qtbot, temp_dir):
        """测试导出 PDF 分支"""
        from unittest.mock import patch
        import sys
        out_path = temp_dir / "test.pdf"
        dialog.path_edit.setText(str(out_path))
        dialog.format_combo.setCurrentIndex(2)  # PDF

        mock_html = MagicMock()
        mock_pdf_class = MagicMock(return_value=mock_html)
        with patch.dict(sys.modules, {"weasyprint": MagicMock(HTML=mock_pdf_class, CSS=MagicMock)}):
            with patch.object(QMessageBox, 'information'):
                dialog._on_export()

        mock_pdf_class.assert_called_once()
        mock_html.write_pdf.assert_called_once_with(str(out_path))

    def test_export_exception(self, dialog, qtbot, temp_dir):
        """测试导出异常处理"""
        from unittest.mock import patch
        out_path = temp_dir / "test.md"
        dialog.path_edit.setText(str(out_path))
        dialog.format_combo.setCurrentIndex(0)

        with patch.object(dialog.export_engine, 'export_markdown', side_effect=RuntimeError("模拟导出失败")):
            with patch.object(QMessageBox, 'critical') as mock_critical:
                dialog._on_export()
                mock_critical.assert_called_once()
