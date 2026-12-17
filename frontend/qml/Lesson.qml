import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: page
    required property var shell
    property bool practice: false
    readonly property var lesson: {
        let version = shell.libraryVersion
        return studio.lesson(shell.lessonId)
    }
    readonly property bool assessed: studio.practiceAvailable && !!lesson.reference
    readonly property bool development: !!lesson.asset?.developmentPreview
    readonly property bool split: width >= Theme.split
    function takeFocus() { heading.takeFocus() }
    spacing: 17

    RowLayout {
        Layout.fillWidth: true
        StudioButton {
            objectName: "backLesson"
            text: page.practice ? "Back to lesson" : "Back to library"
            symbol: "art/back.svg"
            quiet: true
            onClicked: page.shell.back()
        }
        Item { Layout.fillWidth: true }
        StudioButton {
            objectName: "saveLesson"
            visible: !page.practice && !page.development
            enabled: studio.storageAvailable
            readonly property bool saved: {
                let version = page.shell.libraryVersion
                return studio.isSaved(page.shell.lessonId)
            }
            text: saved ? "Remove from saved" : "Save lesson"
            selected: saved
            onClicked: studio.toggleSave(page.shell.lessonId)
        }
    }
    PageTitle {
        id: heading
        Layout.fillWidth: true
        title: (page.practice ? "Practice · " : "") + (page.lesson.title || "Lesson")
        subtitle: page.lesson.meaning || ""
    }
    GridLayout {
        Layout.fillWidth: true
        columns: page.split ? 2 : 1
        columnSpacing: 18
        rowSpacing: 18
        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: page.practice ? 1 : 2
            Layout.alignment: Qt.AlignTop
            spacing: 11
            Copy { role: "section"; text: page.development ? "Inspect the avatar" : page.practice ? "Reference clip" : "Watch the demonstration" }
            Player {
                Layout.fillWidth: true
                subject: "“" + (page.lesson.title || "this lesson") + "”"
                clips: page.lesson.asset && page.lesson.asset.kind ? [page.lesson.asset] : []
                stageHeight: Math.min(page.practice ? 275 : 346, Math.max(220, page.shell.height - 367))
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            Layout.alignment: Qt.AlignTop
            spacing: 11
            Copy { role: "section"; text: page.development ? "Review details" : page.practice ? "Your camera" : "Signing instructions" }
            Loader {
                Layout.fillWidth: true
                sourceComponent: page.development ? reviewDetails : page.practice ? preview : instructions
            }
        }
    }
    Loader {
        Layout.fillWidth: true
        active: page.practice
        sourceComponent: ColumnLayout {
            spacing: 8
            Copy { role: "section"; text: "Practice feedback" }
            Status {
                Layout.fillWidth: true
                title: studio.feedback.error ? "Assessment unavailable" : (studio.feedback.summary || "")
                warning: !!studio.feedback.error
                message: studio.feedback.error || (studio.feedback.summary ? "" : page.assessed
                    ? (studio.cameraStatus || "Start the camera, sign the expression, then finish the attempt.")
                    : "You can practice with the camera preview. Corrective feedback needs an assessment service and a reviewed reference.")
            }
            Repeater {
                model: studio.feedback.items || []
                Status {
                    required property var modelData
                    Layout.fillWidth: true
                    title: modelData.aspect || ""
                    message: modelData.guidance || ""
                }
            }
        }
    }
    Component {
        id: reviewDetails
        Status {
            message: "Pause and seek to inspect finger separation, palm orientation and overlap."
        }
    }
    Component {
        id: preview
        CameraPane {
            stageHeight: 275
            mode: "practice"
            targetId: page.lesson.reference || ""
            lessonId: page.shell.lessonId
            analyze: page.assessed
            canFinish: page.assessed
        }
    }
    Component {
        id: instructions
        ColumnLayout {
            spacing: 11
            Status {
                Layout.fillWidth: true
                visible: !page.lesson.instructions || page.lesson.instructions.length === 0
                message: "Reviewed signing instructions have not been added for this lesson."
            }
            Repeater {
                model: page.lesson.instructions || []
                Copy { required property string modelData; Layout.fillWidth: true; text: modelData }
            }
            Status {
                Layout.fillWidth: true
                visible: !!page.lesson.lastAttempt
                title: "Last assessed practice"
                message: page.lesson.lastAttempt?.summary || ""
            }
            StudioButton {
                objectName: "openPractice"
                Layout.alignment: Qt.AlignLeft
                primary: true
                text: "Practice with camera"
                onClicked: page.shell.go("practice")
            }
        }
    }
}
