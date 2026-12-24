"""Detector-agnostic timing and resource harness."""

import hashlib
import importlib
import os
import platform
import sys
import time
import wave

from .evaluate import manifest_rows, replay
from .metrics import NS_PER_SAMPLE, SAMPLE_RATE


def load_audio(manifest_path, rows):
    root = manifest_path.resolve().parent
    audio = {}
    for clip_id, row in rows.items():
        path = (root / row["audio"]).resolve()
        if not path.is_relative_to(root):
            raise ValueError(f"Audio path escapes the dataset: {clip_id}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["audio_sha256"]:
            raise ValueError(f"Audio checksum does not match manifest: {clip_id}")
        with wave.open(str(path), "rb") as wav:
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getnframes()) != (
                1, 2, SAMPLE_RATE, row["num_samples"]
            ):
                raise ValueError(f"Unexpected WAV format or duration: {clip_id}")
            pcm = wav.readframes(wav.getnframes())
        if len(pcm) != 2 * row["num_samples"]:
            raise ValueError(f"Truncated WAV: {clip_id}")
        audio[clip_id] = pcm
    return audio


def build_engine(factory, settings):
    module, separator, name = factory.partition(":")
    if not separator or not module or not name:
        raise ValueError("Factory must have the form module:function")
    engine = getattr(importlib.import_module(module), name)(settings)
    chunk = engine.chunk_samples
    if type(chunk) is not int or not 0 < chunk <= SAMPLE_RATE:
        raise ValueError("Engine chunk_samples must be an integer in [1, 16000]")
    return engine


def process(engine, pcm, *, capture=False, paced=False):
    engine.reset()
    sample_count = len(pcm) // 2
    epoch = time.perf_counter_ns()
    output = []
    for start in range(0, sample_count, engine.chunk_samples):
        end = min(sample_count, start + engine.chunk_samples)
        if paced:
            target = epoch + end * NS_PER_SAMPLE
            remaining = target - time.perf_counter_ns()
            while remaining > 0:
                time.sleep(remaining / 1_000_000_000)
                remaining = target - time.perf_counter_ns()
        began = time.perf_counter_ns() if capture else 0
        raw = pcm[start * 2:end * 2]
        if end - start < engine.chunk_samples:
            raw += b"\0" * ((engine.chunk_samples - end + start) * 2)
        decision = engine.classify(raw)
        if type(decision) is not bool:
            raise ValueError("Engine classify() must return a bool")
        if capture:
            done = time.perf_counter_ns()
            record = {"end_sample": end, "processing_ns": done - began, "speech": decision}
            if paced:
                record["paced_decision_ready_ns"] = done - epoch
            output.append(record)
    return output


def pace_check(engine, pcm, measured):
    paced = process(engine, pcm, capture=True, paced=True)
    decisions_stable = [x["speech"] for x in measured] == [x["speech"] for x in paced]
    _, transitions, timeline = replay(len(pcm) // 2, measured)
    if decisions_stable:
        ready = {x["start_sample"]: (x["decision_ready_ns"], y["paced_decision_ready_ns"])
                 for x, y in zip(timeline, paced)}
        differences = {
            kind: [{"sample": sample, "simulated_ns": ready[sample][0], "paced_ns": ready[sample][1],
                    "paced_minus_simulated_ns": ready[sample][1] - ready[sample][0]}
                   for sample, _ in events]
            for kind, events in transitions.items()
        }
    else:
        differences = None
    return {"decisions_stable": decisions_stable, "boundary_comparison": differences, "paced_chunks": paced}


def fixed_development_clip(manifest):
    # Manifest order is frozen, so all engines and processes use the same clip.
    for clip_id, row in manifest_rows(manifest, "dev").items():
        if row["condition"] == "clean":
            return clip_id, row
    raise ValueError("The development split must include a clean warm-up and paced-check clip")


def trace_run(manifest_path, manifest, digest, config, split):
    rows = manifest_rows(manifest, split)
    audio = load_audio(manifest_path, rows)
    warmup_clip, warmup_row = fixed_development_clip(manifest)
    warmup = audio.get(warmup_clip)
    if warmup is None:
        warmup = load_audio(manifest_path, {warmup_clip: warmup_row})[warmup_clip]
    cold_start = time.perf_counter_ns()
    engine = build_engine(config["factory"], config.get("settings", {}))
    cold_load_ns = time.perf_counter_ns() - cold_start
    setup = environment(engine)
    warm_start = time.perf_counter_ns()
    process(engine, warmup)
    warmup_ns = time.perf_counter_ns() - warm_start
    clips, paced, measured_warmup_clip = [], None, None
    for clip_id, pcm in audio.items():
        measured = process(engine, pcm, capture=True)
        clips.append({"id": clip_id, "chunks": measured})
        if clip_id == warmup_clip:
            measured_warmup_clip = measured
    if split == "dev":
        repeat_warm_start = time.perf_counter_ns()
        process(engine, warmup)
        paced_warmup_ns = time.perf_counter_ns() - repeat_warm_start
        paced = {"id": warmup_clip, "warmup_ns": paced_warmup_ns,
                 **pace_check(engine, warmup, measured_warmup_clip)}
    return {
        "schema": 1, "manifest_sha256": digest, "configuration": config, "split": split,
        "environment": setup, "cold_load_ns": cold_load_ns, "warmup_ns": warmup_ns,
        "warmup_clip": warmup_clip, "clips": clips, "paced_check": paced,
    }


def peak_memory():
    """Return peak resident memory in bytes using the native OS metric."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class ProcessMemoryCounters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                (key, ctypes.c_size_t) for key in (
                    "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                    "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                    "PagefileUsage", "PeakPagefileUsage")
            ]

        get_process = ctypes.WinDLL("kernel32").GetCurrentProcess
        get_process.restype = wintypes.HANDLE
        get_memory = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
        get_memory.argtypes = (wintypes.HANDLE, ctypes.POINTER(ProcessMemoryCounters), wintypes.DWORD)
        get_memory.restype = wintypes.BOOL
        counters = ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        if not get_memory(get_process(), ctypes.byref(counters), counters.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        return counters.PeakWorkingSetSize, "Windows PeakWorkingSetSize (peak resident working set)"
    if sys.platform.startswith("linux") or sys.platform == "darwin":
        import resource

        multiplier = 1 if sys.platform == "darwin" else 1024
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * multiplier, "getrusage(RUSAGE_SELF).ru_maxrss"
    raise RuntimeError(f"No supported peak RSS metric on {sys.platform}")


def environment(engine):
    info = engine.metadata() if callable(getattr(engine, "metadata", None)) else {}
    if not isinstance(info, dict):
        raise ValueError("Engine metadata must be an object")
    threads, limitation = info.get("threads"), info.get("thread_limit_reason")
    if not ((type(threads) is int and threads > 0)
            or (isinstance(limitation, str) and limitation.strip())):
        raise ValueError("Engine metadata must provide threads or a thread_limit_reason")
    cpu = platform.processor() or platform.machine()
    memory = None
    if sys.platform == "win32":
        import ctypes
        import winreg
        from ctypes import wintypes

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        get_memory = ctypes.WinDLL("kernel32", use_last_error=True).GetPhysicallyInstalledSystemMemory
        get_memory.argtypes = (ctypes.POINTER(ctypes.c_ulonglong),)
        get_memory.restype = wintypes.BOOL
        kilobytes = ctypes.c_ulonglong()
        if get_memory(ctypes.byref(kilobytes)):
            memory = kilobytes.value * 1024
    elif hasattr(os, "sysconf"):
        try:
            pages, size = os.sysconf("SC_PHYS_PAGES"), os.sysconf("SC_PAGE_SIZE")
            if pages > 0 and size > 0:
                memory = pages * size
        except (ValueError, OSError):
            pass
    return {
        "os": platform.platform(),
        "cpu": cpu,
        "logical_cpus": os.cpu_count(),
        "physical_memory_bytes": memory,
        "python": platform.python_version(),
        "engine_runtime": info,
    }


def benchmark_group(condition=None, noise_type=None, snr=None):
    if noise_type is not None and condition not in ("noisy_speech", "noise_only"):
        raise ValueError("--noise-type requires --condition noisy_speech or noise_only")
    if snr is not None and condition != "noisy_speech":
        raise ValueError("--snr requires --condition noisy_speech")
    return {"condition": condition, "noise_type": noise_type, "snr_target_db": snr}


def benchmark_rows(manifest, split, group):
    rows = manifest_rows(manifest, split)
    filters = [(key, value) for key, value in group.items() if value is not None]
    selected = {
        clip_id: row for clip_id, row in rows.items()
        if all(row[key] == value for key, value in filters)
    }
    if not selected:
        raise ValueError(f"No benchmark clips match group {group} in split {split}")
    return selected


def benchmark_worker(manifest_path, manifest, digest, config, split, *,
                     condition=None, noise_type=None, snr=None):
    group = benchmark_group(condition, noise_type, snr)
    rows = benchmark_rows(manifest, split, group)
    warmup_clip, warmup_row = fixed_development_clip(manifest)
    audio = load_audio(manifest_path, rows)
    warmup = audio.get(warmup_clip)
    if warmup is None:
        warmup = load_audio(manifest_path, {warmup_clip: warmup_row})[warmup_clip]

    cold_begin = time.perf_counter_ns()
    engine = build_engine(config["factory"], config.get("settings", {}))
    cold_load_ns = time.perf_counter_ns() - cold_begin
    setup = environment(engine)
    warm_begin = time.perf_counter_ns()
    process(engine, warmup)
    warmup_ns = time.perf_counter_ns() - warm_begin
    wall_start, cpu_start = time.perf_counter_ns(), time.process_time_ns()
    for pcm in audio.values():
        process(engine, pcm)
    cpu_ns, wall_ns = time.process_time_ns() - cpu_start, time.perf_counter_ns() - wall_start
    resident, metric = peak_memory()
    duration = sum(len(pcm) for pcm in audio.values()) / (2 * SAMPLE_RATE)
    return {
        "schema": 1, "manifest_sha256": digest, "configuration": config, "split": split,
        "group": group, "environment": setup, "warmup_clip": warmup_clip,
        "workload_ids": list(audio), "audio_seconds": duration,
        "cold_load_ns": cold_load_ns, "warmup_ns": warmup_ns,
        "wall_ns": wall_ns, "cpu_ns": cpu_ns, "rtf": wall_ns / (duration * 1_000_000_000),
        "cpu_seconds_per_audio_second": cpu_ns / (duration * 1_000_000_000),
        "peak_rss_bytes": resident, "peak_memory_metric": metric, "pid": os.getpid(),
    }
