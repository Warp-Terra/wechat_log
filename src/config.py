"""配置管理模块：自动检测微信数据目录、加载/保存配置"""

import json
import os
import platform
from pathlib import Path
from typing import Optional


class Config:
    """应用配置管理"""

    CONFIG_FILE = Path.home() / ".wechat_log" / "config.json"

    # 微信 4.x 默认数据路径（相对 home）
    WECHAT_RELATIVE_PATHS = ["Documents/xwechat_files", "Documents/WeChat Files"]

    def _get_default_paths(self) -> list[Path]:
        """动态获取默认路径（支持测试 mock）"""
        return [Path.home() / p for p in self.WECHAT_RELATIVE_PATHS]

    def __init__(self):
        self.wechat_data_dir: Optional[Path] = None
        self.decrypted_db_dir: Optional[Path] = None
        self.wxid: Optional[str] = None
        self.load()

    def load(self) -> None:
        """从配置文件加载配置"""
        if self.CONFIG_FILE.exists():
            try:
                with open(self.CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.wechat_data_dir = Path(data.get("wechat_data_dir")) if data.get("wechat_data_dir") else None
                self.decrypted_db_dir = Path(data.get("decrypted_db_dir")) if data.get("decrypted_db_dir") else None
                self.wxid = data.get("wxid")
            except (json.JSONDecodeError, KeyError, TypeError):
                pass

    def save(self) -> None:
        """保存配置到文件"""
        self.CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "wechat_data_dir": str(self.wechat_data_dir) if self.wechat_data_dir else None,
            "decrypted_db_dir": str(self.decrypted_db_dir) if self.decrypted_db_dir else None,
            "wxid": self.wxid,
        }
        with open(self.CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def detect_wechat_data_dir(self) -> Optional[Path]:
        """自动检测微信数据目录"""
        for base_path in self._get_default_paths():
            if base_path.exists():
                # 查找子目录（wxid）
                for subdir in base_path.iterdir():
                    if subdir.is_dir() and (subdir / "db_storage").exists():
                        return subdir
        return None

    def get_db_storage_path(self) -> Optional[Path]:
        """获取数据库存储路径"""
        if self.wechat_data_dir:
            db_path = self.wechat_data_dir / "db_storage"
            if db_path.exists():
                return db_path
        return None

    def get_decrypted_db_path(self) -> Path:
        """获取解密后的数据库目录"""
        if self.decrypted_db_dir:
            return self.decrypted_db_dir
        return Path.home() / ".wechat_log" / "decrypted"


# 全局配置实例
config = Config()
