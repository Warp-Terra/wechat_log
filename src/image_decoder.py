"""图片解码模块：微信 .dat 图片文件解密（XOR / V1 / V2）"""

from pathlib import Path
from typing import Optional, Tuple


class ImageDecoder:
    """微信图片解码器"""

    # V1 加密固定密钥 (16 字节，满足 AES-128 要求)
    V1_KEY = bytes.fromhex("cfcd208495d565ef66e7dff9f98764da")

    @classmethod
    def decode_image(cls, dat_path: Path, output_path: Optional[Path] = None) -> Optional[Path]:
        """解码 .dat 图片文件

        Args:
            dat_path: .dat 文件路径
            output_path: 输出路径，默认根据文件头推断扩展名

        Returns:
            解码后的图片路径
        """
        with open(dat_path, "rb") as f:
            data = f.read()

        if len(data) < 2:
            return None

        # 尝试三种解密方式
        decrypted = cls._try_xor_decode(data)
        if decrypted:
            ext = cls._guess_extension(decrypted)
            return cls._save(decrypted, output_path or dat_path, ext)

        decrypted = cls._try_v1_decode(data)
        if decrypted:
            ext = cls._guess_extension(decrypted)
            return cls._save(decrypted, output_path or dat_path, ext)

        decrypted = cls._try_v2_decode(data)
        if decrypted:
            ext = cls._guess_extension(decrypted)
            return cls._save(decrypted, output_path or dat_path, ext)

        return None

    @classmethod
    def _try_xor_decode(cls, data: bytes) -> Optional[bytes]:
        """尝试 XOR 解密（旧版微信）"""
        if len(data) < 2:
            return None

        # 通过文件头推断 XOR 密钥
        # 常见图片文件头：
        # JPEG: FF D8 FF
        # PNG: 89 50 4E 47
        # GIF: 47 49 46 38
        # BMP: 42 4D
        # WEBP: 52 49 46 46

        possible_headers = [
            b"\xff\xd8\xff",  # JPEG
            b"\x89PNG",         # PNG
            b"GIF8",            # GIF
            b"BM",              # BMP
            b"RIFF",            # WEBP
        ]

        for header in possible_headers:
            key = data[0] ^ header[0]
            # 验证前几个字节
            match = True
            check_len = min(len(header), len(data))
            for i in range(check_len):
                if (data[i] ^ key) != header[i]:
                    match = False
                    break

            if match:
                return bytes(b ^ key for b in data)

        return None

    @classmethod
    def _try_v1_decode(cls, data: bytes) -> Optional[bytes]:
        """尝试 V1 解密"""
        try:
            from Crypto.Cipher import AES
            from Crypto.Util.Padding import unpad
        except ImportError:
            return None

        # V1: 先 XOR 再 AES-ECB
        if len(data) < 16:
            return None

        # 前 8 字节 XOR
        xor_data = bytes(data[i] ^ cls.V1_KEY[i % 8] for i in range(len(data)))

        # AES-ECB 解密
        try:
            cipher = AES.new(cls.V1_KEY, AES.MODE_ECB)
            decrypted = cipher.decrypt(xor_data)
            # 检查是否是有效图片
            if cls._guess_extension(decrypted):
                return decrypted
        except Exception:
            pass

        return None

    @classmethod
    def _try_v2_decode(cls, data: bytes) -> Optional[bytes]:
        """尝试 V2 解密（需要 AES 密钥）"""
        # V2 需要从进程内存提取 AES 密钥，这里暂时返回 None
        # 实际实现需要：
        # 1. 从 Weixin.exe 内存中提取 AES 密钥
        # 2. 使用 AES-128-ECB 解密
        # 3. 再 XOR
        return None

    @staticmethod
    def _guess_extension(data: bytes) -> str:
        """根据文件头猜测图片扩展名"""
        if data.startswith(b"\xff\xd8\xff"):
            return ".jpg"
        if data.startswith(b"\x89PNG"):
            return ".png"
        if data.startswith(b"GIF8"):
            return ".gif"
        if data.startswith(b"BM"):
            return ".bmp"
        if data.startswith(b"RIFF"):
            return ".webp"
        return ""

    @staticmethod
    def _save(data: bytes, base_path: Path, ext: str) -> Path:
        """保存解码后的文件"""
        if ext:
            output = base_path.with_suffix(ext)
        else:
            output = base_path.with_suffix(".bin")

        output.parent.mkdir(parents=True, exist_ok=True)
        with open(output, "wb") as f:
            f.write(data)

        return output

    @classmethod
    def get_thumbnail(cls, image_path: Path, size: Tuple[int, int] = (120, 120)) -> Optional[Path]:
        """生成缩略图"""
        try:
            from PIL import Image
            img = Image.open(image_path)
            img.thumbnail(size)
            thumb_path = image_path.parent / "thumbs" / image_path.name
            thumb_path.parent.mkdir(parents=True, exist_ok=True)
            img.save(thumb_path)
            return thumb_path
        except Exception:
            return None
