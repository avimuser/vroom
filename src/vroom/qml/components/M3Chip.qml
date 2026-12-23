import QtQuick

Rectangle {
    id: root
    property string text: ""
    property bool selected: false
    signal clicked()

    implicitHeight: 30
    implicitWidth: chipLabel.implicitWidth + 22
    radius: 10
    color: selected ? theme.secondaryContainer
         : chipMouse.containsMouse ? theme.surfaceContainerHigh
         : theme.surfaceContainerLow
    border.width: 1
    border.color: selected ? theme.secondary : theme.outlineVariant

    Behavior on color { ColorAnimation { duration: 140 } }

    Text {
        id: chipLabel
        anchors.centerIn: parent
        text: root.text
        font.pixelSize: 12
        font.weight: root.selected ? Font.DemiBold : Font.Normal
        color: root.selected ? theme.onSecondaryContainer : theme.onSurfaceVariant
    }

    MouseArea {
        id: chipMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.clicked()
    }
}
