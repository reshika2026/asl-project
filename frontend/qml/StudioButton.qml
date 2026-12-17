import QtQuick
import QtQuick.Controls

Button {
    id: control
    property bool primary: false
    property bool quiet: false
    property bool selected: false
    property bool alignLeft: false
    property bool navItem: false
    property bool symbolAfter: false
    property int labelSize: 14
    property color labelColor: Theme.ink
    property color focusColor: Theme.focus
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
        spacing: control.symbolAfter ? 6 : 10
        layoutDirection: control.symbolAfter ? Qt.RightToLeft : Qt.LeftToRight
        Image {
            id: icon
            visible: control.symbol.toString() !== ""
            anchors.verticalCenter: parent.verticalCenter
            width: visible ? height : 0
            height: control.symbolAfter ? 15 : 19
            sourceSize: Qt.size(width, height)
            source: control.symbol
        }
        Label {
            id: caption
            anchors.verticalCenter: parent.verticalCenter
            text: control.text
            font.family: Theme.family
            font.pixelSize: control.labelSize
            font.weight: Font.DemiBold
            color: !control.enabled ? Theme.muted : control.primary ? "white" : control.labelColor
        }
        }
    }
    background: Rectangle {
        radius: control.navItem ? 11 : 9
        color: !control.enabled ? Theme.rail
               : control.primary ? (control.hovered ? Theme.actionHover : Theme.action)
               : control.selected || control.checked ? (control.hovered ? Theme.stageText : Theme.tint)
               : control.down ? Theme.tint
               : control.hovered ? (control.navItem ? Theme.surface : Theme.rail)
               : control.quiet ? "transparent" : Theme.surface
        border.width: control.activeFocus ? 2 : control.quiet ? 0 : 1
        border.color: control.activeFocus ? control.focusColor : control.primary ? color : Theme.line
        Rectangle {
            visible: control.navItem && control.selected
            x: 4
            anchors.verticalCenter: parent.verticalCenter
            width: 3
            height: 18
            radius: 2
            color: Theme.action
        }
        Behavior on color { ColorAnimation { duration: studio.reducedMotion ? 0 : 100 } }
    }
}
