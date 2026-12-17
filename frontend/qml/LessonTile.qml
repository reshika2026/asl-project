import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Button {
    id: tile
    required property var entry
    property bool featured: false
    readonly property bool letter: entry.kind === "Letter"
    readonly property bool monogram: featured && letter
    readonly property bool unavailable: entry.id === "please" && !studio.lesson(entry.id).asset.kind
    readonly property string title: featured && entry.id === "thank-you" ? "Thank You" : entry.title
    readonly property string caption: unavailable ? "Coming soon" : entry.category
    readonly property var expressionIcons: ({
        hello: "greeting", "thank-you": "appreciation", sorry: "apology",
        yes: "affirmative", no: "negative", please: "request"
    })
    implicitHeight: monogram ? 62 : featured ? 78 : 72
    implicitWidth: 235
    leftPadding: featured && width < 218 ? 9 : 12
    rightPadding: leftPadding
    hoverEnabled: true
    Accessible.name: title + ", " + caption
    Accessible.description: entry.prototype ? "Unreviewed prototype demonstration" : ""
    background: Rectangle {
        radius: Theme.radius
        color: tile.monogram ? (tile.down || tile.hovered ? Theme.tint : "#F4EFFC")
                             : tile.down ? Theme.tint : tile.hovered ? "#FAF7FF" : Theme.surface
        border.width: tile.activeFocus ? 2 : 1
        border.color: tile.activeFocus ? Theme.focus : tile.hovered ? Theme.action : Theme.line
    }
    contentItem: Item {
        Copy {
            visible: tile.monogram
            anchors.centerIn: parent
            text: tile.title
            font.pixelSize: 31
            font.weight: Font.DemiBold
            color: Theme.stage
        }
        Image {
            visible: tile.monogram
            anchors.verticalCenter: parent.verticalCenter
            anchors.right: parent.right
            anchors.rightMargin: 5
            source: "art/arrow.svg"
            sourceSize: Qt.size(16, 16)
        }
        RowLayout {
            visible: !tile.monogram
            anchors.fill: parent
            spacing: tile.width < 218 ? 8 : 12
            Rectangle {
                Layout.preferredWidth: tile.featured ? (tile.width >= 218 ? 48 : 38) : 42
                Layout.preferredHeight: Layout.preferredWidth
                radius: tile.featured ? 12 : 9
                clip: true
                color: tile.featured ? (tile.unavailable ? Theme.rail : Theme.tint)
                       : tile.entry.category === "Greetings" ? "#EBE0FC"
                       : tile.entry.category === "Politeness" ? "#F7E4D9"
                       : tile.entry.category === "Getting help" ? "#DFEFE4" : "#ECE8F3"
                Image {
                    visible: !tile.letter
                    anchors.centerIn: parent
                    source: tile.featured && tile.expressionIcons[tile.entry.id]
                            ? "art/" + tile.expressionIcons[tile.entry.id] + ".svg"
                            : tile.unavailable ? "art/learn.svg"
                            : tile.entry.category === "Everyday words" ? "art/word.svg" : "art/show.svg"
                    sourceSize: tile.featured ? Qt.size(23, 23) : Qt.size(21, 21)
                }
                Copy {
                    visible: tile.letter
                    anchors.centerIn: parent
                    text: tile.entry.title
                    font.pixelSize: 22
                    font.family: "Georgia"
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Copy { Layout.fillWidth: true; text: tile.title; role: "label"; font.pixelSize: tile.featured ? 17 : 16 }
                Copy {
                    Layout.fillWidth: true
                    text: tile.caption
                    role: tile.unavailable ? "label" : "muted"
                    color: tile.unavailable ? Theme.actionHover : Theme.muted
                    font.pixelSize: 13
                }
            }
            Image {
                visible: !tile.featured || tile.width >= 218
                Layout.preferredWidth: 16
                Layout.preferredHeight: 16
                source: "art/arrow.svg"
                sourceSize: Qt.size(16, 16)
            }
        }
    }
}
