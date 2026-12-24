"""Prepare the pinned local Silero model; inference never calls this module."""

import argparse
from pathlib import Path
import tempfile
from urllib.request import urlopen

from .model_asset import DEFAULT_MODEL_PATH, MODEL_SHA256, MODEL_SIZE, MODEL_URL, read_model, verify_model


def prepare(output, source=None):
    if output.exists():
        read_model(output)
        return
    if source is not None:
        payload = read_model(source)
    else:
        with urlopen(MODEL_URL, timeout=30) as response:
            payload = verify_model(response.read(MODEL_SIZE + 1))
    output.parent.mkdir(parents=True, exist_ok=True)
    # Only publish a complete, verified artifact. Preserve an existing file
    # if another fetch completed between the initial check and publication.
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as file:
            temporary = Path(file.name)
            file.write(payload)
        try:
            output.hardlink_to(temporary)
        except FileExistsError:
            read_model(output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_MODEL_PATH)
    parser.add_argument("--from-file", type=Path, help="Verify and copy a model already downloaded locally")
    args = parser.parse_args()
    try:
        prepare(args.output, args.from_file)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"error: {exc}\n")
    print(f"Verified model: {args.output} (SHA-256 {MODEL_SHA256})")


if __name__ == "__main__":
    main()
