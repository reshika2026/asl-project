import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window
    objectName: "avatarPreview"
    visible: true
    width: 980
    height: 730
    minimumWidth: 440
    minimumHeight: 370
    title: "SignaLingua · Avatar preview"
    color: Theme.paper

    onActiveFocusItemChanged: {
        if (!activeFocusItem || !viewport.contentItem || viewport.contentHeight <= viewport.availableHeight)
            return
        Qt.callLater(revealFocus)
    }
    function revealFocus() {
        if (!activeFocusItem || !viewport.contentItem)
            return
        const flick = viewport.contentItem
        const focused = activeFocusItem.mapToItem(contents, 0, 0)
        const y = focused.y + layout.anchors.topMargin
        if (y < 0 || y > viewport.contentHeight)
            return
        if (y < flick.contentY)
            flick.contentY = y
        else if (y + activeFocusItem.height > flick.contentY + viewport.availableHeight)
            flick.contentY = Math.min(viewport.contentHeight - viewport.availableHeight,
                                      y + activeFocusItem.height - viewport.availableHeight)
    }

    ScrollView {
        id: viewport
        objectName: "avatarScroll"
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        contentHeight: contents.height
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

        Item {
            id: contents
            width: viewport.availableWidth
            height: Math.max(window.height, layout.implicitHeight + 2*layout.anchors.topMargin)
            ColumnLayout {
                id: layout
                anchors.fill: parent
                anchors.margins: window.width < 620 ? 14 : 22
                spacing: window.height < 540 ? 7 : 11

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3
                    Copy {
                        role: "title"
                        text: "Avatar preview"
                        font.pixelSize: window.height < 540 ? 25 : 32
                        Accessible.role: Accessible.Heading
                    }
                    Copy {
                        role: "muted"
                        text: inspector.clip.technical ? "Development · Non-ASL articulation"
                                                       : "Development · Avatar and motion inspection"
                    }
                }

                Flow {
                    id: options
                    Layout.fillWidth: true
                    spacing: 8
                    visible: studio.tests.length > 0
                    StudioCombo {
                        id: test
                        objectName: "avatarTest"
                        width: Math.min(241, options.width)
                        textRole: "title"
                        model: studio.tests
                        Accessible.name: "Articulation test"
                    }
                    StudioCombo {
                        id: view
                        objectName: "avatarView"
                        width: 143
                        model: ["Full avatar", "Left hand", "Right hand"]
                        enabled: !!inspector.clip.hasHandViews
                        Accessible.name: "Inspection view"
                    }
                    StudioButton {
                        objectName: "avatarNeutral"
                        text: "Neutral pose"
                        onClicked: {
                            inspector.pause()
                            view.currentIndex = 0
                            test.currentIndex = studio.tests.length - 1
                        }
                    }
                }

                Player {
                    id: inspector
                    objectName: "avatarInspector"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: studio.tests.length > 0
                    flexibleStage: true
                    stageHeight: 145
                    inspection: true
                    inspectionView: ["full", "left", "right"][view.currentIndex] || "full"
                    clips: test.currentIndex >= 0 && test.currentIndex < studio.tests.length
                        ? [studio.tests[test.currentIndex].clip] : []
                }

                Copy {
                    id: note
                    objectName: "avatarGeometry"
                    Layout.fillWidth: true
                    visible: studio.tests.length > 0
                    role: "muted"
                    font.pixelSize: 13
                    readonly property var issues: inspector.clip.geometry?.[String(inspector.currentFrame + 1)] || []
                    text: inspector.trackingGap ? "Tracking gap · Source landmarks are incomplete."
                        : issues.length ? "Geometry review · " + issues.join(" · ")
                        : "No geometry flags for this frame"
                    maximumLineCount: 1
                    wrapMode: Text.NoWrap
                    elide: Text.ElideRight
                    activeFocusOnTab: issues.length > 0
                    Accessible.description: text
                    ToolTip.visible: (hover.hovered || activeFocus) && issues.length > 0
                    ToolTip.text: text
                    HoverHandler { id: hover }
                }

                Item {
                    id: preparationStage
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.minimumHeight: 120
                    visible: studio.tests.length === 0
                    readonly property bool hasPoster: studio.poster.toString().length > 0

                    Image {
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.bottom: preparationStage.hasPoster ? preparation.top : parent.bottom
                        anchors.bottomMargin: preparationStage.hasPoster ? 10 : 0
                        source: studio.poster.toString() || studio.image
                        asynchronous: true
                        retainWhileLoading: true
                        cache: false
                        fillMode: Image.PreserveAspectFit
                    }
                    ColumnLayout {
                        id: preparation
                        anchors.horizontalCenter: parent.horizontalCenter
                        anchors.verticalCenter: preparationStage.hasPoster ? undefined : parent.verticalCenter
                        anchors.bottom: preparationStage.hasPoster ? parent.bottom : undefined
                        width: Math.min(parent.width - 24, 420)
                        spacing: 8
                        visible: studio.busy || studio.error.length > 0
                        Status {
                            objectName: "previewLoadStatus"
                            Layout.fillWidth: true
                            warning: studio.error.length > 0
                            title: warning ? "Preview could not open" : studio.phase
                            message: warning ? studio.error
                                : studio.total > 0 ? qsTr("%1 of %2 frames").arg(studio.completed).arg(studio.total) : ""
                        }
                        ProgressBar {
                            objectName: "previewProgress"
                            Layout.fillWidth: true
                            visible: studio.busy
                            from: 0
                            to: Math.max(1, studio.total)
                            value: studio.completed
                            indeterminate: studio.total === 0
                            Accessible.name: "Preview preparation progress"
                        }
                    }
                }
            }
        }
    }
}
