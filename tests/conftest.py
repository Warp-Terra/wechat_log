"""pytest 共享 fixtures"""

import json
import os
import sqlite3
import tempfile
from pathlib import Path

import pytest

# 强制使用 offscreen 平台，避免创建真实 GUI 窗口导致内存泄漏
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def temp_dir():
    """创建临时目录"""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def mock_wechat_dir(temp_dir):
    """创建模拟的微信数据目录结构"""
    wechat_dir = temp_dir / "xwechat_files" / "wxid_test123"
    db_storage = wechat_dir / "db_storage"
    db_storage.mkdir(parents=True)

    # 创建模拟的数据库文件
    (db_storage / "contact").mkdir()
    (db_storage / "message").mkdir()
    (db_storage / "session").mkdir()

    # 创建明文测试数据库
    conn = sqlite3.connect(str(db_storage / "contact" / "contact.db"))
    conn.execute("""
        CREATE TABLE Contact (
            UserName TEXT PRIMARY KEY,
            Alias TEXT,
            NickName TEXT,
            Remark TEXT,
            Avatar TEXT,
            Type INTEGER
        )
    """)
    conn.executemany(
        "INSERT INTO Contact VALUES (?, ?, ?, ?, ?, ?)",
        [
            ("wxid_friend1", "friend1", "朋友一", "老张", "", 1),
            ("wxid_friend2", "friend2", "朋友二", "", "", 1),
            ("wxid_group1", "", "测试群", "", "", 2),
        ]
    )
    conn.commit()
    conn.close()

    # 创建 session 数据库
    conn = sqlite3.connect(str(db_storage / "session" / "session.db"))
    conn.execute("""
        CREATE TABLE Session (
            strTalker TEXT,
            nTime INTEGER,
            strContent TEXT,
            nUnReadCount INTEGER
        )
    """)
    conn.executemany(
        "INSERT INTO Session VALUES (?, ?, ?, ?)",
        [
            ("wxid_friend1", 1714953600, "最近消息1", 2),
            ("wxid_group1", 1714953000, "最近消息2", 0),
        ]
    )
    conn.commit()
    conn.close()

    # 创建 message 数据库
    conn = sqlite3.connect(str(db_storage / "message" / "message_0.db"))
    conn.execute("""
        CREATE TABLE MSG (
            localId INTEGER PRIMARY KEY,
            TalkerId INTEGER,
            MsgSvrID INTEGER,
            Type INTEGER,
            SubType INTEGER,
            IsSender INTEGER,
            CreateTime INTEGER,
            StrTalker TEXT,
            StrContent TEXT,
            CompressContent BLOB,
            BytesExtra BLOB,
            DisplayContent TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE Name2ID (
            UserName TEXT PRIMARY KEY,
            TalkerId INTEGER,
            dbFileName TEXT
        )
    """)
    conn.execute("INSERT INTO Name2ID VALUES (?, ?, ?)", ("wxid_friend1", 1, "message_0.db"))
    conn.executemany(
        "INSERT INTO MSG VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (1, 1, 1001, 1, 0, 0, 1714953600, "wxid_friend1", "你好！", None, None, None),
            (2, 1, 1002, 1, 0, 1, 1714953660, "wxid_friend1", "你好，有什么可以帮你的？", None, None, None),
            (3, 1, 1003, 3, 0, 0, 1714953720, "wxid_friend1", "", None, None, None),
            (4, 1, 1004, 49, 5, 0, 1714953780, "wxid_friend1", "<msg><appmsg><title>示例链接</title><url>https://example.com</url></appmsg></msg>", None, None, None),
        ]
    )
    conn.commit()
    conn.close()

    return wechat_dir


@pytest.fixture
def decrypted_dir(temp_dir, mock_wechat_dir):
    """创建解密后的数据库目录（复用 mock_wechat_dir 的结构）"""
    decrypted = temp_dir / "decrypted"
    decrypted.mkdir()

    # 复制 contact
    import shutil
    shutil.copytree(mock_wechat_dir / "db_storage" / "contact", decrypted / "contact")
    shutil.copytree(mock_wechat_dir / "db_storage" / "session", decrypted / "session")
    shutil.copytree(mock_wechat_dir / "db_storage" / "message", decrypted / "message")

    yield decrypted

    # 清理：关闭可能打开的数据库连接，确保临时目录能被删除
    import gc
    gc.collect()
