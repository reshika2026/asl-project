import QtQuick
import QtQuick.Controls

Button {
    id: control
    property bool primary: false
    property bool quiet: false
    property bool selected: false
    property bool alignLeft: false
    property url symbol
    implicitHeight: Theme.target
    implicitWidth: Math.max(64, contentItem.implicitWidth + leftPadding + rightPadding)
    leftPadding: 14
    rightPadding: 14
    hoverEnabled: true
    Accessible.name: text
    Accessible.description: selected ? "Selected" : ""
    Accessible.checkable: checkable
    Accessible.checked: checked
    contentItem: Item {
        implicitWidth: row.implicitWidth
        implicitHeight: row.implicitHeight
        Row {
        id: row
        anchors.verticalCenter: parent.verticalCenter
        x: control.alignLeft ? 0 : Math.max(0, (parent.width - implicitWidth) / 2)
        spacing: 10
        Image {
            id: icon
            visible: control.symbol.toString() !== ""
            anchors.verticalCenter: parent.verticalCenter
            width: visible ? 19 : 0
            height: 19
            sourceSize: Qt.size(width, height)
            source: control.symbol
        }
        Label {
            id: caption
            anchors.verticalCenter: parent.verticalCenter
            text: control.text
            font.family: Theme.family
            font.pixelSize: 14
            font.weight: Font.DemiBold
            color: !control.enabled ? Theme.muted : control.primary ? "white" : Theme.ink
        }
        }
    }
    background: Rectangle {
        radius: 9
        color: !control.enabled ? Theme.rail
               : control.primary ? (control.hovered ? Theme.actionHover : Theme.action)
               : control.selected || control.checked || control.down ? Theme.tint
               : control.hovered ? Theme.rail : control.quiet ? "transparent" : Theme.surface
        border.width: control.activeFocus ? 2 : control.quiet ? 0 : 1
        border.color: control.activeFocus ? Theme.focus : control.primary ? color : Theme.line
        Behavior on color { ColorAnimation { duration: studio.reducedMotion ? 0 : 100 } }
    }
}
