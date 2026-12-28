import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.components as PC
import org.kde.kirigami as Kirigami
import org.denamiel.aspirateur 1.0

PlasmoidItem {
    id: root
    Plasmoid.icon: "aspirateur-robot-kde"
    readonly property int backgroundMode: Plasmoid.configuration.backgroundMode
    readonly property Item wallpaperItem: {
        if (Plasmoid.formFactor !== PlasmaCore.Types.Planar || !Plasmoid.containment)
            return null
        var item=Plasmoid.containment.wallpaperGraphicsObject
        return item && typeof item.mapToItem==="function" ? item : null
    }
    readonly property bool glassReady: !!fullRepresentationItem && !!fullRepresentationItem.glassReady
    Plasmoid.backgroundHints: backgroundMode===1 || glassReady
        ? PlasmaCore.Types.NoBackground
        : backgroundMode===2 ? PlasmaCore.Types.DefaultBackground
        : PlasmaCore.Types.DefaultBackground | PlasmaCore.Types.ConfigurableBackground
    preferredRepresentation: Plasmoid.formFactor === PlasmaCore.Types.Planar ? fullRepresentation : compactRepresentation
    toolTipMainText: "Aspirateur Robot KDE"
    toolTipSubText: controller.status + (controller.battery >= 0 ? " · " + controller.battery + " %" : "")

    RobotController { id: controller }
    Component.onCompleted: {
        controller.reportSmoke("root")
        controller.automaticRefresh()
    }
    Timer {
        interval: 120000
        repeat: true
        running: true
        onTriggered: if (!controller.busy) controller.automaticRefresh()
    }

    compactRepresentation: MouseArea {
        implicitWidth: Kirigami.Units.iconSizes.medium
        implicitHeight: Kirigami.Units.iconSizes.medium
        Accessible.name: root.toolTipMainText
        Accessible.role: Accessible.Button
        onClicked: root.expanded = !root.expanded
        Kirigami.Icon {
            anchors.fill: parent
            source: "aspirateur-robot-kde"
        }
    }

    fullRepresentation: Item {
        id: cardWrapper
        readonly property bool glassReady: glass.ready
        readonly property int padding: glassReady ? Kirigami.Units.largeSpacing : 0
        Layout.minimumWidth: Kirigami.Units.gridUnit * 13 + 2 * padding
        Layout.minimumHeight: view.implicitHeight + 2 * padding
        Layout.preferredWidth: Kirigami.Units.gridUnit * 17 + 2 * padding
        Layout.preferredHeight: Math.max(view.implicitHeight, Kirigami.Units.gridUnit * 10) + 2 * padding
        implicitWidth: Kirigami.Units.gridUnit * 17 + 2 * padding
        implicitHeight: Math.max(view.implicitHeight, Kirigami.Units.gridUnit * 10) + 2 * padding
        FrostedBackground {
            id: glass
            anchors.fill: parent
            wallpaper: root.wallpaperItem
            requested: root.backgroundMode === 2 && Plasmoid.formFactor === PlasmaCore.Types.Planar
            strength: Plasmoid.configuration.blurStrength / 100
            tintColor: Qt.rgba(Kirigami.Theme.backgroundColor.r, Kirigami.Theme.backgroundColor.g, Kirigami.Theme.backgroundColor.b, 0.55)
        }
        ColumnLayout {
            id: view
            anchors.fill: parent
            anchors.margins: cardWrapper.padding
            Component.onCompleted: controller.reportSmoke("controls")
            spacing: Kirigami.Units.smallSpacing
            property string requestedAction: ""
            property string requestedLabel: ""

            function request(action, label) {
                requestedAction = action
                requestedLabel = label
            }

            RowLayout {
                Layout.fillWidth: true
                Kirigami.Icon {
                    source: "aspirateur-robot-kde"
                    Layout.preferredWidth: Kirigami.Units.iconSizes.large
                    Layout.preferredHeight: Kirigami.Units.iconSizes.large
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    PC.Label {
                        text: controller.name
                        textFormat: Text.PlainText
                        font.weight: Font.DemiBold
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                    PC.Label {
                        text: controller.status
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                }
                PC.ToolButton {
                    id: refreshButton
                    readonly property string detailText: controller.message
                    icon.name: !controller.available && !controller.busy ? "dialog-warning" : "view-refresh"
                    Accessible.name: "Actualiser"
                    Accessible.description: detailText
                    QQC2.ToolTip.visible: hovered
                    QQC2.ToolTip.text: detailText ? "Actualiser — " + detailText : "Actualiser"
                    enabled: !controller.busy
                    onClicked: controller.refresh()
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Kirigami.Icon {
                    source: controller.battery < 0 ? "battery-missing" : "battery"
                    Layout.preferredWidth: Kirigami.Units.iconSizes.smallMedium
                    Layout.preferredHeight: Kirigami.Units.iconSizes.smallMedium
                }
                PC.ProgressBar {
                    Layout.fillWidth: true
                    from: 0
                    to: 100
                    value: Math.max(0, controller.battery)
                    Accessible.name: "Batterie"
                }
                PC.Label { text: controller.battery < 0 ? "—" : controller.battery + " %" }
            }
            GridLayout {
                Layout.fillWidth: true
                columns: 2
                Repeater {
                    model: [
                        {command: "start", label: "Démarrer", icon: "media-playback-start"},
                        {command: "pause", label: "Pause", icon: "media-playback-pause"},
                        {command: "resume", label: "Reprendre", icon: "media-playback-start"},
                        {command: "stop", label: "Arrêter", icon: "media-playback-stop"},
                        {command: "dock", label: "Retour à la base", icon: "go-home"}
                    ]
                    delegate: PC.Button {
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.columnSpan: modelData.command === "dock" ? 2 : 1
                        text: modelData.label
                        icon.name: modelData.icon
                        enabled: controller.available && !controller.busy && view.requestedAction === ""
                        onClicked: view.request(modelData.command, modelData.label)
                    }
                }
            }
            RowLayout {
                visible: view.requestedAction !== ""
                Layout.fillWidth: true
                PC.Label {
                    Layout.fillWidth: true
                    text: "Confirmer : " + view.requestedLabel + " ?"
                    wrapMode: Text.Wrap
                }
                PC.Button {
                    text: "Oui"
                    enabled: controller.available && !controller.busy
                    onClicked: {
                        const action = view.requestedAction
                        view.requestedAction = ""
                        controller.command(action)
                    }
                }
                PC.Button { text: "Annuler"; onClicked: view.requestedAction = "" }
            }
            Item { Layout.fillHeight: true }
        }
    }
}
