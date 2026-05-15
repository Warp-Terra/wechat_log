"""测试数据库解密模块（手动 AES 解密版）"""

import shutil
import sqlite3
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from Crypto.Cipher import AES

from src.db_decryptor import (
    DBDecryptor,
    DecryptedDBManager,
    decrypt_page,
    decrypt_db_to_memory,
    PAGE_SZ,
    RESERVE_SZ,
    SALT_SZ,
    SQLITE_HDR,
)


class TestDecryptPage:
    """测试单页解密函数"""

    def test_decrypt_page_1(self):
        """测试第 1 页解密"""
        enc_key = b"a" * 32  # 32 字节 AES 密钥
        iv = b"i" * 16

        # 构造原始第 1 页：SQLite 头 + 数据 + reserve
        original = SQLITE_HDR + b"X" * (PAGE_SZ - len(SQLITE_HDR) - RESERVE_SZ) + b"\x00" * RESERVE_SZ
        assert len(original) == PAGE_SZ

        # 加密（模拟 SQLCipher 的加密方式）
        encrypted_data = original[len(SQLITE_HDR):PAGE_SZ - RESERVE_SZ]
        cipher = AES.new(enc_key, AES.MODE_CBC, iv)
        ciphertext = cipher.encrypt(encrypted_data)

        # 构造加密页面：salt + ciphertext + iv + hmac_placeholder
        salt = b"s" * SALT_SZ
        hmac_placeholder = b"h" * 64
        encrypted_page = salt + ciphertext + iv + hmac_placeholder
        assert len(encrypted_page) == PAGE_SZ

        # 解密
        result = decrypt_page(enc_key, encrypted_page, pgno=1)

        assert len(result) == PAGE_SZ
        assert result[:len(SQLITE_HDR)] == SQLITE_HDR
        assert result[len(SQLITE_HDR):PAGE_SZ - RESERVE_SZ] == b"X" * (PAGE_SZ - len(SQLITE_HDR) - RESERVE_SZ)

    def test_decrypt_page_2(self):
        """测试第 2+ 页解密"""
        enc_key = b"b" * 32
        iv = b"j" * 16

        # 构造原始第 2 页：数据 + reserve
        original = b"Y" * (PAGE_SZ - RESERVE_SZ) + b"\x00" * RESERVE_SZ

        # 加密
        cipher = AES.new(enc_key, AES.MODE_CBC, iv)
        ciphertext = cipher.encrypt(original[:PAGE_SZ - RESERVE_SZ])

        # 构造加密页面
        hmac_placeholder = b"h" * 64
        encrypted_page = ciphertext + iv + hmac_placeholder
        assert len(encrypted_page) == PAGE_SZ

        # 解密
        result = decrypt_page(enc_key, encrypted_page, pgno=2)

        assert len(result) == PAGE_SZ
        assert result[:PAGE_SZ - RESERVE_SZ] == b"Y" * (PAGE_SZ - RESERVE_SZ)


class TestDecryptDBToMemory:
    """测试解密整个数据库到内存"""

    def test_decrypt_db_to_memory(self, temp_dir):
        """测试解密完整的 2 页数据库"""
        enc_key = b"c" * 32
        iv1 = b"i" * 16
        iv2 = b"j" * 16

        # 构造第 1 页
        page1_original = SQLITE_HDR + b"A" * (PAGE_SZ - len(SQLITE_HDR) - RESERVE_SZ) + b"\x00" * RESERVE_SZ
        cipher1 = AES.new(enc_key, AES.MODE_CBC, iv1)
        page1_encrypted = b"s" * SALT_SZ + cipher1.encrypt(page1_original[len(SQLITE_HDR):PAGE_SZ - RESERVE_SZ]) + iv1 + b"h" * 64

        # 构造第 2 页
        page2_original = b"B" * (PAGE_SZ - RESERVE_SZ) + b"\x00" * RESERVE_SZ
        cipher2 = AES.new(enc_key, AES.MODE_CBC, iv2)
        page2_encrypted = cipher2.encrypt(page2_original[:PAGE_SZ - RESERVE_SZ]) + iv2 + b"h" * 64

        db_path = temp_dir / "test_encrypted.db"
        with open(db_path, "wb") as f:
            f.write(page1_encrypted)
            f.write(page2_encrypted)

        # 解密
        result = decrypt_db_to_memory(db_path, enc_key)

        assert len(result) == PAGE_SZ * 2
        assert result[:len(SQLITE_HDR)] == SQLITE_HDR
        assert result[PAGE_SZ:PAGE_SZ + (PAGE_SZ - RESERVE_SZ)] == b"B" * (PAGE_SZ - RESERVE_SZ)


class TestDecryptedDBManager:
    """测试 DecryptedDBManager"""

    @pytest.fixture
    def manager(self, decrypted_dir):
        """创建并自动清理的 DecryptedDBManager"""
        m = DecryptedDBManager(decrypted_dir)
        yield m
        m.close_all()

    def test_get_connection(self, manager):
        """测试获取数据库连接"""
        conn = manager.get_connection("contact/contact.db")

        assert conn is not None
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        assert "Contact" in tables

    def test_get_connection_caches(self, manager):
        """测试连接缓存"""
        conn1 = manager.get_connection("contact/contact.db")
        conn2 = manager.get_connection("contact/contact.db")

        assert conn1 is conn2

    def test_get_connection_not_found(self, manager):
        """测试数据库不存在时抛出异常"""
        with pytest.raises(FileNotFoundError):
            manager.get_connection("nonexistent.db")

    def test_list_databases(self, manager):
        """测试列出所有数据库"""
        databases = manager.list_databases()

        assert len(databases) > 0
        assert all(db.suffix == ".db" for db in databases)

    def test_close_all(self, manager):
        """测试关闭所有连接"""
        conn = manager.get_connection("contact/contact.db")

        manager.close_all()
        with pytest.raises(sqlite3.ProgrammingError):
            conn.cursor().execute("SELECT 1")

    def test_context_manager(self, decrypted_dir):
        """测试上下文管理器"""
        with DecryptedDBManager(decrypted_dir) as manager:
            conn = manager.get_connection("contact/contact.db")
            assert conn is not None


def _create_encrypted_page(enc_key_hex: str) -> bytes:
    """构造一个有效的加密第 1 页（用于测试）"""
    enc_key = bytes.fromhex(enc_key_hex)
    iv = b"t" * 16

    # 原始页面：SQLite 头 + 数据 + reserve(80 字节零)
    page_original = SQLITE_HDR + b"A" * (PAGE_SZ - len(SQLITE_HDR) - RESERVE_SZ) + b"\x00" * RESERVE_SZ

    # 加密
    to_encrypt = page_original[16:PAGE_SZ - RESERVE_SZ]
    cipher = AES.new(enc_key, AES.MODE_CBC, iv)
    ciphertext = cipher.encrypt(to_encrypt)
    encrypted_page = b"s" * SALT_SZ + ciphertext + iv + b"h" * 64

    return encrypted_page


def _create_encrypted_sqlite(db_path: Path, enc_key_hex: str) -> None:
    """创建一个模拟的加密 SQLite 文件（用于测试）"""
    with open(db_path, "wb") as f:
        f.write(_create_encrypted_page(enc_key_hex))


class TestDBDecryptor:
    """测试 DBDecryptor"""

    def test_decryptor_init_creates_dir(self, temp_dir):
        """测试初始化时创建输出目录"""
        output_dir = temp_dir / "new_output"
        assert not output_dir.exists()

        decryptor = DBDecryptor([], output_dir)
        assert output_dir.exists()

    @patch("src.db_decryptor.sqlite3.connect")
    def test_decrypt_single_success(self, mock_connect, temp_dir):
        """测试解密单个数据库成功"""
        output_dir = temp_dir / "decrypted"
        key_info = {
            "db_path": str(temp_dir / "test.db"),
            "enc_key": "c" * 64,
            "relative_path": "test.db"
        }

        _create_encrypted_sqlite(temp_dir / "test.db", "c" * 64)

        mock_conn = MagicMock()
        mock_connect.return_value = mock_conn

        decryptor = DBDecryptor([key_info], output_dir)
        result = decryptor._decrypt_single(key_info)

        assert result is not None
        assert result == output_dir / "test.db"
        assert result.exists()
        mock_connect.assert_called_once()

        # 验证解密后的文件前 16 字节是 SQLite 头
        with open(result, "rb") as f:
            header = f.read(16)
        assert header == SQLITE_HDR

    def test_decrypt_all_empty_keys(self, temp_dir):
        """测试空密钥列表返回空"""
        output_dir = temp_dir / "out"
        decryptor = DBDecryptor([], output_dir)
        result = decryptor.decrypt_all()
        assert result == []

    def test_do_decrypt_invalid_key(self, temp_dir):
        """测试无效密钥时抛出异常"""
        output_dir = temp_dir / "decrypted"
        key_info = {
            "db_path": str(temp_dir / "test.db"),
            "enc_key": "d" * 64,
            "relative_path": "test.db"
        }

        # 写入随机数据（无效加密文件）
        with open(temp_dir / "test.db", "wb") as f:
            f.write(b"\x00" * PAGE_SZ)

        decryptor = DBDecryptor([key_info], output_dir)
        with pytest.raises(RuntimeError, match="解密后文件无效"):
            decryptor._decrypt_single(key_info)

    @patch("src.db_decryptor.sqlite3.connect")
    def test_decrypt_all_exception_handling(self, mock_connect, temp_dir):
        """测试 decrypt_all 中单个失败时继续处理其他密钥"""
        output_dir = temp_dir / "decrypted"

        key1 = {"db_path": str(temp_dir / "a.db"), "enc_key": "a" * 64, "relative_path": "a.db"}
        key2 = {"db_path": str(temp_dir / "b.db"), "enc_key": "b" * 64, "relative_path": "b.db"}

        _create_encrypted_sqlite(temp_dir / "a.db", "a" * 64)
        _create_encrypted_sqlite(temp_dir / "b.db", "b" * 64)

        mock_connect.return_value = MagicMock()

        decryptor = DBDecryptor([key1, key2], output_dir)

        # 让第一个数据库解密失败
        call_count = [0]
        original_do_decrypt = decryptor._do_decrypt

        def side_effect_do_decrypt(src, enc_key, out):
            call_count[0] += 1
            if call_count[0] == 1:
                raise RuntimeError("模拟解密失败")
            original_do_decrypt(src, enc_key, out)

        decryptor._do_decrypt = side_effect_do_decrypt

        result = decryptor.decrypt_all()

        assert len(result) == 1
        assert result[0] == output_dir / "b.db"

    @patch("src.db_decryptor.shutil.copy2", side_effect=shutil.copy2)
    @patch("src.db_decryptor.sqlite3.connect")
    def test_decrypt_permission_error(self, mock_connect, mock_copy, temp_dir):
        """测试文件被占用时复制到临时位置解密"""
        output_dir = temp_dir / "decrypted"
        key_info = {
            "db_path": str(temp_dir / "locked.db"),
            "enc_key": "e" * 64,
            "relative_path": "locked.db"
        }

        _create_encrypted_sqlite(temp_dir / "locked.db", "e" * 64)

        mock_connect.return_value = MagicMock()
        decryptor = DBDecryptor([key_info], output_dir)

        # 第一次调用抛出 PermissionError，第二次成功
        call_count = [0]
        original_do_decrypt = decryptor._do_decrypt

        def side_effect_do_decrypt(src, enc_key, out):
            call_count[0] += 1
            if call_count[0] == 1:
                raise PermissionError("文件被占用")
            original_do_decrypt(src, enc_key, out)

        decryptor._do_decrypt = side_effect_do_decrypt

        result = decryptor._decrypt_single(key_info)

        assert result is not None
        assert call_count[0] == 2
