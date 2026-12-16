import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Button {
    id: tile
    required property var entry
    implicitHeight: 72
    implicitWidth: 235
    hoverEnabled: true
    Accessible.name: entry.title + ", " + entry.category
    background: Rectangle {
        radius: 10
        color: tile.hovered ? Theme.rail : Theme.surface
        border.width: tile.activeFocus ? 2 : 1
        border.color: tile.activeFocus ? Theme.focus : Theme.line
    }
    contentItem: RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 12
        anchors.rightMargin: 14
        spacing: 12
        Rectangle {
            Layout.preferredWidth: 42
            Layout.preferredHeight: 42
            radius: 8
            color: tile.entry.category === "Greetings" ? "#EBE0FC"
                   : tile.entry.category === "Politeness" ? "#F7E4D9"
                   : tile.entry.category === "Getting help" ? "#DFEFE4" : "#ECE8F3"
            Copy {
                anchors.centerIn: parent
                text: tile.entry.kind === "Letter" ? tile.entry.title : tile.entry.category.charAt(0)
                font.pixelSize: 22
                font.family: "Georgia"
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Copy { Layout.fillWidth: true; text: tile.entry.title; role: "label"; font.pixelSize: 15 }
            Copy { Layout.fillWidth: true; text: tile.entry.category; role: "muted"; font.pixelSize: 13 }
        }
        Image { Layout.preferredWidth: 18; Layout.preferredHeight: 18; source: "art/arrow.svg"; sourceSize: Qt.size(18, 18) }
    }
}
