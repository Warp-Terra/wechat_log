"""密钥提取模块：从微信进程内存中提取 SQLCipher 4 数据库密钥

参考 wx-cli (https://github.com/jackwener/wx-cli) 的实现方式：
- 搜索精确的 raw key 模式: x'<64hex_enc_key><32hex_salt>' (共99字节)
- 先收集所有数据库的 salt，再一次性扫描内存，交叉匹配 salt
"""

import hashlib
import hmac
import json
import re
import struct
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

# SQLCipher / WCDB 参数
PAGE_SZ = 4096
SALT_SZ = 16

# WCDB 内存中 raw key 的精确模式: x'<64hex_key><32hex_salt>'
# 总长度 = 2 + 64 + 32 + 1 = 99 字节
RAW_KEY_LEN = 64 + 32  # 96 字符 hex
KEY_PATTERN_STR = r"x'([0-9a-fA-F]{96})'"
KEY_PATTERN = re.compile(KEY_PATTERN_STR.encode("ascii"))


def verify_enc_key(enc_key: bytes, db_page1: bytes) -> bool:
    """通过 HMAC-SHA512 校验 page 1 验证 enc_key 是否正确"""
    salt = db_page1[:SALT_SZ]
    mac_salt = bytes(b ^ 0x3A for b in salt)
    mac_key = hashlib.pbkdf2_hmac("sha512", enc_key, mac_salt, 2, dklen=32)
    hmac_data = db_page1[SALT_SZ : PAGE_SZ - 80 + 16]  # = page1[16:4032]
    stored_hmac = db_page1[PAGE_SZ - 64 : PAGE_SZ]      # = page1[4032:4096]
    hm = hmac.new(mac_key, hmac_data, hashlib.sha512)
    hm.update(struct.pack("<I", 1))
    return hm.digest() == stored_hmac


def read_db_salt(db_path: Path) -> Optional[str]:
    """从加密数据库文件头读取 16-byte salt (hex)

    Args:
        db_path: 数据库文件路径

    Returns:
        32 字符 hex 字符串，如果文件未加密或读取失败则返回 None
    """
    try:
        with open(db_path, "rb") as f:
            header = f.read(16)
        if len(header) < 16:
            return None
        # 如果已经是明文 SQLite，返回 None
        if header[:16] == b"SQLite format 3\x00":
            return None
        return header.hex()
    except Exception:
        return None


def collect_db_salts(db_storage: Path) -> Dict[str, str]:
    """收集所有数据库文件的 salt

    Args:
        db_storage: db_storage 目录路径

    Returns:
        {relative_path: salt_hex, ...}
    """
    salts = {}
    for db_file in db_storage.rglob("*.db"):
        salt = read_db_salt(db_file)
        if salt:
            relative = str(db_file.relative_to(db_storage)).replace("\\", "/")
            salts[relative] = salt
    return salts


def get_pids_by_name(process_name: str) -> List[Tuple[int, int]]:
    """通过 tasklist 获取所有同名进程的 PID 和内存大小

    Returns:
        [(pid, mem_kb), ...]，按内存大小降序排列
    """
    try:
        result = subprocess.run(
            ["tasklist", "/FI", f"IMAGENAME eq {process_name}", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, encoding="utf-8", errors="ignore"
        )
        pids = []
        for line in result.stdout.strip().split("\n"):
            line = line.strip()
            if not line or "没有任务" in line or "No tasks" in line:
                continue
            parts = line.split(",")
            if len(parts) >= 5:
                try:
                    pid = int(parts[1].strip().strip('"'))
                    mem_str = parts[4].strip().strip('"').replace(" K", "").replace(",", "")
                    mem_kb = int(mem_str)
                    pids.append((pid, mem_kb))
                except ValueError:
                    pass
        return sorted(pids, key=lambda x: x[1], reverse=True)
    except Exception:
        return []


class KeyExtractor:
    """从微信进程内存提取数据库密钥"""

    # 可写可读内存保护标志（对齐 wx-cli: 只扫描可写页面）
    READABLE = {0x04, 0x08, 0x40, 0x80}
    # _MODIFIER_MASK: Windows 保护标志中的修饰位（GNU 风格命名）
    _MODIFIER_MASK = 0x100 | 0x200 | 0x400  # PAGE_GUARD | PAGE_NOCACHE | PAGE_WRITECOMBINE

    def __init__(self, db_storage: Path):
        self.db_storage = db_storage

    def extract_all_keys(
        self,
        process_names: Optional[List[str]] = None,
        debug: bool = False,
    ) -> List[dict]:
        """从微信进程内存中提取所有数据库的密钥

        策略：
        1. 先收集所有数据库文件的 salt
        2. 一次性扫描微信进程内存，收集所有候选 raw_key
        3. 交叉匹配：内存中的 salt 与文件中的 salt 一致 → 确认密钥归属

        Args:
            process_names: 要扫描的进程名列表，默认扫描 Weixin.exe
            debug: 是否输出详细调试信息

        Returns:
            密钥列表，每个密钥包含 relative_path, key, enc_key, salt
        """
        try:
            import pymem
        except ImportError:
            raise ImportError("需要安装 pymem 库：pip install pymem")

        if process_names is None:
            process_names = ["Weixin.exe"]

        # 1. 收集所有数据库的 salt
        db_salts = collect_db_salts(self.db_storage)
        if not db_salts:
            if debug:
                print("  未找到加密的数据库文件")
            return []

        if debug:
            print(f"  发现 {len(db_salts)} 个加密数据库")

        # 2. 扫描内存，收集候选 raw_key
        all_raw_keys: List[Tuple[str, str]] = []  # [(enc_key_hex, salt_hex), ...]

        for process_name in process_names:
            pids = get_pids_by_name(process_name)
            if not pids:
                if debug:
                    print(f"  未找到进程: {process_name}")
                continue

            if debug:
                print(f"\n  发现 {len(pids)} 个 {process_name} 进程: {[pid for pid, _ in pids]}")

            for pid, mem_kb in pids:
                try:
                    pm = pymem.Pymem(pid)
                except Exception as e:
                    if debug:
                        print(f"    PID {pid}: 无法打开进程 ({e})")
                    continue

                region_count = 0
                key_count = 0
                try:
                    for mbi in self._enum_memory_regions(pm):
                        region_count += 1
                        if getattr(mbi, "State", 0) != 0x1000:  # MEM_COMMIT
                            continue
                        protect = getattr(mbi, "Protect", 0)
                        if protect == 0:
                            continue
                        # 剥离修饰位（PAGE_GUARD/NOCACHE/WRITECOMBINE）再做可读性判断
                        base_protect = protect & ~self._MODIFIER_MASK
                        if base_protect not in self.READABLE:
                            continue

                        region_size = getattr(mbi, "RegionSize", 0)
                        if region_size == 0:
                            continue

                        try:
                            data = pm.read_bytes(mbi.BaseAddress, region_size)
                        except Exception:
                            continue

                        for match in KEY_PATTERN.finditer(data):
                            key_hex = match.group(1).decode("ascii")
                            enc_key_hex = key_hex[:64]
                            salt_hex = key_hex[64:]
                            all_raw_keys.append((enc_key_hex, salt_hex))
                            key_count += 1
                finally:
                    pm.close_process()

                if debug:
                    print(f"    PID {pid}: 扫描 {region_count} 个区域, 找到 {key_count} 个候选密钥")

        if debug:
            print(f"\n  总共收集 {len(all_raw_keys)} 个候选 raw_key")

        # 3. 去重并交叉匹配 salt
        unique_keys: Dict[str, str] = {}  # salt_hex -> enc_key_hex
        for enc_key_hex, salt_hex in all_raw_keys:
            if salt_hex not in unique_keys:
                unique_keys[salt_hex] = enc_key_hex

        if debug:
            print(f"  去重后: {len(unique_keys)} 个唯一密钥")
            if len(unique_keys) < len(db_salts):
                unmatched = set(db_salts.values()) - set(unique_keys.keys())
                print(f"  还有 {len(unmatched)} 个 salt 未匹配，尝试交叉验证...")

        # 4. 构建结果：salt 匹配的数据库 -> 密钥
        results = []
        matched_dbs = set()
        for relative_path, salt_hex in db_salts.items():
            if salt_hex in unique_keys:
                enc_key_hex = unique_keys[salt_hex]
                results.append({
                    "relative_path": relative_path,
                    "db_path": str(self.db_storage / relative_path),
                    "key": f"x'{enc_key_hex}{salt_hex}'",
                    "enc_key": enc_key_hex,
                    "salt": salt_hex,
                })
                matched_dbs.add(relative_path)

        # 5. 如果还有未匹配的，用 HMAC 验证回退
        if len(matched_dbs) < len(db_salts):
            unmatched_paths = [p for p in db_salts if p not in matched_dbs]
            if debug:
                print(f"  用 HMAC 回退验证 {len(unmatched_paths)} 个数据库...")

            for relative_path in unmatched_paths:
                db_path = self.db_storage / relative_path
                page1 = self._read_page1(db_path)
                if not page1:
                    continue

                for enc_key_hex in unique_keys.values():
                    enc_key = bytes.fromhex(enc_key_hex)
                    if verify_enc_key(enc_key, page1):
                        salt_hex = db_salts[relative_path]
                        results.append({
                            "relative_path": relative_path,
                            "db_path": str(db_path),
                            "key": f"x'{enc_key_hex}{salt_hex}'",
                            "enc_key": enc_key_hex,
                            "salt": salt_hex,
                        })
                        if debug:
                            print(f"    回退匹配成功: {relative_path}")
                        break

        return results

    def _read_page1(self, db_path: Path) -> Optional[bytes]:
        """读取数据库文件的第一页"""
        if not db_path.exists():
            return None
        try:
            with open(db_path, "rb") as f:
                return f.read(PAGE_SZ)
        except Exception:
            return None

    def _enum_memory_regions(self, pm):
        """枚举进程内存区域（从地址 0 开始，对齐 wx-cli）"""
        import pymem
        address = 0
        while True:
            try:
                mbi = pymem.memory.virtual_query(pm.process_handle, address)
            except pymem.exception.WinAPIError as e:
                if getattr(e, "error_code", None) == 87:
                    break
                raise
            except Exception:
                break

            if getattr(mbi, "RegionSize", 0) == 0:
                break

            yield mbi
            address = mbi.BaseAddress + mbi.RegionSize
            if address == 0 or address > 0x7FFFFFFFFFFF:
                break

    @staticmethod
    def save_keys(keys: List[dict], output_path: Path) -> None:
        """保存密钥到 JSON 文件"""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(keys, f, ensure_ascii=False, indent=2)

    @staticmethod
    def load_keys(input_path: Path) -> List[dict]:
        """从 JSON 文件加载密钥"""
        with open(input_path, "r", encoding="utf-8") as f:
            return json.load(f)


def extract_all_keys(
    wechat_data_dir: Path,
    output_path: Optional[Path] = None,
    debug: bool = False,
) -> List[dict]:
    """从微信数据目录提取所有数据库的密钥

    Args:
        wechat_data_dir: 微信数据目录（如 .../xwechat_files/wxid_xxx）
        output_path: 密钥保存路径，默认保存到 ~/.wechat_log/all_keys.json
        debug: 是否输出详细调试信息

    Returns:
        所有数据库的密钥列表
    """
    db_storage = wechat_data_dir / "db_storage"
    if not db_storage.exists():
        raise FileNotFoundError(f"未找到数据库目录: {db_storage}")

    extractor = KeyExtractor(db_storage)

    if debug:
        print(f"开始扫描，共 {len(list(db_storage.rglob('*.db')))} 个数据库文件...")

    keys = extractor.extract_all_keys(debug=debug)

    if debug:
        print(f"\n============================================================")
        print(f"结果: {len(keys)}/{len(collect_db_salts(db_storage))} salts 找到密钥")
        for key in keys:
            db_name = key['relative_path']
            size_mb = Path(key['db_path']).stat().st_size / (1024 * 1024)
            print(f"  OK: {db_name} ({size_mb:.1f}MB)")

    if output_path is None:
        output_path = Path.home() / ".wechat_log" / "all_keys.json"

    if keys:
        KeyExtractor.save_keys(keys, output_path)
        print(f"已保存 {len(keys)} 个密钥到 {output_path}")
    else:
        print("未找到任何密钥")

    return keys
