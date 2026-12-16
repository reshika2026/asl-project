import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: header
    property alias title: heading.text
    property alias subtitle: details.text
    function takeFocus() { heading.forceActiveFocus(Qt.OtherFocusReason) }
    spacing: 5
    Copy {
        id: heading
        objectName: "pageHeading"
        Layout.fillWidth: true
        role: "title"
        Accessible.role: Accessible.Heading
        Accessible.name: text
    }
    Copy {
        id: details
        Layout.fillWidth: true
        role: "muted"
        visible: text.length > 0
    }
}
