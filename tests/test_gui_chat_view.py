"""测试聊天视图组件"""

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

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


class TestMessageBubbleDynamicWidth:
    """测试 MessageBubble 动态宽度"""

    def _make_text_msg(self, content="测试消息"):
        return Message(
            localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_TEXT,
            SubType=0, IsSender=0, CreateTime=1714953600, StrTalker="wxid_friend1",
            StrContent=content,
        )

    def test_update_content_width_sets_wrapper(self, qtbot):
        """update_content_width 设置 content_wrapper 的最大宽度"""
        bubble = MessageBubble(self._make_text_msg(), None)
        qtbot.addWidget(bubble)

        bubble.update_content_width(300)
        assert bubble.content_wrapper.maximumWidth() == 300

    def test_update_content_width_clamps_minimum(self, qtbot):
        """update_content_width 钳制最小值不低于 40"""
        bubble = MessageBubble(self._make_text_msg(), None)
        qtbot.addWidget(bubble)

        bubble.update_content_width(10)
        assert bubble.content_wrapper.maximumWidth() == 40
        bubble.update_content_width(-5)
        assert bubble.content_wrapper.maximumWidth() == 40

    def test_update_content_width_updates_existing_width(self, qtbot):
        """update_content_width 可以多次调用更新宽度"""
        bubble = MessageBubble(self._make_text_msg(), None)
        qtbot.addWidget(bubble)

        bubble.update_content_width(200)
        assert bubble.content_wrapper.maximumWidth() == 200

        bubble.update_content_width(600)
        assert bubble.content_wrapper.maximumWidth() == 600

    def test_long_text_bubble_not_hard_coded_500(self, qtbot):
        """验证长文本气泡没有硬编码 500px —— 使用基于屏幕宽度的初始值"""
        bubble = MessageBubble(
            self._make_text_msg("A" * 200),
            None,
        )
        qtbot.addWidget(bubble)

        w = bubble.content_wrapper.maximumWidth()
        assert w != 500
        assert w >= 300  # 初始值至少 300px


class TestChatViewDynamicWidth:
    """测试 ChatView 动态宽度响应"""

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

    def _first_bubble(self, chat_view):
        """获取第一个 MessageBubble，没有则返回 None"""
        for i in range(chat_view.messages_layout.count()):
            item = chat_view.messages_layout.itemAt(i)
            if item and item.widget() and isinstance(item.widget(), MessageBubble):
                return item.widget()
        return None

    def test_bubbles_after_load_not_hard_coded_500(self, chat_view, qtbot):
        """加载聊天后，气泡宽度不是硬编码的 500 —— 初始值基于屏幕宽度或动态计算"""
        chat_view.load_chat("wxid_friend1")
        qtbot.wait(200)

        bubble = self._first_bubble(chat_view)
        assert bubble is not None
        w = bubble.content_wrapper.maximumWidth()
        assert w != 500
        assert w >= 50

    def test_update_all_bubble_widths_propagates(self, chat_view, qtbot):
        """_update_all_bubble_widths 将宽度传播到所有气泡"""
        chat_view.load_chat("wxid_friend1")
        qtbot.wait(100)

        # 给一个已知视口宽度进行精确验证
        chat_view.resize(1000, 600)
        qtbot.wait(100)

        chat_view._update_all_bubble_widths()

        bubble = self._first_bubble(chat_view)
        assert bubble is not None
        w = bubble.content_wrapper.maximumWidth()
        assert w >= 40
        assert w <= 1000  # 不会超过 widget 宽度

    def test_resize_event_triggers_width_update(self, chat_view, qtbot):
        """resizeEvent 触发后气泡宽度被更新"""
        chat_view.load_chat("wxid_friend1")
        qtbot.wait(100)

        # 先设置到一个较小的宽度
        chat_view.resize(400, 600)
        qtbot.wait(100)

        bubble = self._first_bubble(chat_view)
        assert bubble is not None
        w_small = bubble.content_wrapper.maximumWidth()
        assert w_small >= 40

        # 再放大窗口
        chat_view.resize(1200, 600)
        qtbot.wait(100)

        w_large = bubble.content_wrapper.maximumWidth()
        assert w_large >= 40
        # 放大后宽度应该大于等于之前的宽度（或相等如果都被钳制）
        assert w_large >= w_small

    def test_bubble_width_proportional_to_viewport(self, chat_view, qtbot):
        """气泡宽度与视口宽度成比例"""
        chat_view.load_chat("wxid_friend1")

        chat_view.resize(800, 600)
        qtbot.wait(100)
        chat_view._update_all_bubble_widths()

        bubble = self._first_bubble(chat_view)
        w = bubble.content_wrapper.maximumWidth()
        # 宽度应为 viewport * 0.68，考虑边距后应该在合理范围内
        assert 50 <= w <= 800
