import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.components as PC
import org.kde.kirigami as Kirigami
import org.denamiel.aspirateur 1.0

PlasmoidItem {
    id: root
    Plasmoid.icon: "aspirateur-robot-kde"
    Plasmoid.backgroundHints: PlasmaCore.Types.DefaultBackground | PlasmaCore.Types.ConfigurableBackground
    toolTipMainText: "Aspirateur Robot KDE"
    toolTipSubText: controller.status + (controller.battery >= 0 ? " · " + controller.battery + " %" : "")

    RobotController { id: controller }
    Component.onCompleted: {
        console.warn("AspirateurWidget: prêt")
        controller.refresh()
    }
    Timer {
        interval: 120000
        repeat: true
        running: true
        onTriggered: if (!controller.busy) controller.refresh()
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

    fullRepresentation: ColumnLayout {
        id: view
        Component.onCompleted: console.warn("AspirateurWidget: commandes affichées")
        Layout.minimumWidth: Kirigami.Units.gridUnit * 13
        Layout.minimumHeight: Kirigami.Units.gridUnit * 11
        Layout.preferredWidth: Kirigami.Units.gridUnit * 17
        Layout.preferredHeight: Kirigami.Units.gridUnit * 14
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
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }
                PC.Label {
                    text: controller.status
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }
            }
            PC.ToolButton {
                icon.name: "view-refresh"
                Accessible.name: "Actualiser"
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
        PC.Label {
            Layout.fillWidth: true
            text: controller.message
            wrapMode: Text.Wrap
            opacity: 0.8
        }
        Item { Layout.fillHeight: true }
    }
}
