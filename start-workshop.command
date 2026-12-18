#!/bin/zsh -f
set -eu

# Resolve the real file even when launched via ~/.local/bin from another folder.
script=${0:A}
cd -- "${script:h}"
mode=${1:-all}

usage() {
    print 'Usage: start-workshop [--check | --rehearse | --slides | --notebook | --lab | --install]'
    print 'By default, open the live notebook in VS Code and the slides in your browser.'
    print '  --check     Check local files and VS Code without opening windows.'
    print '  --rehearse  Run the whole notebook in a temporary directory, including training.'
    print '  --slides    Open the offline presentation only.'
    print '  --notebook  Open the live notebook only.'
    print '  --lab       Start the local lab with the rehearsal adapter.'
    print '  --install   Link both launcher names in ~/.local/bin for this user.'
}

if (( $# > 1 )); then usage >&2; exit 2; fi
case "$mode" in
    -h|--help) usage; exit 0 ;;
    --install)
        bin="$HOME/.local/bin"
        /bin/mkdir -p "$bin"
        links=("$bin/start-workshop" "$bin/start-workshop.command")
        for link in "${links[@]}"; do
            if [[ ( -e "$link" || -L "$link" ) && ! "$link" -ef "$script" ]]; then
                print -u2 "Already in use, leaving it untouched: $link"
                exit 1
            fi
        done
        for link in "${links[@]}"; do
            if [[ ! -e "$link" ]]; then /bin/ln -s "$script" "$link"; fi
        done
        print "Installed start-workshop and start-workshop.command in $bin"
        if [[ ":$PATH:" != *":$bin:"* ]]; then
            print 'Add this line to ~/.zshrc and open a new terminal:'
            print 'export PATH="$HOME/.local/bin:$PATH"'
        fi
        exit 0 ;;
    --rehearse|--lab)
        unset PYTHONHOME PYTHONPATH __PYVENV_LAUNCHER__
        if [[ ! -x .venv/bin/python ]]; then print -u2 'Run ./setup.command first.'; exit 1; fi
        if [[ "$mode" == --lab ]]; then exec /bin/zsh -f "$PWD/Лабораторія.command"; fi
        exec .venv/bin/python -u scripts/rehearse.py ;;
    all|--check|--slides|--notebook) ;;
    *) usage >&2; exit 2 ;;
esac

slides="$PWD/slides/workshop.html"
notebook="$PWD/01-workshop.ipynb"
if [[ "$mode" != --notebook && ! -s "$slides" ]]; then
    print -u2 "Missing slides: $slides"
    exit 1
fi

if [[ "$mode" != --slides ]]; then
    vscode="/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"
    if [[ ! -x "$vscode" ]]; then vscode="$HOME$vscode"; fi
    if [[ ! -x "$vscode" ]]; then vscode=${commands[code]:-}; fi
    ready=1
    if [[ ! -x "$vscode" ]]; then print -u2 'VS Code not found.'; ready=0; fi
    if [[ ! -x .venv/bin/python ]]; then print -u2 'Missing .venv/bin/python. Run ./setup.command.'; ready=0; fi
    for file in 01-workshop.ipynb workshop.py show.py local_api.py lab.html scripts/rehearse.py reference/{adapters.safetensors,adapter_config.json} data/{train,checks}.tsv models/{gpt2,lamini}/{model.safetensors,config.json,tokenizer.json}; do
        if [[ ! -s "$file" ]]; then print -u2 "Missing file: $file"; ready=0; fi
    done
    if [[ "$mode" == --check ]]; then
        print "Workshop folder: $PWD"
        (( ready )) || exit 1
        print 'OK: VS Code, notebook, Python, data, models and slides found.'
        exit 0
    fi
    if (( ready )) && "$vscode" --new-window "$PWD" "$notebook"; then
        print 'VS Code: select the .venv kernel and run the cells in order.'
    else
        print -u2 'Could not start the live notebook. Run start-workshop --check for details.'
        if [[ "$mode" == --notebook ]]; then exit 1; fi
        print -u2 'Opening the offline presentation only.'
    fi
fi

if [[ "$mode" != --notebook ]]; then
    /usr/bin/open "$slides"
    print 'Slides: N for presenter notes, D for the recorded demo, F for fullscreen.'
fi
