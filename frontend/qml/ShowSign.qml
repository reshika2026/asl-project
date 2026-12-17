import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: page
    required property var shell
    property var found: ({})
    property var clips: []
    property string outcome: ""
    property string subject: "an English expression"
    property bool attempted: false
    readonly property var suggestions: studio.suggestions(shell.prompt)
    function takeFocus() { heading.takeFocus() }

    function reset() {
        found = ({})
        clips = []
        outcome = ""
        attempted = false
        subject = "an English expression"
    }
    function find() {
        if (!shell.prompt.trim()) return
        attempted = true
        found = studio.lookup(shell.prompt)
        clips = found.asset && found.asset.kind ? [found.asset] : []
        subject = found.title ? "“" + found.title + "”" : "an expression in the library"
        outcome = found.title ? "" : "No matching expression in the local library. Try an available expression below."
    }
    function tryExample(name) {
        field.text = name
        shell.prompt = name
        find()
    }
    Component.onDestruction: studio.stopMic()
    spacing: 17

    PageTitle {
        id: heading
        Layout.fillWidth: true
        title: "Show a Sign"
        subtitle: "Look up a supported ASL demonstration from English text or speech."
    }
    GridLayout {
        Layout.fillWidth: true
        columns: width >= Theme.split ? 2 : 1
        columnSpacing: 19
        rowSpacing: 18
        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 4
            Layout.alignment: Qt.AlignTop
            spacing: 10
            Copy { role: "section"; text: "English input" }
            Input {
                id: field
                objectName: "expressionInput"
                Layout.fillWidth: true
                name: "English expression"
                placeholderText: "For example, Thank you"
                text: page.shell.prompt
                onTextEdited: { page.shell.prompt = text; page.reset() }
                onAccepted: page.find()
            }
            Connections {
                target: studio
                function onTranscript(text) {
                    field.text = text
                    page.shell.prompt = text
                    page.reset()
                    field.forceActiveFocus()
                }
            }
            Flow {
                Layout.fillWidth: true
                spacing: 7
                StudioButton {
                    objectName: "findExpression"
                    text: "Find demonstration"
                    primary: true
                    enabled: page.shell.prompt.trim().length > 0
                    onClicked: page.find()
                }
                StudioButton {
                    text: studio.listening ? "Stop microphone" : "Use microphone"
                    enabled: studio.micAvailable
                    onClicked: studio.toggleMic()
                }
            }
            Copy {
                Layout.fillWidth: true
                role: "muted"
                visible: text !== ""
                text: studio.micError || (studio.listening ? "Listening locally…" : studio.micAvailable ? "" : "Offline speech recognition is unavailable.")
            }
            Status {
                Layout.fillWidth: true
                visible: page.outcome.length > 0
                title: page.found.title ? page.found.title : "Lookup result"
                message: page.outcome
            }
            Copy { Layout.topMargin: 8; role: "label"; text: "Try an expression" }
            Flow {
                Layout.fillWidth: true
                spacing: 6
                Repeater {
                    model: page.suggestions
                    StudioButton {
                        required property var modelData
                        text: modelData.title
                        onClicked: page.tryExample(modelData.title)
                    }
                }
            }
            StudioButton {
                text: "Fingerspell a name"
                quiet: true
                enabled: page.shell.prompt.trim().length > 0
                onClicked: {
                    let result = studio.fingerspell(page.shell.prompt)
                    page.attempted = true
                    page.found = ({})
                    page.outcome = result.error || ""
                    page.clips = result.clips || []
                    page.subject = page.shell.prompt
                }
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 6
            Layout.alignment: Qt.AlignTop
            spacing: 10
            Copy { Layout.fillWidth: true; role: "section"; text: page.found.title || "ASL demonstration" }
            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 340
                color: Theme.stage
                visible: !page.attempted
                ColumnLayout {
                    anchors.centerIn: parent
                    width: Math.min(parent.width - 32, 360)
                    Copy {
                        Layout.fillWidth: true
                        role: "section"
                        color: "#F7F1FF"
                        horizontalAlignment: Text.AlignHCenter
                        text: "Ready for an expression"
                    }
                    Copy {
                        Layout.fillWidth: true
                        color: Theme.stageText
                        horizontalAlignment: Text.AlignHCenter
                        text: "Enter English text or choose one of the examples."
                    }
                }
            }
            Player {
                Layout.fillWidth: true
                visible: page.attempted
                clips: page.clips
                subject: page.subject
                stageHeight: Math.min(340, Math.max(220, page.shell.height - 330))
            }
            Copy {
                Layout.fillWidth: true
                visible: !!page.found.meaning
                role: "muted"
                text: page.found.meaning || ""
            }
        }
    }
}
