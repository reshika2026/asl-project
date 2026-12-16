import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: page
    signal signedOut()
    property string accountError: ""
    function takeFocus() { header.takeFocus() }
    spacing: 15
    PageTitle {
        id: header
        Layout.fillWidth: true
        title: "Settings"
        subtitle: "Adjust playback, motion, and speech preferences."
    }
    Copy { role: "section"; text: "Accessibility and speech" }
    Panel {
        Layout.fillWidth: true
        implicitHeight: options.implicitHeight + 30
        ColumnLayout {
            id: options
            anchors.fill: parent
            anchors.margins: 15
            spacing: 9
            StudioButton {
                objectName: "motionSetting"
                text: studio.reducedMotion ? "Reduced motion on" : "Reduced motion off"
                selected: studio.reducedMotion
                onClicked: studio.setPreference("reducedMotion", !studio.reducedMotion)
            }
            Copy { Layout.fillWidth: true; role: "muted"; text: "Reduce screen and button transitions. Teaching clips keep their playback controls." }
            StudioButton {
                text: studio.autoSpeak ? "Speak recognized letters automatically: On" : "Speak recognized letters automatically: Off"
                selected: studio.autoSpeak
                enabled: studio.voiceAvailable
                onClicked: studio.setPreference("autoSpeak", !studio.autoSpeak)
            }
        }
    }
    Copy { role: "section"; text: "Local services" }
    Status { Layout.fillWidth: true; title: "Speech output"; message: studio.voiceAvailable ? "Windows offline voice ready." : "No Windows offline voice is available."; }
    Status { Layout.fillWidth: true; title: "Speech input"; message: studio.micAvailable ? "Offline microphone service connected." : "Offline microphone service unavailable."; }
    Status { Layout.fillWidth: true; title: "Learning data"; message: studio.storageAvailable ? "Saved lessons, history, and preferences are stored on this device." : "Local learning storage is unavailable."; }
    Copy { role: "section"; text: "Local account" }
    Copy { Layout.fillWidth: true; text: studio.accountName; textFormat: Text.PlainText }
    StudioButton {
        objectName: "signOut"
        text: "Sign out"
        onClicked: {
            page.accountError = studio.signOut()
            if (!page.accountError)
                page.signedOut()
        }
    }
    Status { Layout.fillWidth: true; visible: !!page.accountError; warning: true; message: page.accountError }
}
