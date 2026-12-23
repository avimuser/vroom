import QtQuick

Rectangle {
    id: root
    property int elevation: 1 // 0=low, 1=container, 2=high, 3=highest
    radius: 16
    color: elevation === 0 ? theme.surfaceContainerLow
         : elevation === 2 ? theme.surfaceContainerHigh
         : elevation === 3 ? theme.surfaceContainerHighest
         : theme.surfaceContainer
    border.width: 1
    border.color: theme.outlineVariant

    Behavior on color { ColorAnimation { duration: 180 } }
    Behavior on border.color { ColorAnimation { duration: 180 } }
}
