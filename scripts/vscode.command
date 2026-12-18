#!/bin/zsh -f
set -eu
vscode='/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code'
if [[ ! -x "$vscode" ]]; then vscode="$HOME$vscode"; fi
if [[ ! -x "$vscode" ]]; then vscode=${commands[code]:-}; fi
if [[ ! -x "$vscode" ]]; then
    root=${0:A:h:h}
    if [[ ! -x "$root/.venv/bin/python" ]]; then print -u2 'Запустіть ./setup.command --vscode'; exit 1; fi
    "$root/.venv/bin/python" -I "$root/scripts/install_editor.py"
    vscode="$HOME/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"
fi
installed=$("$vscode" --list-extensions)
for ext in ms-python.python ms-toolsai.jupyter; do
    if ! print -r -- "$installed" | /usr/bin/grep -Fqx "$ext"; then
        "$vscode" --install-extension "$ext"
    fi
done
installed=$("$vscode" --list-extensions)
for ext in ms-python.python ms-toolsai.jupyter; do
    print -r -- "$installed" | /usr/bin/grep -Fqx "$ext" || { print -u2 "Missing extension: $ext"; exit 1; }
    print "OK: $ext"
done
