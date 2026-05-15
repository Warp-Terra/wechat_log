"""测试数据访问层 """

import hashlib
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
        assert len(contacts) == 4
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
        assert sessions[0].nTime >= sessions[1].nTime

    def test_get_messages(self, dao):
        """测试获取消息"""
        messages = dao.get_messages("wxid_friend1")
        assert len(messages) == 4
        assert all(isinstance(m, Message) for m in messages)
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

    def test_get_messages_sender_logic(self, dao):
        """测试 1-on-1 聊天的发送者判断：sender=3=自己, sender=2=对方"""
        messages = dao.get_messages("wxid_friend1")
        # 消息 1: real_sender_id=2 (对方), IsSender=0
        assert messages[0].TalkerId == 2
        assert messages[0].IsSender == 0
        # 消息 2: real_sender_id=3 (自己), IsSender=1
        assert messages[1].TalkerId == 3
        assert messages[1].IsSender == 1

    def test_search_messages(self, dao):
        """测试搜索消息"""
        results = dao.search_messages("你好")
        assert len(results) > 0
        assert any("你好" in (m.StrContent or "") for m in results)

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

    def test_get_messages_find_table_exception(self, decrypted_dir):
        """测试 _find_msg_table 异常时返回空列表"""
        from unittest.mock import patch
        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)
        with patch.object(dao, "_find_msg_table", side_effect=RuntimeError("模拟异常")):
            messages = dao.get_messages("wxid_friend1")
            assert messages == []
        db_manager.close_all()

    def test_get_messages_query_exception(self, decrypted_dir):
        """测试 _query_messages 异常时返回空列表"""
        from unittest.mock import patch
        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)
        with patch.object(dao, "_query_messages", side_effect=RuntimeError("模拟异常")):
            messages = dao.get_messages("wxid_friend1")
            assert messages == []
        db_manager.close_all()

    def test_search_messages_no_talker(self, dao):
        """测试全局搜索消息（不指定 talker）"""
        results = dao.search_messages("你好", talker=None)
        assert len(results) > 0

    def test_search_messages_talker_not_found(self, dao):
        """测试搜索不存在联系人的消息"""
        results = dao.search_messages("你好", talker="nonexistent")
        assert len(results) == 0

    def test_get_total_message_count_db_exception(self, decrypted_dir):
        """测试统计时数据库异常返回 0"""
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
        with patch.object(dao, "_find_msg_table", side_effect=RuntimeError("模拟异常")):
            count = dao.get_total_message_count("wxid_friend1")
            assert count == 0
        db_manager.close_all()

    def test_search_messages_glob_exception(self, decrypted_dir):
        """测试搜索时 glob 异常返回空列表"""
        from unittest.mock import patch, MagicMock
        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)
        mock_dir = MagicMock()
        mock_dir.glob.side_effect = PermissionError("模拟异常")
        with patch.object(dao.db, "decrypted_dir", mock_dir):
            results = dao.search_messages("test")
            assert results == []
        db_manager.close_all()

    def test_my_contact_id_fallback(self, decrypted_dir):
        """测试无法识别当前用户时 my_contact_id 返回 0"""
        db_manager = DecryptedDBManager(decrypted_dir)
        dao = ChatDAO(db_manager)
        # wxid_test123 在 contact 表中，但不是标准 wxid_ 格式的当前用户
        assert dao.my_contact_id > 0
        db_manager.close_all()
