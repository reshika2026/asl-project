import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: page
    required property var shell
    property bool words: false
    property bool translator: false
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
                if (event.committed.startsWith(page.snapshot)) {
                    var delta = event.committed.slice(page.snapshot.length)
                    if (delta.length > 0) {
                        page.shell.messageDraft = page.shell.messageDraft + delta
                    }
                }
                page.snapshot = event.committed
            }
            page.partial = event.partial ?? page.partial
            if (event.suggestions && event.suggestions.length > 0 && page.shell.messageDraft.trim().length > 0) {
                page.suggestions = studio.suggestWords(page.shell.messageDraft)
            } else if (page.shell.messageDraft.trim().length === 0) {
                page.suggestions = []
            }
        }
    }

    PageTitle {
        id: heading
        Layout.fillWidth: true
        title: page.words ? "Word Mode" : page.translator ? "Word Translator" : "Letter Recognition"
        subtitle: page.words ? "Fingerspell a message, review the text, and speak when ready."
                             : page.translator ? "Sign full ASL words in front of the camera to translate and speak them."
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
                mode: page.words ? "words" : page.translator ? "word_translator" : "letters"
                analyze: page.words ? studio.wordAvailable : page.translator ? studio.wordTranslatorAvailable : studio.letterAvailable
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
                      : page.translator ? "Perform each full-word sign clearly inside the camera frame."
                      : "Hold a single handshape in good light. The static baseline covers A–I and K–Y."
            }
        }
    }

    Component {
        id: letters
        ColumnLayout {
            spacing: 10
            readonly property bool modeReady: page.translator ? studio.wordTranslatorAvailable : studio.letterAvailable
            Copy { role: "section"; text: page.translator ? "Translated word" : "Recognized letter" }
            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 182
                color: Theme.rail
                Copy {
                    anchors.centerIn: parent
                    text: studio.letter || "—"
                    Accessible.name: studio.letter ? (page.translator ? "Translated word " : "Recognized letter ") + studio.letter : "None"
                    font.family: "Georgia"
                    font.pixelSize: page.translator && studio.letter.length > 3 ? 52 : 91
                }
            }
            Status {
                Layout.fillWidth: true
                title: !modeReady ? (page.translator ? "Word Translator unavailable" : "Recognition unavailable")
                    : page.cameraStarted ? (studio.cameraStatus || "Starting camera…") : "Waiting for camera"
                message: !modeReady ? (page.translator ? "Train models/model_d.pt on word clips to enable Word Translator."
                                                       : "Install the project’s baseline recognition dependencies to enable static letters.")
                    : (page.translator ? "Trained isolated-word signs are recognized from 30-frame motion clips."
                                       : "Movement-based letters J and Z require a dynamic recognizer.")
            }
            Flow {
                Layout.fillWidth: true
                spacing: 8
                StudioButton {
                    text: studio.speaking ? "Stop speech" : (page.translator ? "Speak word" : "Speak letter")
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
                    ? (page.partial ? "Signing letter: " + page.partial
                       : "Sign letters to form words directly below.")
                    : "You can still type, edit, copy, and speak a message."
            }
            Flow {
                Layout.fillWidth: true
                spacing: 6
                visible: page.suggestions.length > 0
                Repeater {
                    model: page.suggestions
                    StudioButton {
                        required property string modelData
                        text: "Use “" + modelData + "”"
                        onClicked: {
                            editor.replaceLastWord(modelData)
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
                    placeholderText: "Sign letters or type your message here"
                    padding: 14
                    font.family: Theme.family
                    font.pixelSize: 17
                    color: Theme.ink
                    placeholderTextColor: Theme.muted
                    wrapMode: TextEdit.WordWrap
                    selectByMouse: true
                    text: page.shell.messageDraft
                    Component.onCompleted: text = page.shell.messageDraft
                    Connections {
                        target: page.shell
                        function onMessageDraftChanged() {
                            if (editor.text !== page.shell.messageDraft) {
                                editor.text = page.shell.messageDraft
                                editor.cursorPosition = editor.length
                            }
                        }
                    }
                    onTextChanged: {
                        if (page.shell.messageDraft !== text) {
                            page.shell.messageDraft = text
                        }
                        page.copied = false
                        page.suggestions = studio.suggestWords(text)
                    }
                    KeyNavigation.tab: speakButton
                    function replaceLastWord(value) {
                        var updated = /\S+$/.test(text) ? text.replace(/\S+$/, value) : (text + value)
                        text = updated + " "
                        cursorPosition = length
                        forceActiveFocus()
                    }
                    function addSpace() {
                        if (text.length > 0 && !/\s$/.test(text)) {
                            text = text + " "
                        }
                        cursorPosition = length
                    }
                    function backspaceChar() {
                        if (text.length > 0) {
                            text = text.slice(0, text.length - 1)
                        }
                        cursorPosition = length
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
                    objectName: "wordSpace"
                    text: "Space"
                    enabled: editor.text.length > 0 && !/\s$/.test(editor.text)
                    onClicked: editor.addSpace()
                }
                StudioButton {
                    objectName: "wordBackspace"
                    text: "Backspace"
                    enabled: editor.text.length > 0
                    onClicked: editor.backspaceChar()
                }
                StudioButton {
                    objectName: "wordClear"
                    text: "Clear"
                    enabled: editor.text.length > 0
                    onClicked: {
                        editor.text = ""
                        page.suggestions = []
                    }
                }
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
