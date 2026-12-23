import QtQuick
import QtQuick.Controls.Basic

Rectangle {
    id: root
    property string text: ""
    property string variant: "filled" // filled | tonal | outlined | text | danger
    property bool compact: false
    property bool active: false
    signal clicked()

    implicitHeight: compact ? 30 : 38
    implicitWidth: Math.max(compact ? 56 : 76, label.implicitWidth + (compact ? 22 : 30))
    radius: height / 2
    opacity: enabled ? 1.0 : 0.45

    color: {
        if (variant === "filled")
            return mouseArea.pressed ? Qt.darker(theme.primary, 1.12)
                 : mouseArea.containsMouse ? Qt.lighter(theme.primary, 1.06) : theme.primary
        if (variant === "danger")
            return mouseArea.pressed ? Qt.darker(theme.errorContainer, 1.1) : theme.errorContainer
        if (variant === "tonal" || active)
            return mouseArea.pressed ? Qt.darker(theme.primaryContainer, 1.08)
                 : mouseArea.containsMouse ? Qt.lighter(theme.primaryContainer, 1.06) : theme.primaryContainer
        if (variant === "outlined")
            return mouseArea.containsMouse ? theme.surfaceContainerHigh : "transparent"
        return mouseArea.containsMouse ? theme.surfaceContainerHigh : "transparent"
    }

    border.width: variant === "outlined" ? 1 : 0
    border.color: theme.outlineVariant

    Behavior on color { ColorAnimation { duration: 140 } }

    Text {
        id: label
        anchors.centerIn: parent
        text: root.text
        font.pixelSize: root.compact ? 12 : 13
        font.weight: Font.Medium
        color: {
            if (root.variant === "filled") return theme.onPrimary
            if (root.variant === "danger") return theme.onErrorContainer
            if (root.variant === "tonal" || root.active) return theme.onPrimaryContainer
            return theme.onSurface
        }
    }

    MouseArea {
        id: mouseArea
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.clicked()
    }
}
