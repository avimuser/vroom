import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

Rectangle {
    id: root
    color: theme.surfaceContainerLow
    signal openCitationRequested(string relPath, int lineNum)

    Behavior on color { ColorAnimation { duration: 180 } }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 10

        // Header
        RowLayout {
            Layout.fillWidth: true
            Text {
                text: "✦ Local AI Chat"
                font.pixelSize: 16
                font.weight: Font.Bold
                color: theme.onSurface
            }
            Item { Layout.fillWidth: true }
            M3Button {
                text: "Clear"
                variant: "text"
                compact: true
                onClicked: appController.clearChat()
            }
        }

        // Scope selector
        RowLayout {
            Layout.fillWidth: true
            spacing: 6
            M3Chip {
                text: "All Notes"
                selected: appController.chatScope === "all"
                onClicked: appController.setChatScope("all")
            }
            M3Chip {
                text: "Current Project"
                selected: appController.chatScope === "project"
                onClicked: appController.setChatScope("project")
            }
            M3Chip {
                text: "Current Note"
                selected: appController.chatScope === "note"
                onClicked: appController.setChatScope("note")
            }
        }

        Text {
            Layout.fillWidth: true
            text: appController.chatStatus
            font.pixelSize: 11
            color: theme.onSurfaceVariant
            elide: Text.ElideRight
        }

        // Message stream
        ListView {
            id: chatList
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 10
            model: appController.chatMessages
            onCountChanged: Qt.callLater(positionViewAtEnd)

            delegate: ColumnLayout {
                width: chatList.width
                spacing: 6

                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: msgText.implicitHeight + 20
                    radius: 14
                    color: modelData.role === "user" ? theme.primaryContainer : theme.surfaceContainerHigh

                    Text {
                        id: msgText
                        anchors.fill: parent
                        anchors.margins: 10
                        wrapMode: Text.Wrap
                        text: modelData.content || (appController.chatStreaming ? "…" : "")
                        font.pixelSize: 13
                        color: modelData.role === "user" ? theme.onPrimaryContainer : theme.onSurface
                    }
                }

                // Clickable source citations
                Flow {
                    Layout.fillWidth: true
                    visible: modelData.citations && modelData.citations.length > 0
                    spacing: 6

                    Repeater {
                        model: modelData.citations || []
                        delegate: M3Chip {
                            text: "[" + modelData.index + "] " + modelData.title + ":L" + modelData.start_line
                            onClicked: root.openCitationRequested(modelData.rel_path, modelData.start_line)
                        }
                    }
                }
            }
        }

        // Input box
        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            M3TextField {
                id: promptInput
                Layout.fillWidth: true
                placeholderText: "Ask about your notes…"
                enabled: !appController.chatStreaming
                onAccepted: {
                    if (text.trim()) {
                        appController.sendChatMessage(text.trim())
                        text = ""
                    }
                }
            }

            M3Button {
                text: appController.chatStreaming ? "Stop" : "Send"
                variant: appController.chatStreaming ? "danger" : "filled"
                compact: true
                onClicked: {
                    if (appController.chatStreaming) {
                        appController.stopChatStream()
                    } else if (promptInput.text.trim()) {
                        appController.sendChatMessage(promptInput.text.trim())
                        promptInput.text = ""
                    }
                }
            }
        }
    }
}
