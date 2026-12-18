"""Локальні обчислення для воркшопу. Усі шляхи прив'язані до цієї теки."""
import csv
import hashlib
import json
import os
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false")
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".cache" / "matplotlib"))
os.environ.setdefault("HF_HOME", str(ROOT / ".cache" / "hf"))

import mlx.core as mx
from mlx.utils import tree_flatten
from mlx_lm import load
from mlx_lm.generate import generate_step
from mlx_lm.sample_utils import make_sampler
from mlx_lm.tuner import linear_to_lora_layers
from mlx_lm.utils import get_total_parameters

BASE = ROOT / "models/gpt2"
INSTRUCT = ROOT / "models/lamini"
RUN = ROOT / "run"
END = "<|endoftext|>"
SEED = 42
mx.set_cache_limit(128 * 1024**2)


def read_pairs(name="train"):
    with (ROOT / "data" / f"{name}.tsv").open(encoding="utf-8") as file:
        rows = list(csv.reader(file, delimiter="\t"))[1:]
    if not rows or any(len(row) != 2 or not all(row) for row in rows):
        raise ValueError(f"{name}.tsv має містити дві непорожні колонки.")
    if len({q for q, _ in rows}) != len(rows):
        raise ValueError(f"Запитання у {name}.tsv повторюються.")
    return [(q, a) for q, a in rows]


def open_model(path=BASE, adapter=None):
    if not (path / "model.safetensors").exists():
        raise FileNotFoundError(f"Немає ваг у {path.name}. Запустіть Підготовка.command.")
    model, tok = load(str(path), adapter_path=str(adapter) if adapter else None)
    tok.add_eos_token(END)
    return model, tok


def chat_prompt(q):
    """Формат, з яким автори LaMini навчали готову модель."""
    return ("Below is an instruction that describes a task. "
            "Write a response that appropriately completes the request.\n\n"
            f"### Instruction:\n{q}\n\n### Response:")


def encode(tok, text):
    return tok.encode(text, add_special_tokens=False)


def complete(model, tok, text, limit=64, temperature=0.0, on_piece=None):
    """Повертає весь новий текст без обрізання на крапці чи переносі рядка."""
    ids = encode(tok, text)
    if not ids:
        raise ValueError("Введіть текст або запитання.")
    sampler = make_sampler(temp=temperature, top_p=0.9 if temperature else 1.0)
    if limit < 1:
        raise ValueError("Ліміт має бути додатним.")
    if len(ids) + limit > model.args.n_positions:
        raise ValueError('У GPT-2 вміщується 1024 токени разом із відповіддю. Скоротіть текст або ліміт.')
    decoder = tok.detokenizer
    finish = "length"
    steps = generate_step(mx.array(ids), model, max_tokens=limit, sampler=sampler)
    try:
        for n, (token, _) in enumerate(steps, 1):
            if token in tok.eos_token_ids:
                finish = "stop"
                break
            decoder.add_token(token)
            if on_piece and (chunk := decoder.last_segment):
                on_piece(chunk)
    finally:
        # Зокрема й після кнопки «Зупинити» закриваємо потік MLX саме в його робочому потоці.
        steps.close()
    decoder.finalize()
    if on_piece and (chunk := decoder.last_segment):
        on_piece(chunk)
    return dict(text=decoder.text, finish=finish, tokens=n, prompt_tokens=len(ids), last=token)


def top_tokens(model, tok, text, k=5):
    ids = encode(tok, text)
    probs = mx.softmax(model(mx.array([ids]))[0, -1].astype(mx.float32))
    best = mx.argsort(-probs)[:k].tolist()
    return [(i, tok.decode([i]), probs[i].item()) for i in best]


def batches(examples, size=4, epochs=1, seed=SEED):
    """Добираємо близькі за довжиною рядки, доповнюємо праворуч, перемішуємо групи."""
    ordered = sorted(examples, key=lambda x: len(x[0]))
    groups = [ordered[i:i+size] for i in range(0, len(ordered), size)]
    rng = random.Random(seed)
    result = []
    for _ in range(epochs):
        rng.shuffle(groups)
        for group in groups:
            n = max(10, max(len(ids) for ids, _ in group))  # MLX потребує понад 8 позицій для градієнтів уваги
            padded = [ids + [0]*(n-len(ids)) for ids, _ in group]
            masks = [mask + [0]*(n-len(mask)) for _, mask in group]
            result.append((mx.array(padded), mx.array(masks)))
    return result


def adapter_weights(model):
    weights = dict(tree_flatten(model.trainable_parameters()))
    if not weights or not all(k.endswith((".lora_a", ".lora_b")) for k in weights):
        raise ValueError("Серед параметрів є щось, крім LoRA. Ініціалізуйте адаптер заново.")
    return weights


def save_adapter(model, config, folder=RUN):
    folder.mkdir(exist_ok=True, parents=True)
    weights = adapter_weights(model)
    tmp = folder / "next.safetensors"
    mx.save_safetensors(str(tmp), weights)
    tmp.replace(folder / "adapters.safetensors")
    (folder / "adapter_config.json").write_text(json.dumps(config, indent=2) + "\n")
    return (folder / "adapters.safetensors").stat().st_size


def file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def probability(model, tok, prefix, token):
    """Імовірність одного вказаного токена у фіксованій позиції."""
    ids = mx.array([encode(tok, prefix)])
    logits = model(ids)[0, -1].astype(mx.float32)
    return mx.softmax(logits)[token].item()


def release():
    import gc
    gc.collect()
    mx.clear_cache()
