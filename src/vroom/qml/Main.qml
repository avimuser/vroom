import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "components"
import "views"

ApplicationWindow {
    id: window
    visible: true
    width: 1420
    height: 880
    minimumWidth: 1040
    minimumHeight: 680
    title: "vroom — Local-First AI Notes & Todos"
    color: theme.surface

    property string activeTab: "notes" // notes | todos | settings
    property bool chatOpen: true
    property string toastMessage: ""
    property bool toastIsError: false

    Behavior on color { ColorAnimation { duration: 180 } }

    // Global Ctrl+K search shortcut
    Shortcut {
        sequence: "Ctrl+K"
        onActivated: searchOverlay.openSearch()
    }

    Connections {
        target: appController
        function onToastRequested(msg, isError) {
            window.toastMessage = msg
            window.toastIsError = isError
            toastBanner.visible = true
            toastTimer.restart()
        }
    }

    Timer {
        id: toastTimer
        interval: 3400
        onTriggered: toastBanner.visible = false
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // -------- Material 3 Navigation Rail (DankMaterialShell-inspired) --------
        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: 74
            color: theme.surfaceContainerLowest
            border.width: 0

            Behavior on color { ColorAnimation { duration: 180 } }

            ColumnLayout {
                anchors.fill: parent
                anchors.topMargin: 16
                anchors.bottomMargin: 16
                spacing: 10

                // Brand badge
                Rectangle {
                    Layout.alignment: Qt.AlignHCenter
                    width: 44; height: 44; radius: 14
                    color: theme.primaryContainer
                    Text {
                        anchors.centerIn: parent
                        text: "V"
                        font.pixelSize: 20
                        font.weight: Font.Bold
                        color: theme.onPrimaryContainer
                    }
                }

                Item { Layout.preferredHeight: 8 }

                Repeater {
                    model: [
                        { id: "notes", icon: "📝", label: "Notes" },
                        { id: "todos", icon: "✓", label: "Todos" },
                        { id: "search", icon: "⌕", label: "Search" },
                        { id: "settings", icon: "⚙", label: "Settings" }
                    ]
                    delegate: ColumnLayout {
                        Layout.alignment: Qt.AlignHCenter
                        spacing: 3
                        property bool isSel: window.activeTab === modelData.id

                        Rectangle {
                            Layout.alignment: Qt.AlignHCenter
                            width: 52; height: 34; radius: 17
                            color: isSel ? theme.secondaryContainer
                                 : navMouse.containsMouse ? theme.surfaceContainerHigh : "transparent"
                            Behavior on color { ColorAnimation { duration: 140 } }

                            Text {
                                anchors.centerIn: parent
                                text: modelData.icon
                                font.pixelSize: 16
                                color: isSel ? theme.onSecondaryContainer : theme.onSurfaceVariant
                            }
                            MouseArea {
                                id: navMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    if (modelData.id === "search") {
                                        searchOverlay.openSearch()
                                    } else {
                                        window.activeTab = modelData.id
                                    }
                                }
                            }
                        }

                        Text {
                            Layout.alignment: Qt.AlignHCenter
                            text: modelData.label
                            font.pixelSize: 11
                            font.weight: isSel ? Font.DemiBold : Font.Normal
                            color: isSel ? theme.onSurface : theme.onSurfaceVariant
                        }
                    }
                }

                Item { Layout.fillHeight: true }

                // Toggle AI Chat panel
                Rectangle {
                    Layout.alignment: Qt.AlignHCenter
                    width: 46; height: 46; radius: 14
                    color: window.chatOpen ? theme.tertiaryContainer : theme.surfaceContainerHigh
                    Behavior on color { ColorAnimation { duration: 140 } }
                    Text {
                        anchors.centerIn: parent
                        text: "✦"
                        font.pixelSize: 18
                        color: window.chatOpen ? theme.onTertiaryContainer : theme.onSurfaceVariant
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: window.chatOpen = !window.chatOpen
                    }
                    ToolTip.visible: chatTipMouse.containsMouse
                    ToolTip.text: "Toggle AI Chat Panel"
                    MouseArea {
                        id: chatTipMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        acceptedButtons: Qt.NoButton
                    }
                }

                // Quick Dark/Light mode toggle
                Rectangle {
                    Layout.alignment: Qt.AlignHCenter
                    width: 46; height: 46; radius: 14
                    color: theme.surfaceContainerHigh
                    Text {
                        anchors.centerIn: parent
                        text: theme.darkMode ? "☀" : "☾"
                        font.pixelSize: 17
                        color: theme.onSurface
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: appController.updateSettings({ dark_mode: !theme.darkMode })
                    }
                }
            }
        }

        // Subtle divider
        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: 1
            color: theme.outlineVariant
        }

        // -------- Main Content Area --------
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true

            NotesView {
                id: notesView
                anchors.fill: parent
                visible: window.activeTab === "notes"
                onJumpToTodosRequested: window.activeTab = "todos"
                onOpenSearchRequested: searchOverlay.openSearch()
            }

            TodoView {
                id: todoView
                anchors.fill: parent
                visible: window.activeTab === "todos"
                onOpenNoteRequested: function(relPath) {
                    appController.openNote(relPath, 0)
                    window.activeTab = "notes"
                }
            }

            SettingsView {
                id: settingsView
                anchors.fill: parent
                visible: window.activeTab === "settings"
            }
        }

        // -------- Toggleable Right-Side AI Chat Panel --------
        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: window.chatOpen ? 1 : 0
            visible: window.chatOpen
            color: theme.outlineVariant
        }

        ChatPanel {
            id: chatPanel
            Layout.fillHeight: true
            Layout.preferredWidth: window.chatOpen ? 390 : 0
            visible: window.chatOpen
            onOpenCitationRequested: function(relPath, lineNum) {
                window.activeTab = "notes"
                appController.openNote(relPath, lineNum)
            }
        }
    }

    // -------- Ripgrep Command Palette Search Overlay --------
    SearchOverlay {
        id: searchOverlay
        anchors.fill: parent
        onResultSelected: function(relPath, lineNum) {
            window.activeTab = "notes"
            appController.openNote(relPath, lineNum)
        }
    }

    // -------- Material 3 Snackbar / Toast --------
    Rectangle {
        id: toastBanner
        visible: false
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 22
        height: 42
        width: Math.min(parent.width - 80, toastLabel.implicitWidth + 36)
        radius: 21
        color: window.toastIsError ? theme.errorContainer : theme.inverseSurface
        z: 999

        Text {
            id: toastLabel
            anchors.centerIn: parent
            text: window.toastMessage
            font.pixelSize: 13
            font.weight: Font.Medium
            color: window.toastIsError ? theme.onErrorContainer : theme.inverseOnSurface
            elide: Text.ElideRight
            width: parent.width - 28
            horizontalAlignment: Text.AlignHCenter
        }
    }
}
