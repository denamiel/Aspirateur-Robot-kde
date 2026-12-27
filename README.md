# Aspirateur Robot KDE

Panneau local Qt/PySide6 pour piloter un aspirateur robot compatible iRobot Roomba i7. Préversion 0.1.0 RC1, sous licence MIT, sans affiliation à iRobot. Le nom Roomba est utilisé uniquement pour identifier la compatibilité.

## Installation sur Fedora KDE

Télécharger et extraire l'archive du dépôt, puis exécuter `bash Installer.sh` dans le dossier. Ouvrir « Roomba – Pilotage local » dans le menu KDE. L'application utilise une clé locale existante dans le trousseau KDE ; aucun secret n'est inclus dans ce dépôt. Voir `LISEZ-MOI.txt` pour les prérequis, précautions et la désinstallation.

## Validation

`python3 -B -m unittest -v test_roomba.py` : 11 tests de protocole simulés. Lecture réelle de la batterie et de l'état confirmée sur le i7 avec la clé KDE ; interface et déplacements réels non encore qualifiés. La construction Fedora 45 sera validée séparément avant annonce d'une installation fonctionnelle.
