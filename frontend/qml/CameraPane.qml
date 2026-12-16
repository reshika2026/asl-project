import QtQuick
import QtQuick.Layouts
import QtMultimedia

ColumnLayout {
    id: pane
    property string mode
    property string targetId: ""
    property string lessonId: ""
    property bool analyze: true
    property bool canFinish: false
    property bool started: false
    property string problem: ""
    property int stageHeight: 340
    readonly property bool hasCamera: devices.videoInputs.length > 0
    readonly property bool active: camera.active
    spacing: 11

    function start() {
        problem = ""
        started = true
        if (analyze) studio.beginFrames(view.videoSink, mode, targetId, lessonId)
        camera.start()
        cameraTimeout.restart()
    }
    function stop(finish) {
        cameraTimeout.stop()
        if (started && analyze) studio.endFrames(finish)
        started = false
        camera.stop()
    }
    Component.onDestruction: stop(false)
    MediaDevices { id: devices }
    onHasCameraChanged: {
        if (!hasCamera && started) {
            stop(false)
            problem = "The camera was disconnected. Reconnect it and try again."
        }
    }
    Timer {
        id: cameraTimeout
        interval: 6500
        onTriggered: {
            if (pane.started && !camera.active) {
                pane.stop(false)
                pane.problem = "Camera did not start. Close any app using it and try again."
            }
        }
    }

    CaptureSession {
        camera: Camera {
            id: camera
            cameraDevice: devices.defaultVideoInput
            onErrorOccurred: function(error, errorString) {
                if (!pane.started) return
                pane.stop(false)
                pane.problem = "Camera unavailable. Check Windows camera permissions and close other camera apps."
            }
        }
        videoOutput: view
    }

    Rectangle {
        Layout.fillWidth: true
        Layout.preferredHeight: pane.stageHeight
        color: Theme.stage
        radius: Theme.radius
        clip: true
        VideoOutput {
            id: view
            anchors.fill: parent
            visible: pane.active
            transform: Scale { origin.x: view.width / 2; xScale: -1 }
        }
        ColumnLayout {
            visible: !pane.active
            anchors.centerIn: parent
            width: Math.min(340, parent.width - 32)
            spacing: 10
            Rectangle {
                Layout.alignment: Qt.AlignHCenter
                width: 49; height: 49; radius: 16; color: "#E6D9FC"
                Image { anchors.centerIn: parent; width: 24; height: 24; source: "art/camera.svg"; sourceSize: Qt.size(24, 24) }
            }
            Copy {
                Layout.fillWidth: true
                role: "section"
                horizontalAlignment: Text.AlignHCenter
                color: "#F7F1FF"
                text: pane.started ? "Starting camera…" : pane.hasCamera ? "Camera is off" : "No camera detected"
            }
            Copy {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                text: pane.hasCamera ? "Frame your signing space in good light." : "Connect a webcam to use the preview."
                color: Theme.stageText
            }
        }
        Rectangle {
            visible: pane.active
            anchors.left: parent.left
            anchors.top: parent.top
            anchors.margins: 12
            radius: 8
            width: cameraLabel.implicitWidth + 20
            height: 31
            color: Theme.stage
            Copy { id: cameraLabel; anchors.centerIn: parent; color: Theme.stageText; role: "label"; text: "Camera on" }
        }
    }
    Status { Layout.fillWidth: true; visible: pane.problem !== ""; warning: true; message: pane.problem }
    Flow {
        Layout.fillWidth: true
        spacing: 8
        StudioButton {
            objectName: "cameraToggle"
            text: pane.started ? "Stop camera" : "Start camera"
            primary: !pane.started
            enabled: (pane.hasCamera || pane.started) &&
                     !(pane.mode === "practice" && studio.cameraStatus === "Checking attempt…")
            onClicked: pane.started ? pane.stop(false) : pane.start()
        }
        StudioButton {
            objectName: "finishAttempt"
            text: "Finish attempt"
            primary: true
            visible: pane.canFinish && pane.started
            enabled: pane.active && studio.analysisReady
            onClicked: pane.stop(true)
        }
    }
}
