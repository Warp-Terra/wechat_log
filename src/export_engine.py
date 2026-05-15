"""导出引擎：PDF / Markdown / TXT 导出"""

from datetime import datetime
from pathlib import Path
from typing import List, Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .chat_dao import ChatDAO, Contact, Message
from .message_formatter import MessageFormatter


class ExportEngine:
    """聊天记录导出引擎"""

    def __init__(self, chat_dao: ChatDAO, template_dir: Optional[Path] = None):
        self.chat_dao = chat_dao
        self.template_dir = template_dir or Path(__file__).parent / "templates"

    # ==================== Markdown 导出 ====================

    def export_markdown(
        self,
        talker: str,
        out_path: Path,
        contact: Optional[Contact] = None
    ) -> Path:
        """导出为 Markdown"""
        messages = self.chat_dao.get_messages(talker, limit=10000)
        contact = contact or self.chat_dao.get_contact_by_username(talker)

        out_path.parent.mkdir(parents=True, exist_ok=True)

        with open(out_path, "w", encoding="utf-8") as f:
            # 标题
            title = contact.display_name if contact else talker
            f.write(f"# 与 {title} 的聊天记录\n\n")
            f.write(f"> 导出时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            f.write("---\n\n")

            # 按天分组
            current_date = None
            for msg in messages:
                msg_date = msg.datetime.strftime("%Y-%m-%d")
                if msg_date != current_date:
                    current_date = msg_date
                    f.write(f"\n## {msg_date}\n\n")

                sender = "我" if msg.is_from_me else (contact.display_name if contact else "对方")
                time_str = msg.datetime.strftime("%H:%M:%S")
                content = MessageFormatter.format_message_content(msg)

                f.write(f"**{sender}** *{time_str}*\n\n")
                f.write(f"{content}\n\n")
                f.write("---\n\n")

        return out_path

    # ==================== TXT 导出 ====================

    def export_txt(
        self,
        talker: str,
        out_path: Path,
        contact: Optional[Contact] = None
    ) -> Path:
        """导出为 TXT"""
        messages = self.chat_dao.get_messages(talker, limit=10000)
        contact = contact or self.chat_dao.get_contact_by_username(talker)

        out_path.parent.mkdir(parents=True, exist_ok=True)

        with open(out_path, "w", encoding="utf-8") as f:
            title = contact.display_name if contact else talker
            f.write(f"与 {title} 的聊天记录\n")
            f.write(f"导出时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("=" * 50 + "\n\n")

            current_date = None
            for msg in messages:
                msg_date = msg.datetime.strftime("%Y-%m-%d")
                if msg_date != current_date:
                    current_date = msg_date
                    f.write(f"\n[{msg_date}]\n")

                sender = "我" if msg.is_from_me else (contact.display_name if contact else "对方")
                time_str = msg.datetime.strftime("%H:%M:%S")
                content = MessageFormatter.format_message_content(msg)

                f.write(f"[{time_str}] {sender}: {content}\n")

        return out_path

    # ==================== PDF 导出 ====================

    def export_pdf(
        self,
        talker: str,
        out_path: Path,
        contact: Optional[Contact] = None,
        template_name: str = "pdf_template.html"
    ) -> Path:
        """导出为 PDF"""
        try:
            from weasyprint import HTML, CSS
        except ImportError:
            import platform
            if platform.system() == "Windows":
                raise ImportError(
                    "Windows 版本暂不支持 PDF 导出。"
                    "请使用 Markdown 或 TXT 格式导出，或使用 WSL2 完整版。"
                )
            raise ImportError("需要安装 weasyprint：pip install weasyprint")

        messages = self.chat_dao.get_messages(talker, limit=10000)
        contact = contact or self.chat_dao.get_contact_by_username(talker)

        # 渲染 HTML
        html_content = self._render_pdf_html(messages, contact, template_name)

        # 生成 PDF
        out_path.parent.mkdir(parents=True, exist_ok=True)
        HTML(string=html_content).write_pdf(str(out_path))

        return out_path

    def _render_pdf_html(
        self,
        messages: List[Message],
        contact: Optional[Contact],
        template_name: str
    ) -> str:
        """渲染 PDF HTML 模板"""
        env = Environment(
            loader=FileSystemLoader(self.template_dir),
            autoescape=select_autoescape(["html", "xml"])
        )

        try:
            template = env.get_template(template_name)
        except Exception:
            # 使用默认内联模板
            template = env.from_string(self._get_default_pdf_template())

        # 按天分组消息
        days = []
        current_day = None
        day_messages = []

        for msg in messages:
            msg_date = msg.datetime.strftime("%Y-%m-%d")
            if msg_date != current_day:
                if day_messages:
                    days.append({"date": current_day, "messages": day_messages})
                current_day = msg_date
                day_messages = []

            day_messages.append({
                "time": msg.datetime.strftime("%H:%M"),
                "sender": "我" if msg.is_from_me else (contact.display_name if contact else "对方"),
                "is_me": msg.is_from_me,
                "content": MessageFormatter.format_message_content(msg),
                "type": msg.message_type_name,
            })

        if day_messages:
            days.append({"date": current_day, "messages": day_messages})

        title = contact.display_name if contact else "聊天记录"

        return template.render(
            title=title,
            days=days,
            export_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )

    @staticmethod
    def _get_default_pdf_template() -> str:
        """获取默认 PDF 模板"""
        return """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{{ title }}</title>
    <style>
        @page {
            size: A4;
            margin: 2cm;
        }
        body {
            font-family: "Microsoft YaHei", "SimHei", sans-serif;
            font-size: 12pt;
            line-height: 1.6;
            color: #333;
        }
        .header {
            text-align: center;
            border-bottom: 2px solid #07C160;
            padding-bottom: 10px;
            margin-bottom: 20px;
        }
        .header h1 {
            color: #07C160;
            font-size: 20pt;
            margin: 0;
        }
        .header .subtitle {
            color: #999;
            font-size: 10pt;
            margin-top: 5px;
        }
        .day-group {
            margin-bottom: 30px;
        }
        .day-header {
            text-align: center;
            color: #999;
            font-size: 10pt;
            margin: 20px 0;
            position: relative;
        }
        .day-header::before,
        .day-header::after {
            content: "";
            display: inline-block;
            width: 30%;
            height: 1px;
            background: #ddd;
            vertical-align: middle;
            margin: 0 10px;
        }
        .message {
            margin: 10px 0;
            padding: 8px 12px;
            border-radius: 8px;
            max-width: 80%;
            word-wrap: break-word;
        }
        .message.me {
            background: #95EC69;
            margin-left: auto;
            text-align: right;
        }
        .message.other {
            background: #FFF;
            border: 1px solid #E5E5E5;
        }
        .message .sender {
            font-size: 9pt;
            color: #666;
            margin-bottom: 3px;
        }
        .message .time {
            font-size: 8pt;
            color: #999;
            margin-top: 3px;
        }
        .message .content {
            font-size: 11pt;
        }
    </style>
</head>
<body>
    <div class="header">
        <h1>{{ title }}</h1>
        <div class="subtitle">导出时间: {{ export_time }}</div>
    </div>

    {% for day in days %}
    <div class="day-group">
        <div class="day-header">{{ day.date }}</div>
        {% for msg in day.messages %}
        <div class="message {% if msg.is_me %}me{% else %}other{% endif %}">
            <div class="sender">{{ msg.sender }}</div>
            <div class="content">{{ msg.content }}</div>
            <div class="time">{{ msg.time }}</div>
        </div>
        {% endfor %}
    </div>
    {% endfor %}
</body>
</html>
"""
