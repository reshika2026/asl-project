import QtQuick
import QtQuick.Controls

Label {
    property string role: "body"
    color: role === "muted" ? Theme.muted : Theme.ink
    font.family: Theme.family
    font.pixelSize: role === "title" ? 42 : role === "section" ? 23 : role === "label" ? 13 : 15
    font.weight: role === "title" || role === "section" || role === "label" ? Font.DemiBold : Font.Normal
    wrapMode: Text.Wrap
}
