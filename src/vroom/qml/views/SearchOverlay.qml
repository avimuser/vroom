import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

Item {
    id: root
    visible: false
    z: 500
    signal resultSelected(string relPath, int lineNum)

    function openSearch() {
        visible = true
        searchInput.forceActiveFocus()
        searchInput.selectAll()
    }

    function closeSearch() {
        visible = false
    }

    function escapeHtml(str) {
        return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    }

    function highlightSnippet(lineText, mStart, mEnd) {
        if (mEnd <= mStart || mStart < 0 || mEnd > lineText.length) {
            return escapeHtml(lineText)
        }
        var pre = escapeHtml(lineText.substring(0, mStart))
        var hit = escapeHtml(lineText.substring(mStart, mEnd))
        var post = escapeHtml(lineText.substring(mEnd))
        return pre + "<span style='background-color:" + theme.primaryContainer + ";color:" + theme.onPrimaryContainer + ";font-weight:bold;'>" + hit + "</span>" + post
    }

    // Scrim backdrop
    Rectangle {
        anchors.fill: parent
        color: theme.scrim
        opacity: 0.52
        MouseArea {
            anchors.fill: parent
            onClicked: root.closeSearch()
        }
    }

    M3Card {
        elevation: 3
        width: Math.min(720, parent.width - 80)
        height: Math.min(540, parent.height - 120)
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: parent.top
        anchors.topMargin: 64

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 18
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                M3TextField {
                    id: searchInput
                    Layout.fillWidth: true
                    placeholderText: "Search all notes with ripgrep (rg)…"
                    onTextChanged: appController.runGlobalSearch(text)
                    Keys.onEscapePressed: root.closeSearch()
                    Keys.onReturnPressed: {
                        if (appController.searchResults.length > 0) {
                            var first = appController.searchResults[0]
                            root.resultSelected(first.rel_path, first.line_number)
                            root.closeSearch()
                        }
                    }
                }
                M3Button {
                    text: "Esc"
                    variant: "text"
                    compact: true
                    onClicked: root.closeSearch()
                }
            }

            Text {
                text: searchInput.text.trim() === ""
                      ? "Type to search across every Markdown file in your vault."
                      : (appController.searchResults.length + " match(es) via ripgrep")
                font.pixelSize: 12
                color: theme.onSurfaceVariant
            }

            ListView {
                id: resultsList
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 6
                model: appController.searchResults

                delegate: Rectangle {
                    width: resultsList.width
                    height: 62
                    radius: 12
                    color: resMouse.containsMouse ? theme.surfaceContainerHigh : theme.surfaceContainerLow

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 10
                        spacing: 3

                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                text: (modelData.project ? modelData.project + " / " : "") + modelData.title
                                font.pixelSize: 13
                                font.weight: Font.DemiBold
                                color: theme.primary
                            }
                            Item { Layout.fillWidth: true }
                            Text {
                                text: "Line " + modelData.line_number
                                font.pixelSize: 11
                                color: theme.onSurfaceVariant
                            }
                        }

                        Text {
                            Layout.fillWidth: true
                            textFormat: Text.RichText
                            text: root.highlightSnippet(modelData.line_text, modelData.match_start, modelData.match_end)
                            elide: Text.ElideRight
                            font.pixelSize: 12
                            color: theme.onSurface
                        }
                    }

                    MouseArea {
                        id: resMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            root.resultSelected(modelData.rel_path, modelData.line_number)
                            root.closeSearch()
                        }
                    }
                }
            }
        }
    }
}
