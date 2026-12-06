"""Мониторинг нагрузки CPU, GPU и RAM."""

import ctypes
import re
import threading
import time
from ctypes import wintypes

from pcc.config import IS_WIN
from pcc.log import get_log
from pcc.winapi import _k32

log = get_log(__name__)


# ───────────────────────── Мониторинг CPU / GPU / RAM ─────────────────────────
class _MEMSTAT(ctypes.Structure):
    _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


class _FT(ctypes.Structure):
    _fields_ = [("lo", wintypes.DWORD), ("hi", wintypes.DWORD)]


class _PdhVal(ctypes.Structure):
    _fields_ = [("status", wintypes.DWORD), ("value", ctypes.c_double)]


class _PdhItem(ctypes.Structure):
    _fields_ = [("name", ctypes.c_wchar_p), ("fmt", _PdhVal)]


def memory_status():
    """(загрузка %, всего байт, свободно байт)."""
    if not IS_WIN:
        return 0, 0, 0
    m = _MEMSTAT()
    m.dwLength = ctypes.sizeof(m)
    _k32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.dwMemoryLoad, m.ullTotalPhys, m.ullAvailPhys


def cpu_times():
    """(время простоя, всё время) в тиках системы."""
    idle, kern, user = _FT(), _FT(), _FT()
    _k32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user))
    f = lambda x: (x.hi << 32) | x.lo
    return f(idle), f(kern) + f(user)  # kernel уже включает простой


class GpuSampler:
    """Загрузка GPU через счётчики производительности Windows (PDH, «GPU Engine»)."""

    MORE_DATA = 0x800007D2
    NAME_RE = re.compile(r"luid_(0x[0-9a-fA-F]+_0x[0-9a-fA-F]+)_phys_\d+_eng_\d+_engtype_(.+)$")

    def __init__(self):
        self.ok = False
        if not IS_WIN:
            return
        try:
            p = ctypes.WinDLL("pdh")
            H, D = wintypes.HANDLE, wintypes.DWORD
            p.PdhOpenQueryW.argtypes = [wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(H)]
            p.PdhAddEnglishCounterW.argtypes = [H, wintypes.LPCWSTR, ctypes.c_size_t,
                                                ctypes.POINTER(H)]
            p.PdhCollectQueryData.argtypes = [H]
            p.PdhGetFormattedCounterArrayW.argtypes = [H, D, ctypes.POINTER(D),
                                                       ctypes.POINTER(D), ctypes.c_void_p]
            p.PdhCloseQuery.argtypes = [H]
            for fn in (p.PdhOpenQueryW, p.PdhAddEnglishCounterW, p.PdhCollectQueryData,
                       p.PdhGetFormattedCounterArrayW, p.PdhCloseQuery):
                fn.restype = D
            self.pdh = p
            self.ok = True
        except Exception:
            log.warning("Счётчики PDH недоступны — загрузка GPU не показывается", exc_info=True)
            self.ok = False
        self._q = self._c = None
        self._opened = 0.0

    # Запрос держим открытым: раньше он создавался заново каждую секунду. Раз в REOPEN
    # секунд открываем его снова — так в замер попадают видеокарты новых процессов (игр):
    # экземпляры счётчика «GPU Engine» привязаны к процессам.
    REOPEN = 30.0

    def _open(self):
        p = self.pdh
        q, c = wintypes.HANDLE(), wintypes.HANDLE()
        if p.PdhOpenQueryW(None, 0, ctypes.byref(q)) != 0:
            return False
        if p.PdhAddEnglishCounterW(q, r"\GPU Engine(*)\Utilization Percentage", 0,
                                   ctypes.byref(c)) != 0:
            p.PdhCloseQuery(q)
            self.ok = False  # счётчиков нет (старая Windows или драйвер)
            log.info("Счётчик «GPU Engine» не найден — загрузка GPU не показывается")
            return False
        p.PdhCollectQueryData(q)  # первый замер — точка отсчёта для следующего
        self._q, self._c, self._opened = q, c, time.monotonic()
        return True

    def close(self):
        if self._q is not None:
            self.pdh.PdhCloseQuery(self._q)
            self._q = self._c = None

    def sample(self, wait):
        """wait() — пауза между двумя замерами. Возвращает % загрузки или None."""
        if not self.ok:
            wait()
            return None
        if self._q is not None and time.monotonic() - self._opened > self.REOPEN:
            self.close()
        if self._q is None and not self._open():
            wait()
            return None
        p, q, c = self.pdh, self._q, self._c
        try:
            wait()
            if p.PdhCollectQueryData(q) != 0:
                self.close()  # откроем заново на следующем такте
                return None
            size, count = wintypes.DWORD(0), wintypes.DWORD(0)
            fmt = 0x200 | 0x8000  # PDH_FMT_DOUBLE | PDH_FMT_NOCAP100
            st = p.PdhGetFormattedCounterArrayW(c, fmt, ctypes.byref(size),
                                                ctypes.byref(count), None)
            if st != self.MORE_DATA or size.value == 0:
                return 0.0
            buf = ctypes.create_string_buffer(size.value)
            st = p.PdhGetFormattedCounterArrayW(c, fmt, ctypes.byref(size),
                                                ctypes.byref(count), buf)
            if st != 0:
                return None
            items = ctypes.cast(buf, ctypes.POINTER(_PdhItem))
            groups = {}
            for i in range(count.value):
                it = items[i]
                if it.fmt.status not in (0, 1):
                    continue
                m = self.NAME_RE.search(it.name or "")
                key = (m.group(1), m.group(2)) if m else ("?", "?")
                groups[key] = groups.get(key, 0.0) + it.fmt.value
            return min(100.0, max(groups.values())) if groups else 0.0
        except Exception:
            log.debug("Замер GPU не удался", exc_info=True)
            self.close()
            return None


class ResourceMonitor(threading.Thread):
    """Раз в секунду измеряет CPU, GPU и RAM и кладёт результат в очередь."""

    def __init__(self, out):
        super().__init__(daemon=True)
        self.out = out
        self.active = threading.Event()  # снимается, когда окно свёрнуто — экономим ресурсы
        self.active.set()
        self.stop_flag = False

    def run(self):
        gpu = GpuSampler()
        try:
            while not self.stop_flag:
                if not self.active.wait(0.5):
                    gpu.close()  # окно свёрнуто — счётчики не держим
                    continue
                idle1, tot1 = cpu_times()
                gpu_val = gpu.sample(lambda: time.sleep(1.0))
                idle2, tot2 = cpu_times()
                d_tot = tot2 - tot1
                cpu = 100.0 * (1.0 - (idle2 - idle1) / d_tot) if d_tot > 0 else 0.0
                load, total, avail = memory_status()
                self.out.put(("sys", max(0.0, min(100.0, cpu)), gpu_val, load, total, avail))
        except Exception:
            log.exception("Мониторинг нагрузки остановлен из-за ошибки")
        finally:
            gpu.close()
