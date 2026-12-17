import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtMultimedia

ColumnLayout {
    id: player
    property var clips: []
    property string subject: "Demonstration"
    property int stageHeight: 315
    property bool flexibleStage: false
    property bool inspection: false
    property string inspectionView: "full"
    property int clipIndex: 0
    readonly property var clip: clips[clipIndex] || ({})
    readonly property bool isFrames: clip.kind === "frames"
    readonly property bool isVideo: clip.kind === "video"
    readonly property int currentFrame: isFrames
        ? Math.min(clip.frames.length - 1, Math.floor(framePosition * clip.fps / 1000 + 1e-7)) : 0
    readonly property bool trackingGap: !!clip.gapFrames && clip.gapFrames.includes(currentFrame + 1)
    readonly property bool failed: (isVideo && media.error !== MediaPlayer.NoError) ||
                                   (isFrames && frame.status === Image.Error)
    readonly property bool loading: (isVideo && media.mediaStatus === MediaPlayer.LoadingMedia) ||
                                    (isFrames && frame.status === Image.Loading && !runningFrames)
    readonly property bool ready: (isVideo || isFrames) && !failed && !loading
    readonly property bool playing: isFrames ? runningFrames : media.playbackState === MediaPlayer.PlayingState
    readonly property real duration: isFrames ? clip.frames.length * 1000 / clip.fps : media.duration
    readonly property real position: isFrames ? framePosition : media.position
    readonly property bool seekable: ready && duration > 0 && (isFrames || media.seekable)
    readonly property bool multiFrame: isFrames && clip.frames.length > 1
    property real framePosition: 0
    property real lastTick: 0
    property bool runningFrames: false
    property bool resumeNext: false
    property real rate: 1
    spacing: 11

    onClipsChanged: {
        resumeNext = false
        media.stop()
        runningFrames = false
        clipIndex = 0
        framePosition = 0
    }

    function time(ms) {
        if (isFrames && clip.fps > 1 && duration < 2000)
            return (Math.max(0, ms) / 1000).toFixed(2) + " s"
        let seconds = Math.floor(Math.max(0, ms) / 1000)
        return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0")
    }
    function advance() {
        runningFrames = false
        if (clipIndex + 1 < clips.length) {
            resumeNext = true
            framePosition = 0
            clipIndex++
            Qt.callLater(continueWhenReady)
        }
    }
    function continueWhenReady() {
        if (resumeNext && ready) {
            resumeNext = false
            play()
        }
    }
    onReadyChanged: continueWhenReady()
    function play() {
        if (!ready || (isFrames && !multiFrame)) return
        if (isFrames) {
            if (framePosition >= duration) framePosition = 0
            lastTick = Date.now()
            runningFrames = true
        } else {
            if (media.mediaStatus === MediaPlayer.EndOfMedia) media.position = 0
            media.play()
        }
    }
    function step(delta) {
        if (!isFrames || !ready) return
        pause()
        const n = Math.max(0, Math.min(clip.frames.length - 1, currentFrame + delta))
        framePosition = n * 1000 / clip.fps
    }
    function pause() {
        resumeNext = false
        runningFrames = false
        media.pause()
    }
    function replay() {
        pause()
        if (clipIndex !== 0) {
            resumeNext = true
            framePosition = 0
            clipIndex = 0
            Qt.callLater(continueWhenReady)
        } else {
            if (isFrames) {
                framePosition = 0
                resumeNext = true
                Qt.callLater(continueWhenReady)
            } else {
                media.stop()
                play()
            }
        }
    }

    Timer {
        interval: 16
        repeat: true
        running: player.runningFrames
        onTriggered: {
            let now = Date.now()
            player.framePosition = Math.min(player.duration, player.framePosition + (now - player.lastTick) * player.rate)
            player.lastTick = now
            if (player.framePosition >= player.duration) player.advance()
        }
    }

    Status {
        Layout.fillWidth: true
        visible: !player.inspection && !!player.clip.developmentPreview
        title: player.clip.technical ? "Technical articulation preview · Non-ASL" : "Unreviewed motion preview"
        message: player.clip.technical ? "For inspecting the avatar rig." : "Check tracking, handshape, and timing against the authorized reference."
    }

    Status {
        objectName: "prototypeReviewStatus"
        Layout.fillWidth: true
        visible: !!player.clip.unreviewedPrototype
        warning: !!player.clip.qcHold
        title: warning ? "QC hold · Unreviewed prototype" : "Unreviewed prototype"
        message: warning ? (player.clip.qcWarning || "This handshape needs further correction.") : ""
    }

    Rectangle {
        objectName: "playerStage"
        Layout.fillWidth: true
        Layout.fillHeight: player.flexibleStage
        Layout.minimumHeight: player.flexibleStage ? 135 : player.stageHeight
        Layout.preferredHeight: player.stageHeight
        color: player.inspection ? "#EAE7EF" : Theme.stage
        radius: Theme.radius
        clip: true

        MediaPlayer {
            id: media
            source: player.isVideo ? player.clip.url : ""
            videoOutput: video
            audioOutput: AudioOutput {}
            playbackRate: player.rate
            onMediaStatusChanged: {
                if (mediaStatus === MediaPlayer.EndOfMedia)
                    player.advance()
            }
        }
        VideoOutput { id: video; anchors.fill: parent; visible: player.isVideo && !player.failed }
        Image {
            id: frame
            anchors.fill: parent
            anchors.margins: 8
            visible: player.isFrames && !player.failed
            asynchronous: source.toString().startsWith("file:")
            retainWhileLoading: true
            cache: false
            fillMode: Image.PreserveAspectFit
            source: {
                if (!player.isFrames) return ""
                if (player.inspection && player.inspectionView !== "full" && player.clip.hasHandViews)
                    return "image://inspection/" + player.clip.key + "/" + player.inspectionView + "/" + player.currentFrame
                return player.clip.frames[player.currentFrame]
            }
            onStatusChanged: { if (status === Image.Error) player.pause() }
        }
        ColumnLayout {
            anchors.centerIn: parent
            width: Math.min(390, parent.width - 32)
            spacing: 10
            visible: player.trackingGap || player.failed || player.loading || (!player.isFrames && !player.isVideo)
            Rectangle {
                Layout.alignment: Qt.AlignHCenter
                width: 49
                height: 49
                radius: 16
                color: "#E6D9FC"
                Image {
                    anchors.centerIn: parent
                    width: 21; height: 21; sourceSize: Qt.size(21, 21)
                    source: "art/play.svg"
                }
            }
            Copy {
                objectName: "playerStatus"
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                role: "section"
                color: player.inspection ? Theme.ink : "#F7F1FF"
                text: player.trackingGap ? "Tracking gap" : player.failed ? "Clip could not play" : player.loading ? "Loading demonstration…"
                      : "Demonstration unavailable"
            }
            Copy {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                color: player.inspection ? Theme.muted : Theme.stageText
                text: player.trackingGap ? "The source pose could not be reconstructed for this frame."
                      : player.failed ? "Check that the local asset is readable and uses a compatible format."
                      : player.loading ? "" : "A reviewed teaching clip is needed for " + player.subject + "."
                visible: text !== ""
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        visible: player.isVideo || player.isFrames
        Slider {
            id: timeline
            objectName: "playerTimeline"
            Layout.fillWidth: true
            enabled: player.seekable && (!player.isFrames || player.multiFrame)
            from: 0
            to: Math.max(1, player.duration)
            value: player.position
            Accessible.name: "Demonstration timeline"
            onMoved: {
                if (player.isFrames) {
                    if (player.inspection)
                        player.pause()
                    player.framePosition = value
                } else
                    media.position = value
            }
            background: Rectangle {
                x: timeline.leftPadding
                y: timeline.topPadding + timeline.availableHeight / 2 - 2
                width: timeline.availableWidth
                height: 4
                radius: 2
                color: Theme.line
                Rectangle { width: timeline.visualPosition * parent.width; height: 4; radius: 2; color: Theme.action }
            }
            handle: Rectangle {
                x: timeline.leftPadding + timeline.visualPosition * (timeline.availableWidth - width)
                y: timeline.topPadding + timeline.availableHeight / 2 - height / 2
                width: 18; height: 18; radius: 9
                color: Theme.action
                border.width: timeline.activeFocus ? 3 : 0
                border.color: Theme.ink
            }
        }
        Copy {
            objectName: "playerTime"
            role: "muted"
            font.pixelSize: 13
            text: player.inspection && player.isFrames
                ? qsTr("Frame %1 / %2 · %3 s").arg(player.currentFrame + 1).arg(player.clip.frames.length)
                    .arg((player.currentFrame / player.clip.fps).toFixed(3))
                : player.time(player.position) + " / " + player.time(player.duration)
        }
    }

    Flow {
        Layout.fillWidth: true
        spacing: 8
        visible: player.isVideo || player.isFrames
        StudioButton {
            objectName: "playerPlay"
            text: player.playing ? "Pause" : "Play"
            primary: true
            enabled: (player.ready || player.playing) && (!player.isFrames || player.multiFrame)
            onClicked: player.playing ? player.pause() : player.play()
        }
        StudioButton {
            objectName: "playerReplay"
            text: "Replay"
            enabled: player.ready && (!player.isFrames || player.multiFrame)
            onClicked: player.replay()
        }
        StudioCombo {
            objectName: "playerSpeed"
            width: 111
            model: ["0.5× speed", "0.75× speed", "1× speed", "1.25× speed"]
            currentIndex: 2
            Accessible.name: "Playback speed"
            enabled: !player.isFrames || player.multiFrame
            onActivated: function(index) { player.rate = [0.5, 0.75, 1, 1.25][index] }
        }
        StudioButton {
            objectName: "playerPreviousFrame"
            visible: player.inspection
            enabled: player.ready && player.isFrames && player.currentFrame > 0
            text: "Previous frame"
            onClicked: player.step(-1)
        }
        StudioButton {
            objectName: "playerNextFrame"
            visible: player.inspection
            enabled: player.ready && player.multiFrame && player.currentFrame < player.clip.frames.length - 1
            text: "Next frame"
            onClicked: player.step(1)
        }
        Copy {
            visible: player.clips.length > 1
            topPadding: 11
            text: (player.clipIndex + 1) + " of " + player.clips.length + " clips"
            role: "muted"
        }
    }
}
