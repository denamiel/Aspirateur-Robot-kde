%global commit b35b8811f81e8c17a30236c0539b081e6970c051

Name:           aspirateur-robot-kde
Version:        0.1.0
Release:        0.1.rc1%{?dist}
Summary:        Panneau local Qt/KDE pour aspirateur robot compatible Roomba i7
License:        MIT
URL:            https://github.com/denamiel/Aspirateur-Robot-kde
Source0:        %{url}/archive/%{commit}.tar.gz#/Aspirateur-Robot-kde-%{commit}.tar.gz
BuildArch:      noarch
BuildRequires:  python3-devel
BuildRequires:  python3-pyside6
BuildRequires:  desktop-file-utils
Requires:       python3-pyside6
Requires:       libsecret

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
install -Dpm 0644 aspirateur-robot-kde.desktop %{buildroot}%{_datadir}/applications/%{name}.desktop

%check
%{python3} -B -m unittest -v test_roomba.py
desktop-file-validate aspirateur-robot-kde.desktop
QT_QPA_PLATFORM=offscreen %{python3} -B -c 'from PySide6.QtWidgets import QApplication, QWidget; app=QApplication([]); w=QWidget(); w.show(); app.processEvents(); w.close()'

%files
%license LICENSE
%doc README.md LISEZ-MOI.txt
%{_bindir}/%{name}
%{_datadir}/applications/%{name}.desktop

%changelog
* Sun Dec 27 2026 Aspirateur Robot KDE contributors - 0.1.0-0.1.rc1
- Première préversion privée en développement, préparée pour Fedora 45.
