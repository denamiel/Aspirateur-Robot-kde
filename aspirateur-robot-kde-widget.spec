%global commit ad7cb3542440b356883e570bd8dd08f5db3de367
%global appletid org.denamiel.aspirateurrobot

Name:           aspirateur-robot-kde-widget
Version:        0.1.0
Release:        0.5.rc5%{?dist}
Summary:        Widget Plasma 6 pour Aspirateur Robot KDE
License:        MIT
URL:            https://github.com/denamiel/Aspirateur-Robot-kde
Source0:        %{url}/archive/%{commit}.tar.gz#/Aspirateur-Robot-kde-%{commit}.tar.gz
BuildRequires:  cmake
BuildRequires:  gcc-c++
BuildRequires:  qt6-qtbase-devel
BuildRequires:  qt6-qtdeclarative-devel
BuildRequires:  python3-devel
BuildRequires:  plasma-sdk
BuildRequires:  plasma-desktop
BuildRequires:  dbus-daemon
BuildRequires:  xorg-x11-server-Xvfb
BuildRequires:  xorg-x11-xauth
BuildRequires:  mesa-dri-drivers
BuildRequires:  libglvnd-glx
BuildRequires:  python3-pillow
BuildRequires:  dbus-tools
Requires:       aspirateur-robot-kde >= 0.1.0-0.3.rc3
Requires:       plasma-workspace >= 6
Requires:       kf6-kirigami
Requires:       qt6-qtdeclarative

%description
Composant graphique natif Plasma 6 pour consulter l'état du robot et le piloter
manuellement sans ouvrir l'application principale. Fond Plasma standard,
transparent ou verre dépoli réglable, avec repli sûr. Utilise le moteur du paquet
aspirateur-robot-kde et le trousseau KDE de l'utilisateur.

%prep
%autosetup -n Aspirateur-Robot-kde-%{commit}

%build
cmake -S widget/backend -B build -DCMAKE_BUILD_TYPE=RelWithDebInfo -DQML_INSTALL_DIR=%{_libdir}/qt6/qml
cmake --build build --parallel %{_smp_build_ncpus}

%install
DESTDIR=%{buildroot} cmake --install build --prefix %{_prefix}
install -Dpm 0755 widget/backend/helper.py %{buildroot}%{_libexecdir}/aspirateur-robot-kde-widget-helper
install -d %{buildroot}%{_datadir}/plasma/plasmoids/%{appletid}
cp -a widget/package/. %{buildroot}%{_datadir}/plasma/plasmoids/%{appletid}/

%check
(cd widget/backend && %{python3} -B -m unittest -v test_helper.py)
ctest --test-dir build --output-on-failure
# Load the actual installed applet using the official Plasma SDK, in a disposable session.
# Use an absolute package path and capture messages directly rather than journald.
export XDG_RUNTIME_DIR=$(mktemp -d)
chmod 700 "$XDG_RUNTIME_DIR"
export XDG_CONFIG_HOME=$(mktemp -d) XDG_CACHE_HOME=$(mktemp -d)
export XDG_DATA_HOME=$(mktemp -d)
# Keep KDE activity-manager data outside the RPM staging tree.
export QT_QPA_PLATFORM=xcb QT_QUICK_BACKEND=software QT_QPA_PLATFORMTHEME=generic QT_NO_XDG_DESKTOP_PORTAL=1 QT_FORCE_STDERR_LOGGING=1
export XDG_CURRENT_DESKTOP=KDE QT_LOGGING_RULES='*.warning=true;*.critical=true'
export ASPIRATEUR_WIDGET_SMOKE_TEST=1
export QML_IMPORT_PATH="%{buildroot}%{_libdir}/qt6/qml"
export XDG_DATA_DIRS="%{buildroot}%{_datadir}:%{_datadir}"
set +e
timeout --kill-after=5s 45s xvfb-run -a -s "-screen 0 1280x720x24" dbus-run-session -- plasmoidviewer -a "%{buildroot}%{_datadir}/plasma/plasmoids/%{appletid}" -l floating -f planar -s 600x480 > widget-smoke.log 2>&1
rc=$?
set -e
cat widget-smoke.log
test "$rc" = 124 -o "$rc" = 0
grep -F 'AspirateurWidget smoke: root' widget-smoke.log
grep -F 'AspirateurWidget smoke: controls' widget-smoke.log
! grep -E 'Error loading QML file|is not a type|Cannot assign|ReferenceError|module .* is not installed' widget-smoke.log

# Verify actual wallpaper pixels and settings on the real applet; no hardware commands.
bash widget/tests/test_plasma_viewer_glass.sh "%{buildroot}%{_datadir}/plasma/plasmoids/%{appletid}"

%files
%license LICENSE
%{_libexecdir}/aspirateur-robot-kde-widget-helper
%{_libdir}/qt6/qml/org/denamiel/aspirateur/
%{_datadir}/plasma/plasmoids/%{appletid}/

%changelog
* Mon Dec 28 2026 Aspirateur Robot KDE contributors - 0.1.0-0.5.rc5
- Moteur sécurisé commun, blocage des commandes et actualisations manuelles après incertitude.
* Mon Dec 28 2026 Aspirateur Robot KDE contributors - 0.1.0-0.4.rc4
- Affiche le pourcentage de flou à côté du curseur.
* Mon Dec 28 2026 Aspirateur Robot KDE contributors - 0.1.0-0.3.rc3
- Présentation plus compacte ; détails et erreurs dans l’infobulle Actualiser.
* Mon Dec 28 2026 Aspirateur Robot KDE contributors - 0.1.0-0.2.rc2
- Verre dépoli réglable, fond natif et repli logiciel ; aucun changement du moteur.
* Sun Dec 27 2026 Aspirateur Robot KDE contributors - 0.1.0-0.1.rc1
- Premier composant graphique natif Plasma 6, moteur réutilisé et fond configurable.
