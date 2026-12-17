import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window
    objectName: "signroom"
    width: 1320
    height: 870
    minimumWidth: 780
    minimumHeight: 620
    visible: true
    title: "SignaLingua · ASL studio"
    color: Theme.paper

    property string route: "welcome"
    readonly property bool inWorkspace: route !== "welcome" && route !== "account"
    property string libraryTab: "Discover"
    property string search: ""
    property string pathway: "All topics"
    property string lessonId: ""
    property string prompt: ""
    property string messageDraft: ""
    property int libraryVersion: 0

    onActiveFocusItemChanged: {
        if (inWorkspace)
            Qt.callLater(revealWorkspaceFocus)
    }
    function revealWorkspaceFocus() {
        const flick = viewport.contentItem
        const item = activeFocusItem
        if (!item || !flick || !flick.contentItem)
            return
        const name = item.objectName
        if (!name.startsWith("player") &&
                !(route === "learn" && (name.startsWith("lesson-") || name.startsWith("library"))))
            return
        const top = item.mapToItem(flick.contentItem, 0, 0).y
        const bottom = top + item.height
        if (top < flick.contentY)
            flick.contentY = Math.max(0, top - 8)
        else if (bottom > flick.contentY + viewport.availableHeight)
            flick.contentY = Math.min(Math.max(0, flick.contentHeight - viewport.availableHeight),
                                      bottom - viewport.availableHeight + 8)
    }

    function go(next) {
        if (route === next || (!studio.accountName && next !== "welcome" && next !== "account"))
            return
        studio.stopSpeech()
        studio.stopMic()
        route = next
        viewport.contentItem.contentY = 0
        Qt.callLater(focusPage)
    }
    function focusPage() {
        if (screen.item)
            screen.item.takeFocus()
    }
    function openLesson(id) {
        lessonId = id
        studio.visit(id)
        go("lesson")
    }
    function back() {
        if (route === "practice")
            go("lesson")
        else if (route === "lesson")
            go("learn")
    }

    Connections {
        target: studio
        function onLibraryChanged() { window.libraryVersion++ }
    }
    Shortcut { sequence: "Esc"; enabled: window.route === "lesson" || window.route === "practice"; onActivated: window.back() }
    Shortcut { sequence: "Ctrl+1"; enabled: window.inWorkspace; onActivated: window.go("learn") }
    Shortcut { sequence: "Ctrl+2"; enabled: window.inWorkspace; onActivated: window.go("show") }
    Shortcut { sequence: "Ctrl+3"; enabled: window.inWorkspace; onActivated: window.go("letters") }
    Shortcut { sequence: "Ctrl+4"; enabled: window.inWorkspace; onActivated: window.go("words") }
    Shortcut { sequence: "Ctrl+5"; enabled: window.inWorkspace; onActivated: window.go("word_translator") }
    Shortcut {
        sequence: "F6"
        enabled: window.inWorkspace
        onActivated: {
            if (window.route === "settings") settings.forceActiveFocus()
            else {
                let active = window.route === "show" ? 1 : window.route === "letters" ? 2 : window.route === "words" ? 3 : window.route === "word_translator" ? 4 : 0
                navRepeater.itemAt(active).forceActiveFocus()
            }
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
            visible: window.inWorkspace
            Layout.fillHeight: true
            Layout.preferredWidth: window.width < 1000 ? 192 : 216
            color: Theme.rail
            Rectangle { width: 1; height: parent.height; anchors.right: parent.right; color: Theme.line }
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 16
                spacing: 5
                RowLayout {
                    Layout.fillWidth: true
                    Layout.topMargin: 10
                    Layout.bottomMargin: 18
                    Layout.leftMargin: 5
                    spacing: 10
                    Image {
                        Layout.preferredWidth: 40
                        Layout.preferredHeight: 40
                        source: "art/signal.svg"
                    }
                    ColumnLayout {
                        spacing: 0
                        Copy { text: "SignaLingua"; font.pixelSize: 19; font.weight: Font.Bold }
                        Copy { text: "ASL studio"; role: "muted"; font.pixelSize: 12 }
                    }
                }
                Rectangle {
                    Layout.fillWidth: true
                    Layout.bottomMargin: 10
                    Layout.leftMargin: 5
                    Layout.rightMargin: 5
                    implicitHeight: 1
                    color: Theme.line
                }
                Repeater {
                    id: navRepeater
                    model: [
                        {name: "Learn", route: "learn", icon: "learn"},
                        {name: "Show a Sign", route: "show", icon: "show"},
                        {name: "Letter Recognition", route: "letters", icon: "letter"},
                        {name: "Word Mode", route: "words", icon: "word"},
                        {name: "Word Translator", route: "word_translator", icon: "show"}
                    ]
                    StudioButton {
                        required property var modelData
                        objectName: "nav-" + modelData.route
                        Layout.fillWidth: true
                        quiet: true
                        navItem: true
                        alignLeft: true
                        leftPadding: 13
                        rightPadding: 5
                        labelColor: selected ? Theme.actionHover : Theme.ink
                        text: modelData.name
                        symbol: "art/" + modelData.icon + ".svg"
                        selected: window.route === modelData.route ||
                                  (modelData.route === "learn" && ["lesson", "practice"].includes(window.route))
                        onClicked: window.go(modelData.route)
                    }
                }
                Item { Layout.fillHeight: true }
                StudioButton {
                    id: settings
                    objectName: "nav-settings"
                    Layout.fillWidth: true
                    quiet: true
                    navItem: true
                    alignLeft: true
                    leftPadding: 13
                    labelColor: selected ? Theme.actionHover : Theme.ink
                    text: "Settings"
                    symbol: "art/settings.svg"
                    selected: window.route === "settings"
                    onClicked: window.go("settings")
                }
                Rectangle { Layout.fillWidth: true; Layout.topMargin: 10; height: 1; color: Theme.line }
                RowLayout {
                    Layout.topMargin: 8
                    Layout.bottomMargin: 4
                    Layout.leftMargin: 10
                    spacing: 8
                    Rectangle { width: 7; height: 7; radius: 4; color: Theme.success }
                    Copy { text: "Offline workspace"; role: "label"; color: Theme.success }
                }
            }
        }

        ScrollView {
            id: viewport
            objectName: "viewport"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            Item {
                width: viewport.availableWidth
                implicitHeight: content.implicitHeight + 2 * content.anchors.topMargin
                ColumnLayout {
                    id: content
                    anchors.top: parent.top
                    anchors.topMargin: window.width < 1000 ? 23 : Theme.gutter
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: Math.min(1232, parent.width - 2 * anchors.topMargin)
                    spacing: 14
                    Status {
                        Layout.fillWidth: true
                        visible: studio.notice.length > 0
                        message: studio.notice
                        warning: true
                    }
                    Loader {
                        id: screen
                        Layout.fillWidth: true
                        sourceComponent: ({
                            welcome: welcomeScreen, account: accountScreen,
                            learn: libraryScreen, lesson: lessonScreen, practice: practiceScreen,
                            show: showScreen, letters: letterScreen, words: wordScreen,
                            word_translator: wordTranslatorScreen, settings: settingsScreen
                        })[window.route]
                        onLoaded: {
                            if (!studio.reducedMotion) {
                                opacity = 0
                                reveal.restart()
                            } else {
                                reveal.stop()
                                opacity = 1
                            }
                        }
                        NumberAnimation on opacity { id: reveal; from: 0; to: 1; duration: Theme.fade; running: false }
                    }
                }
            }
        }
    }

    Component { id: libraryScreen; Learn { shell: window } }
    Component { id: lessonScreen; Lesson { shell: window } }
    Component { id: practiceScreen; Lesson { shell: window; practice: true } }
    Component { id: showScreen; ShowSign { shell: window } }
    Component { id: letterScreen; Recognition { shell: window } }
    Component { id: wordScreen; Recognition { shell: window; words: true } }
    Component { id: wordTranslatorScreen; Recognition { shell: window; translator: true } }
    Component {
        id: settingsScreen
        Settings {
            onSignedOut: {
                window.go("welcome")
                window.libraryTab = "Discover"
                window.search = ""
                window.pathway = "All topics"
                window.lessonId = ""
                window.prompt = ""
                window.messageDraft = ""
            }
        }
    }
    Component { id: welcomeScreen; Welcome { shell: window } }
    Component { id: accountScreen; AccountPage { shell: window } }
    Component.onCompleted: {
        if (studio.accountName)
            go("learn")
        else
            Qt.callLater(focusPage)
    }
}
