"""数据访问层：解密后数据库的查询接口（联系人、消息、会话）

微信 4.x WCDB schema（适配实际数据库结构）：
- contact/contact.db: {contact} 表（小写），列: username, alias, nick_name, remark, small_head_url, local_type
- session/session.db: {SessionTable}, 列: username, sort_timestamp, summary, unread_count
- message/message_*.db: {Msg_<md5(username)>} 表（每联系人单独分表），通过 {Name2Id} 索引
  - real_sender_id: 私聊中 3=自己, 2=对方; 群聊中 = contact.id
"""

import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

import zstandard

from .db_decryptor import DecryptedDBManager


def _try_decompress(data: bytes) -> bytes:
    """尝试使用 zstd 解压数据，如果失败则返回原数据。"""
    if not data:
        return data
    try:
        dctx = zstandard.ZstdDecompressor()
        return dctx.decompress(data)
    except Exception:
        return data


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
        self._my_contact_id: Optional[int] = None
        self._username_to_contact_id: dict = {}
        self._load_contact_ids()

    def _load_contact_ids(self):
        """预加载所有联系人的 username -> contact.id 映射"""
        try:
            conn = self.db.get_connection("contact/contact.db")
            for row in conn.execute("SELECT id, username FROM contact"):
                self._username_to_contact_id[row[1]] = row[0]
        except Exception:
            pass

    @property
    def my_contact_id(self) -> int:
        """获取当前用户的 contact.id"""
        if self._my_contact_id is not None:
            return self._my_contact_id
        for wxid in self._username_to_contact_id:
            if wxid.startswith("wxid_"):
                self._my_contact_id = self._username_to_contact_id[wxid]
                return self._my_contact_id
        self._my_contact_id = 0
        return 0

    # ==================== 联系人查询 ====================

    def get_contacts(self, keyword: str = "") -> List[Contact]:
        """获取联系人列表"""
        try:
            conn = self.db.get_connection("contact/contact.db")
            cursor = conn.cursor()
            if keyword:
                sql = """
                    SELECT username, alias, nick_name, remark, small_head_url, local_type
                    FROM contact
                    WHERE username LIKE ? OR alias LIKE ? OR nick_name LIKE ? OR remark LIKE ?
                    ORDER BY remark, nick_name
                """
                like = f"%{keyword}%"
                cursor.execute(sql, (like, like, like, like))
            else:
                cursor.execute("""
                    SELECT username, alias, nick_name, remark, small_head_url, local_type
                    FROM contact
                    ORDER BY remark, nick_name
                """)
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
                "SELECT username, alias, nick_name, remark, small_head_url, local_type "
                "FROM contact WHERE username = ?",
                (username,),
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
                SELECT username, sort_timestamp, summary, unread_count
                FROM SessionTable
                ORDER BY sort_timestamp DESC
            """)
            return [Session(*row) for row in cursor.fetchall()]
        except Exception as e:
            print(f"查询会话失败: {e}")
            return []

    # ==================== 消息查询 ====================

    def _find_msg_table(self, username: str) -> Optional[Tuple[str, str]]:
        """查找指定用户的消息表 (数据库文件, 表名)

        在所有 message_*.db 中查找 Name2Id 中包含该 username 的数据库，
        然后通过 MD5(username) 定位 Msg_<hash> 表。
        """
        msg_hash = hashlib.md5(username.encode()).hexdigest()
        msg_table = f"Msg_{msg_hash}"
        db_files = self._get_message_db_files()
        for db_file in db_files:
            try:
                conn = self.db.get_connection(db_file)
                exists = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
                    (msg_table,),
                ).fetchone()
                if exists:
                    return (db_file, msg_table)
            except Exception:
                continue
        return None

    def _get_message_db_files(self) -> List[str]:
        """获取所有 message_*.db 的相对路径"""
        try:
            files = []
            for path in self.db.decrypted_dir.glob("message/message_*.db"):
                rel = str(path.relative_to(self.db.decrypted_dir)).replace("\\", "/")
                files.append(rel)
            files.sort()
            return files
        except Exception:
            return []

    def get_messages(
        self,
        talker: str,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Message]:
        """获取指定联系人的消息"""
        try:
            result = self._find_msg_table(talker)
        except Exception:
            return []
        if result is None:
            return []

        db_file, msg_table = result
        try:
            return self._query_messages(db_file, msg_table, talker, limit, offset)
        except Exception as e:
            print(f"查询消息失败 {talker}: {e}")
            return []

    def _query_messages(
        self, db_file: str, msg_table: str, talker: str,
        limit: int, offset: int = 0,
    ) -> List[Message]:
        """从指定 Msg_* 表查询消息"""
        is_group = "@chatroom" in talker
        my_cid = self.my_contact_id

        try:
            conn = self.db.get_connection(db_file)
            cursor = conn.cursor()
            cursor.execute(f"""
                SELECT local_id, real_sender_id, server_id, local_type, create_time,
                       message_content, compress_content, packed_info_data
                FROM [{msg_table}]
                ORDER BY create_time DESC
                LIMIT ? OFFSET ?
            """, (limit, offset))

            messages = []
            for row in cursor.fetchall():
                try:
                    local_id = row[0]
                    real_sender_id = row[1]
                    server_id = row[2]
                    msg_type = row[3]
                    create_time = row[4]
                    content = row[5]
                    compress = row[6]
                    extra = row[7]

                    if is_group:
                        is_sender = 1 if real_sender_id == my_cid else 0
                    else:
                        is_sender = 1 if real_sender_id == 3 else 0

                    # 尝试 zstd 解压再解码
                    def _safe_decode(raw):
                        if raw is None:
                            return None
                        if isinstance(raw, str):
                            return raw
                        decompressed = _try_decompress(raw)
                        try:
                            return decompressed.decode("utf-8")
                        except Exception:
                            return decompressed.decode("utf-8", errors="replace")

                    msg = Message(
                        localId=local_id,
                        TalkerId=real_sender_id,
                        MsgSvrID=server_id,
                        Type=msg_type,
                        SubType=0,
                        IsSender=is_sender,
                        CreateTime=create_time,
                        StrTalker=talker,
                        StrContent=_safe_decode(content),
                        CompressContent=_try_decompress(compress) if isinstance(compress, bytes) else (
                            _try_decompress(compress.encode("utf-8")) if isinstance(compress, str) and compress else None
                        ),
                        BytesExtra=extra if isinstance(extra, bytes) else None,
                    )
                    messages.append(msg)
                except Exception:
                    continue

            messages.reverse()
            return messages
        except Exception as e:
            print(f"查询消息失败 {talker}: {e}")
            return []

    def search_messages(
        self,
        keyword: str,
        talker: Optional[str] = None,
        limit: int = 100,
    ) -> List[Message]:
        """搜索消息"""
        results = []
        like = f"%{keyword}%"
        is_group = "@chatroom" in (talker or "")
        my_cid = self.my_contact_id

        if talker:
            result = self._find_msg_table(talker)
            if result is None:
                return []
            db_file, msg_table = result
            try:
                conn = self.db.get_connection(db_file)
                cursor = conn.cursor()
                cursor.execute(f"""
                    SELECT local_id, real_sender_id, server_id, local_type, create_time,
                           message_content, compress_content, packed_info_data
                    FROM [{msg_table}]
                    WHERE message_content LIKE ?
                    ORDER BY create_time DESC
                    LIMIT ?
                """, (like, limit))
                for row in cursor.fetchall():
                    results.append(self._row_to_message(row, talker, my_cid, is_group))
            except Exception:
                pass
        else:
            # 遍历所有 message_*.db 中的所有 Msg_* 表
            for db_file in self._get_message_db_files():
                try:
                    conn = self.db.get_connection(db_file)
                    cursor = conn.cursor()
                    msg_tables = [
                        r[0] for r in
                        cursor.execute(
                            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'Msg_%'"
                        )
                    ]
                    for msg_table in msg_tables:
                        try:
                            cursor.execute(f"""
                                SELECT local_id, real_sender_id, server_id, local_type,
                                       create_time, message_content, compress_content, packed_info_data
                                FROM [{msg_table}]
                                WHERE message_content LIKE ?
                                ORDER BY create_time DESC
                                LIMIT ?
                            """, (like, limit))
                            for row in cursor.fetchall():
                                # 表名 Msg_<hash>，无法直接反推 username
                                results.append(self._row_to_message(row, "", my_cid, is_group))
                        except Exception:
                            continue
                except Exception:
                    continue

        results.sort(key=lambda m: m.CreateTime)
        return results[:limit]

    def _row_to_message(self, row: tuple, talker: str, my_cid: int, is_group: bool) -> Message:
        """将数据库行转换为 Message 对象"""
        local_id = row[0]
        real_sender_id = row[1]
        server_id = row[2]
        msg_type = row[3]
        create_time = row[4]
        content = row[5]
        compress = row[6]
        extra = row[7]

        if is_group:
            is_sender = 1 if real_sender_id == my_cid else 0
        else:
            is_sender = 1 if real_sender_id == 3 else 0

        def _safe_decode(raw):
            if raw is None:
                return None
            if isinstance(raw, str):
                return raw
            decompressed = _try_decompress(raw)
            try:
                return decompressed.decode("utf-8")
            except Exception:
                return decompressed.decode("utf-8", errors="replace")

        return Message(
            localId=local_id,
            TalkerId=real_sender_id,
            MsgSvrID=server_id,
            Type=msg_type,
            SubType=0,
            IsSender=is_sender,
            CreateTime=create_time,
            StrTalker=talker,
            StrContent=_safe_decode(content),
            CompressContent=_try_decompress(compress) if isinstance(compress, bytes) else (
                _try_decompress(compress.encode("utf-8")) if isinstance(compress, str) and compress else None
            ),
            BytesExtra=extra if isinstance(extra, bytes) else None,
        )

    def get_total_message_count(self, talker: str) -> int:
        """获取指定联系人的消息总数"""
        try:
            result = self._find_msg_table(talker)
        except Exception:
            return 0
        if result is None:
            return 0

        db_file, msg_table = result
        try:
            conn = self.db.get_connection(db_file)
            cursor = conn.cursor()
            cursor.execute(f"SELECT COUNT(*) FROM [{msg_table}]")
            return cursor.fetchone()[0]
        except Exception:
            return 0
