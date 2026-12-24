"""Verify the portable release in a Windows AppContainer with zero network capabilities."""

import argparse
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import uuid
import zipfile


PROBE = """\
import ctypes as C
from ctypes import wintypes as W
import json
from pathlib import Path
import runpy
import socket
import sys

out = Path(sys.argv[1])
kernel = C.WinDLL('kernel32', use_last_error=True)
advapi = C.WinDLL('advapi32', use_last_error=True)
kernel.GetCurrentProcess.restype = W.HANDLE
kernel.CloseHandle.argtypes = [W.HANDLE]
advapi.OpenProcessToken.argtypes = [W.HANDLE, W.DWORD, C.POINTER(W.HANDLE)]
advapi.GetTokenInformation.argtypes = [W.HANDLE, C.c_int, W.LPVOID, W.DWORD, C.POINTER(W.DWORD)]
token = W.HANDLE()
if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 8, C.byref(token)):
    raise C.WinError(C.get_last_error())
try:
    isolated, size = W.DWORD(), W.DWORD()
    if not advapi.GetTokenInformation(token, 29, C.byref(isolated), C.sizeof(isolated), C.byref(size)):
        raise C.WinError(C.get_last_error())
    advapi.GetTokenInformation(token, 30, None, 0, C.byref(size))
    groups = C.create_string_buffer(size.value)
    if not advapi.GetTokenInformation(token, 30, groups, size.value, C.byref(size)):
        raise C.WinError(C.get_last_error())
    capabilities = W.DWORD.from_buffer_copy(groups).value
finally:
    kernel.CloseHandle(token)
if isolated.value != 1 or capabilities != 0:
    raise RuntimeError('The process is not in a zero-capability AppContainer')

connection = None
try:
    with socket.create_connection(('127.0.0.1', int(sys.argv[2])), timeout=2):
        raise RuntimeError('Unexpected network access')
except TimeoutError:
    connection = 'timed out'
except OSError as exc:
    if exc.winerror != 10013:
        raise
    connection = 'denied (10013)'
out.joinpath('isolation.json').write_text(json.dumps({
    'appcontainer': bool(isolated.value), 'capabilities': capabilities, 'loopback': connection,
}))

sys.argv = ['vad_offline', 'samples/sample.wav', '--output', str(out/'sample-result.json')]
runpy.run_module('vad_offline', run_name='__main__')
"""


class Capabilities(C.Structure):
    _fields_ = [("sid", W.LPVOID), ("entries", W.LPVOID), ("count", W.DWORD), ("reserved", W.DWORD)]


class Startup(C.Structure):
    _fields_ = [
        ("cb", W.DWORD), ("reserved", W.LPWSTR), ("desktop", W.LPWSTR), ("title", W.LPWSTR),
        *[(name, W.DWORD) for name in ("x", "y", "width", "height", "cols", "rows", "fill", "flags")],
        ("show", W.WORD), ("reserved_len", W.WORD), ("reserved_bytes", W.LPVOID),
        ("stdin", W.HANDLE), ("stdout", W.HANDLE), ("stderr", W.HANDLE),
    ]


class StartupEx(C.Structure):
    _fields_ = [("base", Startup), ("attributes", W.LPVOID)]


class ProcessInfo(C.Structure):
    _fields_ = [("process", W.HANDLE), ("thread", W.HANDLE), ("pid", W.DWORD), ("tid", W.DWORD)]


def api(dll, name, result, *args):
    method = getattr(dll, name)
    method.restype = result
    method.argtypes = args
    return method


def check(ok):
    if not ok:
        raise C.WinError(C.get_last_error())


def set_access(directory, sid, rights):
    subprocess.run(["icacls.exe", str(directory), "/grant", f"*{sid}:(OI)(CI)({rights})", "/T", "/Q"],
                   check=True, stdout=subprocess.DEVNULL)


def launch(sid, executable, cwd, out, port):
    kernel = C.WinDLL("kernel32", use_last_error=True)
    size_type = C.c_size_t
    initialize = api(kernel, "InitializeProcThreadAttributeList", W.BOOL, W.LPVOID, W.DWORD, W.DWORD, C.POINTER(size_type))
    update = api(kernel, "UpdateProcThreadAttribute", W.BOOL, W.LPVOID, W.DWORD, size_type,
                 W.LPVOID, size_type, W.LPVOID, W.LPVOID)
    delete = api(kernel, "DeleteProcThreadAttributeList", None, W.LPVOID)
    create = api(kernel, "CreateProcessW", W.BOOL, W.LPCWSTR, W.LPWSTR, W.LPVOID, W.LPVOID, W.BOOL,
                 W.DWORD, W.LPVOID, W.LPCWSTR, C.POINTER(StartupEx), C.POINTER(ProcessInfo))
    wait = api(kernel, "WaitForSingleObject", W.DWORD, W.HANDLE, W.DWORD)
    get_exit = api(kernel, "GetExitCodeProcess", W.BOOL, W.HANDLE, C.POINTER(W.DWORD))
    terminate = api(kernel, "TerminateProcess", W.BOOL, W.HANDLE, W.UINT)
    close = api(kernel, "CloseHandle", W.BOOL, W.HANDLE)
    size = size_type()
    initialize(None, 1, 0, C.byref(size))
    attributes = C.create_string_buffer(size.value)
    check(initialize(attributes, 1, 0, C.byref(size)))
    try:
        caps = Capabilities(sid, None, 0, 0)
        check(update(attributes, 0, 0x00020009, C.byref(caps), C.sizeof(caps), None, None))
        startup, process = StartupEx(), ProcessInfo()
        startup.base.cb = C.sizeof(startup)
        startup.attributes = C.cast(attributes, W.LPVOID)
        command = subprocess.list2cmdline([str(executable), "-B", "offline-probe.py", str(out), str(port)])
        variables = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "COMSPEC") if k in os.environ}
        variables |= {key: str(out) for key in ("HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "TEMP", "TMP")}
        env = C.create_unicode_buffer("\0".join(f"{k}={v}" for k, v in sorted(variables.items())) + "\0")
        check(create(str(executable), C.create_unicode_buffer(command), None, None, False, 0x00080400,
                     env, str(cwd), C.byref(startup), C.byref(process)))
        try:
            result = wait(process.process, 45_000)
            if result == 0x102:
                terminate(process.process, 2)
                wait(process.process, 5_000)
                raise RuntimeError("AppContainer smoke test timed out")
            if result != 0:
                raise C.WinError(C.get_last_error())
            code = W.DWORD()
            check(get_exit(process.process, C.byref(code)))
            if code.value:
                raise RuntimeError(f"AppContainer sample exited with code {code.value}")
        finally:
            close(process.thread)
            close(process.process)
    finally:
        delete(attributes)


def verify(archive):
    userenv = C.WinDLL("userenv", use_last_error=True)
    advapi = C.WinDLL("advapi32", use_last_error=True)
    kernel = C.WinDLL("kernel32", use_last_error=True)
    create = api(userenv, "CreateAppContainerProfile", C.c_long, W.LPCWSTR, W.LPCWSTR, W.LPCWSTR,
                 W.LPVOID, W.DWORD, C.POINTER(W.LPVOID))
    delete = api(userenv, "DeleteAppContainerProfile", C.c_long, W.LPCWSTR)
    convert = api(advapi, "ConvertSidToStringSidW", W.BOOL, W.LPVOID, C.POINTER(W.LPWSTR))
    free = api(advapi, "FreeSid", W.LPVOID, W.LPVOID)
    local_free = api(kernel, "LocalFree", W.LPVOID, W.LPVOID)
    name = "VADOfflineSmoke-" + uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix="vad-offline-smoke-") as folder:
        root = Path(folder)
        with zipfile.ZipFile(archive) as package:
            package.extractall(root)
        release = root / "VAD-Offline-Windows"
        (release / "offline-probe.py").write_text(PROBE, encoding="utf-8")
        out = root / "out"
        out.mkdir()
        sid = W.LPVOID()
        result = create(name, name, "Temporary network-isolated VAD verification", None, 0, C.byref(sid))
        if result != 0:
            raise RuntimeError(f"CreateAppContainerProfile failed: 0x{result & 0xffffffff:08x}")
        try:
            sid_text = W.LPWSTR()
            check(convert(sid, C.byref(sid_text)))
            try:
                set_access(root, sid_text.value, "RX")
                set_access(out, sid_text.value, "M")
            finally:
                local_free(C.cast(sid_text, W.LPVOID))
            subprocess.run(["icacls.exe", str(out), "/setintegritylevel", "(OI)(CI)L", "/Q"],
                           check=True, stdout=subprocess.DEVNULL)
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen()
                with socket.create_connection(listener.getsockname(), timeout=2):
                    client, _ = listener.accept()
                    client.close()
                launch(sid, release / "runtime" / "python.exe", release, out, listener.getsockname()[1])
            net = json.loads((out / "isolation.json").read_text(encoding="utf-8"))
            produced = (out / "sample-result.json").read_bytes()
            expected = (release / "samples" / "sample.expected.json").read_bytes()
            if not (net["appcontainer"] is True and net["capabilities"] == 0
                    and net["loopback"] in ("timed out", "denied (10013)") and produced == expected):
                raise ValueError("Network probe or isolated sample output differed from expectations")
            print(f"PASS: zero-capability Windows AppContainer; loopback {net['loopback']} "
                  f"after a successful unrestricted control; "
                  f"sample output SHA-256 {hashlib.sha256(produced).hexdigest()}")
        finally:
            free(sid)
            removed = delete(name)
            if removed != 0:
                print(f"Warning: temporary AppContainer profile cleanup failed: 0x{removed & 0xffffffff:08x}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    try:
        verify(args.archive.resolve())
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(2, f"error: {exc}\n")
