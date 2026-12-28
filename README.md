# Aspirateur Robot KDE

Panneau local Qt/PySide6 pour piloter un aspirateur robot compatible iRobot Roomba i7. Candidate de sécurité 0.1.0 RC3 (branche de qualification, non publiée), sous licence MIT, sans affiliation à iRobot. Le nom Roomba est utilisé uniquement pour identifier la compatibilité.

## Installation sur Fedora KDE

Activer le [dépôt COPR Fedora 45](https://copr.fedorainfracloud.org/coprs/pdenams/Aspirateur-Robot-kde/) puis installer le paquet :

```bash
sudo dnf copr enable pdenams/Aspirateur-Robot-kde
sudo dnf install aspirateur-robot-kde
```

Ouvrir « Aspirateur Robot KDE » dans le menu KDE. L'application utilise une clé locale existante dans le trousseau KDE ; aucun secret n'est inclus dans ce dépôt. Les mises à jour passent par DNF. Pour une installation manuelle ou les prérequis de connexion, consulter `LISEZ-MOI.txt`.

### Transition d’une installation manuelle vers le RPM

**Avant d’utiliser la version sécurisée**, ferme l’ancien panneau et retire
son ancien lanceur personnel si tu avais utilisé `Installer.sh`. Le lanceur
personnel de même nom peut masquer celui du RPM ; une mise à jour DNF ne
remplace pas les fichiers de ton dossier personnel. L’ancienne copie ne
vérifie pas le certificat TLS. Le nouveau lanceur système utilise le chemin
absolu `/usr/bin/aspirateur-robot-kde`.

Depuis les sources de cette version, la vérification suivante ne modifie rien :

```bash
python3 Migrer-vers-RPM.py
```

Si une ancienne installation est détectée, après avoir fermé son panneau,
tu peux mettre les fichiers connus de côté dans une sauvegarde privée :

```bash
python3 Migrer-vers-RPM.py --mettre-de-cote
```

Le programme affiche le chemin de sauvegarde ; il ne touche ni à la clé KDE,
ni à l’empreinte TLS, ni aux autres configurations. Ne relance pas le code
ancien sauvegardé. Si le RPM est déjà installé, les mêmes deux commandes
sont disponibles via `/usr/bin/aspirateur-robot-kde-migration` (ajoute
`--mettre-de-cote` uniquement pour effectuer le déplacement). En cas de lien
symbolique ou de lanceur dans un dossier XDG personnalisé, le script refuse
une migration automatique ; examine le fichier indiqué. Après installation,
ouvre `/usr/bin/aspirateur-robot-kde` et procède à l’enrôlement ci-dessous.
`Installer.sh` refuse désormais de créer une copie personnelle si le paquet
système est installé.

## Certificat TLS du robot : configuration de sécurité (RC3)

Le robot i7 utilise un certificat autosigné. Le programme ne transmet plus
la clé MQTT avant d'avoir vérifié l'empreinte SHA-256 du certificat exact,
liée à l’identifiant du robot enregistré. Une empreinte absente ou différente
bloque toute connexion MQTT et toute commande. L’identification UDP ne constitue
pas une preuve d’identité.

La première configuration nécessite **une empreinte obtenue ou vérifiée de
façon indépendante** : idéalement par un canal de confiance du constructeur ou
un registre de provisionnement authentifié. À défaut, un enrôlement physique
sur un réseau temporaire isolé sous ton contrôle, où seuls le robot identifié
physiquement et le poste d’enrôlement sont présents, permet de relever
l’empreinte du robot connu avant de l’utiliser sur le réseau courant. Ne valide
pas une empreinte simplement parce qu’elle apparaît dans la commande de lecture
sur le même réseau potentiellement compromis. Ce relevé n’est pas une
attestation cryptographique du constructeur.

Sans envoyer la clé MQTT ni aucune commande au robot :

```bash
aspirateur-robot-kde --empreinte-tls
```

Puis, **uniquement après vérification indépendante** (remplace le texte entre
guillemets par les 64 caractères hexadécimaux de l’empreinte vérifiée) :

```bash
aspirateur-robot-kde --enregistrer-empreinte "EMPREINTE_SHA256_VERIFIEE"
```

L’enregistrement compare à nouveau le certificat présenté, et écrit uniquement
son empreinte dans un fichier privé du dossier de configuration utilisateur.
La clé MQTT reste dans le trousseau KDE. Aucune acceptation automatique à la
première connexion, ni exception en cas de certificat modifié. Après un
changement de certificat légitime (réinitialisation, intervention du constructeur),
vérifie à nouveau indépendamment l’empreinte et utilise explicitement
`--enregistrer-empreinte "EMPREINTE_SHA256_VERIFIEE" --remplacer-empreinte`.
Une mise à jour de Fedora ou le changement d’adresse IP DHCP ne nécessite
pas de réenrôlement si le certificat et l’identité restent inchangés.

## Résultats des commandes et concurrence

Le protocole MQTT utilisé par le robot (QoS 0) ne fournit pas d'accusé de
réception applicatif de la commande. L’application distingue l’absence
d’envoi, un état compatible observé après envoi (sans prétendre que le robot a
accusé réception), et un résultat non confirmé. Les publications MQTT
retenues de l’abonnement ne confirment jamais une commande. En cas de résultat
ambigu, aucune commande n’est répétée automatiquement et les commandes
restent bloquées **dans les deux interfaces**, même après une interruption du
processus. Vérifie physiquement le robot, puis clique sur Actualiser (ou
exécute `aspirateur-robot-kde --actualiser-manuellement`) pour effectuer une nouvelle lecture
authentifiée et lever le blocage. Une lecture périodique ou la commande habituelle `--status` ne débloque rien.

Le moteur partagé utilise un verrou de session pour empêcher simultanément
le dialogue Qt, le widget et les commandes CLI d’ouvrir une seconde connexion
MQTT. Il ne contrôle pas les logiciels externes (Home Assistant, iRobot, autre
ordinateur). Ferme ou suspend les autres clients MQTT locaux si nécessaire.
Le verrou attend au plus deux secondes avant de refuser une demande non
envoyée ; cette attente ne répète jamais une commande MQTT.

## Validation

`python3 -B -m unittest -v test_roomba.py` : 11 tests de protocole simulés. Lecture réelle de la batterie et de l'état confirmée sur le i7 avec la clé KDE ; interface RC1 et lecture de l'état validées sur Fedora 45 KDE Wayland. Démarrage, arrêt et retour à la base ont été validés sur un Roomba i7 réel. Pause et reprise restent à qualifier séparément. RC2 : correction de l'identité de la fenêtre et nouvelle icône vectorielle ; icône de la barre des tâches vérifiée sur Fedora 45 KDE Wayland.

## Composant graphique Plasma 6 (0.1.0 RC5, candidat non publié)

Le widget est un paquet optionnel séparé, `aspirateur-robot-kde-widget`, dans le même dépôt COPR. Il réutilise le moteur du paquet principal et le trousseau KDE, sans nécessiter l'ouverture de l'application. Le widget n'envoie aucune commande de déplacement automatiquement : les boutons demandent confirmation.

Installer avec `sudo dnf install --refresh aspirateur-robot-kde-widget`, puis clic droit sur le bureau, entrer en mode édition, ajouter « Aspirateur Robot KDE » depuis les composants graphiques. Dans les paramètres du widget, rubrique « Présentation », choisir le fond Plasma, aucun fond ou le verre dépoli réglable. Le curseur affiche son intensité exacte en pourcentage. Le verre dépoli ne floute que le papier peint du bureau sous le widget ; si l’effet graphique est indisponible, le fond Plasma reste utilisé. Dans la barre des tâches, l’affichage reste natif. La ligne de message inférieure a été retirée pour gagner de la place : les détails de connexion et d’erreur sont dans l’infobulle du bouton Actualiser, signalé par une icône d’avertissement si l’état n’est pas confirmé.

[Construction COPR Fedora 45, widget RC4](https://copr.fedorainfracloud.org/coprs/pdenams/Aspirateur-Robot-kde/build/11606568/) : trois tests du moteur simulé, test d’import du plugin C++ QML, chargement de l’applet et de la vue des commandes par `plasmoidviewer` dans une session Xvfb/D-Bus isolée. Avec un papier peint synthétique, les tests mesurent le rendu effectif du flou OpenGL, le repli au fond Plasma en rendu logiciel, les paramètres, l’affichage de l’intensité à 0, 55 et 100 %, l’infobulle et la hauteur minimale de la confirmation. Le bureau Wayland et le matériel réels restent à valider avec l’utilisateur pour cette version du widget.
