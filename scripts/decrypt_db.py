#!/usr/bin/env python3
"""数据库解密脚本

用法:
    python decrypt_db.py <密钥文件> [输出目录]

示例:
    python decrypt_db.py /mnt/c/Users/xxx/.wechat_log/all_keys.json
    python decrypt_db.py /mnt/c/Users/xxx/.wechat_log/all_keys.json /mnt/c/Users/xxx/.wechat_log/decrypted
"""

import json
import sys
from pathlib import Path
from typing import List, Optional

# 将项目 src 目录加入路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from db_decryptor import DBDecryptor
from key_extractor import KeyExtractor


def main(argv: Optional[List[str]] = None) -> None:
    """命令行入口"""
    argv = sys.argv[1:] if argv is None else argv

    if not argv:
        print("Usage: python decrypt_db.py <密钥文件> [输出目录]", file=sys.stderr)
        print("示例: python decrypt_db.py /mnt/c/Users/xxx/.wechat_log/all_keys.json", file=sys.stderr)
        sys.exit(1)

    keys_file = Path(argv[0])
    if not keys_file.exists():
        print(f"错误: 密钥文件不存在: {keys_file}", file=sys.stderr)
        sys.exit(1)

    output_dir = Path(argv[1]) if len(argv) > 1 else Path.home() / ".wechat_log" / "decrypted"

    try:
        keys = KeyExtractor.load_keys(keys_file)
    except json.JSONDecodeError as e:
        print(f"错误: 密钥文件 JSON 解析失败: {e}", file=sys.stderr)
        sys.exit(1)

    if not keys:
        print("警告: 密钥文件为空，未找到任何密钥", file=sys.stderr)
        sys.exit(1)

    try:
        decryptor = DBDecryptor(keys, output_dir)
        decrypted = decryptor.decrypt_all()
    except Exception as e:
        print(f"错误: 解密失败: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"解密完成！共解密 {len(decrypted)} 个数据库")
    print(f"输出目录: {output_dir}")


if __name__ == "__main__":
    main()
