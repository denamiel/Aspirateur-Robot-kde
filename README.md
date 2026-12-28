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

`python3 -B -m unittest -v test_roomba.py` : 11 tests de protocole simulés. Lecture réelle de la batterie et de l'état confirmée sur le i7 avec la clé KDE ; interface RC1 et lecture de l'état validées sur Fedora 45 KDE Wayland. Démarrage, arrêt et retour à la base ont été validés sur un Roomba i7 réel. Pause et reprise restent à qualifier séparément. RC2 : correction de l'identité de la fenêtre et nouvelle icône vectorielle ; icône de la barre des tâches vérifiée sur Fedora 45 KDE Wayland.

## Composant graphique Plasma 6 (0.1.0 RC4)

Le widget est un paquet optionnel séparé, `aspirateur-robot-kde-widget`, dans le même dépôt COPR. Il réutilise le moteur du paquet principal et le trousseau KDE, sans nécessiter l'ouverture de l'application. Le widget n'envoie aucune commande de déplacement automatiquement : les boutons demandent confirmation.

Installer avec `sudo dnf install --refresh aspirateur-robot-kde-widget`, puis clic droit sur le bureau, entrer en mode édition, ajouter « Aspirateur Robot KDE » depuis les composants graphiques. Dans les paramètres du widget, rubrique « Présentation », choisir le fond Plasma, aucun fond ou le verre dépoli réglable. Le curseur affiche son intensité exacte en pourcentage. Le verre dépoli ne floute que le papier peint du bureau sous le widget ; si l’effet graphique est indisponible, le fond Plasma reste utilisé. Dans la barre des tâches, l’affichage reste natif. La ligne de message inférieure a été retirée pour gagner de la place : les détails de connexion et d’erreur sont dans l’infobulle du bouton Actualiser, signalé par une icône d’avertissement si l’état n’est pas confirmé.

[Construction COPR Fedora 45, widget RC4](https://copr.fedorainfracloud.org/coprs/pdenams/Aspirateur-Robot-kde/build/11606568/) : trois tests du moteur simulé, test d’import du plugin C++ QML, chargement de l’applet et de la vue des commandes par `plasmoidviewer` dans une session Xvfb/D-Bus isolée. Avec un papier peint synthétique, les tests mesurent le rendu effectif du flou OpenGL, le repli au fond Plasma en rendu logiciel, les paramètres, l’affichage de l’intensité à 0, 55 et 100 %, l’infobulle et la hauteur minimale de la confirmation. Le bureau Wayland et le matériel réels restent à valider avec l’utilisateur pour cette version du widget.
