"""测试密钥提取模块"""

import hashlib
import hmac
import json
import struct
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.key_extractor import (
    KeyExtractor,
    collect_db_salts,
    extract_all_keys,
    read_db_salt,
    verify_enc_key,
)


class TestVerifyEncKey:
    """测试 verify_enc_key 函数"""

    def test_verify_key_no_file(self, temp_dir):
        """测试数据库文件不存在时返回 False"""
        result = verify_enc_key(bytes.fromhex("a" * 64), b"")
        assert result is False

    def test_verify_key_small_file(self, temp_dir):
        """测试过小的文件返回 False"""
        db_path = temp_dir / "small.db"
        db_path.write_bytes(b"tiny")
        with open(db_path, "rb") as f:
            page = f.read(4096)
        result = verify_enc_key(bytes.fromhex("a" * 64), page)
        assert result is False

    def test_verify_key_valid(self, temp_dir):
        """测试验证有效密钥（按 wechat-decrypt 逻辑）"""
        enc_key = bytes.fromhex("a" * 64)
        salt = bytes.fromhex("b" * 32)

        # 构造可通过验证的 page
        mac_salt = bytes(b ^ 0x3A for b in salt)
        mac_key = hashlib.pbkdf2_hmac("sha512", enc_key, mac_salt, 2, dklen=32)

        # page1 layout: salt(16) + data_for_hmac(4016) + hmac(64) = 4096
        # data_for_hmac includes encrypted payload + iv
        data_for_hmac = b"\x00" * 4016
        page = salt + data_for_hmac
        hm = hmac.new(mac_key, data_for_hmac, hashlib.sha512)
        hm.update(struct.pack("<I", 1))
        page += hm.digest()

        assert len(page) == 4096
        result = verify_enc_key(enc_key, page)
        assert result is True

    def test_verify_key_invalid(self, temp_dir):
        """测试错误密钥返回 False"""
        enc_key = bytes.fromhex("a" * 64)
        salt = bytes.fromhex("b" * 32)

        mac_salt = bytes(b ^ 0x3A for b in salt)
        mac_key = hashlib.pbkdf2_hmac("sha512", enc_key, mac_salt, 2, dklen=32)

        data_for_hmac = b"\x00" * 4016
        page = salt + data_for_hmac
        hm = hmac.new(mac_key, data_for_hmac, hashlib.sha512)
        hm.update(struct.pack("<I", 1))
        page += hm.digest()

        wrong_key = bytes.fromhex("c" * 64)
        result = verify_enc_key(wrong_key, page)
        assert result is False


class TestReadDbSalt:
    """测试 read_db_salt 函数"""

    def test_encrypted_db(self, temp_dir):
        """测试加密数据库返回 salt"""
        db_path = temp_dir / "enc.db"
        salt = bytes.fromhex("aabbccdd" * 4)
        db_path.write_bytes(salt + b"\x00" * 4080)
        result = read_db_salt(db_path)
        assert result == "aabbccdd" * 4

    def test_plaintext_db(self, temp_dir):
        """测试明文数据库返回 None"""
        db_path = temp_dir / "plain.db"
        db_path.write_bytes(b"SQLite format 3\x00" + b"\x00" * 4080)
        result = read_db_salt(db_path)
        assert result is None

    def test_small_file(self, temp_dir):
        """测试小文件返回 None"""
        db_path = temp_dir / "small.db"
        db_path.write_bytes(b"tiny")
        result = read_db_salt(db_path)
        assert result is None

    def test_nonexistent_file(self, temp_dir):
        """测试不存在的文件返回 None"""
        result = read_db_salt(temp_dir / "no.db")
        assert result is None


class TestCollectDbSalts:
    """测试 collect_db_salts 函数"""

    def test_collect_salts(self, temp_dir):
        """测试收集多个数据库的 salt"""
        db1 = temp_dir / "msg.db"
        db2 = temp_dir / "sub" / "contact.db"
        db2.parent.mkdir(parents=True)
        plain = temp_dir / "plain.db"

        db1.write_bytes(bytes.fromhex("1111" * 8) + b"\x00" * 4080)
        db2.write_bytes(bytes.fromhex("2222" * 8) + b"\x00" * 4080)
        plain.write_bytes(b"SQLite format 3\x00" + b"\x00" * 4080)

        salts = collect_db_salts(temp_dir)
        assert len(salts) == 2
        assert salts["msg.db"] == "1111" * 8
        assert salts["sub/contact.db"] == "2222" * 8

    def test_no_dbs(self, temp_dir):
        """测试没有数据库时返回空字典"""
        salts = collect_db_salts(temp_dir)
        assert salts == {}


class TestKeyExtractor:
    """测试 KeyExtractor"""

    @pytest.fixture
    def mock_pymem_module(self):
        """创建模拟的 pymem 模块"""
        mock_module = MagicMock()
        mock_pm = MagicMock()
        mock_module.Pymem.return_value = mock_pm

        class ProcessNotFound(Exception):
            pass
        mock_module.exception.ProcessNotFound = ProcessNotFound

        class WinAPIError(Exception):
            def __init__(self, msg):
                super().__init__(msg)
                self.error_code = 87
        mock_module.exception.WinAPIError = WinAPIError

        return mock_module, mock_pm

    def test_extract_all_keys_no_process(self, temp_dir, mock_pymem_module):
        """测试未找到微信进程时返回空列表"""
        mock_module, _ = mock_pymem_module
        mock_module.Pymem.side_effect = mock_module.exception.ProcessNotFound("Weixin.exe")

        db_storage = temp_dir / "db_storage"
        db_storage.mkdir()
        (db_storage / "test.db").write_bytes(bytes.fromhex("aabb" * 8) + b"\x00" * 4080)

        with patch.dict(sys.modules, {"pymem": mock_module}):
            extractor = KeyExtractor(db_storage)
            keys = extractor.extract_all_keys()
            assert keys == []

    def test_extract_all_keys_no_keys_found(self, temp_dir, mock_pymem_module):
        """测试内存中没有密钥时返回空列表"""
        mock_module, mock_pm = mock_pymem_module

        mock_mbi = MagicMock()
        mock_mbi.BaseAddress = 0x1000
        mock_mbi.RegionSize = 0x1000
        mock_mbi.State = 0x1000
        mock_mbi.Protect = 0x04

        db_storage = temp_dir / "db_storage"
        db_storage.mkdir()
        (db_storage / "test.db").write_bytes(bytes.fromhex("aabb" * 8) + b"\x00" * 4080)

        with patch.dict(sys.modules, {"pymem": mock_module}):
            with patch.object(KeyExtractor, "_enum_memory_regions", return_value=[mock_mbi]):
                mock_pm.read_bytes.return_value = b"no keys here"
                extractor = KeyExtractor(db_storage)
                keys = extractor.extract_all_keys()
                assert keys == []

    def test_save_keys(self, temp_dir):
        """测试保存密钥"""
        keys = [
            {"db_path": "/a/b.db", "key": "key1", "enc_key": "e1", "salt": "s1"},
            {"db_path": "/c/d.db", "key": "key2", "enc_key": "e2", "salt": "s2"},
        ]
        output = temp_dir / "keys.json"
        KeyExtractor.save_keys(keys, output)

        assert output.exists()
        loaded = json.loads(output.read_text())
        assert len(loaded) == 2
        assert loaded[0]["key"] == "key1"

    def test_load_keys(self, temp_dir):
        """测试加载密钥"""
        keys = [{"key": "test", "salt": "salt"}]
        output = temp_dir / "keys.json"
        output.write_text(json.dumps(keys))

        loaded = KeyExtractor.load_keys(output)
        assert loaded == keys

    def test_extract_all_keys_function(self, temp_dir, mock_pymem_module):
        """测试 extract_all_keys 函数"""
        mock_module, mock_pm = mock_pymem_module

        # 内存中匹配模式的密钥: x'<64hex_key><32hex_salt>'
        salt_hex = "aabbccdd" * 4  # 32 chars
        key_hex = "11223344" * 8   # 64 chars
        raw_pattern = b"x'" + (key_hex + salt_hex).encode() + b"'"
        mock_pm.read_bytes.return_value = b"data " + raw_pattern + b" more"

        mock_mbi = MagicMock()
        mock_mbi.BaseAddress = 0x1000
        mock_mbi.RegionSize = 0x1000
        mock_mbi.State = 0x1000
        mock_mbi.Protect = 0x04

        wechat_dir = temp_dir / "xwechat_files" / "wxid_test"
        db_storage = wechat_dir / "db_storage"
        db_storage.mkdir(parents=True)
        # 写入与内存中 salt 匹配的数据库
        (db_storage / "test.db").write_bytes(bytes.fromhex(salt_hex) + b"\x00" * 4080)

        with patch.dict(sys.modules, {"pymem": mock_module}):
            with patch("src.key_extractor.get_pids_by_name", return_value=[(1234, 100000)]):
                with patch.object(KeyExtractor, "_enum_memory_regions", return_value=[mock_mbi]):
                    result = extract_all_keys(wechat_dir, temp_dir / "output.json")

        assert len(result) > 0
        assert result[0]["salt"] == salt_hex
        assert result[0]["enc_key"] == key_hex
        assert (temp_dir / "output.json").exists()

    def test_extract_all_keys_no_db_storage(self, temp_dir):
        """测试没有 db_storage 目录时抛出异常"""
        with pytest.raises(FileNotFoundError):
            extract_all_keys(temp_dir / "empty")

    def test_pymem_import_error(self, temp_dir):
        """测试 pymem 未安装时抛出 ImportError"""
        db_storage = temp_dir / "db_storage"
        db_storage.mkdir()
        with patch.dict(sys.modules, {"pymem": None}):
            extractor = KeyExtractor(db_storage)
            with pytest.raises(ImportError, match="pymem"):
                extractor.extract_all_keys()

    def test_enum_memory_regions(self, mock_pymem_module):
        """测试枚举内存区域"""
        mock_module, mock_pm = mock_pymem_module
        mock_mbi = MagicMock()
        mock_mbi.BaseAddress = 0x7FFFFFFF0000
        mock_mbi.RegionSize = 0x1000

        # 第一次返回有效区域，第二次抛出异常结束枚举
        call_count = [0]

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] > 1:
                raise mock_module.exception.WinAPIError("end")
            return mock_mbi

        mock_module.memory.virtual_query.side_effect = side_effect

        with patch.dict(sys.modules, {"pymem": mock_module}):
            extractor = KeyExtractor(Path("/tmp/db_storage"))
            regions = list(extractor._enum_memory_regions(mock_pm))
            assert len(regions) == 1
            assert regions[0] == mock_mbi

    def test_extract_all_keys_memory_read_error(self, temp_dir, mock_pymem_module):
        """测试内存读取失败时跳过该区域"""
        mock_module, mock_pm = mock_pymem_module

        mock_mbi = MagicMock()
        mock_mbi.BaseAddress = 0x1000
        mock_mbi.RegionSize = 0x1000
        mock_mbi.State = 0x1000
        mock_mbi.Protect = 0x04

        mock_pm.read_bytes.side_effect = [Exception("读取失败"), b"data"]

        db_storage = temp_dir / "db_storage"
        db_storage.mkdir()
        (db_storage / "test.db").write_bytes(bytes.fromhex("aabb" * 8) + b"\x00" * 4080)

        with patch.dict(sys.modules, {"pymem": mock_module}):
            with patch.object(KeyExtractor, "_enum_memory_regions", return_value=[mock_mbi, mock_mbi]):
                extractor = KeyExtractor(db_storage)
                keys = extractor.extract_all_keys()
                assert keys == []

    def test_extract_all_keys_skip_invalid_region(self, temp_dir, mock_pymem_module):
        """测试跳过不符合条件的内存区域"""
        mock_module, mock_pm = mock_pymem_module

        mbi1 = MagicMock()
        mbi1.State = 0x2000  # 非 MEM_COMMIT
        mbi1.Protect = 0x04

        mbi2 = MagicMock()
        mbi2.BaseAddress = 0x2000
        mbi2.RegionSize = 0x1000
        mbi2.State = 0x1000
        mbi2.Protect = 0x04

        db_storage = temp_dir / "db_storage"
        db_storage.mkdir()
        (db_storage / "test.db").write_bytes(bytes.fromhex("aabb" * 8) + b"\x00" * 4080)

        with patch.dict(sys.modules, {"pymem": mock_module}):
            with patch.object(KeyExtractor, "_enum_memory_regions", return_value=[mbi1, mbi2]):
                mock_pm.read_bytes.return_value = b"no keys"
                extractor = KeyExtractor(db_storage)
                keys = extractor.extract_all_keys()
                assert keys == []

    def test_extract_all_keys_default_output(self, temp_dir, mock_pymem_module):
        """测试 extract_all_keys 使用默认输出路径"""
        mock_module, mock_pm = mock_pymem_module

        salt_hex = "aabbccdd" * 4
        key_hex = "11223344" * 8
        raw_pattern = b"x'" + (key_hex + salt_hex).encode() + b"'"
        mock_pm.read_bytes.return_value = b"data " + raw_pattern + b" more"

        mock_mbi = MagicMock()
        mock_mbi.BaseAddress = 0x1000
        mock_mbi.RegionSize = 0x1000
        mock_mbi.State = 0x1000
        mock_mbi.Protect = 0x04

        wechat_dir = temp_dir / "xwechat_files" / "wxid_test"
        db_storage = wechat_dir / "db_storage"
        db_storage.mkdir(parents=True)
        (db_storage / "test.db").write_bytes(bytes.fromhex(salt_hex) + b"\x00" * 4080)

        with patch.dict(sys.modules, {"pymem": mock_module}):
            with patch("src.key_extractor.get_pids_by_name", return_value=[(1234, 100000)]):
                with patch.object(KeyExtractor, "_enum_memory_regions", return_value=[mock_mbi]):
                    result = extract_all_keys(wechat_dir)

        assert len(result) > 0
        assert (Path.home() / ".wechat_log" / "all_keys.json").exists()

    def test_extract_all_keys_fallback_hmac(self, temp_dir, mock_pymem_module):
        """测试 salt 不匹配时的 HMAC 回退验证"""
        mock_module, mock_pm = mock_pymem_module

        # 内存中的 salt 和数据库文件中的 salt 不同
        mem_salt_hex = "aabbccdd" * 4
        db_salt_hex = "11223344" * 4
        key_hex = "55667788" * 8
        raw_pattern = b"x'" + (key_hex + mem_salt_hex).encode() + b"'"
        mock_pm.read_bytes.return_value = b"data " + raw_pattern + b" more"

        mock_mbi = MagicMock()
        mock_mbi.BaseAddress = 0x1000
        mock_mbi.RegionSize = 0x1000
        mock_mbi.State = 0x1000
        mock_mbi.Protect = 0x04

        wechat_dir = temp_dir / "xwechat_files" / "wxid_test"
        db_storage = wechat_dir / "db_storage"
        db_storage.mkdir(parents=True)
        (db_storage / "test.db").write_bytes(bytes.fromhex(db_salt_hex) + b"\x00" * 4080)

        with patch.dict(sys.modules, {"pymem": mock_module}):
            with patch("src.key_extractor.get_pids_by_name", return_value=[(1234, 100000)]):
                with patch.object(KeyExtractor, "_enum_memory_regions", return_value=[mock_mbi]):
                    with patch("src.key_extractor.verify_enc_key", return_value=True):
                        result = extract_all_keys(wechat_dir, temp_dir / "output.json")

        # 即使 salt 不匹配，HMAC 回退也应该匹配成功
        assert len(result) > 0
