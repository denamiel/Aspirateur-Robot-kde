#!/usr/bin/env bash
set -euo pipefail
src="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ -e /usr/bin/aspirateur-robot-kde || -L /usr/bin/aspirateur-robot-kde ]] ||
   { command -v rpm >/dev/null && rpm -q --quiet aspirateur-robot-kde; }; then
  echo "Une installation système existe déjà. Utilise DNF et la procédure de migration du README ; aucune copie personnelle n’a été créée." >&2
  exit 1
fi
command -v secret-tool >/dev/null || { echo "Le trousseau secret-tool est requis."; exit 1; }
python3 -c 'import PySide6.QtWidgets' || { echo "Installe d’abord PySide6 (sudo dnf install python3-pyside6)."; exit 1; }
if ! test -r "$src/roomba.py"; then echo "Fichier roomba.py absent : extrais l’archive en entier."; exit 1; fi
dir="$HOME/.local/share/tress-roomba"
desktop="$HOME/.local/share/applications/aspirateur-robot-kde.desktop"
icon="$HOME/.local/share/icons/hicolor/scalable/apps/aspirateur-robot-kde.svg"
install -d "$dir" "$(dirname "$desktop")"
install -m 755 "$src/roomba.py" "$dir/roomba.py"
install -D -m 644 "$src/aspirateur-robot-kde.svg" "$icon"
if [[ "$dir" == *'"'* || "$dir" == *'%'* || "$dir" == *'\'* || "$dir" == *'$'* || "$dir" == *'`'* ]]; then
  echo "Le chemin contient un caractère incompatible avec le lanceur. Exécute python3 \"$dir/roomba.py\"."; exit 1
fi
printf '[Desktop Entry]\nType=Application\nName=Aspirateur Robot KDE\nComment=Pilotage local du Roomba i7\nExec=python3 "%s/roomba.py"\nIcon=aspirateur-robot-kde\nStartupWMClass=aspirateur-robot-kde\nTerminal=false\nCategories=Utility;\n' "$dir" > "$desktop"
echo "Installé. Cherche « Aspirateur Robot KDE » dans le menu KDE."
echo "Lecture en terminal : python3 \"$dir/roomba.py\" --status"
