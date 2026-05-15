"""测试配置管理模块"""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from src.config import Config, config


class TestConfig:
    """测试 Config 类"""

    def test_config_default_values(self, temp_dir):
        """测试默认值为空"""
        config_file = temp_dir / "empty_config.json"
        with patch.object(Config, "CONFIG_FILE", config_file):
            c = Config()
            assert c.wechat_data_dir is None
            assert c.decrypted_db_dir is None
            assert c.wxid is None

    def test_config_save_and_load(self, temp_dir):
        """测试保存和加载配置"""
        config_file = temp_dir / "config.json"

        with patch.object(Config, "CONFIG_FILE", config_file):
            c = Config()
            c.wechat_data_dir = temp_dir / "wechat"
            c.decrypted_db_dir = temp_dir / "decrypted"
            c.wxid = "wxid_test"
            c.save()

            # 重新加载
            c2 = Config()
            assert c2.wechat_data_dir == temp_dir / "wechat"
            assert c2.decrypted_db_dir == temp_dir / "decrypted"
            assert c2.wxid == "wxid_test"

    def test_detect_wechat_data_dir(self, temp_dir):
        """测试自动检测微信数据目录"""
        # 创建模拟的微信目录
        wechat_path = temp_dir / "Documents" / "xwechat_files" / "wxid_abc"
        (wechat_path / "db_storage").mkdir(parents=True)

        with patch.object(Path, "home", return_value=temp_dir):
            c = Config()
            detected = c.detect_wechat_data_dir()
            assert detected == wechat_path

    def test_detect_not_found(self, temp_dir):
        """测试未找到微信目录时返回 None"""
        with patch.object(Path, "home", return_value=temp_dir):
            c = Config()
            assert c.detect_wechat_data_dir() is None

    def test_get_db_storage_path(self, temp_dir):
        """测试获取数据库存储路径"""
        c = Config()
        c.wechat_data_dir = temp_dir / "wechat"
        (c.wechat_data_dir / "db_storage").mkdir(parents=True)

        assert c.get_db_storage_path() == temp_dir / "wechat" / "db_storage"

    def test_get_db_storage_path_not_exists(self, temp_dir):
        """测试数据库路径不存在时返回 None"""
        c = Config()
        c.wechat_data_dir = temp_dir / "nonexistent"
        assert c.get_db_storage_path() is None

    def test_get_decrypted_db_path_custom(self, temp_dir):
        """测试自定义解密目录"""
        c = Config()
        c.decrypted_db_dir = temp_dir / "my_decrypted"
        assert c.get_decrypted_db_path() == temp_dir / "my_decrypted"

    def test_get_decrypted_db_path_default(self):
        """测试默认解密目录"""
        c = Config()
        c.decrypted_db_dir = None
        expected = Path.home() / ".wechat_log" / "decrypted"
        assert c.get_decrypted_db_path() == expected

    def test_config_file_creation(self, temp_dir):
        """测试配置文件自动创建目录"""
        config_file = temp_dir / "nested" / "config.json"
        with patch.object(Config, "CONFIG_FILE", config_file):
            c = Config()
            c.wxid = "test"
            c.save()
            assert config_file.exists()

    def test_config_load_invalid_json(self, temp_dir):
        """测试加载无效 JSON 时不崩溃"""
        config_file = temp_dir / "config.json"
        config_file.write_text("invalid json")

        with patch.object(Config, "CONFIG_FILE", config_file):
            c = Config()
            assert c.wxid is None
