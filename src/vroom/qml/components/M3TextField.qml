import QtQuick
import QtQuick.Controls.Basic

TextField {
    id: root
    implicitHeight: 38
    leftPadding: 14
    rightPadding: 14
    font.pixelSize: 13
    color: theme.onSurface
    placeholderTextColor: theme.onSurfaceVariant
    selectionColor: theme.primaryContainer
    selectedTextColor: theme.onPrimaryContainer

    background: Rectangle {
        radius: 12
        color: theme.surfaceContainerHighest
        border.width: root.activeFocus ? 2 : 1
        border.color: root.activeFocus ? theme.primary : theme.outlineVariant
        Behavior on border.color { ColorAnimation { duration: 140 } }
    }
}
