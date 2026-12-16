import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    visible: true
    width: 1000
    height: 810
    minimumWidth: 540
    minimumHeight: 460
    title: "Signroom · Avatar preview"
    color: Theme.paper

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 24
        spacing: 12

        PageTitle {
            Layout.fillWidth: true
            title: "Avatar preview"
            subtitle: "Development workspace for inspecting body, hands, and tracking."
        }
        Player {
            Layout.fillWidth: true
            visible: !!previewClip.kind
            stageHeight: Math.max(230, parent.height - 210)
            clips: previewClip.kind ? [previewClip] : []
        }
        ScrollView {
            id: viewport
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: !previewClip.kind
            clip: true
            Image {
                source: previewImage
                width: Math.min(implicitWidth, viewport.availableWidth)
                height: sourceSize.width > 0 ? width * sourceSize.height / sourceSize.width : 0
            }
        }
    }
}
