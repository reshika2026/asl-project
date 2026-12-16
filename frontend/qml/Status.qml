import QtQuick
import QtQuick.Layouts

Panel {
    id: box
    property string title
    property string message
    property bool warning: false
    implicitHeight: words.implicitHeight + 30
    color: warning ? "#FFF1F1" : Theme.rail
    ColumnLayout {
        id: words
        anchors.fill: parent
        anchors.margins: 15
        spacing: 4
        Copy {
            Layout.fillWidth: true
            role: "label"
            text: box.title
            color: box.warning ? Theme.error : Theme.ink
            visible: text !== ""
        }
        Copy {
            Layout.fillWidth: true
            role: "muted"
            text: box.message
            visible: text !== ""
        }
    }
}
