import QtQuick
import QtQuick.Controls

ComboBox {
    id: control
    height: Theme.target
    font.family: Theme.family
    font.pixelSize: 14
    leftPadding: 12
    rightPadding: 29
    palette.buttonText: Theme.ink
    palette.highlight: Theme.tint
    palette.highlightedText: Theme.ink

    background: Rectangle {
        radius: 9
        color: control.down ? Theme.tint : Theme.surface
        opacity: control.enabled ? 1 : .65
        border.width: control.activeFocus ? 2 : 1
        border.color: control.activeFocus ? Theme.focus : Theme.line
    }

    indicator: Item {
        width: 12
        height: 10
        x: control.width - width - 12
        y: (control.height-height)/2
        opacity: control.enabled ? 1 : .45
        Rectangle {
            x: 1; y: 4; width: 7; height: 1.5
            rotation: 43
            color: Theme.muted
        }
        Rectangle {
            x: 5; y: 4; width: 7; height: 1.5
            rotation: -43
            color: Theme.muted
        }
    }
}
