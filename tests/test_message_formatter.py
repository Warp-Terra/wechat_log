"""测试消息格式化模块"""

import pytest

from src.chat_dao import Message
from src.message_formatter import MessageFormatter


class TestMessageFormatter:
    """测试 MessageFormatter"""

    def test_decompress_zstd_none(self):
        """测试 None 输入返回空字节"""
        assert MessageFormatter.decompress_zstd(None) == b""

    def test_decompress_zstd_empty(self):
        """测试空输入返回空字节"""
        assert MessageFormatter.decompress_zstd(b"") == b""

    def test_decompress_zstd_raw(self):
        """测试非压缩数据原样返回"""
        data = b"hello world"
        result = MessageFormatter.decompress_zstd(data)
        assert result == data

    def test_decompress_zstd_invalid(self):
        """测试 zstandard 已安装但数据无效时返回原始数据"""
        data = b"not valid zstd data"
        result = MessageFormatter.decompress_zstd(data)
        assert result == data

    def test_parse_xml_valid(self):
        """测试解析有效 XML"""
        xml = "<root><title>测试</title><url>https://example.com</url></root>"
        result = MessageFormatter.parse_xml(xml)
        assert "root.title" in result
        assert result["root.title"] == "测试"
        assert result["root.url"] == "https://example.com"

    def test_parse_xml_with_attributes(self):
        """测试解析带属性的 XML"""
        xml = '<msg type="5"><appmsg><title>链接</title></appmsg></msg>'
        result = MessageFormatter.parse_xml(xml)
        assert result.get("msg@type") == "5"
        assert result.get("msg.appmsg.title") == "链接"

    def test_parse_xml_invalid(self):
        """测试无效 XML 返回空字典"""
        assert MessageFormatter.parse_xml("not xml") == {}
        assert MessageFormatter.parse_xml("") == {}
        assert MessageFormatter.parse_xml(None) == {}

    def test_parse_xml_malformed(self):
        """测试格式错误但带尖括号的 XML"""
        assert MessageFormatter.parse_xml("<invalid") == {}

    def test_format_text_message(self):
        """测试文本消息格式化"""
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_TEXT,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="",
                      StrContent="你好")
        assert MessageFormatter.format_message_content(msg) == "你好"

    def test_format_image_message(self):
        """测试图片消息格式化"""
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_IMAGE,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="")
        assert MessageFormatter.format_message_content(msg) == "[图片]"

    def test_format_voice_message(self):
        """测试语音消息格式化"""
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_VOICE,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="")
        assert MessageFormatter.format_message_content(msg) == "[语音]"

    def test_format_video_message(self):
        """测试视频消息格式化"""
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_VIDEO,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="")
        assert MessageFormatter.format_message_content(msg) == "[视频]"

    def test_format_emoji_message(self):
        """测试表情消息格式化"""
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_EMOJI,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="")
        assert MessageFormatter.format_message_content(msg) == "[表情]"

    def test_format_location_message(self):
        """测试位置消息格式化"""
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_LOCATION,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="")
        assert MessageFormatter.format_message_content(msg) == "[位置]"

    def test_format_unknown_message(self):
        """测试未知类型消息格式化"""
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=999,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="",
                      StrContent=None)
        result = MessageFormatter.format_message_content(msg)
        assert "[未知消息类型: 999]" in result

    def test_format_link_message(self):
        """测试链接消息格式化"""
        xml = '<msg><appmsg type="5"><title>示例链接</title><url>https://example.com</url></appmsg></msg>'
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_LINK,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="",
                      StrContent=xml)
        result = MessageFormatter.format_message_content(msg)
        assert "示例链接" in result

    def test_format_link_transfer(self):
        """测试转账消息格式化"""
        xml = '<msg><appmsg type="2000"><title>转账</title></appmsg></msg>'
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_LINK,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="",
                      StrContent=xml)
        assert MessageFormatter.format_message_content(msg) == "[转账]"

    def test_format_link_miniprogram(self):
        """测试小程序消息格式化"""
        xml = '<msg><appmsg type="33"><title>小程序</title></appmsg></msg>'
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_LINK,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="",
                      StrContent=xml)
        assert "[小程序]" in MessageFormatter.format_message_content(msg)

    def test_format_link_forward(self):
        """测试合并转发消息格式化"""
        xml = '<msg><appmsg type="19"><title>转发</title></appmsg></msg>'
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_LINK,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="",
                      StrContent=xml)
        assert MessageFormatter.format_message_content(msg) == "[合并转发]"

    def test_format_link_reply(self):
        """测试引用回复消息格式化"""
        xml = '<msg><appmsg type="57"><title>回复内容</title></appmsg></msg>'
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_LINK,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="",
                      StrContent=xml)
        result = MessageFormatter.format_message_content(msg)
        assert "[引用回复]" in result

    def test_format_link_no_parsed_content(self):
        """测试无法解析的链接消息"""
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_LINK,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="",
                      StrContent="invalid xml")
        assert MessageFormatter.format_message_content(msg) == "[链接/文件]"

    def test_format_link_empty_type_and_title(self):
        """测试链接消息无 type 也无 title"""
        xml = '<msg><appmsg><des>仅描述</des></appmsg></msg>'
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_LINK,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="",
                      StrContent=xml)
        assert MessageFormatter.format_message_content(msg) == "[链接/文件]"

    def test_format_file_message(self):
        """测试文件消息格式化"""
        xml = '<msg><appmsg type="6"><title>document.pdf</title></appmsg></msg>'
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_LINK,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="",
                      StrContent=xml)
        result = MessageFormatter.format_message_content(msg)
        assert "document.pdf" in result

    def test_format_system_message(self):
        """测试系统消息格式化"""
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_SYSTEM,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="",
                      StrContent="系统通知内容")
        assert MessageFormatter.format_message_content(msg) == "系统通知内容"

    def test_get_link_info(self):
        """测试获取链接消息详情"""
        xml = '<msg><appmsg type="5"><title>标题</title><des>描述</des><url>http://test.com</url></appmsg></msg>'
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_LINK,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="",
                      StrContent=xml)
        info = MessageFormatter.get_link_info(msg)
        assert info["type"] == "5"
        assert info["title"] == "标题"
        assert info["desc"] == "描述"
        assert info["url"] == "http://test.com"

    def test_get_link_info_none_content(self):
        """测试 StrContent 为 None 时的链接信息"""
        msg = Message(localId=1, TalkerId=1, MsgSvrID=1, Type=Message.TYPE_LINK,
                      SubType=0, IsSender=0, CreateTime=0, StrTalker="",
                      StrContent=None)
        info = MessageFormatter.get_link_info(msg)
        assert info["type"] == ""
        assert info["title"] == ""

    def test_format_time(self):
        """测试时间格式化"""
        result = MessageFormatter.format_time(1714953600)
        assert "2024-05-06" in result
        assert "08:00:00" in result
