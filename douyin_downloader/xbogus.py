from __future__ import annotations

import base64
import hashlib
import time


class XBogus:
    character = "Dkdpgh4ZKsQB80/Mfvw36XI1R25-WUAlEi7NLboqYTOPuzmFjJnryx9HVGcaStCe="

    def __init__(self, user_agent: str) -> None:
        self.user_agent = user_agent or (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
        )
        self.ua_key = self.md5_str_to_array(hashlib.md5(self.user_agent.encode("utf-8")).hexdigest())

    @staticmethod
    def md5_str_to_array(value: str | bytes) -> list[int]:
        if isinstance(value, bytes):
            return list(value)
        if len(value) == 32:
            return [int(value[i : i + 2], 16) for i in range(0, 32, 2)]
        return [ord(ch) for ch in value]

    @classmethod
    def md5(cls, value: str | bytes) -> list[int]:
        if isinstance(value, str):
            value = value.encode("utf-8")
        digest = hashlib.md5()
        digest.update(value)
        return cls.md5_str_to_array(digest.hexdigest())

    def md5_encrypt(self, url_path: str) -> list[int]:
        return self.md5(url_path)

    @staticmethod
    def rc4_encrypt(key: bytes | bytearray, data: bytes | bytearray) -> bytearray:
        s = list(range(256))
        j = 0
        out = bytearray()
        for i in range(256):
            j = (j + s[i] + key[i % len(key)]) % 256
            s[i], s[j] = s[j], s[i]
        i = j = 0
        for ch in data:
            i = (i + 1) % 256
            j = (j + s[i]) % 256
            s[i], s[j] = s[j], s[i]
            out.append(ch ^ s[(s[i] + s[j]) % 256])
        return out

    def _calc(self, a: int, b: int, c: int) -> int:
        return ((a ^ b) + c) & 255

    def _encode_layout(self, payload: list[int]) -> str:
        data = bytes(payload)
        return base64.b64encode(data).decode("ISO-8859-1").rstrip("=")

    def _encode_layout2(self, values: list[int]) -> str:
        return "".join(self.character[item & 63] for item in values)

    def get_xbogus(self, url_path: str) -> str:
        url_md5 = self.md5_encrypt(url_path)
        timer = int(time.time())
        salt = [
            64,
            0,
            1,
            14,
            (timer >> 24) & 255,
            (timer >> 16) & 255,
            (timer >> 8) & 255,
            timer & 255,
            url_md5[14],
            url_md5[15],
            self.ua_key[14],
            self.ua_key[15],
        ]
        checksum = 0
        for value in salt:
            checksum ^= value
        salt.extend(
            [
                checksum,
                255,
                self._calc(salt[0], salt[2], salt[4]),
                self._calc(salt[1], salt[3], salt[5]),
                self._calc(salt[6], salt[8], salt[10]),
                self._calc(salt[7], salt[9], salt[11]),
            ]
        )
        encrypted = self.rc4_encrypt(bytes(self.ua_key), bytes(salt))
        return self._encode_layout2(self.md5_str_to_array(self._encode_layout(list(encrypted))))
