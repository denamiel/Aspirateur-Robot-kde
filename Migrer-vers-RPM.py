#!/usr/bin/env python3
"""Vérification locale sans réseau ; sauvegarde réversible sur demande."""
import argparse
import os
from pathlib import Path
import stat
import sys
import tempfile

LEGACY = (
    '.local/share/applications/aspirateur-robot-kde.desktop',
    '.local/share/applications/tress-roomba.desktop',
    '.local/share/tress-roomba/roomba.py',
    '.local/share/icons/hicolor/scalable/apps/aspirateur-robot-kde.svg',
)


def known_regular_file(home, relative):
    path = home / relative
    # Do not follow symlinks or move an unrelated directory, even when it
    # happens to occupy an old installer's well-known filename.
    for ancestor in path.relative_to(home).parents:
        candidate = home / ancestor
        if candidate != home and candidate.is_symlink():
            raise OSError(f'Vérification manuelle nécessaire : {candidate} est un lien.')
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
        raise OSError(f'Vérification manuelle nécessaire : {path} n’est pas un fichier personnel ordinaire.')
    return path


def migrate(home, *, move=False):
    home = Path(home)
    found = [path for relative in LEGACY if (path := known_regular_file(home, relative)) is not None]
    data = os.environ.get('XDG_DATA_HOME')
    if data and Path(data) != home / '.local/share':
        for name in ('aspirateur-robot-kde.desktop', 'tress-roomba.desktop'):
            extra = Path(data) / 'applications' / name
            if os.path.lexists(extra):
                raise OSError(f'Lanceur supplémentaire à vérifier manuellement : {extra}')
    if not found:
        print('Aucune ancienne copie installée par Installer.sh n’a été trouvée.')
        return 0
    for path in found:
        print(f'Ancien fichier : {path}')
    if not move:
        print('Aucune modification. Ferme l’ancien panneau ; utilise --mettre-de-cote pour sauvegarder ces fichiers.')
        return 1
    if os.environ.get('SUDO_USER'):
        raise OSError('Utilise cette commande dans ta session, sans sudo.')
    backup = Path(tempfile.mkdtemp(prefix='aspirateur-robot-kde-ancienne-installation-', dir=home / '.local/share'))
    print(f'Sauvegarde : {backup}', flush=True)
    moved = []
    try:
        for path in found:
            dest = backup / path.relative_to(home)
            dest.parent.mkdir(parents=True, exist_ok=True)
            # Private, freshly created backup directory: no overwrite of a
            # prior backup, copy, credential or configuration file.
            path.rename(dest)
            moved.append((path, dest))
    except OSError:
        for path, dest in reversed(moved):
            if not os.path.lexists(path):
                try:
                    dest.rename(path)
                except OSError:
                    pass  # The private backup still holds the original.
        raise
    print('Ancienne installation mise de côté ; clé KDE et configuration intactes. Tu peux installer le RPM.')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mettre-de-cote', action='store_true', help='Déplacer les fichiers connus vers une sauvegarde privée, sans les supprimer')
    args = parser.parse_args(argv)
    try:
        return migrate(Path.home(), move=args.mettre_de_cote)
    except OSError as exc:
        print(f'Migration interrompue : {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
