import QtQuick
import QtQuick.Controls

TextField {
    id: field
    property string name: placeholderText
    property url symbol
    implicitHeight: 50
    padding: 14
    leftPadding: emblem.visible ? 45 : 14
    font.family: Theme.family
    font.pixelSize: 15
    color: Theme.ink
    placeholderTextColor: Theme.muted
    selectionColor: Theme.action
    selectedTextColor: "white"
    selectByMouse: true
    Accessible.name: name
    Image {
        id: emblem
        visible: field.symbol.toString() !== ""
        source: field.symbol
        sourceSize: Qt.size(18, 18)
        x: 15
        anchors.verticalCenter: parent.verticalCenter
    }
    background: Rectangle {
        radius: 9
        color: Theme.surface
        border.width: field.activeFocus ? 2 : 1
        border.color: field.activeFocus ? Theme.focus : Theme.line
    }
}
