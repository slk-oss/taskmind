from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from math import hypot, isfinite, sumprod
from pathlib import Path
import re

from taskmind.discovery.fragments import Action
from taskmind.domain.events import Event


type Encoder = Callable[[list[str]], Sequence[Sequence[float]]]
MODEL_DIR = Path("models/minilm-e8f8c21")


class MiniLM:
    """Encode UI descriptions with quantized multilingual MiniLM and masked mean pooling."""

    def __init__(self, directory: Path) -> None:
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as error:
            raise ValueError("install semantic dependencies: uv sync --extra semantic --frozen") from error

        for name in ("model.onnx", "tokenizer.json"):
            if not (directory / name).is_file():
                raise ValueError(f"missing {directory / name}; see model setup in README")
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=128)
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(directory / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )

    def __call__(self, texts: list[str]) -> list[list[float]]:
        import numpy as np

        vectors = []
        for offset in range(0, len(texts), 32):
            batch = self.tokenizer.encode_batch(texts[offset:offset + 32])
            ids = np.asarray([item.ids for item in batch], dtype=np.int64)
            mask = np.asarray([item.attention_mask for item in batch], dtype=np.int64)
            feeds = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
            tokens = self.session.run(None, {i.name: feeds[i.name] for i in self.session.get_inputs()})[0]
            vectors.extend(((tokens * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1)[:, None]).tolist())
        return vectors


def group_actions(events: list[Event], encode: Encoder, threshold: float) -> dict[Action, Action]:
    """Assign sorted action keys to the closest compatible representative above threshold."""
    if not isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("threshold must be between 0 and 1")

    labels: dict[Action, Counter[str]] = defaultdict(Counter)
    for event in events:
        key = (event.application, event.event_type, event.element_id)
        labels[key][event.element_text.strip()] += 1
    keys = sorted(labels)
    texts = []
    for key in keys:
        caption = min(labels[key], key=lambda text: (-labels[key][text], text))
        element = re.sub(r"[_./-]+", " ", key[2]).strip()
        texts.append(f"{caption}. {element}" if caption else element)

    representatives: dict[tuple[str, str], list[tuple[Action, list[float]]]] = defaultdict(list)
    mapping = {}
    for key, raw in zip(keys, encode(texts), strict=True):
        norm = hypot(*raw)
        if not isfinite(norm) or norm == 0:
            raise ValueError("invalid action embedding")
        vector = [value / norm for value in raw]
        candidates = representatives[key[:2]]
        similarities = [(sumprod(vector, other), rep) for rep, other in candidates]
        nearest = max(similarities, key=lambda pair: pair[0], default=None)
        if nearest and nearest[0] >= threshold:
            mapping[key] = nearest[1]
        else:
            mapping[key] = key
            candidates.append((key, vector))
    return mapping
