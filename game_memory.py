"""Read-only access to the objects of a running IL2CPP (Unity) game.

Classes and fields are found by name, so a game update does not break fixed addresses.
"""
import ctypes
import struct
from ctypes import wintypes

PROCESS_VM_READ = 0x0010
PROCESS_QUERY_INFORMATION = 0x0400
MEM_COMMIT = 0x1000
MEM_PRIVATE = 0x20000
PAGE_READWRITE = 0x04
PAGE_UNREADABLE = 0x101  # PAGE_NOACCESS | PAGE_GUARD
STILL_ACTIVE = 259
CHUNK = 16 * 1024 * 1024

# Offsets inside Il2CppClass and FieldInfo for metadata version 31.
METADATA_HEADER = struct.pack("<Ii", 0xFAB11BAF, 31)
CLASS_NAME, CLASS_PARENT, CLASS_SELF, CLASS_FIELDS, CLASS_STATICS = 0x10, 0x58, 0x78, 0x80, 0xB8
FIELD_SIZE, FIELD_PARENT, FIELD_OFFSET = 32, 16, 24

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class MemoryInfo(ctypes.Structure):
    _fields_ = [("base", ctypes.c_uint64), ("alloc_base", ctypes.c_uint64), ("alloc_protect", wintypes.DWORD),
                ("partition", wintypes.WORD), ("size", ctypes.c_uint64), ("state", wintypes.DWORD),
                ("protect", wintypes.DWORD), ("type", wintypes.DWORD)]


class ProcessEntry(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                ("heap", ctypes.c_uint64), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
                ("exe", ctypes.c_char * 260)]


kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.Process32First.argtypes = kernel32.Process32Next.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
kernel32.VirtualQueryEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
kernel32.VirtualQueryEx.restype = ctypes.c_size_t
kernel32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]


def find_process(name):
    snapshot = kernel32.CreateToolhelp32Snapshot(2, 0)
    try:
        entry = ProcessEntry(size=ctypes.sizeof(ProcessEntry))
        found = kernel32.Process32First(snapshot, ctypes.byref(entry))
        while found:
            if entry.exe.decode(errors="replace").lower() == name.lower():
                return entry.pid
            found = kernel32.Process32Next(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return None


class Game:
    def __init__(self, pid, class_names):
        self.handle = kernel32.OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_INFORMATION, False, pid)
        if not self.handle:
            raise OSError("Windows did not allow read access to the game")
        self.field_cache = {}
        self.name_cache = {}
        try:
            self.classes = self.find_classes(class_names)
        except Exception:
            self.close()
            raise

    def close(self):
        kernel32.CloseHandle(self.handle)

    def is_running(self):
        code = wintypes.DWORD()
        return bool(kernel32.GetExitCodeProcess(self.handle, ctypes.byref(code))) and code.value == STILL_ACTIVE

    def read(self, address, size):
        buffer = ctypes.create_string_buffer(size)
        if not kernel32.ReadProcessMemory(self.handle, address, buffer, size, None):
            raise OSError(f"Cannot read game memory at {address:#x}")
        return buffer.raw

    def unpack(self, fmt, address):
        return struct.unpack("<" + fmt, self.read(address, struct.calcsize("<" + fmt)))

    def pointer(self, address):
        return self.unpack("Q", address)[0]

    def int32(self, address):
        return self.unpack("i", address)[0]

    def text(self, address):
        if address not in self.name_cache:
            size = min(128, 4096 - address % 4096)
            raw = self.read(address, size)
            if b"\0" not in raw and size < 128:
                raw += self.read(address + size, 128 - size)
            self.name_cache[address] = raw.split(b"\0")[0].decode(errors="replace")
        return self.name_cache[address]

    def regions(self):
        info, address = MemoryInfo(), 0
        while kernel32.VirtualQueryEx(self.handle, address, ctypes.byref(info), ctypes.sizeof(info)):
            if info.state == MEM_COMMIT and not info.protect & PAGE_UNREADABLE:
                yield info.base, info.size, info.protect, info.type
            address = info.base + info.size

    def chunks(self, base, size):
        for start in range(base, base + size, CHUNK):
            try:
                yield start, self.read(start, min(CHUNK, base + size - start))
            except OSError:
                continue

    def find_classes(self, names):
        regions = list(self.regions())
        metadata = next((r for r in regions if r[1] > 1 << 20 and self.read(r[0], 8) == METADATA_HEADER), None)
        if not metadata:
            raise LookupError("The game metadata was not found in memory")
        raw = self.read(metadata[0], metadata[1])
        wanted = {}
        for name in names:
            at = raw.find(b"\0" + name.encode() + b"\0")
            if at < 0:
                raise LookupError(f"The game has no class with the name {name}")
            wanted[struct.pack("<Q", metadata[0] + at + 1)] = name

        found = {}
        for base, size, protect, kind in regions:
            if protect != PAGE_READWRITE or kind != MEM_PRIVATE:
                continue
            for start, block in self.chunks(base, size):
                for needle, name in wanted.items():
                    at = block.find(needle)
                    while at >= 0 and name not in found:
                        klass = start + at - CLASS_NAME
                        if at % 8 == 0 and self.is_class(klass):
                            found[name] = klass
                        at = block.find(needle, at + 1)
                if len(found) == len(names):
                    return found
        return found

    def is_class(self, address):
        try:
            return self.pointer(address + CLASS_SELF) == address
        except OSError:
            return False

    def fields(self, klass):
        """Return {field name: offset} for a class and its parents."""
        if klass not in self.field_cache:
            result, current = {}, klass
            while current:
                at = self.pointer(current + CLASS_FIELDS)
                while at and self.pointer(at + FIELD_PARENT) == current:
                    result.setdefault(self.text(self.pointer(at)), self.int32(at + FIELD_OFFSET))
                    at += FIELD_SIZE
                current = self.pointer(current + CLASS_PARENT)
            self.field_cache[klass] = result
        return self.field_cache[klass]

    def class_name(self, obj):
        return self.text(self.pointer(self.pointer(obj) + CLASS_NAME))

    def at(self, obj, field):
        return obj + self.fields(self.pointer(obj))[field]

    def ref(self, obj, field):
        return self.pointer(self.at(obj, field))

    def static_ref(self, class_name, field):
        klass = self.classes.get(class_name)
        statics = self.pointer(klass + CLASS_STATICS) if klass else 0
        return self.pointer(statics + self.fields(klass)[field]) if statics else 0

    def array(self, address, fmt="Q"):
        """Read a managed array, or the used part of a List<T>."""
        if not address:
            return []
        if self.class_name(address).startswith("List`"):
            count, address = self.int32(self.at(address, "_size")), self.ref(address, "_items")
        else:
            count = self.unpack("Q", address + 0x18)[0]
        if count > 10000:
            raise ValueError(f"Unexpected array length {count}")
        return list(self.unpack(f"{count}{fmt}", address + 0x20)) if count else []
