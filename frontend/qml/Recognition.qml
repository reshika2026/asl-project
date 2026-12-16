import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: page
    required property var shell
    property bool words: false
    property string committed: ""
    property string snapshot: ""
    property string acceptedPrefix: ""
    property string partial: ""
    property var suggestions: []
    property bool copied: false
    property bool cameraStarted: false
    function takeFocus() { heading.takeFocus() }
    spacing: 17

    Connections {
        target: studio
        function onWordResult(event) {
            if (event.committed !== undefined) {
                page.snapshot = event.committed
                page.committed = page.snapshot.startsWith(page.acceptedPrefix)
                    ? page.snapshot.slice(page.acceptedPrefix.length).trimStart() : ""
            }
            page.partial = event.partial ?? page.partial
            page.suggestions = event.suggestions ?? page.suggestions
        }
    }

    PageTitle {
        id: heading
        Layout.fillWidth: true
        title: page.words ? "Word Mode" : "Letter Recognition"
        subtitle: page.words ? "Fingerspell a message, review the text, and speak when ready."
                             : "Sign one letter at a time and read the camera’s current candidate."
    }
    GridLayout {
        Layout.fillWidth: true
        columns: width >= Theme.split ? 2 : 1
        columnSpacing: 18
        rowSpacing: 18
        Repeater {
            model: page.words ? [wordComposer, cameraColumn] : [cameraColumn, letters]
            Loader {
                required property var modelData
                Layout.fillWidth: true
                Layout.preferredWidth: modelData === cameraColumn ? 6 : 5
                Layout.alignment: Qt.AlignTop
                sourceComponent: modelData
            }
        }
    }

    Component {
        id: cameraColumn
        ColumnLayout {
            spacing: 10
            Copy { role: "section"; text: "Signing camera" }
            CameraPane {
                id: capture
                Layout.fillWidth: true
                mode: page.words ? "words" : "letters"
                analyze: page.words ? studio.wordAvailable : studio.letterAvailable
                onStartedChanged: {
                    page.cameraStarted = started
                    if (page.words && started) {
                        page.committed = ""
                        page.snapshot = ""
                        page.acceptedPrefix = ""
                        page.partial = ""
                        page.suggestions = []
                    }
                }
            }
            Copy {
                Layout.fillWidth: true
                role: "muted"
                text: page.words ? "Keep your signing hand in frame. Review the captured text before speaking."
                      : "Hold a single handshape in good light. The static baseline covers A–I and K–Y."
            }
        }
    }

    Component {
        id: letters
        ColumnLayout {
            spacing: 10
            Copy { role: "section"; text: "Recognized letter" }
            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 182
                color: Theme.rail
                Copy {
                    anchors.centerIn: parent
                    text: studio.letter || "—"
                    Accessible.name: studio.letter ? "Recognized letter " + studio.letter : "No letter"
                    font.family: "Georgia"
                    font.pixelSize: 91
                }
            }
            Status {
                Layout.fillWidth: true
                title: !studio.letterAvailable ? "Recognition unavailable"
                    : page.cameraStarted ? (studio.cameraStatus || "Starting camera…") : "Waiting for camera"
                message: !studio.letterAvailable ? "Install the project’s baseline recognition dependencies to enable static letters."
                    : "Movement-based letters J and Z require a dynamic recognizer."
            }
            Flow {
                Layout.fillWidth: true
                spacing: 8
                StudioButton {
                    text: studio.speaking ? "Stop speech" : "Speak letter"
                    enabled: studio.speaking || (studio.voiceAvailable && !!studio.letter)
                    onClicked: studio.speaking ? studio.stopSpeech() : studio.speak(studio.letter)
                }
                StudioButton {
                    text: studio.autoSpeak ? "Auto-speak on" : "Auto-speak off"
                    selected: studio.autoSpeak
                    enabled: studio.voiceAvailable
                    onClicked: studio.setPreference("autoSpeak", !studio.autoSpeak)
                }
            }
            Copy { Layout.fillWidth: true; visible: !studio.voiceAvailable; role: "muted"; text: "An offline Windows voice is unavailable." }
        }
    }

    Component {
        id: wordComposer
        ColumnLayout {
            spacing: 10
            Copy { role: "section"; text: "Message" }
            Status {
                Layout.fillWidth: true
                title: studio.wordAvailable ? (studio.cameraStatus || "Fingerspelling ready") : "Continuous recognition unavailable"
                message: studio.wordAvailable
                    ? ([page.committed, page.partial ? "In progress: " + page.partial : ""].filter(Boolean).join("\n")
                       || "Recognized text will appear here.")
                    : "You can still type, edit, copy, and speak a message."
            }
            Flow {
                Layout.fillWidth: true
                spacing: 6
                visible: page.committed.length > 0
                StudioButton {
                    text: "Add recognized text"
                    onClicked: {
                        editor.appendText(page.committed)
                        page.acceptedPrefix = page.snapshot
                        page.committed = ""
                        page.suggestions = []
                    }
                }
                Repeater {
                    model: page.suggestions
                    StudioButton {
                        required property string modelData
                        text: "Add “" + modelData + "”"
                        onClicked: {
                            editor.appendText(modelData)
                            page.acceptedPrefix = page.snapshot
                            page.committed = ""
                            page.suggestions = []
                        }
                    }
                }
            }
            ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: 160
                clip: true
                TextArea {
                    id: editor
                    objectName: "messageEditor"
                    width: parent.width
                    Accessible.name: "Editable message"
                    placeholderText: "Type or edit your message here"
                    padding: 14
                    font.family: Theme.family
                    font.pixelSize: 17
                    color: Theme.ink
                    placeholderTextColor: Theme.muted
                    wrapMode: TextEdit.WordWrap
                    selectByMouse: true
                    text: page.shell.messageDraft
                    onTextChanged: {
                        page.shell.messageDraft = text
                        page.copied = false
                    }
                    KeyNavigation.tab: speakButton
                    function appendText(value) {
                        text = text && !/\s$/.test(text) ? text + " " + value : text + value
                        cursorPosition = length
                        forceActiveFocus()
                    }
                    background: Rectangle {
                        color: Theme.surface
                        radius: 9
                        border.width: editor.activeFocus ? 2 : 1
                        border.color: editor.activeFocus ? Theme.focus : Theme.line
                    }
                }
            }
            Flow {
                Layout.fillWidth: true
                spacing: 7
                StudioButton {
                    id: speakButton
                    objectName: "speakMessage"
                    text: studio.speaking ? "Stop speech" : "Speak message"
                    primary: true
                    enabled: studio.speaking || (studio.voiceAvailable && editor.text.trim().length > 0)
                    onClicked: studio.speaking ? studio.stopSpeech() : studio.speak(editor.text)
                }
                StudioButton {
                    text: page.copied ? "Copied" : "Copy message"
                    enabled: editor.text.length > 0
                    onClicked: { studio.copy(editor.text); page.copied = true }
                }
            }
            Copy { Layout.fillWidth: true; visible: !studio.voiceAvailable; role: "muted"; text: "An offline Windows voice is unavailable." }
        }
    }
}
