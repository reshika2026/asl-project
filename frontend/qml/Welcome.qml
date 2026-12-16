import QtQuick
import QtQuick.Layouts

Item {
    id: page
    required property var shell
    implicitHeight: Math.max(hero.implicitHeight, shell.height - 64)
    function takeFocus() { start.forceActiveFocus() }

    Rectangle {
        id: hero
        anchors.centerIn: parent
        width: Math.min(parent.width, 1050)
        implicitHeight: Math.max(360, intro.implicitHeight + 96)
        radius: Theme.radius
        clip: true
        color: Theme.stage

        Image {
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width * 0.45
            height: 300
            source: "art/hero.svg"
            fillMode: Image.PreserveAspectFit
            opacity: parent.width < 820 ? 0.5 : 1
        }
        ColumnLayout {
            id: intro
            anchors.left: parent.left
            anchors.leftMargin: 40
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width * 0.52
            spacing: 15
            Copy { role: "label"; color: Theme.stageText; text: "Signroom" }
            Copy {
                objectName: "welcomeGreeting"
                Layout.fillWidth: true
                role: "title"
                color: "white"
                textFormat: Text.PlainText
                wrapMode: Text.WrapAnywhere
                text: studio.accountName ? "Welcome back, " + studio.accountName : "Welcome to Signroom"
            }
            Copy {
                Layout.fillWidth: true
                color: Theme.stageText
                text: "Learn American Sign Language at your own pace, practice with your camera, and explore tools for everyday communication."
            }
            StudioButton {
                id: start
                objectName: "getStarted"
                text: "Get started"
                onClicked: page.shell.go(studio.accountName ? "learn" : "account")
            }
        }
    }
}
