from __future__ import annotations

import hashlib
from random import choice, randint, random
from re import compile
from time import time
from urllib.parse import urlencode


class ABogus:
    _filter = compile(r"%([0-9A-F]{2})")
    _end_string = "cus"
    _table = "Dkdpgh2ZmsQB80/MfvV36XI1R45-WUAlEixNLwoqYTOPuzKFjJnry79HbGcaStCe"
    _reg = [1937774191, 1226093241, 388252375, 3666478592, 2842636476, 372324522, 3817729613, 2969243214]

    def __init__(self, platform: str = "Win32") -> None:
        self.browser, self.browser_code, self.ua_code = self.generate_browser_info(platform)

    @staticmethod
    def _sm3_bytes(data: bytes) -> list[int]:
        try:
            h = hashlib.new("sm3")
        except ValueError:
            h = hashlib.sha256()
        h.update(data)
        digest = h.hexdigest()
        return [int(digest[i : i + 2], 16) for i in range(0, len(digest), 2)]

    @classmethod
    def sm3_to_array(cls, data: str | list[int]) -> list[int]:
        if isinstance(data, str):
            data = data.encode("utf-8")
        if isinstance(data, bytes):
            return cls._sm3_bytes(data)
        return list(data)

    @classmethod
    def generate_browser_info(cls, platform: str = "Win32") -> tuple[str, list[int], list[int]]:
        browser = "|".join(
            [
                platform,
                "5.0",
                "Windows",
                str(randint(10, 15)),
                str(randint(100, 999)),
                str(randint(1000, 9999)),
                str(randint(10, 99)),
            ]
        )
        browser_code = [ord(ch) & 255 for ch in browser[:32].ljust(32, "0")]
        ua_seed = f"{browser}|{choice('abcdef')}|{random():.8f}"
        ua_code = cls.sm3_to_array(ua_seed)[:32]
        return browser, browser_code, ua_code

    @staticmethod
    def _de(value: int, rotate: int) -> int:
        rotate &= 31
        value &= 0xFFFFFFFF
        return ((value << rotate) | (value >> (32 - rotate))) & 0xFFFFFFFF

    @staticmethod
    def _pe(index: int) -> int:
        return (index * 13 + 37) & 255

    @staticmethod
    def _he(index: int, r: int, t: int, n: int) -> int:
        return ((index ^ r) + t + n) & 255

    @staticmethod
    def _ve(index: int, r: int, t: int, n: int) -> int:
        return ((index + r) ^ t ^ n) & 255

    @staticmethod
    def _random_list(a: int, b: int, c: int, d: int = 0, e: int = 0, f: int = 0, seed: float | None = None) -> list[int]:
        values = [a, b, c, d, e, f]
        if seed is not None:
            values.extend(int(seed * 255).to_bytes(2, "big", signed=False))
        return [item & 255 for item in values]

    def _generate_string_1(self, random_num_1: int, random_num_2: int, random_num_3: int) -> str:
        seed_values = self._random_list(random_num_1, random_num_2, random_num_3, randint(0, 255), randint(0, 255), randint(0, 255))
        return "".join("".join(chr(item) for item in seed_values))

    def _generate_f(self, data: list[int]) -> list[int]:
        result: list[int] = []
        for index in range(len(data)):
            result.append(self._de(data[index] ^ self._pe(index), index % 8) & 255)
        return result

    @staticmethod
    def _rc4_encrypt(plaintext: str, key: str) -> str:
        s = list(range(256))
        j = 0
        out: list[str] = []
        for i in range(256):
            j = (j + s[i] + ord(key[i % len(key)])) % 256
            s[i], s[j] = s[j], s[i]
        i = j = 0
        for char in plaintext:
            i = (i + 1) % 256
            j = (j + s[i]) % 256
            s[i], s[j] = s[j], s[i]
            out.append(chr(ord(char) ^ s[(s[i] + s[j]) % 256]))
        return "".join(out)

    def _generate_result(self, value: str) -> str:
        encoded = []
        for index, char in enumerate(value):
            mapped = self._table[(ord(char) + index) % len(self._table)]
            encoded.append(mapped)
        return "".join(encoded).replace("=", "")

    def get_value(
        self,
        url_params: dict | str,
        method: str = "GET",
        random_num_1: int = 170,
        random_num_2: int = 85,
        random_num_3: int = 0,
    ) -> str:
        params = urlencode(url_params) if isinstance(url_params, dict) else url_params
        string_1 = self._generate_string_1(random_num_1, random_num_2, random_num_3)
        start_time = int(time() * 1000)
        end_time = start_time + randint(4, 8)
        params_array = self.sm3_to_array(self.sm3_to_array(params + self._end_string))
        method_array = self.sm3_to_array(self.sm3_to_array(method + self._end_string))
        values = [
            44,
            (end_time >> 24) & 255,
            0,
            0,
            0,
            0,
            24,
            params_array[21 % len(params_array)],
            method_array[21 % len(method_array)],
            0,
            self.ua_code[23 % len(self.ua_code)],
            (end_time >> 16) & 255,
            0,
            0,
            0,
            1,
            0,
            239,
            params_array[22 % len(params_array)],
            method_array[22 % len(method_array)],
            self.ua_code[24 % len(self.ua_code)],
            (end_time >> 8) & 255,
            self.browser_code[0],
            self.browser_code[1],
            self.browser_code[2],
            self.browser_code[3],
            end_time & 255,
        ]
        checksum = 0
        for value in values:
            checksum ^= value
        values.append(checksum & 255)
        raw = "".join(chr(item & 255) for item in values)
        raw = self._rc4_encrypt(raw, string_1 or "y")
        return self._generate_result(raw)
