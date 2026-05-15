"""测试联系人树形列表组件"""

import pytest
from PyQt6.QtCore import Qt

from src.chat_dao import ChatDAO
from src.db_decryptor import DecryptedDBManager
from src.gui.contact_tree import ContactTree


class TestContactTree:
    """测试 ContactTree"""

    @pytest.fixture
    def contact_tree(self, qtbot, decrypted_dir):
        db_manager = DecryptedDBManager(decrypted_dir)
        chat_dao = ChatDAO(db_manager)
        widget = ContactTree(chat_dao)
        qtbot.addWidget(widget)
        yield widget
        widget.close()
        db_manager.close_all()
        qtbot.wait(50)

    def test_initial_title(self, contact_tree):
        """测试初始标题"""
        assert contact_tree.title_label.text() == "最近聊天"

    def test_load_sessions(self, contact_tree):
        """测试加载会话"""
        assert contact_tree.tree.topLevelItemCount() == 2

    def test_session_display_name(self, contact_tree):
        """测试会话显示名称使用备注"""
        item = contact_tree.tree.topLevelItem(0)
        # 按时间倒序，第一个是 wxid_friend1 (老张)
        assert "老张" in item.text(0)

    def test_session_data(self, contact_tree):
        """测试会话携带 talker 数据"""
        item = contact_tree.tree.topLevelItem(0)
        talker = item.data(0, Qt.ItemDataRole.UserRole)
        assert talker == "wxid_friend1"

    def test_search_filters(self, contact_tree, qtbot):
        """测试搜索过滤"""
        contact_tree.search_edit.setText("老张")
        qtbot.wait(100)

        for i in range(contact_tree.tree.topLevelItemCount()):
            item = contact_tree.tree.topLevelItem(i)
            talker = item.data(0, Qt.ItemDataRole.UserRole)
            if talker == "wxid_friend1":
                assert not item.isHidden()
            else:
                assert item.isHidden()

    def test_search_by_nickname(self, contact_tree, qtbot):
        """测试按昵称搜索"""
        contact_tree.search_edit.setText("朋友一")
        qtbot.wait(100)

        for i in range(contact_tree.tree.topLevelItemCount()):
            item = contact_tree.tree.topLevelItem(i)
            talker = item.data(0, Qt.ItemDataRole.UserRole)
            if talker == "wxid_friend1":
                assert not item.isHidden()
            else:
                assert item.isHidden()

    def test_search_no_match(self, contact_tree, qtbot):
        """测试无匹配搜索"""
        contact_tree.search_edit.setText("不存在的人")
        qtbot.wait(100)

        for i in range(contact_tree.tree.topLevelItemCount()):
            item = contact_tree.tree.topLevelItem(i)
            assert item.isHidden()

    def test_click_emits_signal(self, contact_tree, qtbot):
        """测试点击联系人发射信号"""
        from PyQt6.QtCore import QCoreApplication

        received = []
        contact_tree.contact_selected.connect(lambda t: received.append(t))

        item = contact_tree.tree.topLevelItem(0)
        rect = contact_tree.tree.visualItemRect(item)
        qtbot.mouseClick(contact_tree.tree.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
        qtbot.wait(100)

        assert len(received) == 1
        assert received[0] == "wxid_friend1"

    def test_refresh_reloads(self, contact_tree):
        """测试刷新重新加载"""
        count_before = contact_tree.tree.topLevelItemCount()
        contact_tree.refresh()
        count_after = contact_tree.tree.topLevelItemCount()
        assert count_before == count_after
