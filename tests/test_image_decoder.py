"""测试图片解码模块"""

from pathlib import Path
from unittest.mock import patch

import pytest

from src.image_decoder import ImageDecoder


class TestImageDecoder:
    """测试 ImageDecoder"""

    def test_guess_extension_jpeg(self):
        """测试识别 JPEG 文件头"""
        data = b"\xff\xd8\xff\xe0\x00\x10JFIF"
        assert ImageDecoder._guess_extension(data) == ".jpg"

    def test_guess_extension_png(self):
        """测试识别 PNG 文件头"""
        data = b"\x89PNG\r\n\x1a\n"
        assert ImageDecoder._guess_extension(data) == ".png"

    def test_guess_extension_gif(self):
        """测试识别 GIF 文件头"""
        data = b"GIF89a"
        assert ImageDecoder._guess_extension(data) == ".gif"

    def test_guess_extension_bmp(self):
        """测试识别 BMP 文件头"""
        data = b"BM\x36\x00\x00\x00"
        assert ImageDecoder._guess_extension(data) == ".bmp"

    def test_guess_extension_webp(self):
        """测试识别 WEBP 文件头"""
        data = b"RIFF\x00\x00\x00\x00WEBP"
        assert ImageDecoder._guess_extension(data) == ".webp"

    def test_guess_extension_unknown(self):
        """测试未知文件头返回空字符串"""
        data = b"UNKNOWN"
        assert ImageDecoder._guess_extension(data) == ""

    def test_xor_decode_jpeg(self, temp_dir):
        """测试 XOR 解密 JPEG"""
        # 创建一个 XOR 加密的 JPEG 文件（密钥为 0xAA）
        key = 0xAA
        original = b"\xff\xd8\xff\xe0" + b"some jpeg data"
        encrypted = bytes(b ^ key for b in original)

        dat_path = temp_dir / "test.dat"
        with open(dat_path, "wb") as f:
            f.write(encrypted)

        result = ImageDecoder.decode_image(dat_path)
        assert result is not None
        assert result.suffix == ".jpg"

    def test_xor_decode_png(self, temp_dir):
        """测试 XOR 解密 PNG"""
        key = 0x55
        original = b"\x89PNG\r\n\x1a\nsome png data"
        encrypted = bytes(b ^ key for b in original)

        dat_path = temp_dir / "test.dat"
        with open(dat_path, "wb") as f:
            f.write(encrypted)

        result = ImageDecoder.decode_image(dat_path)
        assert result is not None
        assert result.suffix == ".png"

    def test_decode_empty_file(self, temp_dir):
        """测试空文件返回 None"""
        dat_path = temp_dir / "empty.dat"
        with open(dat_path, "wb") as f:
            f.write(b"")

        result = ImageDecoder.decode_image(dat_path)
        assert result is None

    def test_decode_too_small(self, temp_dir):
        """测试过小的文件返回 None"""
        dat_path = temp_dir / "small.dat"
        with open(dat_path, "wb") as f:
            f.write(b"\x01")

        result = ImageDecoder.decode_image(dat_path)
        assert result is None

    def test_decode_unsupported(self, temp_dir):
        """测试无法解密的文件返回 None"""
        dat_path = temp_dir / "unknown.dat"
        with open(dat_path, "wb") as f:
            # 写入随机数据，无法匹配任何已知文件头
            f.write(b"\xde\xad\xbe\xef" * 100)

        result = ImageDecoder.decode_image(dat_path)
        assert result is None

    def test_save_output(self, temp_dir):
        """测试保存输出文件"""
        data = b"\xff\xd8\xff\xe0test"
        base_path = temp_dir / "output"
        result = ImageDecoder._save(data, base_path, ".jpg")
        assert result == temp_dir / "output.jpg"
        assert result.exists()
        assert result.read_bytes() == data

    def test_get_thumbnail_not_found(self, temp_dir):
        """测试生成缩略图失败时返回 None"""
        fake_path = temp_dir / "nonexistent.jpg"
        result = ImageDecoder.get_thumbnail(fake_path)
        assert result is None

    def test_xor_decode_too_small(self, temp_dir):
        """测试 XOR 解密过小数据"""
        dat_path = temp_dir / "small.dat"
        with open(dat_path, "wb") as f:
            f.write(b"\x01")
        result = ImageDecoder._try_xor_decode(b"\x01")
        assert result is None

    def test_v1_decode_success(self, temp_dir):
        """测试 V1 解密成功"""
        from Crypto.Cipher import AES
        from Crypto.Util.Padding import pad

        # 创建原始 JPEG 数据
        original = b"\xff\xd8\xff\xe0" + b"A" * 64

        # V1 加密：先 AES-ECB 再 XOR
        cipher = AES.new(ImageDecoder.V1_KEY, AES.MODE_ECB)
        encrypted = cipher.encrypt(pad(original, AES.block_size))

        # XOR
        encrypted = bytes(encrypted[i] ^ ImageDecoder.V1_KEY[i % 8] for i in range(len(encrypted)))

        dat_path = temp_dir / "v1.dat"
        with open(dat_path, "wb") as f:
            f.write(encrypted)

        result = ImageDecoder.decode_image(dat_path)
        assert result is not None
        assert result.suffix == ".jpg"

    def test_v1_decode_import_error(self, temp_dir):
        """测试 V1 解密时 Crypto 未安装"""
        import sys
        # 临时移除 Crypto 模块
        crypto_modules = {k: sys.modules.pop(k) for k in list(sys.modules.keys()) if k.startswith("Crypto")}
        try:
            result = ImageDecoder._try_v1_decode(b"\xff\xd8\xff\xe0" + b"A" * 64)
            assert result is None
        finally:
            sys.modules.update(crypto_modules)

    def test_v1_decode_too_small(self, temp_dir):
        """测试 V1 解密数据过短"""
        result = ImageDecoder._try_v1_decode(b"\x01" * 8)
        assert result is None

    def test_v1_decode_invalid(self, temp_dir):
        """测试 V1 解密无效数据"""
        import sys
        crypto_modules = {k: sys.modules.pop(k) for k in list(sys.modules.keys()) if k.startswith("Crypto")}
        try:
            # 重新导入使模块内部状态重置
            result = ImageDecoder._try_v1_decode(b"\x00" * 32)
            assert result is None
        finally:
            sys.modules.update(crypto_modules)

    def test_v1_decode_aes_exception(self, temp_dir):
        """测试 V1 解密时 AES 抛出异常"""
        from unittest.mock import patch
        with patch("Crypto.Cipher.AES.new") as mock_new:
            mock_cipher = mock_new.return_value
            mock_cipher.decrypt.side_effect = ValueError("模拟 AES 错误")
            result = ImageDecoder._try_v1_decode(b"\xff\xd8\xff\xe0" + b"A" * 64)
            assert result is None

    def test_save_without_extension(self, temp_dir):
        """测试保存时无扩展名使用 .bin"""
        data = b"test data"
        base_path = temp_dir / "output"
        result = ImageDecoder._save(data, base_path, "")
        assert result == temp_dir / "output.bin"
        assert result.exists()

    def test_get_thumbnail_success(self, temp_dir):
        """测试缩略图生成成功"""
        from PIL import Image as PILImage
        img_path = temp_dir / "test.jpg"
        img = PILImage.new("RGB", (200, 200), color="red")
        img.save(img_path)

        result = ImageDecoder.get_thumbnail(img_path, size=(50, 50))
        assert result is not None
        assert result.exists()

    def test_decode_image_v1_path(self, temp_dir):
        """测试 decode_image 调用 V1 解密路径"""
        from Crypto.Cipher import AES
        from Crypto.Util.Padding import pad

        original = b"\xff\xd8\xff\xe0" + b"B" * 64
        cipher = AES.new(ImageDecoder.V1_KEY, AES.MODE_ECB)
        encrypted = cipher.encrypt(pad(original, AES.block_size))
        encrypted = bytes(encrypted[i] ^ ImageDecoder.V1_KEY[i % 8] for i in range(len(encrypted)))

        dat_path = temp_dir / "v1_path.dat"
        with open(dat_path, "wb") as f:
            f.write(encrypted)

        out_path = temp_dir / "decoded.jpg"
        result = ImageDecoder.decode_image(dat_path, out_path)
        assert result is not None
        assert result == out_path

    def test_v2_decode_returns_none(self):
        """测试 V2 解密始终返回 None（未实现）"""
        result = ImageDecoder._try_v2_decode(b"any data")
        assert result is None

    def test_v1_decode_import_error(self):
        """测试 V1 解密时 Crypto 未安装"""
        import builtins
        original_import = builtins.__import__

        def mock_import(name, *args, **kwargs):
            if name.startswith("Crypto"):
                raise ImportError("No module named 'Crypto'")
            return original_import(name, *args, **kwargs)

        with patch.object(builtins, "__import__", mock_import):
            result = ImageDecoder._try_v1_decode(b"\xff\xd8\xff\xe0" + b"A" * 64)
            assert result is None

    def test_v2_decode_success_path(self, temp_dir):
        """测试 V2 解密成功路径"""
        key = 0x55
        original = b"\x89PNG\r\n\x1a\nsome png data"
        encrypted = bytes(b ^ key for b in original)

        dat_path = temp_dir / "test_v2.dat"
        with open(dat_path, "wb") as f:
            f.write(encrypted)

        with patch.object(ImageDecoder, "_try_xor_decode", return_value=None):
            with patch.object(ImageDecoder, "_try_v1_decode", return_value=None):
                with patch.object(ImageDecoder, "_try_v2_decode", return_value=original):
                    result = ImageDecoder.decode_image(dat_path)

        assert result is not None
        assert result.suffix == ".png"
