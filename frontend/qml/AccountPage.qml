import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    required property var shell
    property bool creating: true
    property string error: ""
    implicitHeight: form.implicitHeight + 34

    function takeFocus() { heading.takeFocus() }
    function submit() {
        error = creating
                ? studio.signUp(displayName.text, email.text, password.text, confirmation.text, remember.checked)
                : studio.signIn(email.text, password.text, remember.checked)
        if (!error)
            shell.go("learn")
    }

    ColumnLayout {
        id: form
        anchors.top: parent.top
        anchors.horizontalCenter: parent.horizontalCenter
        width: Math.min(parent.width, 470)
        spacing: 8

        StudioButton {
            text: "Back to welcome"
            symbol: "art/back.svg"
            quiet: true
            onClicked: page.shell.go("welcome")
        }
        PageTitle {
            id: heading
            Layout.fillWidth: true
            title: page.creating ? "Create your account" : "Sign in to SignaLingua"
            subtitle: "Your account is stored on this device."
        }
        RowLayout {
            spacing: 8
            Image { source: "art/signal.svg"; Layout.preferredWidth: 26; Layout.preferredHeight: 26 }
            Copy { text: "SignaLingua"; role: "label" }
        }
        RowLayout {
            StudioButton {
                objectName: "chooseSignUp"
                text: "Sign up"
                selected: page.creating
                onClicked: { page.creating = true; page.error = "" }
            }
            StudioButton {
                objectName: "chooseSignIn"
                text: "Sign in"
                selected: !page.creating
                onClicked: { page.creating = false; page.error = "" }
            }
        }
        Copy { visible: page.creating; role: "label"; text: "Display name" }
        Input {
            id: displayName
            objectName: "accountName"
            Layout.fillWidth: true
            visible: page.creating
            name: "Display name"
            onAccepted: email.forceActiveFocus()
        }
        Copy { role: "label"; text: "Email address" }
        Input {
            id: email
            objectName: "accountEmail"
            Layout.fillWidth: true
            name: "Email address"
            inputMethodHints: Qt.ImhEmailCharactersOnly
            onAccepted: password.forceActiveFocus()
        }
        Copy { role: "label"; text: "Password" }
        Input {
            id: password
            objectName: "accountPassword"
            Layout.fillWidth: true
            name: "Password"
            echoMode: TextInput.Password
            onAccepted: page.creating ? confirmation.forceActiveFocus() : page.submit()
        }
        Copy { visible: page.creating; role: "label"; text: "Confirm password" }
        Input {
            id: confirmation
            objectName: "accountConfirmation"
            Layout.fillWidth: true
            visible: page.creating
            name: "Confirm password"
            echoMode: TextInput.Password
            onAccepted: page.submit()
        }
        CheckBox {
            id: remember
            objectName: "rememberMe"
            text: "Remember me on this device"
            implicitHeight: Theme.target
            leftPadding: 7
            rightPadding: 12
            indicator: Rectangle {
                x: remember.leftPadding
                y: (remember.height - height) / 2
                width: 20
                height: 20
                radius: 4
                color: remember.checked ? Theme.action : Theme.surface
                border.color: remember.checked ? Theme.action : Theme.muted
                Text {
                    anchors.centerIn: parent
                    text: "✓"
                    color: "white"
                    font.pixelSize: 15
                    visible: remember.checked
                }
            }
            contentItem: Copy {
                leftPadding: remember.indicator.width + 12
                verticalAlignment: Text.AlignVCenter
                text: remember.text
            }
            background: Rectangle {
                radius: 9
                color: remember.hovered ? Theme.rail : "transparent"
                border.width: remember.activeFocus ? 2 : 0
                border.color: Theme.focus
            }
        }
        StudioButton {
            objectName: "submitAccount"
            primary: true
            text: page.creating ? "Create account" : "Sign in"
            onClicked: page.submit()
        }
        Status {
            objectName: "accountError"
            Layout.fillWidth: true
            visible: !!page.error
            warning: true
            message: page.error
        }
    }
}
