"""Одноразове завантаження відкритих ваг. Повторно перевіряє наявні файли без мережі."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parent
SOURCES = json.loads((ROOT / "models.lock.json").read_text())


def verified(path, spec):
    if not path.is_file() or path.stat().st_size != spec["bytes"]:
        return False
    if "sha256" in spec:
        with path.open("rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest() == spec["sha256"]
    git_blob = f"blob {spec['bytes']}\0".encode() + path.read_bytes()
    return hashlib.sha1(git_blob).hexdigest() == spec["git_sha1"]


def pack(src, dst):
    """Прибираємо службові маски й зберігаємо параметри у FP16."""
    import numpy as np
    from safetensors.numpy import load_file, save_file
    tensors = {k.removeprefix("transformer."): v.astype(np.float16)
               for k, v in load_file(src).items() if not k.endswith((".attn.bias", ".attn.masked_bias"))}
    save_file(tensors, dst)


def fetch(kind, offline=False):
    meta = SOURCES[kind]
    target = ROOT / "models" / kind
    target.mkdir(exist_ok=True, parents=True)
    for name, spec in meta["files"].items():
        dst = target / name
        packed = meta.get("fp16")
        if name == "model.safetensors" and packed and verified(dst, packed):
            continue
        if not verified(dst, spec):
            if offline:
                raise RuntimeError(f"Файл {kind}/{name} відсутній або пошкоджений. Перевірте автономний комплект.")
            url = f"https://huggingface.co/{meta['repo']}/resolve/{meta['revision']}/{name}"
            tmp = dst.with_suffix(dst.suffix + ".part")
            print(f"Завантажую {kind}/{name} ({spec['bytes'] / 1e6:.1f} МБ)\n", end="", flush=True)
            subprocess.run(["/usr/bin/curl", "-q", "--proto", "=https", "--proto-redir", "=https",
                            "-fsSL", "--retry", "4", "--connect-timeout", "25", "--speed-limit", "1024", "--speed-time", "90",
                            "--output", str(tmp), url], check=True)
            if not verified(tmp, spec):
                raise RuntimeError(f"Контрольна сума {tmp.name} не збігається. Повторіть запуск.")
            tmp.replace(dst)
        if name == "model.safetensors":
            smaller = dst.with_suffix(".fp16.safetensors")
            pack(dst, smaller)
            if packed and not verified(smaller, packed):
                raise RuntimeError(f"Помилка перетворення ваг у {kind}.")
            smaller.replace(dst)
    print(f"Перевірено {meta['repo']}  {meta['revision'][:10]}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Заборонити завантаження з мережі")
    args = parser.parse_args()
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda key: fetch(key, args.offline), SOURCES))
    from workshop import BASE, INSTRUCT, open_model, get_total_parameters, mx
    print("MLX", mx.default_device())
    if not mx.metal.is_available():
        raise RuntimeError("Немає доступу до Metal. Запустіть команду в Terminal на Mac з Apple Silicon.")
    for path in (BASE, INSTRUCT):
        model, tokenizer = open_model(path)
        print(path.name, get_total_parameters(model), "параметрів")
        del model, tokenizer
    from workshop import complete
    model, tokenizer = open_model(BASE, ROOT / "reference")
    answer = complete(model, tokenizer, "What is the capital of France?", 36)
    if answer["text"].strip() != "Paris." or answer["finish"] != "stop":
        raise RuntimeError(f"Перевірте адаптер репетиції. Отримано {answer!r}")
    print("GPT-2 + LoRA · Paris. · EOS")
