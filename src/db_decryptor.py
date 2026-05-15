"""数据库解密模块：手动 AES-256-CBC 解密微信 SQLCipher 4 数据库

不依赖 sqlcipher3-binary，使用 pycryptodome 逐页解密。
参考 wechat-decrypt 的解密逻辑实现。
支持 WAL 日志回放，确保最近的事务数据不丢失。
"""

import shutil
import sqlite3
import struct
from pathlib import Path
from typing import List, Optional

from Crypto.Cipher import AES

# SQLCipher / WCDB 参数
PAGE_SZ = 4096
SALT_SZ = 16
IV_SZ = 16
HMAC_SZ = 64
RESERVE_SZ = 80
SQLITE_HDR = b"SQLite format 3\x00"

# WAL 常量
WAL_HDR_SZ = 32
WAL_FRAME_HDR = 24


def decrypt_page(enc_key_bytes: bytes, page_data: bytes, pgno: int) -> bytes:
    """解密单个数据库页面

    Args:
        enc_key_bytes: 32 字节 AES 密钥
        page_data: 4096 字节的加密页面数据
        pgno: 页号（从 1 开始）

    Returns:
        4096 字节的解密后页面数据
    """
    iv = page_data[PAGE_SZ - RESERVE_SZ : PAGE_SZ - RESERVE_SZ + IV_SZ]

    if pgno == 1:
        encrypted = page_data[SALT_SZ : PAGE_SZ - RESERVE_SZ]
        cipher = AES.new(enc_key_bytes, AES.MODE_CBC, iv)
        decrypted = cipher.decrypt(encrypted)
        page = bytearray(SQLITE_HDR + decrypted + b"\x00" * RESERVE_SZ)
        return bytes(page)
    else:
        encrypted = page_data[: PAGE_SZ - RESERVE_SZ]
        cipher = AES.new(enc_key_bytes, AES.MODE_CBC, iv)
        decrypted = cipher.decrypt(encrypted)
        return decrypted + b"\x00" * RESERVE_SZ


def decrypt_db_to_memory(db_path: Path, enc_key_bytes: bytes) -> bytes:
    """解密整个数据库到内存 bytes

    Args:
        db_path: 加密数据库文件路径
        enc_key_bytes: 32 字节 AES 密钥

    Returns:
        解密后的数据库 bytes，可直接写入文件或用 sqlite3 打开
    """
    chunks = []
    with open(db_path, "rb") as fin:
        pgno = 1
        while True:
            page = fin.read(PAGE_SZ)
            if not page:
                break
            if len(page) < PAGE_SZ:
                page = page + b"\x00" * (PAGE_SZ - len(page))
            decrypted = decrypt_page(enc_key_bytes, page, pgno)
            chunks.append(decrypted)
            pgno += 1

    return b"".join(chunks)


def apply_wal(enc_key_bytes: bytes, wal_path: Path, out_path: Path) -> None:
    """将 WAL 日志中的变更应用到已解密数据库
    
    微信的 WAL 帧也是加密的，需要用相同的 AES 密钥逐帧解密后，
    将解密后的页面写入解密数据库的正确偏移位置。
    
    Args:
        enc_key_bytes: 32 字节 AES 密钥
        wal_path: 加密的 WAL 文件路径（如 message_0.db-wal）
        out_path: 已解密的主数据库文件路径
    """
    if not wal_path.exists():
        return

    wal_data = wal_path.read_bytes()
    if len(wal_data) <= WAL_HDR_SZ:
        return

    # 解析 WAL 头：salt1(offset 16) 和 salt2(offset 20)
    s1 = struct.unpack_from(">I", wal_data, 16)[0]
    s2 = struct.unpack_from(">I", wal_data, 20)[0]

    frame_size = WAL_FRAME_HDR + PAGE_SZ
    frame_area = wal_data[WAL_HDR_SZ:]

    with open(out_path, "r+b") as db_f:
        pos = 0
        while pos + frame_size <= len(frame_area):
            fh = frame_area[pos : pos + WAL_FRAME_HDR]
            page_data = frame_area[pos + WAL_FRAME_HDR : pos + frame_size]

            pgno = struct.unpack_from(">I", fh, 0)[0]
            fs1 = struct.unpack_from(">I", fh, 8)[0]
            fs2 = struct.unpack_from(">I", fh, 12)[0]

            pos += frame_size

            # 跳过无效页码（pgno 0 = 无操作，异常大值 = 损坏）
            if pgno == 0 or pgno > 1_000_000:
                continue
            # salt 不匹配的帧属于已检查点或旧事务
            if fs1 != s1 or fs2 != s2:
                continue

            page_buf = bytearray(page_data)
            if len(page_buf) < PAGE_SZ:
                page_buf += b"\x00" * (PAGE_SZ - len(page_buf))

            # WAL 帧的页数据无 SALT 头（与主数据库第一页不同）
            # 直接使用正常的 decrypt_page，第一页也走普通解密路径
            dec = decrypt_page(enc_key_bytes, bytes(page_buf), pgno)

            file_offset = (pgno - 1) * PAGE_SZ
            db_f.seek(file_offset)
            db_f.write(dec)


def _clean_wal_files(out_path: Path) -> None:
    """删除解密后数据库的 WAL/SHM 文件
    
    解密后的数据库与原始加密 WAL 的 salt 不匹配，
    SQLite 如果检测到有 WAL 文件会尝试用错误的密钥重放，导致损坏。
    因此必须删除解密目录中的 WAL/SHM 文件。
    """
    for suffix in ("-wal", "-shm"):
        wal = out_path.with_suffix(out_path.suffix + suffix)
        if wal.exists():
            wal.unlink()


class DBDecryptor:
    """数据库解密器"""

    def __init__(self, keys: List[dict], output_dir: Path):
        """
        Args:
            keys: 密钥列表，每个元素包含 db_path, key, enc_key, salt
            output_dir: 解密后的数据库输出目录
        """
        self.keys = keys
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def decrypt_all(self) -> List[Path]:
        """解密所有数据库"""
        decrypted_paths = []
        for key_info in self.keys:
            try:
                out_path = self._decrypt_single(key_info)
                if out_path:
                    decrypted_paths.append(out_path)
            except Exception as e:
                print(f"解密失败 {key_info.get('db_path')}: {e}")
        return decrypted_paths

    def _decrypt_single(self, key_info: dict) -> Optional[Path]:
        """解密单个数据库"""
        db_path = Path(key_info["db_path"])
        enc_key = key_info["enc_key"]  # 64 位 hex
        relative_path = key_info.get("relative_path", db_path.name)

        out_path = self.output_dir / relative_path
        out_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            self._do_decrypt(db_path, enc_key, out_path)
        except PermissionError:
            temp_db = Path.home() / ".wechat_log" / "temp" / db_path.name
            temp_db.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(db_path, temp_db)
            self._do_decrypt(temp_db, enc_key, out_path)
            temp_db.unlink(missing_ok=True)

        return out_path

    def _do_decrypt(self, src_path: Path, enc_key: str, out_path: Path) -> None:
        """执行解密操作（含 WAL 回放）"""
        enc_key_bytes = bytes.fromhex(enc_key)
        data = decrypt_db_to_memory(src_path, enc_key_bytes)
        with open(out_path, "wb") as f:
            f.write(data)

        # 应用 WAL 日志中的未提交变更
        wal_path = src_path.with_suffix(src_path.suffix + "-wal")
        apply_wal(enc_key_bytes, wal_path, out_path)

        # 验证解密后的文件是有效的 SQLite 数据库
        conn = None
        try:
            conn = sqlite3.connect(str(out_path))
            conn.execute("SELECT count(*) FROM sqlite_master")
        except sqlite3.DatabaseError as e:
            if conn:
                conn.close()
            out_path.unlink(missing_ok=True)
            raise RuntimeError(f"解密后文件无效（密钥可能错误）: {e}")
        finally:
            if conn:
                conn.close()

        # 清理解密数据库的 WAL/SHM 文件（旧的关键对不上会导致损坏）
        _clean_wal_files(out_path)


class DecryptedDBManager:
    """解密后的数据库管理器"""

    def __init__(self, decrypted_dir: Path):
        self.decrypted_dir = Path(decrypted_dir)
        self._connections = {}

    def get_connection(self, relative_path: str) -> sqlite3.Connection:
        """获取指定数据库的连接"""
        if relative_path not in self._connections:
            db_path = self.decrypted_dir / relative_path
            if not db_path.exists():
                raise FileNotFoundError(f"数据库不存在: {db_path}")
            self._connections[relative_path] = sqlite3.connect(str(db_path))
            self._connections[relative_path].execute("PRAGMA foreign_keys = ON")
        return self._connections[relative_path]

    def close_all(self) -> None:
        """关闭所有连接"""
        for conn in self._connections.values():
            conn.close()
        self._connections.clear()

    def list_databases(self) -> List[Path]:
        """列出所有解密后的数据库"""
        return list(self.decrypted_dir.rglob("*.db"))

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close_all()
