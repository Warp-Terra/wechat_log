"""pytest 共享 fixtures"""

import hashlib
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
    """创建模拟的微信数据目录结构（WCDB 4.x 真实 schema）"""
    wechat_dir = temp_dir / "xwechat_files" / "wxid_test123"
    db_storage = wechat_dir / "db_storage"
    db_storage.mkdir(parents=True)

    (db_storage / "contact").mkdir()
    (db_storage / "message").mkdir()
    (db_storage / "session").mkdir()

    # --- contact.db ---
    conn = sqlite3.connect(str(db_storage / "contact" / "contact.db"))
    conn.execute("""
        CREATE TABLE contact (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            alias TEXT,
            nick_name TEXT,
            remark TEXT,
            small_head_url TEXT,
            local_type INTEGER
        )
    """)
    conn.executemany(
        "INSERT INTO contact (username, alias, nick_name, remark, small_head_url, local_type) VALUES (?, ?, ?, ?, ?, ?)",
        [
            ("wxid_friend1", "friend1", "朋友一", "老张", "", 1),
            ("wxid_friend2", "friend2", "朋友二", "", "", 1),
            ("wxid_group1", "", "测试群", "", "", 2),
            ("wxid_test123", "", "我", "", "", 1),
        ]
    )
    conn.commit()
    conn.close()

    # --- session.db ---
    conn = sqlite3.connect(str(db_storage / "session" / "session.db"))
    conn.execute("""
        CREATE TABLE SessionTable (
            username TEXT,
            sort_timestamp INTEGER,
            summary TEXT,
            unread_count INTEGER
        )
    """)
    conn.executemany(
        "INSERT INTO SessionTable VALUES (?, ?, ?, ?)",
        [
            ("wxid_friend1", 1714953600, "最近消息1", 2),
            ("wxid_group1", 1714953000, "最近消息2", 0),
        ]
    )
    conn.commit()
    conn.close()

    # --- message_0.db ---
    conn = sqlite3.connect(str(db_storage / "message" / "message_0.db"))
    conn.execute("""
        CREATE TABLE Name2Id (
            user_name TEXT,
            is_session INTEGER
        )
    """)
    conn.execute("INSERT INTO Name2Id VALUES ('wxid_friend1', 1)")
    conn.execute("INSERT INTO Name2Id VALUES ('wxid_test123', 0)")

    # 创建 wxid_friend1 的 Msg_<md5> 表
    tbl = f"Msg_{hashlib.md5(b'wxid_friend1').hexdigest()}"
    conn.execute(f"""
        CREATE TABLE [{tbl}] (
            local_id INTEGER PRIMARY KEY,
            real_sender_id INTEGER,
            server_id INTEGER,
            local_type INTEGER,
            create_time INTEGER,
            message_content TEXT,
            compress_content TEXT,
            packed_info_data BLOB
        )
    """)
    conn.executemany(
        f"INSERT INTO [{tbl}] VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (1, 2, 1001, 1, 1714953600, "你好！", None, None),
            (2, 3, 1002, 1, 1714953660, "你好，有什么可以帮你的？", None, None),
            (3, 2, 1003, 3, 1714953720, "", None, None),
            (4, 2, 1004, 49, 1714953780, "<msg><appmsg><title>示例链接</title><url>https://example.com</url></appmsg></msg>", None, None),
        ]
    )
    conn.commit()
    conn.close()

    return wechat_dir


@pytest.fixture
def decrypted_dir(temp_dir, mock_wechat_dir):
    """创建解密后的数据库目录（复用 mock_wechat_dir 的 db_storage 结构）"""
    import shutil
    decrypted = temp_dir / "decrypted"
    shutil.copytree(mock_wechat_dir / "db_storage", decrypted)
    yield decrypted
    import gc
    gc.collect()
