"""数据库工具函数"""

import sqlite3
from pathlib import Path
from typing import List, Optional


def get_tables(conn: sqlite3.Connection) -> List[str]:
    """获取数据库中的所有表名"""
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    return [row[0] for row in cursor.fetchall()]


def get_table_schema(conn: sqlite3.Connection, table_name: str) -> List[dict]:
    """获取表结构"""
    cursor = conn.cursor()
    cursor.execute(f"PRAGMA table_info({table_name})")
    columns = []
    for row in cursor.fetchall():
        columns.append({
            "cid": row[0],
            "name": row[1],
            "type": row[2],
            "notnull": row[3],
            "default": row[4],
            "pk": row[5],
        })
    return columns


def guess_wxid(wechat_data_dir: Path) -> Optional[str]:
    """从微信数据目录猜测 wxid"""
    if not wechat_data_dir.exists():
        return None

    # 检查目录名是否是 wxid
    if wechat_data_dir.name.startswith("wxid_"):
        return wechat_data_dir.name

    # 检查子目录
    for subdir in wechat_data_dir.iterdir():
        if subdir.is_dir() and subdir.name.startswith("wxid_"):
            return subdir.name

    return None


def safe_sql_value(value) -> str:
    """安全地转义 SQL 值"""
    if value is None:
        return "NULL"
    if isinstance(value, str):
        escaped = value.replace("'", "''")
        return f"'{escaped}'"
    if isinstance(value, bytes):
        return "X'" + value.hex() + "'"
    return str(value)
