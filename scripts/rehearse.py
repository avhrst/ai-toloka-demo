"""Запускає живий ноутбук у новому ядрі, не змінюючи його й попередній адаптер."""
from pathlib import Path
from datetime import datetime, timezone
import json
import os
import shutil
import sys
import tempfile
import time

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache"
# Keep the original cells intact. The two extra cells exist only in this test kernel.
BEGIN = """
import os, socket, sys
from pathlib import Path
assert Path(sys.prefix).samefile(os.environ['TOLOKA_VENV'])
_external = []
_real_connect = socket.socket.connect
def _local_connect(self, addr):
    if isinstance(addr, tuple) and addr[0] not in ('127.0.0.1', 'localhost', '::1'):
        _external.append(str(addr))
        raise RuntimeError('External network disabled for rehearsal')
    return _real_connect(self, addr)
socket.socket.connect = _local_connect
"""

END = """
import json
from urllib.request import build_opener, ProxyHandler
try:
    assert mx.metal.is_available() and mx.default_device() == mx.gpu
    assert w.ROOT.samefile(Path.cwd()) and w.RUN.parent.samefile(w.ROOT)
    assert len(pairs) == 160 and len(checks) == 32
    assert step == 240 and count == 442368 and history[-1][1] < history[0][1]
    assert before['finish'] == 'length' and before['text'].count('Paris.') > 1
    assert after['text'] == 'Paris.' and after['finish'] == 'stop' and after['last'] == 50256
    assert p_after > p_before
    assert reply['model'] == 'instruct' and reply['choices'][0]['text'].strip()
    for model_key, expected in [('base', before), ('sft', after)]:
        out = local_api.request(url, model=model_key, prompt=question, max_tokens=limit)
        assert out['choices'][0]['text'] == expected['text']
    local = build_opener(ProxyHandler({}))
    assert local.open(url + '/', timeout=10).read() == Path('lab.html').read_bytes()
    assert json.load(local.open(url + '/v1/status', timeout=10))['adapter'] == 'run'
    assert not _external
    metrics = dict(device=str(mx.default_device()), updates=step, train_seconds=round(seconds,2),
                   question=question, before=before, after=after, instruct_cat=reply['choices'][0]['text'],
                   sft_stops=stops, sft_exact=exact, checks=len(checks), base_sha256=checksum,
                   adapter_sha256=w.file_hash(w.RUN/'adapters.safetensors'))
    Path('rehearsal.json').write_text(json.dumps(metrics, ensure_ascii=False))
finally:
    local_api.stop()
"""

def progress(cell, **_):
    if cell.cell_type != 'code':
        return
    for start, label in [
        ('import workshop', 'Відкриваю GPT-2 і перевіряю продовження тексту'),
        ('assert len(history)', 'Навчаю LoRA на 160 парах'),
        ('after = w.complete', 'Завантажую адаптер і повторюю запитання'),
        ('del tuned', 'Перевіряю готову LaMini та локальний API'),
        ('for name in ["base"', 'Виконую 64 генерації на 32 запитах'),
    ]:
        if cell.source.startswith(start):
            print(label, flush=True)

def rehearse():
    start = time.monotonic()
    CACHE.mkdir(exist_ok=True)
    notebook = nbformat.read(ROOT / '01-workshop.ipynb', as_version=4)
    nbformat.validate(notebook)
    count = sum(c.cell_type == 'code' for c in notebook.cells)
    if count != 24:
        raise RuntimeError(f"Очікували 24 комірки коду, знайдено {count}")
    notebook.cells.insert(0, nbformat.v4.new_code_cell(BEGIN))
    notebook.cells.append(nbformat.v4.new_code_cell(END))
    # macOS places a short limit on the length of local socket paths.
    with tempfile.TemporaryDirectory(dir='/private/tmp', prefix='toloka-') as name:
        work = Path(name)
        for file in ('workshop.py', 'local_api.py', 'show.py', 'lab.html'):
            shutil.copyfile(ROOT / file, work / file)
        shutil.copytree(ROOT / 'data', work / 'data')
        (work / 'models').symlink_to(ROOT / 'models', target_is_directory=True)
        # A dedicated kernel spec prevents Jupyter from selecting a global Python.
        spec = work / 'jupyter/kernels/toloka'
        spec.mkdir(parents=True)
        (spec / 'kernel.json').write_text(json.dumps({
            'argv': [sys.executable, '-m', 'ipykernel_launcher', '-f', '{connection_file}'],
            'display_name': 'AI Toloka', 'language': 'python',
        }))
        os.environ.update(
            TOLOKA_VENV=str(ROOT / '.venv'),
            JUPYTER_PATH=str(work / 'jupyter'), JUPYTER_RUNTIME_DIR=str(work / 'runtime'),
            JUPYTER_CONFIG_DIR=str(work / 'config'), IPYTHONDIR=str(work / 'ipython'),
            MPLCONFIGDIR=str(CACHE / 'matplotlib'), HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1',
        )
        client = NotebookClient(notebook, timeout=240, kernel_name='toloka', on_cell_start=progress,
                                resources={'metadata': {'path': str(work)}})
        kernel = client.create_kernel_manager()
        kernel.transport = 'ipc'
        kernel.ip = str(work / 'kernel')
        client.execute()
        for cell in notebook.cells[1:-1]:
            if cell.cell_type == 'code' and (not cell.outputs or cell.execution_count is None):
                raise RuntimeError(f"Неповний результат комірки {cell.source.splitlines()[0]}")
        result = json.loads((work / 'rehearsal.json').read_text())
    result.update(code_cells=count, total_seconds=round(time.monotonic() - start, 2),
                  python=sys.version.split()[0], finished_at=datetime.now(timezone.utc).isoformat())
    report = CACHE / 'last-rehearsal.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    print(f"{result['device']} · {result['updates']} кроків · навчання {result['train_seconds']} с")
    print(f"До навчання · {result['before']['text'].count('Paris.')} повтори · ліміт {result['before']['tokens']} токенів")
    print(f"{result['question']} → {result['after']['text']} EOS")
    print(f"LaMini · {result['instruct_cat']}")
    print(f"З адаптером · EOS {result['sft_stops']}/32 · точний збіг {result['sft_exact']}/32")
    if result['sft_stops'] != 32 or result['sft_exact'] != 24:
        print("Увага! Є відмінність від репетиції на першому M4 (32 EOS, 24 точні збіги).")
    print(f"OK · {count} комірки коду · локальний API · разом {result['total_seconds']} с")
    print("Звіт у .cache/last-rehearsal.json. Файли ноутбука, run/ та reference/ не змінено.")

if __name__ == '__main__':
    rehearse()
