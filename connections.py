"""Store explicit UI settings as one Windows generic credential."""
import ctypes as c
from ctypes import wintypes as w
import json
import os

KEYS = ("GROQ_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
TARGET = "PulseBrief/dipsink-marketplace-brief/connections-v1"
WINDOWS = os.name == "nt"
GENERIC, LOCAL_MACHINE, NOT_FOUND = 1, 2, 1168


class Credential(c.Structure):
    _fields_ = [
        ("Flags", w.DWORD), ("Type", w.DWORD), ("TargetName", w.LPWSTR),
        ("Comment", w.LPWSTR), ("LastWritten", w.FILETIME),
        ("CredentialBlobSize", w.DWORD), ("CredentialBlob", c.c_void_p),
        ("Persist", w.DWORD), ("AttributeCount", w.DWORD),
        ("Attributes", c.c_void_p), ("TargetAlias", w.LPWSTR), ("UserName", w.LPWSTR),
    ]


if WINDOWS:
    api = c.WinDLL("advapi32", use_last_error=True)
    pointer = c.POINTER(Credential)
    api.CredReadW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, c.POINTER(pointer)]
    api.CredWriteW.argtypes = [pointer, w.DWORD]
    api.CredDeleteW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD]
    api.CredFree.argtypes = [c.c_void_p]
    api.CredFree.restype = None


def read():
    if not WINDOWS:
        return {}
    ptr = pointer()
    if not api.CredReadW(TARGET, GENERIC, 0, c.byref(ptr)):
        if c.get_last_error() == NOT_FOUND:
            return {}
        raise RuntimeError("Не удалось открыть Диспетчер учётных данных Windows.")
    try:
        item = ptr.contents
        data = json.loads(c.string_at(item.CredentialBlob, item.CredentialBlobSize))
        if not isinstance(data, dict) or any(
            key not in KEYS or not isinstance(value, str) for key, value in data.items()
        ):
            raise ValueError
        return data
    except ValueError:
        raise RuntimeError("Не удалось прочитать сохранённые подключения.") from None
    finally:
        api.CredFree(ptr)


def write(values):
    if not WINDOWS:
        return
    if not values:
        if not api.CredDeleteW(TARGET, GENERIC, 0) and c.get_last_error() != NOT_FOUND:
            raise RuntimeError("Не удалось удалить подключения из Windows.")
        return
    raw = json.dumps(values).encode()
    buffer = c.create_string_buffer(raw)
    item = Credential(Type=GENERIC, TargetName=TARGET, UserName="PulseBrief",
                      Persist=LOCAL_MACHINE, CredentialBlobSize=len(raw),
                      CredentialBlob=c.cast(buffer, c.c_void_p))
    if not api.CredWriteW(c.byref(item), 0):
        raise RuntimeError("Windows не сохранила настройки. Проверьте Диспетчер учётных данных.")


def effective(saved):
    return {key: saved.get(key) or os.getenv(key, "").strip() for key in KEYS}
