import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
Kirigami.FormLayout {
    property alias cfg_backgroundMode: background.currentIndex
    property alias cfg_blurStrength: blurLevel.value
    QQC2.ComboBox { id: background; Kirigami.FormData.label: "Fond du widget :"; model: ["Fond Plasma", "Aucun fond", "Verre dépoli"] }
    QQC2.Slider { id: blurLevel; Kirigami.FormData.label: "Intensité du flou :"; from:0; to:100; stepSize:5; snapMode:QQC2.Slider.SnapAlways; visible:background.currentIndex===2; Layout.fillWidth:true; Accessible.name:"Intensité du flou" }
    QQC2.Label { visible:background.currentIndex===2; text:"Le verre dépoli floute uniquement le papier peint situé derrière le widget sur le bureau. Si l’effet graphique est indisponible, le fond Plasma reste utilisé."; wrapMode:Text.Wrap; Layout.preferredWidth:Kirigami.Units.gridUnit*20; Layout.fillWidth:true }
}
