"""Wie viel darf gerade gerechnet werden? Bei Benutzung des PCs auf einer CPU, nach kurzem Leerlauf auf allen (Windows)."""
import ctypes
import os
from ctypes import wintypes

import konfig as K
from sprache import T


class _LII(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


class _MEM(ctypes.Structure):
    _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD)] + [
        (n, ctypes.c_ulonglong) for n in ("total", "frei", "tp", "ap", "tv", "av", "ae")]


def ohne_eingabe():
    s = _LII(ctypes.sizeof(_LII), 0)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(s))
    return ((ctypes.windll.kernel32.GetTickCount() - s.dwTime) & 0xFFFFFFFF) / 1000


def ram_frei_mb():
    m = _MEM()
    m.dwLength = ctypes.sizeof(_MEM)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.frei // 2 ** 20


def vollbild():
    """Film, Spiel oder Praesentation im Vollbild"""
    v = ctypes.c_int()
    return ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(v)) == 0 and v.value in (2, 3, 4)


def gedrosselt(modus):
    """-> Grund, warum nur eine CPU benutzt wird, oder None = alle"""
    if modus == "jetzt":
        return None
    if ohne_eingabe() < K.LEERLAUF_S:
        return T("You are using the PC")
    return T("An application is running full screen") if vollbild() else None


def sperre(modus, laeuft):
    """None = rechnen erlaubt, sonst Grund. laeuft: es wird gerade gerechnet (RAM ist dann schon belegt)"""
    if modus == "pause":
        return T("Paused (by you)")
    if ram_frei_mb() < (K.NOT_RAM_MB if laeuft else K.MIN_RAM_MB):
        return T("Not enough free memory ({free} MB, {needed} needed)", free=ram_frei_mb(), needed=K.MIN_RAM_MB)
    return None


# ---- Zahl der CPUs ---------------------------------------------------------
class _PE(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t),
                ("modul", wintypes.DWORD), ("threads", wintypes.DWORD), ("ppid", wintypes.DWORD), ("prio", wintypes.LONG),
                ("flags", wintypes.DWORD), ("name", ctypes.c_wchar * 260)]


_k = ctypes.WinDLL("kernel32", use_last_error=True)
_k.CreateToolhelp32Snapshot.restype = _k.OpenProcess.restype = ctypes.c_void_p
_k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
_k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
for _f in (_k.Process32FirstW, _k.Process32NextW):
    _f.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PE)]
_k.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
_k.CloseHandle.argtypes = [ctypes.c_void_p]


def _prozesse():
    """-> {pid: (elternpid, name)}"""
    r, h, e = {}, _k.CreateToolhelp32Snapshot(2, 0), _PE()
    e.dwSize = ctypes.sizeof(_PE)
    weiter = _k.Process32FirstW(h, ctypes.byref(e))
    while weiter:
        r[e.pid] = (e.ppid, e.name.lower())
        weiter = _k.Process32NextW(h, ctypes.byref(e))
    _k.CloseHandle(h)
    return r


def cpus_setzen(eine):
    """Arbeitsprozess, seine Kindprozesse und die rechnenden Ollama-Prozesse auf eine oder alle CPUs legen"""
    p, alle = _prozesse(), (1 << (os.cpu_count() or 1)) - 1
    ziel = {os.getpid()}
    while neu := {i for i, (e, _) in p.items() if e in ziel and i not in ziel}:
        ziel |= neu
    ziel |= {i for i, (e, n) in p.items() if n in ("ollama.exe", "ollama_llama_server.exe", "llama-server.exe") and p.get(e, (0, ""))[1] == "ollama.exe"}
    maske = alle ^ (alle >> 1) if eine else alle                         # die letzte CPU
    for i in ziel:
        h = _k.OpenProcess(0x0200, False, i)                             # PROCESS_SET_INFORMATION
        if h:
            _k.SetProcessAffinityMask(h, maske)
            _k.CloseHandle(h)
