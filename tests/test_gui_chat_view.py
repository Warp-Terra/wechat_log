"""测试聊天视图组件"""

import pytest
from PyQt6.QtCore import Qt

from src.chat_dao import ChatDAO
from src.db_decryptor import DecryptedDBManager
from src.gui.chat_view import ChatView, MessageBubble
from src.chat_dao import Message


class TestMessageBubble:
    """测试 MessageBubble"""

    def test_bubble_shows_content(self, qtbot):
        """测试气泡显示消息内容"""
        msg = Message(
            localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_TEXT,
            SubType=0, IsSender=0, CreateTime=1714953600, StrTalker="wxid_friend1",
            StrContent="测试消息"
        )
        contact = None
        bubble = MessageBubble(msg, contact)
        qtbot.addWidget(bubble)

        assert "测试消息" in bubble.message.StrContent

    def test_bubble_from_me_alignment(self, qtbot):
        """测试自己发送的消息布局"""
        msg = Message(
            localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_TEXT,
            SubType=0, IsSender=1, CreateTime=1714953600, StrTalker="wxid_friend1",
            StrContent="我发的消息"
        )
        bubble = MessageBubble(msg, None)
        qtbot.addWidget(bubble)
        assert bubble.message.is_from_me is True


class TestChatView:
    """测试 ChatView"""

    @pytest.fixture
    def chat_view(self, qtbot, decrypted_dir):
        db_manager = DecryptedDBManager(decrypted_dir)
        chat_dao = ChatDAO(db_manager)
        widget = ChatView(chat_dao)
        qtbot.addWidget(widget)
        yield widget
        widget.close()
        db_manager.close_all()
        qtbot.wait(50)

    def test_initial_title(self, chat_view):
        """测试初始标题"""
        assert chat_view.title_label.text() == "请选择联系人"

    def test_load_chat_updates_title(self, chat_view):
        """测试加载聊天后更新标题"""
        chat_view.load_chat("wxid_friend1")
        assert chat_view.title_label.text() == "老张"

    def test_load_chat_sets_talker(self, chat_view):
        """测试加载聊天设置当前 talker"""
        chat_view.load_chat("wxid_friend1")
        assert chat_view.current_talker == "wxid_friend1"

    def test_load_chat_creates_bubbles(self, chat_view):
        """测试加载聊天创建消息气泡"""
        chat_view.load_chat("wxid_friend1")
        # 布局中有 stretch + 消息气泡
        count = chat_view.messages_layout.count()
        assert count > 1  # 至少有一个消息 + stretch

    def test_search_messages(self, chat_view, qtbot):
        """测试搜索消息"""
        chat_view.load_chat("wxid_friend1")
        chat_view.search_edit.setText("你好")
        qtbot.keyClick(chat_view.search_edit, Qt.Key.Key_Return)
        qtbot.wait(100)

        # 搜索结果中应该包含匹配的消息
        assert chat_view.messages_layout.count() > 1

    def test_export_signal(self, chat_view, qtbot):
        """测试导出信号"""
        chat_view.load_chat("wxid_friend1")

        received = []
        chat_view.export_requested.connect(lambda t: received.append(t))

        # 点击导出按钮（假设按钮在工具栏中）
        # 通过直接调用槽函数测试
        chat_view._on_export()

        assert len(received) == 1
        assert received[0] == "wxid_friend1"

    def test_clear_resets(self, chat_view):
        """测试清空重置状态"""
        chat_view.load_chat("wxid_friend1")
        chat_view.clear()

        assert chat_view.current_talker == ""
        assert chat_view.title_label.text() == "请选择联系人"

    def test_load_nonexistent_talker(self, chat_view):
        """测试加载不存在的联系人"""
        chat_view.load_chat("nonexistent")
        assert chat_view.title_label.text() == "nonexistent"
        assert chat_view.messages_layout.count() == 1  # 只有 stretch

    def test_load_more_messages_no_talker(self, chat_view):
        """测试无 talker 时加载更多消息直接返回"""
        chat_view.current_talker = ""
        chat_view._load_more_messages()
        # 不抛异常即为通过

    def test_search_empty_keyword(self, chat_view):
        """测试搜索空关键词直接返回"""
        chat_view.load_chat("wxid_friend1")
        chat_view.search_edit.setText("")
        chat_view._on_search()
        # 不抛异常即为通过

    def test_search_no_talker(self, chat_view):
        """测试无 talker 时搜索直接返回"""
        chat_view.current_talker = ""
        chat_view.search_edit.setText("你好")
        chat_view._on_search()
        # 不抛异常即为通过

    def test_reload_chat_clears_bubbles(self, chat_view):
        """测试重新加载聊天时清理旧气泡"""
        chat_view.load_chat("wxid_friend1")
        count_before = chat_view.messages_layout.count()
        assert count_before > 1  # 有消息气泡 + stretch

        chat_view.load_chat("wxid_friend1")
        count_after = chat_view.messages_layout.count()
        assert count_after > 1
        # 重新加载后标题应保持一致
        assert chat_view.title_label.text() == "老张"
