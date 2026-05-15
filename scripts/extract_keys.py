#!/usr/bin/env python3
"""Windows 专用密钥提取脚本

从微信进程内存中提取 SQLCipher 4 数据库密钥。

用法:
    python extract_keys.py <微信数据目录> [输出文件] [--debug]

示例:
    python extract_keys.py "C:\\Users\\xxx\\Documents\\xwechat_files\\wxid_xxx"
    python extract_keys.py "C:\\Users\\xxx\\Documents\\xwechat_files\\wxid_xxx" keys.json --debug
"""

import sys
from pathlib import Path
from typing import List, Optional

# 将项目 src 目录加入路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from key_extractor import extract_all_keys


def main(argv: Optional[List[str]] = None) -> None:
    """命令行入口"""
    argv = sys.argv[1:] if argv is None else argv

    debug = False
    if "--debug" in argv:
        debug = True
        argv.remove("--debug")

    if not argv:
        print("Usage: python extract_keys.py <微信数据目录> [输出文件] [--debug]", file=sys.stderr)
        print("示例: python extract_keys.py C:\\Users\\xxx\\Documents\\xwechat_files\\wxid_xxx", file=sys.stderr)
        sys.exit(1)

    wechat_dir = Path(argv[0])
    if not wechat_dir.exists():
        print(f"错误: 目录不存在: {wechat_dir}", file=sys.stderr)
        sys.exit(1)

    db_storage = wechat_dir / "db_storage"
    if not db_storage.exists():
        print(f"错误: 未找到 db_storage 子目录: {db_storage}", file=sys.stderr)
        sys.exit(1)

    output_path = Path(argv[1]) if len(argv) > 1 else None

    try:
        keys = extract_all_keys(wechat_dir, output_path=output_path, debug=debug)
    except ImportError as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)
    except RuntimeError as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"\n成功提取 {len(keys)} 个密钥")


if __name__ == "__main__":
    main()
