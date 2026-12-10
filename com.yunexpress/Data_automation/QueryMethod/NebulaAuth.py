# -*- coding: utf-8 -*-
# @Author: Bluewindsspecs
# @Email : Bluewindsspecs@gmail.com

"""
@file:NebulaAuth.py
@author:Bluewindsspecs

星云系统登录模块

- 首次使用时输入账号密码，之后自动登录，不再重复询问
- 账号密码保存在本机用户目录（不进入代码仓库），使用 Windows DPAPI 加密
- token 有效期 8 小时，过期后自动静默重新登录
"""

import base64
import ctypes
import datetime
import getpass
import json
import os
import time
from ctypes import wintypes

import requests
import urllib3

from QueryMethod import Proxy

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _make_blob(data: bytes):
    # buffer 必须一直被引用，否则会被回收导致野指针
    buffer = ctypes.create_string_buffer(data, len(data))
    blob = _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    return blob, buffer


def _dpapi_encrypt(data: bytes) -> bytes:
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    blob_in, _buffer_in = _make_blob(data)
    blob_out = _DataBlob()
    if not crypt32.CryptProtectData(
            ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))


def _dpapi_decrypt(data: bytes) -> bytes:
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    blob_in, _buffer_in = _make_blob(data)
    blob_out = _DataBlob()
    if not crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))


def _encode(data: bytes) -> str:
    try:
        return "dpapi:" + base64.b64encode(_dpapi_encrypt(data)).decode("ascii")
    except Exception:
        # DPAPI 不可用时降级，仍然只保存在本机用户目录
        return "base64:" + base64.b64encode(data).decode("ascii")


def _decode(text: str) -> bytes:
    if text.startswith("dpapi:"):
        return _dpapi_decrypt(base64.b64decode(text[len("dpapi:"):]))
    return base64.b64decode(text.split(":", 1)[-1])


class NebulaAuth:
    """星云系统登录（单例，整个程序只登录一次）"""

    AUTH_URL = "https://authentication.yunexpress.com/Authentication/Authenticate?resultType="
    BASE_URL = "https://services-portal.yunexpress.com/omsv2-portal/api/protal"

    _instance = None

    def __init__(self):
        self.default_username = ""
        self._token = None
        self._token_expire_at = 0.0
        self._username = ""
        self._password = ""
        self._credential_loaded = False
        self.proxy = Proxy.Proxy.get_proxy()

    @classmethod
    def instance(cls) -> "NebulaAuth":
        if cls._instance is None:
            cls._instance = NebulaAuth()
        return cls._instance

    @staticmethod
    def _credential_path() -> str:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        folder = os.path.join(base, "NebulaAutomation")
        os.makedirs(folder, exist_ok=True)
        return os.path.join(folder, "credential.json")

    def _load_credential(self):
        if self._credential_loaded:
            return
        self._credential_loaded = True
        try:
            with open(self._credential_path(), "r", encoding="utf-8") as f:
                data = json.load(f)
            self._username = data.get("username", "") or ""
            password = data.get("password", "")
            self._password = _decode(password).decode("utf-8") if password else ""
        except FileNotFoundError:
            pass
        except Exception as e:
            print(f"读取本机登录信息失败，将重新登录：{e}")
            self._username = ""
            self._password = ""

    def _save_credential(self):
        payload = {
            "username": self._username,
            "password": _encode(self._password.encode("utf-8")),
        }
        with open(self._credential_path(), "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    def _ask_credential(self):
        print("=" * 50)
        print("请输入星云系统账号密码（只保存在本机，不会上传或提交到代码仓库）")
        print("提示：密码输入时不会显示任何字符，输入完直接按回车即可")
        print("如需清除已保存的登录信息，请在账号处输入 reset")
        default = self._username or self.default_username
        hint = f"（直接回车使用 {default}）" if default else ""
        username = input(f"账号/工号{hint}>>>>").strip()
        if username.lower() == "reset" or username == "重置":
            self.reset_credential()
            print("已清除本机保存的登录信息")
            return self._ask_credential()
        if not username:
            username = default
        while not username:
            username = input("账号/工号不能为空，请重新输入>>>>").strip()
        password = self._read_password()
        self._username = username
        self._password = password
        self._save_credential()
        print(f"登录信息已保存（账号 {self._username}，密码 {len(self._password)} 位），后续运行将自动登录")
        print("=" * 50)

    @staticmethod
    def _read_password() -> str:
        """读取密码：隐藏输入；若明显过短（多为中文输入法截断），提示后重试，最终可改明文输入"""
        for attempt in range(3):
            password = getpass.getpass("密码（不显示字符；请先按 Shift 切换到英文输入法）>>>>").strip()
            if not password:
                print("密码不能为空，请重新输入")
                continue
            if len(password) > 2:
                return password
            print(f"检测到密码只有 {len(password)} 位，可能没有输入完整。")
            print("请先按 Shift 切换到英文输入法，或复制密码后在窗口内右键粘贴，然后再试。")
        print("多次检测到密码过短，改为明文输入（会显示在屏幕上，请确认周围无人）")
        while True:
            password = input("密码（明文显示）>>>>").strip()
            if password:
                return password
            print("密码不能为空，请重新输入")

    def reset_credential(self):
        """清除本机保存的账号密码和当前 token"""
        self._username = ""
        self._password = ""
        self._token = None
        self._token_expire_at = 0.0
        self._credential_loaded = True
        try:
            os.remove(self._credential_path())
        except FileNotFoundError:
            pass

    def _authenticate(self) -> str:
        payload = {
            "$AuthenticationType": "PasswordCredential",
            "Username": self._username,
            "Password": self._password,
            "AuthenticationSource": "AMS",
        }
        response = requests.post(
            self.AUTH_URL, json=payload, proxies=self.proxy, verify=False, timeout=60
        )
        body = response.text or ""
        if not body:
            raise RuntimeError(
                f"登录接口返回空响应（HTTP {response.status_code}），"
                f"请确认账号密码是否正确；若密码确认无误，可能是登录接口地址已变更")
        try:
            data = response.json()
        except ValueError:
            raise RuntimeError(
                f"登录接口返回非 JSON 内容（HTTP {response.status_code}）：{body[:200]}")
        token = data.get("token")
        if not token:
            raise RuntimeError(f"登录失败（HTTP {response.status_code}）：{data}")
        expired = data.get("expired")
        if expired:
            try:
                self._token_expire_at = datetime.datetime.strptime(
                    expired, "%Y-%m-%dT%H:%M:%SZ"
                ).replace(tzinfo=datetime.timezone.utc).timestamp() - 60
            except ValueError:
                self._token_expire_at = time.time() + 7 * 3600
        else:
            self._token_expire_at = time.time() + 7 * 3600
        return token

    def get_token(self) -> str:
        self._load_credential()
        if not self._username or not self._password:
            self._ask_credential()
        if self._token and time.time() < self._token_expire_at:
            return self._token
        last_error = None
        for _ in range(3):
            try:
                self._token = self._authenticate()
                print(f"星云系统登录成功：{self._username}")
                return self._token
            except Exception as e:
                last_error = e
                print(f"登录失败：{e}")
                self._ask_credential()
        raise RuntimeError(f"星云系统登录失败：{last_error}")

    def request(self, method: str, path: str, payload: dict = None, timeout: int = 120):
        """调用新版业务接口，自动带上 token；401 重新登录，429/5xx 自动重试"""
        url = self.BASE_URL + path
        last_error = ""
        for attempt in range(4):
            token = self.get_token()
            headers = {
                "Authorization": f"Nebula token:{token}",
                "zoneId": "Asia/Shanghai",
                "Content-Type": "application/json",
                "Origin": "https://portal.yunexpress.com",
                "Referer": "https://portal.yunexpress.com/",
            }
            response = requests.request(
                method, url, headers=headers, json=payload,
                proxies=self.proxy, verify=False, timeout=timeout
            )
            if response.status_code == 401 and attempt < 3:
                self._token = None
                continue
            if response.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                last_error = f"HTTP {response.status_code} {response.text[:300]}"
                time.sleep(2 * (attempt + 1))
                continue
            if response.status_code >= 400:
                raise RuntimeError(
                    f"接口请求失败：HTTP {response.status_code} {url}\n{response.text[:500]}")
            return response
        raise RuntimeError(f"接口请求失败（已重试）：{last_error}")
