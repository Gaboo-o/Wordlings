"""Build-time download of the quantized multilingual MiniLM weights and tokenizer."""

import hashlib
import sys
import urllib.request
from pathlib import Path

REVISION = "2c4055b12046f11709e9df2c122e59ffbdc2f900"
BASE = f"https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2/resolve/{REVISION}/"
FILES = {
    "tokenizer.json": "b60b6b43406a48bf3638526314f3d232d97058bc93472ff2de930d43686fa441",
    "onnx/model_quantized.onnx": "66fc00f5f29afcaff34092e1bdd20008ca3918265a82fb9695a551e510cc4ebc",
}


def download(dest):
    dest.mkdir(parents=True, exist_ok=True)
    for source, expected in FILES.items():
        target = dest / Path(source).name
        pending = target.with_suffix(".part")
        with (
            urllib.request.urlopen(BASE + source, timeout=120) as response,
            pending.open("wb") as out,
        ):
            while chunk := response.read(1024 * 1024):
                out.write(chunk)
        with pending.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise RuntimeError(f"Unexpected contents for {source}")
        pending.replace(target)


if __name__ == "__main__":
    download(Path(sys.argv[1]))
