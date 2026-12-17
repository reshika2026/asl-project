import QtQuick
import QtQuick.Controls

TextField {
    id: field
    property string name: placeholderText
    property url symbol
    property bool clearable: false
    signal clearRequested()
    implicitHeight: 50
    padding: 14
    leftPadding: emblem.visible ? (clearable ? 52 : 45) : 14
    rightPadding: reset.visible ? reset.width + 8 : 14
    hoverEnabled: true
    font.family: Theme.family
    font.pixelSize: 15
    color: Theme.ink
    placeholderTextColor: Theme.muted
    selectionColor: Theme.action
    selectedTextColor: "white"
    selectByMouse: true
    Accessible.name: name
    Rectangle {
        id: emblem
        visible: field.symbol.toString() !== ""
        x: field.clearable ? 10 : 11
        width: field.clearable ? 32 : 28
        height: width
        radius: 9
        color: field.clearable ? (field.activeFocus ? Theme.tint : Theme.rail) : "transparent"
        anchors.verticalCenter: parent.verticalCenter
        Image {
            anchors.centerIn: parent
            source: field.symbol
            sourceSize: Qt.size(20, 20)
        }
    }
    ToolButton {
        id: reset
        objectName: "libraryClear"
        visible: field.clearable && field.text.length > 0
        width: Theme.target
        height: Theme.target
        anchors.right: parent.right
        anchors.rightMargin: 5
        anchors.verticalCenter: parent.verticalCenter
        Accessible.name: "Clear search"
        onClicked: {
            field.forceActiveFocus()
            field.clearRequested()
        }
        contentItem: Image {
            source: "art/clear.svg"
            sourceSize: Qt.size(19, 19)
            fillMode: Image.Pad
        }
        background: Rectangle {
            radius: 9
            color: reset.hovered || reset.activeFocus ? Theme.tint : "transparent"
            border.width: reset.activeFocus ? 2 : 0
            border.color: Theme.focus
        }
    }
    background: Rectangle {
        radius: field.clearable ? 12 : 9
        color: Theme.surface
        border.width: field.activeFocus ? 2 : 1
        border.color: field.activeFocus ? Theme.focus
                      : field.clearable ? (field.hovered ? Theme.action : "#BDB1CF") : Theme.line
    }
}
