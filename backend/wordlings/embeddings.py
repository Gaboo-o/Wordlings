"""One explicit encoder per deployment. Local inference never makes an HTTP request."""

import http.client
import json
import math
import re
from functools import lru_cache
from pathlib import Path

from flask import current_app

MODELS = {"local": "minilm-multi-int8-v1", "cloudflare": "@cf/baai/bge-m3"}
DIMENSIONS = {"local": 384, "cloudflare": 1024}
MIN_SCORE = {"local": 0.32, "cloudflare": 0.46}
NEIGHBOR_SCORE = {"local": 0.37, "cloudflare": 0.48}


class Unavailable(Exception):
    """A safe error category. Do not log text, tokens, or provider responses."""


def provider():
    cfg = current_app.config
    mode = cfg["AI_PROVIDER"]
    if mode == "local":
        return mode
    if (
        mode == "cloudflare"
        and re.fullmatch("[a-fA-F0-9]{32}", cfg["CLOUDFLARE_ACCOUNT_ID"])
        and cfg["CLOUDFLARE_API_TOKEN"].strip()
    ):
        return mode
    return "off"


@lru_cache(maxsize=1)
def local_encoder(folder):
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    path = Path(folder)
    tokenizer = Tokenizer.from_file(str(path / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=128)
    tokenizer.no_padding()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    model = ort.InferenceSession(
        str(path / "model_quantized.onnx"),
        sess_options=options,
        providers=["CPUExecutionProvider"],
    )

    def encode(text):
        # One sequence at a time, so every token is unpadded. Mean-pool all
        # token states. pgvector's cosine distance normalizes both operands.
        ids = np.array([tokenizer.encode(text).ids], dtype=np.int64)
        hidden = model.run(
            ["last_hidden_state"],
            {
                "input_ids": ids,
                "attention_mask": np.ones_like(ids),
                "token_type_ids": np.zeros_like(ids),
            },
        )[0]
        return hidden[0].mean(axis=0).tolist()

    return encode


def cloudflare(texts):
    cfg = current_app.config
    path = f"/client/v4/accounts/{cfg['CLOUDFLARE_ACCOUNT_ID']}/ai/run/{MODELS['cloudflare']}"
    client = http.client.HTTPSConnection("api.cloudflare.com", timeout=5)
    try:
        client.request(
            "POST",
            path,
            json.dumps({"text": texts}).encode(),
            {
                "Authorization": "Bearer " + cfg["CLOUDFLARE_API_TOKEN"],
                "Content-Type": "application/json",
            },
        )
        response = client.getresponse()
        if response.status == 429:
            raise Unavailable("quota")
        if response.status != 200:
            raise Unavailable("provider")
        body = json.loads(response.read(1_000_000))
        if body.get("success") is not True:
            raise Unavailable("provider")
        return body["result"]["data"]
    finally:
        client.close()


def embed(texts):
    mode = provider()
    if not texts or len(texts) > 8 or mode == "off":
        raise Unavailable("off")
    try:
        if mode == "local":
            encode = local_encoder(current_app.config["MODEL_DIR"])
            vectors = [encode(t) for t in texts]
        else:
            vectors = cloudflare(texts)
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise Unavailable("invalid")
        for row in vectors:
            if (
                not isinstance(row, list)
                or len(row) != DIMENSIONS[mode]
                or any(
                    type(x) not in (float, int) or not math.isfinite(x) or abs(x) > 1e10
                    for x in row
                )
                or not any(row)
            ):
                raise Unavailable("invalid")
        return vectors
    except Unavailable:
        raise
    except TimeoutError:
        raise Unavailable("timeout") from None
    except Exception:
        # Network, provider JSON and optional native model errors stay local.
        raise Unavailable("provider") from None
