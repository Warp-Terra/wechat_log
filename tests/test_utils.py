"""测试工具模块"""

import sqlite3

import pytest

from src.utils.db_utils import get_tables, get_table_schema, guess_wxid, safe_sql_value


class TestDBUtils:
    """测试数据库工具函数"""

    @pytest.fixture
    def conn(self, temp_dir):
        """创建测试数据库连接"""
        db_path = temp_dir / "test.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT)")
        conn.execute("CREATE TABLE posts (id INTEGER PRIMARY KEY, title TEXT)")
        conn.commit()
        return conn

    def test_get_tables(self, conn):
        """测试获取所有表名"""
        tables = get_tables(conn)
        assert "users" in tables
        assert "posts" in tables

    def test_get_table_schema(self, conn):
        """测试获取表结构"""
        schema = get_table_schema(conn, "users")
        assert len(schema) == 2

        id_col = next(c for c in schema if c["name"] == "id")
        assert id_col["type"] == "INTEGER"
        assert id_col["pk"] == 1

        name_col = next(c for c in schema if c["name"] == "name")
        assert name_col["type"] == "TEXT"

    def test_guess_wxid_from_dirname(self, temp_dir):
        """测试从目录名猜测 wxid"""
        wxid_dir = temp_dir / "wxid_abc123"
        wxid_dir.mkdir()
        assert guess_wxid(wxid_dir) == "wxid_abc123"

    def test_guess_wxid_from_parent(self, temp_dir):
        """测试从父目录的子目录猜测 wxid"""
        parent = temp_dir / "wechat_files"
        wxid_dir = parent / "wxid_def456"
        wxid_dir.mkdir(parents=True)
        assert guess_wxid(parent) == "wxid_def456"

    def test_guess_wxid_not_found(self, temp_dir):
        """测试无法猜测时返回 None"""
        assert guess_wxid(temp_dir) is None

    def test_guess_wxid_nonexistent(self, temp_dir):
        """测试目录不存在时返回 None"""
        assert guess_wxid(temp_dir / "nonexistent") is None

    def test_safe_sql_value_string(self):
        """测试字符串 SQL 值转义"""
        assert safe_sql_value("hello") == "'hello'"
        assert safe_sql_value("it's") == "'it''s'"

    def test_safe_sql_value_none(self):
        """测试 None 转义为 NULL"""
        assert safe_sql_value(None) == "NULL"

    def test_safe_sql_value_bytes(self):
        """测试字节转义为十六进制"""
        assert safe_sql_value(b"\x01\x02") == "X'0102'"

    def test_safe_sql_value_int(self):
        """测试整数转义"""
        assert safe_sql_value(42) == "42"
