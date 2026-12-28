%global commit 7051e4aaed6d603316ea13df7fdc1b1bd9de7b29

Name:           aspirateur-robot-kde
Version:        0.1.0
Release:        0.3.rc3%{?dist}
Summary:        Panneau local Qt/KDE pour aspirateur robot compatible Roomba i7
License:        MIT
URL:            https://github.com/denamiel/Aspirateur-Robot-kde
Source0:        %{url}/archive/%{commit}.tar.gz#/Aspirateur-Robot-kde-%{commit}.tar.gz
BuildArch:      noarch
BuildRequires:  python3-devel
BuildRequires:  python3-pyside6
BuildRequires:  desktop-file-utils
BuildRequires:  hicolor-icon-theme
BuildRequires:  qt6-qtsvg
BuildRequires:  openssl
Requires:       python3-pyside6
Requires:       libsecret
Requires:       hicolor-icon-theme
Requires:       qt6-qtsvg

%description
Panneau local avec lecture de l'état et commandes manuelles pour un
aspirateur robot compatible iRobot Roomba i7.
Application indépendante, sans affiliation à iRobot. Préversion.
La clé de connexion reste dans le trousseau de la session utilisateur.

%prep
%autosetup -n Aspirateur-Robot-kde-%{commit}

%build
# Application Python, pas de compilation native.

%install
install -Dpm 0755 roomba.py %{buildroot}%{_bindir}/%{name}
install -Dpm 0755 Migrer-vers-RPM.py %{buildroot}%{_bindir}/%{name}-migration
install -Dpm 0644 aspirateur-robot-kde.desktop %{buildroot}%{_datadir}/applications/%{name}.desktop
install -Dpm 0644 aspirateur-robot-kde.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg

%check
%{python3} -B -m unittest -v test_roomba.py test_audit.py test_migration.py
QT_QPA_PLATFORM=offscreen PYTHONFAULTHANDLER=1 %{python3} -B -m unittest -v test_gui.py
desktop-file-validate aspirateur-robot-kde.desktop
XDG_DATA_DIRS=%{buildroot}%{_datadir}:%{_datadir} QT_QPA_PLATFORM=offscreen %{python3} -B -c 'from PySide6.QtWidgets import QApplication, QWidget; from PySide6.QtGui import QIcon; from roomba import configure_application; app=QApplication([]); QIcon.setThemeSearchPaths(["%{buildroot}%{_datadir}/icons"]+QIcon.themeSearchPaths()); QIcon.setThemeName("hicolor"); configure_application(app); assert app.desktopFileName()=="aspirateur-robot-kde", app.desktopFileName(); assert not app.windowIcon().pixmap(32,32).isNull(), "Icône SVG non rendue"; w=QWidget(); w.show(); app.processEvents(); w.close()'

%files
%license LICENSE
%doc README.md LISEZ-MOI.txt
%{_bindir}/%{name}
%{_bindir}/%{name}-migration
%{_datadir}/applications/%{name}.desktop
%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg

%changelog
* Mon Dec 28 2026 Aspirateur Robot KDE contributors - 0.1.0-0.3.rc3
- Épinglage TLS avant MQTT, verrou partagé et blocage interprocessus des commandes incertaines.
* Sun Dec 27 2026 Aspirateur Robot KDE contributors - 0.1.0-0.2.rc2
- Associer la fenêtre Wayland au lanceur KDE, ajouter une icône SVG et tester son chargement.

* Sun Dec 27 2026 Aspirateur Robot KDE contributors - 0.1.0-0.1.rc1
- Première préversion privée en développement, préparée pour Fedora 45.
