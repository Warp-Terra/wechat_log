"""数据访问层：解密后数据库的查询接口（联系人、消息、会话）"""

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from .db_decryptor import DecryptedDBManager


@dataclass
class Contact:
    """联系人"""
    UserName: str
    Alias: Optional[str] = None
    NickName: Optional[str] = None
    Remark: Optional[str] = None
    Avatar: Optional[str] = None
    Type: Optional[int] = None

    @property
    def display_name(self) -> str:
        """显示名称优先级：备注 > 昵称 > 微信号 > UserName"""
        return self.Remark or self.NickName or self.Alias or self.UserName


@dataclass
class Session:
    """会话"""
    strTalker: str
    nTime: int
    strContent: Optional[str] = None
    nUnReadCount: int = 0

    @property
    def datetime(self) -> datetime:
        return datetime.fromtimestamp(self.nTime)


@dataclass
class Message:
    """消息"""
    localId: int
    TalkerId: int
    MsgSvrID: int
    Type: int
    SubType: int
    IsSender: int
    CreateTime: int
    StrTalker: str
    StrContent: Optional[str] = None
    CompressContent: Optional[bytes] = None
    BytesExtra: Optional[bytes] = None
    DisplayContent: Optional[str] = None

    # 消息类型常量
    TYPE_TEXT = 1
    TYPE_IMAGE = 3
    TYPE_VOICE = 34
    TYPE_VIDEO = 43
    TYPE_EMOJI = 47
    TYPE_LINK = 49
    TYPE_LOCATION = 48
    TYPE_SYSTEM = 10000

    @property
    def datetime(self) -> datetime:
        return datetime.fromtimestamp(self.CreateTime)

    @property
    def is_from_me(self) -> bool:
        return self.IsSender == 1

    @property
    def message_type_name(self) -> str:
        type_names = {
            self.TYPE_TEXT: "文本",
            self.TYPE_IMAGE: "图片",
            self.TYPE_VOICE: "语音",
            self.TYPE_VIDEO: "视频",
            self.TYPE_EMOJI: "表情",
            self.TYPE_LINK: "链接/文件",
            self.TYPE_LOCATION: "位置",
            self.TYPE_SYSTEM: "系统消息",
        }
        return type_names.get(self.Type, f"未知({self.Type})")


class ChatDAO:
    """聊天记录数据访问对象"""

    def __init__(self, db_manager: DecryptedDBManager):
        self.db = db_manager

    # ==================== 联系人查询 ====================

    def get_contacts(self, keyword: str = "") -> List[Contact]:
        """获取联系人列表"""
        try:
            conn = self.db.get_connection("contact/contact.db")
            cursor = conn.cursor()

            if keyword:
                sql = """
                    SELECT UserName, Alias, NickName, Remark, Avatar, Type
                    FROM Contact
                    WHERE UserName LIKE ? OR Alias LIKE ? OR NickName LIKE ? OR Remark LIKE ?
                    ORDER BY Remark, NickName
                """
                like = f"%{keyword}%"
                cursor.execute(sql, (like, like, like, like))
            else:
                sql = """
                    SELECT UserName, Alias, NickName, Remark, Avatar, Type
                    FROM Contact
                    ORDER BY Remark, NickName
                """
                cursor.execute(sql)

            return [Contact(*row) for row in cursor.fetchall()]
        except Exception as e:
            print(f"查询联系人失败: {e}")
            return []

    def get_contact_by_username(self, username: str) -> Optional[Contact]:
        """根据 UserName 获取联系人"""
        try:
            conn = self.db.get_connection("contact/contact.db")
            cursor = conn.cursor()
            cursor.execute(
                "SELECT UserName, Alias, NickName, Remark, Avatar, Type FROM Contact WHERE UserName = ?",
                (username,)
            )
            row = cursor.fetchone()
            return Contact(*row) if row else None
        except Exception:
            return None

    # ==================== 会话查询 ====================

    def get_sessions(self) -> List[Session]:
        """获取会话列表（最近聊天）"""
        try:
            conn = self.db.get_connection("session/session.db")
            cursor = conn.cursor()
            cursor.execute("""
                SELECT strTalker, nTime, strContent, nUnReadCount
                FROM Session
                ORDER BY nTime DESC
            """)
            return [Session(*row) for row in cursor.fetchall()]
        except Exception as e:
            print(f"查询会话失败: {e}")
            return []

    # ==================== 消息查询 ====================

    def get_messages(
        self,
        talker: str,
        limit: int = 100,
        offset: int = 0
    ) -> List[Message]:
        """获取指定联系人的消息"""
        messages = []

        # 微信 4.x 的消息分散在多个 message_*.db 中
        try:
            # 先查找 Name2ID 映射
            name2id = self._get_name2id(talker)

            if name2id:
                # 使用 Name2ID 映射查询
                talker_id = name2id["TalkerId"]
                db_file = name2id["dbFileName"]
                conn = self.db.get_connection(f"message/{db_file}")
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT localId, TalkerId, MsgSvrID, Type, SubType, IsSender,
                           CreateTime, StrTalker, StrContent, CompressContent, BytesExtra, DisplayContent
                    FROM MSG
                    WHERE TalkerId = ?
                    ORDER BY CreateTime DESC
                    LIMIT ? OFFSET ?
                """, (talker_id, limit, offset))
            else:
                # 回退：遍历所有 message_*.db，使用 StrTalker 查询
                all_messages = []
                db_files = list(self.db.decrypted_dir.glob("message/message_*.db"))
                for db_file in db_files:
                    try:
                        relative = str(db_file.relative_to(self.db.decrypted_dir))
                        conn = self.db.get_connection(relative)
                        cursor = conn.cursor()

                        # 检查 MSG 表是否有 StrTalker 列
                        cursor.execute("PRAGMA table_info(MSG)")
                        columns = [col[1] for col in cursor.fetchall()]

                        if "StrTalker" in columns:
                            cursor.execute("""
                                SELECT localId, TalkerId, MsgSvrID, Type, SubType, IsSender,
                                       CreateTime, StrTalker, StrContent, CompressContent, BytesExtra, DisplayContent
                                FROM MSG
                                WHERE StrTalker = ?
                                ORDER BY CreateTime DESC
                                LIMIT ? OFFSET ?
                            """, (talker, limit, offset))
                        else:
                            continue

                        all_messages.extend(Message(*row) for row in cursor.fetchall())
                    except Exception:
                        continue

                # 按时间排序并分页
                all_messages.sort(key=lambda m: m.CreateTime, reverse=True)
                paginated = all_messages[offset:offset + limit]
                paginated.reverse()
                return paginated

            messages = [Message(*row) for row in cursor.fetchall()]
            messages.reverse()  # 按时间正序

        except Exception as e:
            print(f"查询消息失败 {talker}: {e}")

        return messages

    def search_messages(
        self,
        keyword: str,
        talker: Optional[str] = None,
        limit: int = 100
    ) -> List[Message]:
        """搜索消息"""
        results = []
        like = f"%{keyword}%"

        # 遍历所有 message_*.db
        try:
            db_files = list(self.db.decrypted_dir.glob("message/message_*.db"))
        except Exception:
            db_files = []

        for db_file in db_files:
            try:
                relative = str(db_file.relative_to(self.db.decrypted_dir))
                conn = self.db.get_connection(relative)
                cursor = conn.cursor()

                # 检查 MSG 表结构
                cursor.execute("PRAGMA table_info(MSG)")
                columns = [col[1] for col in cursor.fetchall()]
                has_str_talker = "StrTalker" in columns

                if talker:
                    # 先尝试 Name2ID 映射
                    name2id = self._get_name2id(talker)
                    if name2id:
                        cursor.execute("""
                            SELECT localId, TalkerId, MsgSvrID, Type, SubType, IsSender,
                                   CreateTime, StrTalker, StrContent, CompressContent, BytesExtra, DisplayContent
                            FROM MSG
                            WHERE TalkerId = ? AND StrContent LIKE ?
                            ORDER BY CreateTime DESC
                            LIMIT ?
                        """, (name2id["TalkerId"], like, limit))
                    elif has_str_talker:
                        cursor.execute("""
                            SELECT localId, TalkerId, MsgSvrID, Type, SubType, IsSender,
                                   CreateTime, StrTalker, StrContent, CompressContent, BytesExtra, DisplayContent
                            FROM MSG
                            WHERE StrTalker = ? AND StrContent LIKE ?
                            ORDER BY CreateTime DESC
                            LIMIT ?
                        """, (talker, like, limit))
                    else:
                        continue
                else:
                    cursor.execute("""
                        SELECT localId, TalkerId, MsgSvrID, Type, SubType, IsSender,
                               CreateTime, StrTalker, StrContent, CompressContent, BytesExtra, DisplayContent
                        FROM MSG
                        WHERE StrContent LIKE ?
                        ORDER BY CreateTime DESC
                        LIMIT ?
                    """, (like, limit))

                results.extend(Message(*row) for row in cursor.fetchall())
            except Exception as e:
                print(f"搜索消息失败 {db_file}: {e}")

        # 按时间排序
        results.sort(key=lambda m: m.CreateTime)
        return results[:limit]

    def _get_name2id(self, talker: str) -> Optional[dict]:
        """获取 Name2ID 映射"""
        try:
            # 尝试在所有 message_*.db 中查找
            db_files = list(self.db.decrypted_dir.glob("message/message_*.db"))
        except Exception:
            return None

        for db_file in db_files:
            try:
                relative = str(db_file.relative_to(self.db.decrypted_dir))
                conn = self.db.get_connection(relative)
                cursor = conn.cursor()

                # 检查 Name2ID 表是否存在
                cursor.execute("""
                    SELECT name FROM sqlite_master WHERE type='table' AND name='Name2ID'
                """)
                if not cursor.fetchone():
                    continue

                cursor.execute(
                    "SELECT TalkerId, dbFileName FROM Name2ID WHERE UserName = ?",
                    (talker,)
                )
                row = cursor.fetchone()
                if row:
                    return {"TalkerId": row[0], "dbFileName": row[1]}
            except Exception:
                continue

        return None

    def get_total_message_count(self, talker: str) -> int:
        """获取指定联系人的消息总数"""
        try:
            name2id = self._get_name2id(talker)
            if name2id:
                conn = self.db.get_connection(f"message/{name2id['dbFileName']}")
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM MSG WHERE TalkerId = ?", (name2id["TalkerId"],))
                return cursor.fetchone()[0]

            # 回退：遍历所有 message_*.db，使用 StrTalker 查询
            total = 0
            db_files = list(self.db.decrypted_dir.glob("message/message_*.db"))
            for db_file in db_files:
                try:
                    relative = str(db_file.relative_to(self.db.decrypted_dir))
                    conn = self.db.get_connection(relative)
                    cursor = conn.cursor()

                    cursor.execute("PRAGMA table_info(MSG)")
                    columns = [col[1] for col in cursor.fetchall()]
                    if "StrTalker" not in columns:
                        continue

                    cursor.execute("SELECT COUNT(*) FROM MSG WHERE StrTalker = ?", (talker,))
                    total += cursor.fetchone()[0]
                except Exception:
                    continue
            return total
        except Exception:
            return 0
