"""测试数据库解密脚本"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from decrypt_db import main as decrypt_main


class TestDecryptDbScript:
    """测试 decrypt_db.py"""

    def test_no_args_shows_help(self, capsys):
        """测试无参数时显示帮助并退出"""
        with pytest.raises(SystemExit) as exc_info:
            decrypt_main([])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "Usage" in captured.err

    def test_keys_file_not_found(self, temp_dir, capsys):
        """测试密钥文件不存在时提示错误"""
        fake_keys = temp_dir / "fake_keys.json"
        with pytest.raises(SystemExit) as exc_info:
            decrypt_main([str(fake_keys)])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "不存在" in captured.err

    def test_invalid_keys_json(self, temp_dir, capsys):
        """测试密钥文件内容非法时提示错误"""
        keys_file = temp_dir / "keys.json"
        keys_file.write_text("not json")
        with pytest.raises(SystemExit) as exc_info:
            decrypt_main([str(keys_file)])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "JSON" in captured.err or "解析" in captured.err

    def test_successful_decryption(self, temp_dir, capsys):
        """测试成功解密数据库"""
        keys_file = temp_dir / "keys.json"
        keys = [
            {
                "db_path": str(temp_dir / "test.db"),
                "key": "a" * 96,
                "relative_path": "test.db",
            }
        ]
        keys_file.write_text(str(keys).replace("'", '"'))

        output_dir = temp_dir / "decrypted"

        mock_decryptor = MagicMock()
        mock_decryptor.decrypt_all.return_value = [output_dir / "test.db"]

        with patch("decrypt_db.DBDecryptor", return_value=mock_decryptor):
            decrypt_main([str(keys_file), str(output_dir)])

        captured = capsys.readouterr()
        assert "成功" in captured.out or "解密" in captured.out
        mock_decryptor.decrypt_all.assert_called_once()

    def test_default_output_path(self, temp_dir, monkeypatch, capsys):
        """测试默认输出路径"""
        keys_file = temp_dir / "keys.json"
        keys = [
            {
                "db_path": str(temp_dir / "test.db"),
                "key": "a" * 96,
                "relative_path": "test.db",
            }
        ]
        keys_file.write_text(str(keys).replace("'", '"'))

        monkeypatch.setenv("HOME", str(temp_dir))

        mock_decryptor = MagicMock()
        mock_decryptor.decrypt_all.return_value = []

        with patch("decrypt_db.DBDecryptor", return_value=mock_decryptor):
            decrypt_main([str(keys_file)])

        captured = capsys.readouterr()
        assert "解密" in captured.out
