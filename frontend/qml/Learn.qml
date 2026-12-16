import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: page
    required property var shell
    function takeFocus() { heading.takeFocus() }
    readonly property var topics: ["All topics", "Greetings", "Introductions", "Politeness", "Getting help", "Everyday words"]
    readonly property var entries: {
        let version = shell.libraryVersion
        let visibleEntries = studio.library(shell.libraryTab, shell.search)
        return shell.libraryTab === "Pathways" && shell.pathway !== "All topics"
                ? visibleEntries.filter(entry => entry.category === shell.pathway) : visibleEntries
    }
    readonly property bool home: shell.libraryTab === "Discover" && shell.search.length === 0
    spacing: 17

    PageTitle {
        id: heading
        Layout.fillWidth: true
        title: "Learn ASL"
        subtitle: "Find an expression, study the sign, and practice at your pace."
    }

    Rectangle {
        Layout.fillWidth: true
        Layout.preferredHeight: 202
        visible: page.home
        radius: Theme.radius
        clip: true
        color: Theme.stage
        Image {
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width < 680 ? 220 : 390
            height: 210
            opacity: parent.width < 680 ? 0.48 : 1
            source: "art/hero.svg"
            fillMode: Image.PreserveAspectFit
        }
        ColumnLayout {
            anchors.left: parent.left
            anchors.leftMargin: 27
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(parent.width - 44, 470)
            spacing: 9
            Copy { text: "Start with a phrase"; color: "#F8F3FF"; font.pixelSize: 33; font.family: "Georgia" }
            Copy {
                Layout.fillWidth: true
                text: "Open “Hello” to start with an everyday greeting."
                color: Theme.stageText
            }
            StudioButton {
                Layout.topMargin: 6
                text: "Open Hello"
                onClicked: page.shell.openLesson("hello")
            }
        }
    }
    Input {
        id: searchBox
        objectName: "librarySearch"
        Layout.fillWidth: true
        name: "Search the lesson library"
        symbol: "art/search.svg"
        placeholderText: "Search expressions, words, or letters"
        text: page.shell.search
        onTextEdited: page.shell.search = text
        Keys.onEscapePressed: function(event) {
            clear()
            page.shell.search = ""
            event.accepted = true
        }
    }
    Flow {
        Layout.fillWidth: true
        spacing: 7
        Repeater {
            model: ["Discover", "Alphabet", "Pathways", "Saved", "History", "Revision"]
            StudioButton {
                required property string modelData
                objectName: "library-" + modelData
                text: modelData
                selected: page.shell.libraryTab === modelData
                quiet: !selected
                onClicked: {
                    page.shell.libraryTab = modelData
                    searchBox.clear()
                    page.shell.search = ""
                }
            }
        }
    }
    Flow {
        Layout.fillWidth: true
        spacing: 7
        visible: page.shell.libraryTab === "Pathways"
        Repeater {
            model: page.topics
            StudioButton {
                required property string modelData
                text: modelData
                selected: page.shell.pathway === modelData
                onClicked: page.shell.pathway = modelData
            }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        Copy {
            Layout.fillWidth: true
            text: page.shell.search ? "Search results" : ({
                Discover: "Everyday expressions", Alphabet: "ASL alphabet", Pathways: "Lessons by topic",
                Saved: "Saved lessons", History: "Recently opened", Revision: "Ready to review"
            })[page.shell.libraryTab]
            role: "section"
        }
        Copy {
            visible: page.entries.length > 0
            text: page.entries.length + (page.entries.length === 1 ? " lesson" : " lessons")
            role: "muted"
            font.pixelSize: 13
        }
    }
    GridLayout {
        Layout.fillWidth: true
        columns: width >= 850 ? 3 : width >= 510 ? 2 : 1
        columnSpacing: 11
        rowSpacing: 10
        Repeater {
            model: page.entries
            LessonTile {
                required property var modelData
                entry: modelData
                objectName: "lesson-" + entry.id
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                onClicked: page.shell.openLesson(entry.id)
            }
        }
    }
    Status {
        Layout.fillWidth: true
        visible: !page.entries.length
        title: page.shell.search ? "No matching lessons" : ({
            Saved: "No saved lessons", History: "No lessons opened yet", Revision: "No revision sessions available"
        })[page.shell.libraryTab] || "No lessons here"
        message: page.shell.search ? "Try a shorter search or choose another library view."
                 : page.shell.libraryTab === "Revision" ? (studio.revisionAvailable
                     ? "Review appointments will appear here when due."
                     : "Personalized review will appear when a revision scheduler is connected.")
                 : page.shell.libraryTab === "History" ? "Open a lesson to add it to your history."
                 : page.shell.libraryTab === "Saved" ? "Open a lesson and choose Save lesson to revisit it here."
                 : "Choose a different topic."
    }
}
