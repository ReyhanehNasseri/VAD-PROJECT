"""Build a self-contained Windows x64 Silero deliverable from local prerequisites."""

import argparse
import hashlib
import json
from importlib.metadata import distributions
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_SHA256 = "f15c69a6c7fc804c0e54b8493ee0e7be7d75236d4edf1c57cedabdc7d5d5dc51"
SILERO_LICENSE_SHA256 = "2e63e9a38b6e8fc0c7bc37ce174caca1862870856c6daf5697cfb785e925520b"


def canonical(name):
    return re.sub(r"[-_.]+", "-", name.lower())


def copy_dependencies(target, vendor):
    names = {}
    for raw in (ROOT / "requirements-offline.txt").read_text(encoding="utf-8").splitlines():
        line = raw.split(";", 1)[0].strip()
        if line and not line.startswith("#"):
            name, version = line.split("==")
            names[canonical(name)] = version
    found = {}
    for dist in distributions(path=[str(target)]):
        name = canonical(dist.metadata["Name"])
        if name in names:
            if name in found or dist.version != names[name]:
                raise ValueError(f"Unexpected dependency version or duplicate: {name} {dist.version}")
            found[name] = dist
    if names.keys() != found.keys():
        raise ValueError(f"Missing dependencies: {', '.join(sorted(names.keys() - found.keys()))}")
    for name, dist in found.items():
        if dist.files is None:
            raise ValueError(f"Missing wheel installation metadata: {name}")
        for file in dist.files:
            relative = Path(str(file))
            if ("__pycache__" in relative.parts or relative.suffix == ".pyc"
                    or relative.parts[0] in ("bin", "Scripts")):
                continue
            current = Path(dist.locate_file(file)).resolve()
            if not current.is_relative_to(target) or relative.is_absolute() or ".." in relative.parts:
                raise ValueError(f"Dependency manifest path escapes the package: {file}")
            destination = vendor / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(current, destination)


def copy_python(source, runtime):
    runtime.mkdir()
    for name in ("python.exe", "python312.dll", "python3.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
        shutil.copy2(source / name, runtime / name)
    shutil.copytree(source / "DLLs", runtime / "DLLs", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(
        source / "Lib", runtime / "Lib",
        ignore=shutil.ignore_patterns("site-packages", "__pycache__", "test", "tests"),
    )
    (runtime / "python312._pth").write_text("Lib\nDLLs\n.\n../vendor\n..\n", encoding="ascii")


def build(python_root, dependency_root, model, silero_license, sample, output):
    if sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64"):
        raise ValueError("Build this portable release on Windows x64")
    if output.suffix.lower() != ".zip" or output.exists() or not output.parent.is_dir():
        raise ValueError("Choose a new .zip file in an existing directory")
    if hashlib.sha256(sample.read_bytes()).hexdigest() != SAMPLE_SHA256:
        raise ValueError("The sample does not match the attributed T03 LibriSpeech WAV")
    if hashlib.sha256(silero_license.read_bytes()).hexdigest() != SILERO_LICENSE_SHA256:
        raise ValueError("Silero license does not match the pinned upstream file")
    with tempfile.TemporaryDirectory(prefix="vad-package-", dir=output.parent) as tmp:
        work = Path(tmp)
        release = work / "VAD-Offline-Windows"
        release.mkdir()
        runtime = release / "runtime"
        copy_python(python_root, runtime)
        copy_dependencies(dependency_root, release / "vendor")
        shutil.copytree(ROOT / "vad_offline", release / "vad_offline", ignore=shutil.ignore_patterns("__pycache__"))
        engines = release / "vad_engines"
        engines.mkdir()
        for name in ("__init__.py", "model_asset.py", "silero_engine.py"):
            shutil.copy2(ROOT / "vad_engines" / name, engines / name)
        config = Path("configs/engines/silero-threshold-035.json")
        (release / config.parent).mkdir(parents=True)
        shutil.copy2(ROOT / config, release / config)
        models = release / "models"
        models.mkdir()
        shutil.copy2(model, models / "silero_vad_16k_op15.onnx")
        licenses = release / "licenses"
        licenses.mkdir()
        shutil.copy2(python_root / "LICENSE.txt", licenses / "Python-LICENSE.txt")
        shutil.copy2(silero_license, licenses / "Silero-LICENSE.txt")
        samples = release / "samples"
        samples.mkdir()
        shutil.copy2(sample, samples / "sample.wav")
        for name in ("run-vad.cmd", "START-HERE.md", "THIRD-PARTY-NOTICES.md"):
            shutil.copy2(ROOT / "packaging" / "windows" / name, release / name)
        shutil.copy2(ROOT / "requirements-offline.txt", release)
        executable = runtime / "python.exe"
        version = subprocess.check_output(
            [str(executable), "-c", "import platform; print(platform.python_version())"], text=True, cwd=work,
        ).strip()
        if version != "3.12.10":
            raise ValueError(f"Expected Python 3.12.10, found {version}")
        subprocess.run([
            str(executable), "-B", "-m", "vad_offline", str(samples / "sample.wav"),
            "--output", str(samples / "sample.expected.json"),
        ], cwd=work, check=True)
        result = json.loads((samples / "sample.expected.json").read_text(encoding="utf-8"))
        if result["configuration_id"] != "silero-threshold-035" or not result["speech_intervals"]:
            raise ValueError("The packaged sample did not produce the expected Silero result")
        archive = Path(shutil.make_archive(str(work / "bundle"), "zip", root_dir=work, base_dir=release.name))
        archive.rename(output)
    print(f"Created {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("python-root", "dependency-root", "model", "silero-license", "sample", "output"):
        parser.add_argument(f"--{name}", type=lambda s: Path(s).resolve(), required=True)
    args = parser.parse_args()
    try:
        build(args.python_root, args.dependency_root, args.model, args.silero_license, args.sample, args.output)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(2, f"error: {exc}\n")


if __name__ == "__main__":
    main()
