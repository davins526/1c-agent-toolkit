"""Bounded local work. No process discovery or background daemon."""
import hashlib
from itertools import islice
import os
import sys


def memory():
    try:
        if sys.platform == "win32":
            import ctypes
            class Memory(ctypes.Structure):
                _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
                            ("total", ctypes.c_uint64), ("free", ctypes.c_uint64),
                            ("rest", ctypes.c_uint64 * 5)]
            value = Memory()
            value.length = ctypes.sizeof(value)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(value)):
                return value.total, value.free
        elif sys.platform.startswith("linux"):
            with open("/proc/meminfo", encoding="ascii") as f:
                values = {k: int(v.split()[0])*1024 for k,v in (line.split(":") for line in f)}
            total, free = values["MemTotal"], values["MemAvailable"]
            try:
                with open("/sys/fs/cgroup/memory.max") as cap, open("/sys/fs/cgroup/memory.current") as used:
                    limit = int(cap.read())
                    total, free = min(total,limit), min(free,limit-int(used.read()))
            except (ValueError, OSError):
                pass
            return total, free
    except (AttributeError, ValueError, OSError, KeyError):
        pass
    return 0, 0


def policy():
    total, free = memory()
    cpus = os.cpu_count() or 1
    if total <= 8*2**30 or free < 3*2**30 or cpus < 2:
        return dict(mode="Light", workers=1, cache_kib=1024, hints=4)
    if total >= 15*2**30 and free >= 7*2**30 and cpus >= 4:
        return dict(mode="Performance", workers=min(4,cpus//2), cache_kib=8192, hints=12)
    return dict(mode="Normal", workers=1, cache_kib=4096, hints=8)


def checksum(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def hashes(paths, workers):
    paths = iter(paths)
    if workers > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=workers) as pool:
            while batch := list(islice(paths, workers*2)):
                try:
                    digests = list(pool.map(checksum, batch))
                except (RuntimeError, MemoryError):
                    yield from hashes(batch, 1)
                    break
                yield from zip(batch, digests)
    for path in paths:
        yield path, checksum(path)
