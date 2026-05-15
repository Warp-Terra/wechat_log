"""测试 Windows 密钥提取脚本"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# 将 scripts 目录加入路径
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from extract_keys import main as extract_main


class TestExtractKeysScript:
    """测试 extract_keys.py"""

    def test_no_args_shows_help(self, capsys):
        """测试无参数时显示帮助并退出"""
        with pytest.raises(SystemExit) as exc_info:
            extract_main([])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "Usage" in captured.err

    def test_nonexistent_dir(self, temp_dir, capsys):
        """测试数据目录不存在时提示错误"""
        fake_dir = temp_dir / "nonexistent"
        with pytest.raises(SystemExit) as exc_info:
            extract_main([str(fake_dir)])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "不存在" in captured.err

    def test_missing_db_storage(self, temp_dir, capsys):
        """测试缺少 db_storage 子目录时提示错误"""
        wechat_dir = temp_dir / "xwechat_files" / "wxid_test"
        wechat_dir.mkdir(parents=True)
        with pytest.raises(SystemExit) as exc_info:
            extract_main([str(wechat_dir)])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "db_storage" in captured.err

    def test_successful_extraction(self, temp_dir, capsys):
        """测试成功提取密钥并保存"""
        wechat_dir = temp_dir / "xwechat_files" / "wxid_test"
        db_storage = wechat_dir / "db_storage"
        db_storage.mkdir(parents=True)
        (db_storage / "test.db").write_bytes(b"\x00" * 4096)

        output_path = temp_dir / "keys.json"
        mock_keys = [
            {"db_path": str(db_storage / "test.db"), "key": "a" * 96, "enc_key": "a" * 64, "salt": "a" * 32, "relative_path": "test.db"}
        ]

        with patch("extract_keys.extract_all_keys", return_value=mock_keys):
            extract_main([str(wechat_dir), str(output_path)])

        captured = capsys.readouterr()
        assert "成功提取" in captured.out

    def test_default_output_path(self, temp_dir, monkeypatch, capsys):
        """测试默认输出路径"""
        wechat_dir = temp_dir / "xwechat_files" / "wxid_test"
        db_storage = wechat_dir / "db_storage"
        db_storage.mkdir(parents=True)
        (db_storage / "test.db").write_bytes(b"\x00" * 4096)

        monkeypatch.setenv("HOME", str(temp_dir))

        mock_keys = [
            {"db_path": str(db_storage / "test.db"), "key": "a" * 96, "enc_key": "a" * 64, "salt": "a" * 32, "relative_path": "test.db"}
        ]

        with patch("extract_keys.extract_all_keys", return_value=mock_keys):
            extract_main([str(wechat_dir)])

        captured = capsys.readouterr()
        assert "成功提取" in captured.out

    def test_debug_flag(self, temp_dir, capsys):
        """测试 --debug 参数传递"""
        wechat_dir = temp_dir / "xwechat_files" / "wxid_test"
        db_storage = wechat_dir / "db_storage"
        db_storage.mkdir(parents=True)
        (db_storage / "test.db").write_bytes(b"\x00" * 4096)

        mock_keys = []

        with patch("extract_keys.extract_all_keys", return_value=mock_keys) as mock_extract:
            extract_main([str(wechat_dir), "--debug"])

        mock_extract.assert_called_once()
        _, kwargs = mock_extract.call_args
        assert kwargs.get("debug") is True

    def test_import_error(self, temp_dir, capsys):
        """测试缺少 pymem 时提示错误"""
        wechat_dir = temp_dir / "xwechat_files" / "wxid_test"
        db_storage = wechat_dir / "db_storage"
        db_storage.mkdir(parents=True)
        (db_storage / "test.db").write_bytes(b"\x00" * 4096)

        with patch("extract_keys.extract_all_keys", side_effect=ImportError("需要安装 pymem")):
            with pytest.raises(SystemExit) as exc_info:
                extract_main([str(wechat_dir)])
            assert exc_info.value.code == 1
