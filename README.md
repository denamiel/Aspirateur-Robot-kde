# Aspirateur Robot KDE

Panneau local Qt/PySide6 pour piloter un aspirateur robot compatible iRobot Roomba i7. Préversion 0.1.0 RC2, sous licence MIT, sans affiliation à iRobot. Le nom Roomba est utilisé uniquement pour identifier la compatibilité.

## Installation sur Fedora KDE

Activer le [dépôt COPR Fedora 45](https://copr.fedorainfracloud.org/coprs/pdenams/Aspirateur-Robot-kde/) puis installer le paquet :

```bash
sudo dnf copr enable pdenams/Aspirateur-Robot-kde
sudo dnf install aspirateur-robot-kde
```

Ouvrir « Aspirateur Robot KDE » dans le menu KDE. L'application utilise une clé locale existante dans le trousseau KDE ; aucun secret n'est inclus dans ce dépôt. Les mises à jour passent par DNF. Pour une installation manuelle ou les prérequis de connexion, consulter `LISEZ-MOI.txt`.

## Validation

`python3 -B -m unittest -v test_roomba.py` : 11 tests de protocole simulés. Lecture réelle de la batterie et de l'état confirmée sur le i7 avec la clé KDE ; interface RC1 et lecture de l'état validées sur Fedora 45 KDE Wayland. Les déplacements réels restent à qualifier. RC2 : correction de l'identité de la fenêtre et nouvelle icône vectorielle ; validation de la barre des tâches à effectuer sur le poste.
