#!/usr/bin/env bash
set -euo pipefail
src="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
command -v secret-tool >/dev/null || { echo "Le trousseau secret-tool est requis."; exit 1; }
python3 -c 'import PySide6.QtWidgets' || { echo "Installe d’abord PySide6 (sudo dnf install python3-pyside6)."; exit 1; }
if ! test -r "$src/roomba.py"; then echo "Fichier roomba.py absent : extrais l’archive en entier."; exit 1; fi
dir="$HOME/.local/share/tress-roomba"
desktop="$HOME/.local/share/applications/tress-roomba.desktop"
install -d "$dir" "$(dirname "$desktop")"
install -m 755 "$src/roomba.py" "$dir/roomba.py"
if [[ "$dir" == *'"'* || "$dir" == *'%'* || "$dir" == *'\'* || "$dir" == *'$'* || "$dir" == *'`'* ]]; then
  echo "Le chemin contient un caractère incompatible avec le lanceur. Exécute python3 \"$dir/roomba.py\"."; exit 1
fi
printf '[Desktop Entry]\nType=Application\nName=Roomba – Pilotage local\nComment=Pilotage local du Roomba i7\nExec=python3 "%s/roomba.py"\nIcon=go-home\nTerminal=false\nCategories=Utility;\n' "$dir" > "$desktop"
echo "Installé. Cherche « Roomba – Pilotage local » dans le menu KDE."
echo "Lecture en terminal : python3 \"$dir/roomba.py\" --status"
