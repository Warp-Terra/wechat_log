"""消息格式化模块：消息解析、XML 解析、内容格式化"""

import xml.etree.ElementTree as ET
from typing import Optional


class MessageFormatter:
    """消息格式化器"""

    @staticmethod
    def decompress_zstd(data: bytes) -> bytes:
        """解压 zstd 压缩的数据"""
        if data is None or len(data) == 0:
            return b""
        try:
            import zstandard
            dctx = zstandard.ZstdDecompressor()
            return dctx.decompress(data)
        except Exception:
            return data

    @staticmethod
    def parse_xml(content: str) -> dict:
        """解析 XML 内容"""
        if not content or not content.strip().startswith("<"):
            return {}

        try:
            root = ET.fromstring(content)
            result = {}

            def _traverse(element, prefix=""):
                tag = element.tag.split("}")[-1] if "}" in element.tag else element.tag
                key = f"{prefix}.{tag}" if prefix else tag

                if element.text and element.text.strip():
                    result[key] = element.text.strip()

                for attr, val in element.attrib.items():
                    result[f"{key}@{attr}"] = val

                for child in element:
                    _traverse(child, key)

            _traverse(root)
            return result
        except ET.ParseError:
            return {}

    @classmethod
    def format_message_content(cls, msg) -> str:
        """格式化消息内容为可读的字符串"""
        from .chat_dao import Message

        # 富媒体消息优先使用 CompressContent（解压后的 XML/文本）
        raw_content = msg.StrContent
        if msg.CompressContent:
            if isinstance(msg.CompressContent, bytes):
                try:
                    raw_content = msg.CompressContent.decode("utf-8")
                except Exception:
                    raw_content = msg.CompressContent.decode("utf-8", errors="replace")
            else:
                raw_content = str(msg.CompressContent)

        if msg.Type == Message.TYPE_TEXT:
            return raw_content or ""

        if msg.Type == Message.TYPE_IMAGE:
            return "[图片]"

        if msg.Type == Message.TYPE_VOICE:
            return "[语音]"

        if msg.Type == Message.TYPE_VIDEO:
            return "[视频]"

        if msg.Type == Message.TYPE_EMOJI:
            return "[表情]"

        if msg.Type == Message.TYPE_LINK:
            return cls._format_link_message(msg)

        if msg.Type == Message.TYPE_LOCATION:
            return "[位置]"

        if msg.Type == Message.TYPE_SYSTEM:
            return raw_content or "[系统消息]"

        return raw_content or f"[未知消息类型: {msg.Type}]"

    @classmethod
    def _format_link_message(cls, msg) -> str:
        """格式化链接/文件消息"""
        # 优先使用 CompressContent（解压后的 XML/文本）
        if msg.CompressContent:
            if isinstance(msg.CompressContent, bytes):
                try:
                    content = msg.CompressContent.decode("utf-8")
                except Exception:
                    content = msg.CompressContent.decode("utf-8", errors="replace")
            else:
                content = str(msg.CompressContent)
        else:
            content = msg.StrContent or ""

        parsed = cls.parse_xml(content)

        if not parsed:
            return "[链接/文件]"

        # 检查是否是文件（支持带或不带 msg. 前缀的 key）
        msg_type = parsed.get("appmsg@type") or parsed.get("msg.appmsg@type")
        title = parsed.get("appmsg.title") or parsed.get("msg.appmsg.title") or ""

        if msg_type:
            if msg_type == "6":
                return f"[文件] {title or '未知文件'}"
            elif msg_type == "5":
                url = parsed.get("appmsg.url") or parsed.get("msg.appmsg.url") or ""
                return f"[链接] {title}\n{url}"
            elif msg_type == "19":
                return "[合并转发]"
            elif msg_type == "57":
                return f"[引用回复] {title}"
            elif msg_type == "2000":
                return "[转账]"
            elif msg_type in ("33", "36"):
                return "[小程序]"

        if title:
            return f"[链接] {title}"

        return "[链接/文件]"

    @classmethod
    def get_link_info(cls, msg) -> dict:
        """获取链接消息的详细信息"""
        if msg.CompressContent:
            if isinstance(msg.CompressContent, bytes):
                try:
                    content = msg.CompressContent.decode("utf-8")
                except Exception:
                    content = msg.CompressContent.decode("utf-8", errors="replace")
            else:
                content = str(msg.CompressContent)
        else:
            content = msg.StrContent or ""
        parsed = cls.parse_xml(content)

        return {
            "type": parsed.get("appmsg@type") or parsed.get("msg.appmsg@type", ""),
            "title": parsed.get("appmsg.title") or parsed.get("msg.appmsg.title", ""),
            "desc": parsed.get("appmsg.des") or parsed.get("msg.appmsg.des", ""),
            "url": parsed.get("appmsg.url") or parsed.get("msg.appmsg.url", ""),
            "thumb_url": parsed.get("appmsg.thumburl") or parsed.get("msg.appmsg.thumburl", ""),
            "app_name": parsed.get("appinfo.appname") or parsed.get("msg.appinfo.appname", ""),
        }

    @classmethod
    def format_time(cls, timestamp: int) -> str:
        """格式化时间戳"""
        from datetime import datetime
        dt = datetime.fromtimestamp(timestamp)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
