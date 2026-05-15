"""测试导出引擎"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.chat_dao import ChatDAO
from src.db_decryptor import DecryptedDBManager
from src.export_engine import ExportEngine


class TestExportEngine:
    """测试 ExportEngine"""

    @pytest.fixture
    def engine(self, decrypted_dir):
        db_manager = DecryptedDBManager(decrypted_dir)
        chat_dao = ChatDAO(db_manager)
        yield ExportEngine(chat_dao)
        db_manager.close_all()

    def test_export_markdown(self, engine, temp_dir):
        """测试 Markdown 导出"""
        out_path = temp_dir / "test.md"
        result = engine.export_markdown("wxid_friend1", out_path)

        assert result.exists()
        content = result.read_text(encoding="utf-8")
        assert "与 老张 的聊天记录" in content
        assert "你好！" in content
        assert "你好，有什么可以帮你的？" in content
        assert "---" in content

    def test_export_txt(self, engine, temp_dir):
        """测试 TXT 导出"""
        out_path = temp_dir / "test.txt"
        result = engine.export_txt("wxid_friend1", out_path)

        assert result.exists()
        content = result.read_text(encoding="utf-8")
        assert "与 老张 的聊天记录" in content
        assert "你好" in content

    def test_export_with_nonexistent_talker(self, engine, temp_dir):
        """测试导出不存在联系人的聊天记录"""
        out_path = temp_dir / "empty.md"
        result = engine.export_markdown("nonexistent", out_path)

        assert result.exists()
        content = result.read_text(encoding="utf-8")
        assert "nonexistent" in content

    def test_export_creates_parent_dir(self, engine, temp_dir):
        """测试导出自动创建父目录"""
        out_path = temp_dir / "nested" / "deep" / "test.md"
        result = engine.export_markdown("wxid_friend1", out_path)

        assert result.exists()

    def test_render_pdf_html(self, engine):
        """测试 PDF HTML 模板渲染"""
        messages = engine.chat_dao.get_messages("wxid_friend1")
        contact = engine.chat_dao.get_contact_by_username("wxid_friend1")

        html = engine._render_pdf_html(messages, contact, "nonexistent.html")

        assert "老张" in html
        assert "你好！" in html
        assert "<!DOCTYPE html>" in html
        assert "<html>" in html

    def test_render_pdf_html_no_contact(self, engine):
        """测试无联系人时的 HTML 渲染"""
        messages = engine.chat_dao.get_messages("wxid_friend1")
        html = engine._render_pdf_html(messages, None, "nonexistent.html")

        assert "聊天记录" in html

    def test_render_pdf_html_empty_messages(self, engine):
        """测试空消息列表的 HTML 渲染"""
        html = engine._render_pdf_html([], None, "nonexistent.html")
        assert "<!DOCTYPE html>" in html
        assert "聊天记录" in html

    def test_render_pdf_html_multi_day(self, engine):
        """测试跨天消息的 HTML 渲染，覆盖 day_messages 非空时 append 分支"""
        from src.chat_dao import Message
        # 创建两天不同日期的消息
        msg1 = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=1, SubType=0,
                       IsSender=0, CreateTime=1714867200, StrTalker="wxid_friend1", StrContent="昨天")
        msg2 = Message(localId=2, TalkerId=1, MsgSvrID=2, Type=1, SubType=0,
                       IsSender=0, CreateTime=1714953600, StrTalker="wxid_friend1", StrContent="今天")
        html = engine._render_pdf_html([msg1, msg2], None, "nonexistent.html")
        assert "昨天" in html
        assert "今天" in html

    def test_default_pdf_template(self):
        """测试默认 PDF 模板不为空"""
        template = ExportEngine._get_default_pdf_template()
        assert len(template) > 0
        assert "{{ title }}" in template
        assert "{% for day in days %}" in template
        assert "{{ export_time }}" in template

    def test_export_pdf_weasyprint_not_installed(self, engine, temp_dir):
        """测试 weasyprint 未安装时抛出 ImportError"""
        out_path = temp_dir / "test.pdf"
        with patch.dict(sys.modules, {"weasyprint": None}):
            with pytest.raises(ImportError, match="weasyprint"):
                engine.export_pdf("wxid_friend1", out_path)

    def test_export_pdf_weasyprint_windows(self, engine, temp_dir):
        """测试 Windows 下 weasyprint 未安装时提示使用其他格式"""
        out_path = temp_dir / "test.pdf"
        with patch.dict(sys.modules, {"weasyprint": None}):
            with patch("platform.system", return_value="Windows"):
                with pytest.raises(ImportError, match="暂不支持 PDF"):
                    engine.export_pdf("wxid_friend1", out_path)

    def test_export_pdf_success(self, engine, temp_dir):
        """测试 PDF 导出成功"""
        out_path = temp_dir / "test.pdf"

        mock_html = MagicMock()
        mock_pdf_class = MagicMock(return_value=mock_html)

        with patch.dict(sys.modules, {"weasyprint": MagicMock(HTML=mock_pdf_class, CSS=MagicMock)}):
            result = engine.export_pdf("wxid_friend1", out_path)

        assert result == out_path
        assert out_path.parent.exists()
        mock_pdf_class.assert_called_once()
        mock_html.write_pdf.assert_called_once_with(str(out_path))
