"""测试数据访问层"""

import sqlite3

import pytest

from src.chat_dao import ChatDAO, Contact, Message, Session
from src.db_decryptor import DecryptedDBManager


class TestChatDAO:
    """测试 ChatDAO"""

    @pytest.fixture
    def dao(self, decrypted_dir):
        db_manager = DecryptedDBManager(decrypted_dir)
        yield ChatDAO(db_manager)
        db_manager.close_all()

    def test_get_contacts(self, dao):
        """测试获取联系人列表"""
        contacts = dao.get_contacts()
        assert len(contacts) == 3
        assert all(isinstance(c, Contact) for c in contacts)

    def test_get_contacts_search(self, dao):
        """测试搜索联系人"""
        contacts = dao.get_contacts("老张")
        assert len(contacts) == 1
        assert contacts[0].Remark == "老张"

    def test_get_contacts_search_by_nickname(self, dao):
        """测试按昵称搜索"""
        contacts = dao.get_contacts("朋友一")
        assert len(contacts) == 1
        assert contacts[0].NickName == "朋友一"

    def test_get_contacts_no_match(self, dao):
        """测试无匹配结果"""
        contacts = dao.get_contacts("不存在的人")
        assert len(contacts) == 0

    def test_get_contact_by_username_found(self, dao):
        """测试根据 UserName 获取联系人"""
        contact = dao.get_contact_by_username("wxid_friend1")
        assert contact is not None
        assert contact.NickName == "朋友一"
        assert contact.display_name == "老张"

    def test_get_contact_by_username_not_found(self, dao):
        """测试获取不存在的联系人"""
        contact = dao.get_contact_by_username("nonexistent")
        assert contact is None

    def test_contact_display_name_priority(self):
        """测试显示名称优先级"""
        c1 = Contact("wxid", Remark="备注", NickName="昵称", Alias="微信号")
        assert c1.display_name == "备注"

        c2 = Contact("wxid", Remark=None, NickName="昵称", Alias="微信号")
        assert c2.display_name == "昵称"

        c3 = Contact("wxid", Remark=None, NickName=None, Alias="微信号")
        assert c3.display_name == "微信号"

        c4 = Contact("wxid")
        assert c4.display_name == "wxid"

    def test_get_sessions(self, dao):
        """测试获取会话列表"""
        sessions = dao.get_sessions()
        assert len(sessions) == 2
        assert all(isinstance(s, Session) for s in sessions)
        # 按时间倒序
        assert sessions[0].nTime >= sessions[1].nTime

    def test_get_messages(self, dao):
        """测试获取消息"""
        messages = dao.get_messages("wxid_friend1")
        assert len(messages) == 4
        assert all(isinstance(m, Message) for m in messages)
        # 时间正序
        assert messages[0].CreateTime <= messages[1].CreateTime

    def test_get_messages_pagination(self, dao):
        """测试消息分页"""
        messages = dao.get_messages("wxid_friend1", limit=2)
        assert len(messages) == 2

    def test_get_messages_offset(self, dao):
        """测试消息偏移"""
        messages = dao.get_messages("wxid_friend1", limit=2, offset=2)
        assert len(messages) == 2

    def test_get_messages_not_found(self, dao):
        """测试获取不存在的联系人消息"""
        messages = dao.get_messages("nonexistent")
        assert len(messages) == 0

    def test_search_messages(self, dao):
        """测试搜索消息"""
        results = dao.search_messages("你好")
        assert len(results) > 0
        assert all("你好" in (m.StrContent or "") for m in results)

    def test_search_messages_with_talker(self, dao):
        """测试在指定联系人中搜索"""
        results = dao.search_messages("你好", talker="wxid_friend1")
        assert len(results) > 0

    def test_search_messages_no_match(self, dao):
        """测试搜索无结果"""
        results = dao.search_messages("不存在的关键词")
        assert len(results) == 0

    def test_get_total_message_count(self, dao):
        """测试获取消息总数"""
        count = dao.get_total_message_count("wxid_friend1")
        assert count == 4

    def test_get_total_message_count_not_found(self, dao):
        """测试获取不存在联系人的消息数"""
        count = dao.get_total_message_count("nonexistent")
        assert count == 0

    def test_message_type_name(self):
        """测试消息类型名称"""
        m = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=1, SubType=0,
                    IsSender=0, CreateTime=0, StrTalker="")
        assert m.message_type_name == "文本"

        m2 = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=3, SubType=0,
                     IsSender=0, CreateTime=0, StrTalker="")
        assert m2.message_type_name == "图片"

    def test_message_is_from_me(self):
        """测试判断消息是否为自己发送"""
        m1 = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=1, SubType=0,
                     IsSender=1, CreateTime=0, StrTalker="")
        assert m1.is_from_me is True

        m2 = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=1, SubType=0,
                     IsSender=0, CreateTime=0, StrTalker="")
        assert m2.is_from_me is False

    def test_message_datetime(self):
        """测试消息时间转换"""
        from datetime import datetime
        m = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=1, SubType=0,
                    IsSender=0, CreateTime=1714953600, StrTalker="")
        assert isinstance(m.datetime, datetime)

    def test_session_datetime(self):
        """测试会话时间转换"""
        from datetime import datetime
        s = Session(strTalker="wxid_test", nTime=1714953600)
        assert isinstance(s.datetime, datetime)

    def test_get_contacts_exception(self, dao):
        """测试查询联系人异常时返回空列表"""
        from unittest.mock import patch
        with patch.object(dao.db, "get_connection", side_effect=sqlite3.Error("模拟异常")):
            contacts = dao.get_contacts()
            assert contacts == []

    def test_get_contact_by_username_exception(self, dao):
        """测试查询联系人异常时返回 None"""
        from unittest.mock import patch
        with patch.object(dao.db, "get_connection", side_effect=sqlite3.Error("模拟异常")):
            contact = dao.get_contact_by_username("wxid_friend1")
            assert contact is None

    def test_get_sessions_exception(self, dao):
        """测试查询会话异常时返回空列表"""
        from unittest.mock import patch
        with patch.object(dao.db, "get_connection", side_effect=sqlite3.Error("模拟异常")):
            sessions = dao.get_sessions()
            assert sessions == []

    def test_get_messages_fallback(self, decrypted_dir):
        """测试无 Name2ID 表时使用 StrTalker 回退查询"""
        import sqlite3
        # 创建额外的 message_1.db，无 Name2ID 表但有 StrTalker 列
        db_path = decrypted_dir / "message" / "message_1.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("""
            CREATE TABLE MSG (
                localId INTEGER PRIMARY KEY, TalkerId INTEGER, MsgSvrID INTEGER,
                Type INTEGER, SubType INTEGER, IsSender INTEGER, CreateTime INTEGER,
                StrTalker TEXT, StrContent TEXT, CompressContent BLOB,
                BytesExtra BLOB, DisplayContent TEXT
            )
        """)
        conn.execute("INSERT INTO MSG VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (10, 99, 2001, 1, 0, 0, 1714954000, "wxid_fallback", "回退消息", None, None, None))
        conn.commit()
        conn.close()

        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)
        messages = dao.get_messages("wxid_fallback")
        db_manager.close_all()

        assert len(messages) == 1
        assert messages[0].StrContent == "回退消息"

    def test_search_messages_no_talker(self, dao):
        """测试全局搜索消息（不指定 talker）"""
        results = dao.search_messages("你好", talker=None)
        assert len(results) > 0

    def test_search_messages_no_str_talker_column(self, decrypted_dir):
        """测试 MSG 表无 StrTalker 列时跳过该数据库"""
        import sqlite3
        db_path = decrypted_dir / "message" / "message_2.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("""
            CREATE TABLE MSG (
                localId INTEGER PRIMARY KEY, TalkerId INTEGER, MsgSvrID INTEGER,
                Type INTEGER, SubType INTEGER, IsSender INTEGER, CreateTime INTEGER,
                StrContent TEXT
            )
        """)
        conn.commit()
        conn.close()

        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)
        # 搜索应正常工作，跳过无 StrTalker 列的数据库
        results = dao.search_messages("你好", talker="wxid_friend1")
        db_manager.close_all()
        assert len(results) > 0

    def test_get_total_message_count_fallback(self, decrypted_dir):
        """测试无 Name2ID 时使用 StrTalker 回退统计消息数"""
        import sqlite3
        db_path = decrypted_dir / "message" / "message_3.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("""
            CREATE TABLE MSG (
                localId INTEGER PRIMARY KEY, TalkerId INTEGER, MsgSvrID INTEGER,
                Type INTEGER, SubType INTEGER, IsSender INTEGER, CreateTime INTEGER,
                StrTalker TEXT, StrContent TEXT
            )
        """)
        conn.execute("INSERT INTO MSG VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (1, 1, 1, 1, 0, 0, 1714953600, "wxid_count_test", "测试消息"))
        conn.commit()
        conn.close()

        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)
        count = dao.get_total_message_count("wxid_count_test")
        db_manager.close_all()
        assert count == 1

    def test_get_messages_no_str_talker_column(self, decrypted_dir):
        """测试回退查询时 MSG 表无 StrTalker 列则跳过"""
        import sqlite3
        db_path = decrypted_dir / "message" / "message_no_str.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("CREATE TABLE MSG (localId INTEGER PRIMARY KEY, TalkerId INTEGER, StrContent TEXT)")
        conn.commit()
        conn.close()

        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)
        messages = dao.get_messages("wxid_no_str")
        db_manager.close_all()
        assert messages == []

    def test_get_messages_fallback_exception(self, decrypted_dir):
        """测试回退查询中单个数据库异常时继续处理其他"""
        from unittest.mock import patch
        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)

        with patch.object(db_manager, "get_connection", side_effect=sqlite3.Error("模拟异常")):
            messages = dao.get_messages("wxid_friend1")
            assert messages == []

        db_manager.close_all()

    def test_get_messages_main_exception(self, decrypted_dir):
        """测试 get_messages 主异常处理"""
        from unittest.mock import patch
        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)

        with patch.object(dao, "_get_name2id", side_effect=RuntimeError("模拟异常")):
            messages = dao.get_messages("wxid_friend1")
            assert messages == []

        db_manager.close_all()

    def test_search_messages_no_str_talker_fallback(self, decrypted_dir):
        """测试搜索时 talker 存在但数据库无 StrTalker 列也无 Name2ID 映射"""
        import sqlite3
        db_path = decrypted_dir / "message" / "message_search_fallback.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("CREATE TABLE MSG (localId INTEGER PRIMARY KEY, StrContent TEXT)")
        conn.commit()
        conn.close()

        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)
        results = dao.search_messages("test", talker="wxid_no_name2id")
        db_manager.close_all()
        assert results == []

    def test_get_name2id_db_exception(self, decrypted_dir):
        """测试 _get_name2id 中数据库连接异常时继续处理其他"""
        import sqlite3
        from unittest.mock import patch

        # 创建一个额外的数据库，包含 Name2ID 映射
        db_path = decrypted_dir / "message" / "message_n2id_extra.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("CREATE TABLE Name2ID (UserName TEXT PRIMARY KEY, TalkerId INTEGER, dbFileName TEXT)")
        conn.execute("INSERT INTO Name2ID VALUES (?, ?, ?)", ("wxid_extra", 99, "message_n2id_extra.db"))
        conn.commit()
        conn.close()

        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)

        call_count = [0]
        original_get_connection = db_manager.get_connection

        def side_effect(path):
            call_count[0] += 1
            if "message_0" in str(path):
                raise sqlite3.Error("模拟异常")
            return original_get_connection(path)

        with patch.object(db_manager, "get_connection", side_effect=side_effect):
            result = dao._get_name2id("wxid_extra")
            # message_0.db 异常被跳过，message_n2id_extra.db 正常返回结果
            assert result is not None
            assert result["TalkerId"] == 99

        db_manager.close_all()

    def test_get_total_message_count_no_str_talker(self, decrypted_dir):
        """测试统计时 MSG 表无 StrTalker 列则跳过"""
        import sqlite3
        db_path = decrypted_dir / "message" / "message_count_no_str.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("CREATE TABLE MSG (localId INTEGER PRIMARY KEY, TalkerId INTEGER)")
        conn.commit()
        conn.close()

        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)
        count = dao.get_total_message_count("wxid_no_str")
        db_manager.close_all()
        assert count == 0

    def test_get_total_message_count_db_exception(self, decrypted_dir):
        """测试统计时单个数据库异常则继续处理其他"""
        from unittest.mock import patch
        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)

        with patch.object(db_manager, "get_connection", side_effect=sqlite3.Error("模拟异常")):
            count = dao.get_total_message_count("wxid_friend1")
            assert count == 0

        db_manager.close_all()

    def test_get_total_message_count_main_exception(self, decrypted_dir):
        """测试 get_total_message_count 主异常处理"""
        from unittest.mock import patch
        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)

        with patch.object(dao, "_get_name2id", side_effect=RuntimeError("模拟异常")):
            count = dao.get_total_message_count("wxid_friend1")
            assert count == 0

        db_manager.close_all()

    def test_search_messages_glob_exception(self, decrypted_dir):
        """测试 search_messages 中 glob 异常时返回空列表"""
        from unittest.mock import patch, MagicMock
        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)

        mock_dir = MagicMock()
        mock_dir.glob.side_effect = PermissionError("模拟异常")
        with patch.object(dao.db, "decrypted_dir", mock_dir):
            results = dao.search_messages("test")
            assert results == []

        db_manager.close_all()

    def test_get_name2id_glob_exception(self, decrypted_dir):
        """测试 _get_name2id 中 glob 异常时返回 None"""
        from unittest.mock import patch, MagicMock
        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)

        mock_dir = MagicMock()
        mock_dir.glob.side_effect = PermissionError("模拟异常")
        with patch.object(dao.db, "decrypted_dir", mock_dir):
            result = dao._get_name2id("wxid_friend1")
            assert result is None

        db_manager.close_all()
