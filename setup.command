#!/bin/zsh -f
# Usage: ./setup.command [--no-links] [--vscode]
set -euo pipefail
cd -- "${0:A:h}"
unset PYTHONHOME PYTHONPATH __PYVENV_LAUNCHER__
export PYTHONNOUSERSITE=1

links=1
editor=0
for arg in "$@"; do
    case "$arg" in
        --no-links) links=0 ;;
        --vscode) editor=1 ;;
        -h|--help)
            print 'Usage: ./setup.command [--no-links] [--vscode]'
            print '  --no-links  Do not install the two shortcuts in ~/.local/bin.'
            print '  --vscode    Install VS Code if missing, then its Python and Jupyter extensions.'
            exit 0 ;;
        *) print -u2 "Unknown option: $arg"; exit 2 ;;
    esac
done
if [[ "$(/usr/bin/uname -m)" != arm64 || "$(/usr/bin/uname -s)" != Darwin ]]; then
    print -u2 'Для MLX відкрийте звичайний Terminal на Mac з Apple Silicon без Rosetta.'
    exit 1
fi
macos=$(/usr/bin/sw_vers -productVersion)
if (( ${macos%%.*} < 15 )); then
    print -u2 'Цей набір пакетів вимагає macOS 15 або новішої. Слайди доступні у slides/workshop.html.'
    exit 1
fi
print "AI Toloka · macOS $macos · arm64"

print '1/4  Python та середовище проєкту'
if [[ ! -x .venv/bin/python ]]; then
    if [[ -e .venv || -L .venv ]]; then
        print -u2 'Знайдено неповну .venv. Перейменуйте її та повторіть запуск у постійній теці проєкту.'
        exit 1
    fi
    pyurl='https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.14.11%2B20261215-aarch64-apple-darwin-install_only.tar.gz'
    pysha='1484d8e95022ead98930a7adb668a33f318c23e99ac148b416d8b9c31f37fcd9'
    /bin/mkdir -p .runtime
    archive=.runtime/python-arm64.tar.gz
    if [[ ! -f "$archive" || "$(/usr/bin/shasum -a 256 "$archive" | /usr/bin/cut -d' ' -f1)" != "$pysha" ]]; then
        /usr/bin/curl -q -fsSL --proto '=https' --proto-redir '=https' --retry 4 --connect-timeout 25 \
            -o "$archive.part" "$pyurl"
        /bin/mv "$archive.part" "$archive"
    fi
    if [[ ! -s "$archive" ]] || ! printf '%s  %s\n' "$pysha" "$archive" | /usr/bin/shasum -a 256 -c -; then
        print -u2 'Відсутній або пошкоджений архів Python. Перевірте з’єднання і повторіть підготовку.'
        exit 1
    fi
    /usr/bin/tar -xzf "$archive" -C .runtime
    .runtime/python/bin/python3.14 -I -m venv .venv
fi
py="$PWD/.venv/bin/python"
"$py" -I -c 'import platform, sys
if sys.version_info[:2] != (3, 14) or platform.machine() != "arm64" or sys.prefix == sys.base_prefix:
    sys.exit("Потрібна .venv для Python 3.14 arm64. Перейменуйте попередню .venv і повторіть запуск.")
print("Python", platform.python_version(), platform.machine())'

print '2/4  Встановлення пакетів з перевіркою SHA-256'
"$py" -I -m pip --isolated --disable-pip-version-check install --quiet --only-binary=:all: \
    --require-hashes --index-url https://pypi.org/simple -r requirements.txt
"$py" -I -m pip --isolated --disable-pip-version-check check

print '3/4  Перевірка ваг та відкриття обох моделей в MLX'
"$py" -u prepare.py

print '4/4  Запуск із термінала'
if (( links )); then
    if ! ./start-workshop.command --install; then
        print -u2 'Наявні команди залишено без змін. Запускайте ./start-workshop.command із цієї теки.'
    fi
fi
if (( editor )); then
    ./scripts/vscode.command
fi
print 'Готово. Для репетиції запустіть ./start-workshop.command --rehearse'
print 'Для виступу запустіть ./start-workshop.command'
