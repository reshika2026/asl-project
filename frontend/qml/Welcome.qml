import QtQuick
import QtQuick.Layouts

Item {
    id: page
    required property var shell
    readonly property int gutter: shell.width < 1000 ? 23 : Theme.gutter
    implicitHeight: Math.max(hero.implicitHeight, shell.height - 2 * gutter)
    function takeFocus() { start.forceActiveFocus() }

    Rectangle {
        id: hero
        anchors.centerIn: parent
        width: Math.min(parent.width, 1120)
        implicitHeight: Math.max(width < 680 ? 0 : 524, composition.implicitHeight + 2 * composition.anchors.margins)
        radius: 24
        color: Theme.stage

        GridLayout {
            id: composition
            anchors.fill: parent
            anchors.margins: hero.width < 850 ? 32 : 56
            columns: hero.width < 680 ? 1 : 2
            columnSpacing: 18
            rowSpacing: 16

            ColumnLayout {
                Layout.fillWidth: true
                Layout.preferredWidth: 440
                spacing: 16

                RowLayout {
                    spacing: 10
                    Rectangle {
                        Layout.preferredWidth: 42
                        Layout.preferredHeight: 42
                        radius: 12
                        color: "#51406D"
                        Image { anchors.fill: parent; anchors.margins: 3; source: "art/signal.svg" }
                    }
                    Copy { role: "label"; text: "SignaLingua"; color: Theme.stageText; font.pixelSize: 18 }
                }
                Copy {
                    objectName: "welcomeGreeting"
                    Layout.fillWidth: true
                    Layout.topMargin: 8
                    role: "title"
                    font.pixelSize: hero.width < 850 ? 40 : 56
                    color: "white"
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    text: "Learn to sign.\nConnect in ASL."
                    Accessible.role: Accessible.Heading
                }
                Copy {
                    Layout.fillWidth: true
                    Layout.maximumWidth: 375
                    color: Theme.stageText
                    font.pixelSize: 17
                    text: "Explore everyday expressions and the American Sign Language alphabet at your own pace."
                }
                StudioButton {
                    id: start
                    objectName: "getStarted"
                    Layout.topMargin: 12
                    Layout.preferredWidth: 212
                    Layout.preferredHeight: 60
                    labelSize: 18
                    focusColor: Theme.stageText
                    text: "Get started"
                    primary: true
                    onClicked: page.shell.go(studio.accountName ? "learn" : "account")
                }
            }
            Image {
                Layout.fillWidth: true
                Layout.preferredWidth: 440
                Layout.preferredHeight: hero.width < 680 ? 220 : 406
                source: "art/welcome.svg"
                fillMode: Image.PreserveAspectFit
            }
        }
    }
}
