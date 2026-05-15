# 微信聊天记录查看器

一个能够读取 Windows 微信 4.x 加密聊天记录的 GUI 工具，支持精美展示和多种格式导出。

## 功能特性

- **读取加密数据库**：自动从微信进程内存中提取密钥，解密 SQLCipher 4 加密的数据库
- **精美 GUI 界面**：使用 PyQt6 构建，仿微信界面风格
- **按联系人分组**：左侧显示联系人/群聊列表，右侧展示聊天记录
- **消息搜索**：支持全局搜索和单聊内搜索
- **多格式导出**：支持导出为 **PDF**、**Markdown**、**TXT** 格式
- **富媒体支持**：支持文本、图片、语音、视频、文件、链接卡片等多种消息类型

## 技术栈

- Python 3.10+
- PyQt6 / PySide6 (GUI)
- sqlcipher3-binary (数据库解密)
- pymem (进程内存读取)
- WeasyPrint (PDF 导出)
- Pillow (图片处理)

## 安装

### 1. 克隆仓库

```bash
git clone <仓库地址>
cd wechat_log
```

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

> **注意**：在 Windows 上运行需要管理员权限，以便读取微信进程内存。

### 3. 运行程序

```bash
python main.py
```

## 使用说明

### 首次使用

1. **确保微信正在运行**（需要管理员权限运行本程序）
2. 点击 **文件 -> 加载微信数据**，选择微信数据目录
   - 默认路径：`C:\Users\<用户名>\Documents\xwechat_files\<wxid>`
3. 程序会自动提取密钥并解密数据库
4. 解密完成后，左侧会显示联系人列表，点击即可查看聊天记录

## Windows 打包版使用指南（无需 Python 环境）

如果你使用的是通过 PyInstaller 打包的 Windows 可执行文件（.exe），可以直接在 Windows 上完成**密钥提取、解密、查看、导出**全部流程。

### 前置准备

- 确保 **微信正在运行** 且已登录
- 以**管理员身份**运行本程序（读取微信进程内存需要管理员权限）

### 使用步骤

1. 运行 `微信聊天记录查看器.exe`
2. 点击 **文件 -> 加载微信数据**
3. 选择微信数据目录（例如：`C:\Users\xxx\Documents\xwechat_files\wxid_xxx`）
4. 程序会自动提取密钥并解密数据库
5. 解密完成后，左侧显示联系人列表，点击即可查看聊天记录

### 导出聊天记录

1. 选择要导出的联系人/群聊
2. 点击聊天窗口右上角的 **导出** 按钮
3. 选择导出格式（Markdown / TXT）和保存路径
4. 点击 **导出** 即可

> **注意**：Windows 打包版暂不支持 PDF 导出，请使用 Markdown 或 TXT 格式。

## 项目结构

```
wechat_log/
├── main.py                     # 程序入口
├── requirements.txt            # 依赖列表
├── wechat_log/                 # 主包
│   ├── config.py               # 配置管理
│   ├── key_extractor.py        # 密钥提取（从微信进程内存）
│   ├── db_decryptor.py         # 数据库解密
│   ├── chat_dao.py             # 数据访问层
│   ├── message_formatter.py    # 消息格式化
│   ├── image_decoder.py        # 图片解密（.dat 文件）
│   ├── export_engine.py        # 导出引擎
│   ├── gui/                    # GUI 模块
│   │   ├── main_window.py      # 主窗口
│   │   ├── contact_tree.py     # 联系人列表
│   │   ├── chat_view.py        # 聊天视图
│   │   └── export_dialog.py    # 导出对话框
│   └── utils/                  # 工具模块
│       └── db_utils.py         # 数据库工具
```

## 微信数据库结构（4.x）

微信 4.0 将数据分散存储在约 26 个加密 SQLite 数据库中：

| 数据库文件 | 用途 | 核心表 |
|-----------|------|--------|
| `session/session.db` | 会话列表 | Session |
| `message/message_*.db` | 聊天记录（按时间分片） | MSG, Name2ID |
| `contact/contact.db` | 联系人信息 | Contact, ChatRoom |
| `media_*/media_*.db` | 媒体文件索引 | 图片、语音、视频索引 |

### MSG 表核心字段

| 字段 | 含义 |
|------|------|
| `localId` | 本地消息 ID |
| `TalkerId` | 会话数字 ID |
| `MsgSvrID` | 服务器消息 ID |
| `Type` | 消息类型（1=文本, 3=图片, 34=语音, 43=视频, 49=链接/文件） |
| `IsSender` | 1=自己发送，0=对方发送 |
| `CreateTime` | Unix 时间戳（毫秒） |
| `StrTalker` | 对方微信号/群聊 ID |
| `StrContent` | 文本内容（非文本消息常为 XML） |
| `CompressContent` | 压缩的富内容（zstd 压缩） |

## 注意事项

1. **管理员权限**：读取微信进程内存需要管理员权限
2. **微信版本**：仅支持微信 4.x（新版），不支持 3.x
3. **数据安全**：本工具仅用于解密自己的微信数据，请勿用于非法用途
4. **WSL2 限制**：密钥提取模块需在 Windows 原生环境运行，解密后的数据库可在 WSL2 中查看

## 参考项目

- [wechat-decrypt](https://github.com/ylytdeng/wechat-decrypt) - 最完整的微信 4.x 解密方案
- [WeChatMsg](https://github.com/LC044/WeChatMsg) - 数据库结构文档
- [WeFlow](https://github.com/hicccc77/WeFlow) - 功能最丰富的 Electron 实现

## 免责声明

本工具仅供学习和个人数据备份使用，请遵守相关法律法规。使用本工具产生的一切法律责任由使用者自行承担。
