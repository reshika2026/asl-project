import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: page
    required property var shell
    readonly property var tabs: ["Discover", "Alphabet", "Pathways", "Saved", "History"]
    readonly property var topics: ["All topics", "Greetings", "Introductions", "Politeness", "Getting help", "Everyday words"]
    readonly property bool home: shell.libraryTab === "Discover" && shell.search.length === 0
    readonly property var entries: {
        let version = shell.libraryVersion
        const results = studio.library(shell.libraryTab, shell.search)
        return shell.libraryTab === "Pathways" && shell.pathway !== "All topics"
                ? results.filter(entry => entry.category === shell.pathway) : results
    }
    property int localHour: new Date().getHours()

    function takeFocus() { heading.forceActiveFocus(Qt.OtherFocusReason) }
    function selectTab(tab) {
        shell.search = ""
        shell.libraryTab = tab
    }
    function viewAll(tab) {
        if (tab === "Pathways")
            shell.pathway = "All topics"
        selectTab(tab)
        tabButtons.itemAt(tabs.indexOf(tab)).forceActiveFocus(Qt.OtherFocusReason)
    }
    function featured(tab, ids) {
        const catalogue = studio.library(tab, "")
        return ids.map(id => catalogue.find(entry => entry.id === id)).filter(entry => !!entry)
                  .map(entry => tab === "Alphabet" ? Object.assign({}, entry, {
                      prototype: !!studio.lesson(entry.id).asset.unreviewedPrototype
                  }) : entry)
    }

    spacing: 14
    Timer {
        interval: 60000
        running: true
        repeat: true
        onTriggered: page.localHour = new Date().getHours()
    }

    Rectangle {
        Layout.fillWidth: true
        implicitHeight: intro.implicitHeight + 2 * intro.anchors.margins
        radius: page.home ? 20 : Theme.radius
        color: page.home ? Theme.stage : Theme.tint
        clip: true

        Image {
            id: heroArt
            visible: page.home && page.width >= 750
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            width: Math.min(340, parent.width * 0.34)
            source: "art/learn-hero.svg"
            fillMode: Image.PreserveAspectFit
        }
        ColumnLayout {
            id: intro
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: heroArt.visible ? heroArt.left : parent.right
            anchors.margins: page.home ? 25 : 20
            spacing: 5

            Copy {
                id: heading
                objectName: "pageHeading"
                Layout.fillWidth: true
                role: "title"
                font.pixelSize: page.home ? (page.width >= 800 ? 39 : 32) : 30
                color: page.home ? Theme.surface : Theme.ink
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                Accessible.role: Accessible.Heading
                text: {
                    const greeting = page.localHour < 12 ? "Good morning"
                                   : page.localHour < 18 ? "Good afternoon" : "Good evening"
                    const name = studio.accountName.trim()
                    return name ? greeting + ", " + name + "." : greeting + "."
                }
            }
            Copy {
                Layout.fillWidth: true
                role: "muted"
                color: page.home ? Theme.stageText : Theme.muted
                text: "Keep building your ASL skills, one sign at a time."
            }
            StudioButton {
                objectName: "libraryStartHello"
                visible: page.home
                Layout.topMargin: 10
                quiet: true
                selected: true
                focusColor: Theme.surface
                text: "Start with Hello"
                symbol: "art/play.svg"
                onClicked: page.shell.openLesson("hello")
            }
        }
    }
    Input {
        id: searchBox
        objectName: "librarySearch"
        Layout.fillWidth: true
        Layout.preferredHeight: 52
        name: page.shell.libraryTab === "Discover" ? "Search the lesson catalogue" : "Search " + page.shell.libraryTab
        symbol: "art/search.svg"
        placeholderText: page.shell.libraryTab === "Discover" ? "Search for a sign, word, or letter" : name
        clearable: true
        text: page.shell.search
        onTextEdited: page.shell.search = text
        onClearRequested: page.shell.search = ""
        Keys.onEscapePressed: function(event) {
            page.shell.search = ""
            event.accepted = true
        }
    }
    Flow {
        Layout.fillWidth: true
        spacing: 6
        Repeater {
            id: tabButtons
            model: page.tabs
            StudioButton {
                required property string modelData
                objectName: "library-" + modelData
                text: modelData
                selected: page.shell.libraryTab === modelData
                quiet: !selected
                onClicked: page.selectTab(modelData)
            }
        }
    }
    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.line }

    FeaturedSection {
        visible: page.home
        Layout.fillWidth: true
        title: "Everyday expressions"
        destination: "Pathways"
        lessons: page.home ? page.featured("Discover", ["hello", "thank-you", "sorry", "yes", "no", "please"]) : []
    }
    FeaturedSection {
        visible: page.home
        Layout.fillWidth: true
        title: "Alphabet"
        destination: "Alphabet"
        lessons: page.home ? page.featured("Alphabet", ["letter-a", "letter-b", "letter-c", "letter-d", "letter-e", "letter-f"]) : []
    }

    component FeaturedSection: ColumnLayout {
        id: section
        required property string title
        required property string destination
        required property var lessons
        readonly property bool hasPrototypes: lessons.some(entry => entry.prototype)
        spacing: 8

        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                spacing: 0
                Copy {
                    role: "section"
                    Accessible.role: Accessible.Heading
                    text: section.title
                }
                Copy {
                    visible: section.hasPrototypes
                    role: "muted"
                    font.pixelSize: 13
                    text: "Includes prototype demonstrations"
                }
            }
            Item { Layout.fillWidth: true }
            StudioButton {
                objectName: "libraryViewAll-" + section.destination
                Layout.alignment: Qt.AlignTop
                quiet: true
                text: "View all"
                symbol: "art/arrow.svg"
                symbolAfter: true
                labelColor: Theme.actionHover
                Accessible.name: "View all " + section.title.toLowerCase()
                onClicked: page.viewAll(section.destination)
            }
        }
        GridLayout {
            objectName: "featured-" + section.destination
            Layout.fillWidth: true
            columns: 3
            columnSpacing: 12
            rowSpacing: 8
            Repeater {
                model: section.lessons
                LessonTile {
                    required property var modelData
                    entry: modelData
                    featured: true
                    objectName: "lesson-" + entry.id
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    onClicked: page.shell.openLesson(entry.id)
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
                objectName: "libraryTopic-" + modelData
                text: modelData
                selected: page.shell.pathway === modelData
                onClicked: page.shell.pathway = modelData
            }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        visible: !page.home
        Copy {
            Layout.fillWidth: true
            text: page.shell.search ? "Search results" : ({
                Alphabet: "ASL alphabet", Pathways: "Lessons by topic",
                Saved: "Saved lessons", History: "Recently opened", Revision: "Ready to review"
            })[page.shell.libraryTab] || "Lessons"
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
        visible: !page.home
        Layout.fillWidth: true
        columns: width >= 850 ? 3 : width >= 510 ? 2 : 1
        columnSpacing: 12
        rowSpacing: 10
        Repeater {
            model: page.home ? [] : page.entries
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
        visible: !page.home && !page.entries.length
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
