"""Додаткова локальна перевірка. Запуск із кореня проєкту через .venv/bin/python verify.py"""
import argparse
import json
import workshop as w


def audit(folder):
    pairs = w.read_pairs("train")
    checks = w.read_pairs("checks")
    assert set(q for q, _ in pairs).isdisjoint(q for q, _ in checks)
    outputs = []
    for adapter in (None, folder):
        model, tok = w.open_model(adapter=adapter)
        data = [w.complete(model, tok, q, 36) for q, _ in checks]
        outputs.append(data)
        exact = sum(r['text'].strip() == a for r, (_, a) in zip(data, checks))
        stops = sum(r['finish'] == 'stop' for r in data)
        print("Після" if adapter else "До", f"  EOS {stops}/{len(data)}   точний текст {exact}/{len(data)}")
        del model, tok
        w.release()
    result = [dict(question=q, expected=a, before=b, after=r)
              for (q,a), b, r in zip(checks, *outputs)]
    destination = w.RUN / "checks.json"
    w.RUN.mkdir(exist_ok=True)
    destination.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print("Повні тексти збережено в run/checks.json")
    print("Точний текст вимагає збігу регістру та пунктуації. Правильна відповідь іншими словами може не збігтися.")
    print("Це контрольні запити для розробки демо. Їхні результати не оцінюють загальну точність моделі.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--trained", action="store_true", help="використати останній адаптер з ноутбука")
    args = cli.parse_args()
    audit(w.RUN if args.trained else w.ROOT / 'reference')
