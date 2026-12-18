#!/bin/zsh
set -eu
cd "${0:A:h}"
if [[ ! -x .venv/bin/python || ! -s models/gpt2/model.safetensors || ! -s models/lamini/model.safetensors ]]; then
    echo "Для роботи лабораторії спочатку запустіть Підготовка.command."
    exit 1
fi
echo "Використовую збережений адаптер з репетиції. Для нового адаптера відкрийте посилання з ноутбука."
exec .venv/bin/python -u local_api.py --open
