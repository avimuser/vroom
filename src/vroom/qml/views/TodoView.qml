import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

Item {
    id: root
    signal openNoteRequested(string relPath)

    property string filterQuery: ""
    property string filterProject: "" // "" = all, "__none__" = no project, else project name
    property string filterStatus: "all" // all | open | done

    property string editingUuid: ""

    function applyFilters() {
        appController.setTodoFilters(filterQuery, filterProject, filterStatus)
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 24
        spacing: 16

        // Header + Sync Now bar
        RowLayout {
            Layout.fillWidth: true
            spacing: 12

            ColumnLayout {
                spacing: 2
                Text {
                    text: "Todo Manager"
                    font.pixelSize: 24
                    font.weight: Font.Bold
                    color: theme.onSurface
                }
                Text {
                    text: "Unified SQLite todos • P2P Sync: " + appController.syncStatus
                    font.pixelSize: 12
                    color: theme.onSurfaceVariant
                }
            }

            Item { Layout.fillWidth: true }

            M3Button {
                text: appController.syncBusy ? "Syncing…" : "↻ Sync Now"
                variant: "tonal"
                enabled: !appController.syncBusy
                onClicked: appController.syncNow()
            }
        }

        // Quick Add Todo Card
        M3Card {
            Layout.fillWidth: true
            Layout.preferredHeight: 62
            elevation: 1

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 14
                anchors.rightMargin: 14
                spacing: 10

                M3TextField {
                    id: quickTodoInput
                    Layout.fillWidth: true
                    placeholderText: "Add a new todo…"
                    onAccepted: {
                        if (text.trim()) {
                            var proj = newTodoProjCombo.currentText === "No Project" ? "" : newTodoProjCombo.currentText
                            appController.createTodo(text.trim(), proj)
                            text = ""
                        }
                    }
                }

                ComboBox {
                    id: newTodoProjCombo
                    implicitWidth: 150
                    implicitHeight: 38
                    model: ["No Project"].concat(appController.projects)
                    contentItem: Text {
                        leftPadding: 10
                        text: newTodoProjCombo.displayText
                        font.pixelSize: 12
                        color: theme.onSurface
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight
                    }
                    background: Rectangle {
                        radius: 12
                        color: theme.surfaceContainerHighest
                        border.width: 1
                        border.color: theme.outlineVariant
                    }
                }

                M3Button {
                    text: "+ Add"
                    variant: "filled"
                    onClicked: {
                        if (quickTodoInput.text.trim()) {
                            var proj = newTodoProjCombo.currentText === "No Project" ? "" : newTodoProjCombo.currentText
                            appController.createTodo(quickTodoInput.text.trim(), proj)
                            quickTodoInput.text = ""
                        }
                    }
                }
            }
        }

        // Filter & Search Row
        RowLayout {
            Layout.fillWidth: true
            spacing: 10

            M3TextField {
                Layout.preferredWidth: 260
                placeholderText: "Filter todos by title or ID…"
                onTextChanged: {
                    root.filterQuery = text
                    root.applyFilters()
                }
            }

            M3Chip {
                text: "All"
                selected: root.filterStatus === "all"
                onClicked: { root.filterStatus = "all"; root.applyFilters() }
            }
            M3Chip {
                text: "Open"
                selected: root.filterStatus === "open"
                onClicked: { root.filterStatus = "open"; root.applyFilters() }
            }
            M3Chip {
                text: "Completed"
                selected: root.filterStatus === "done"
                onClicked: { root.filterStatus = "done"; root.applyFilters() }
            }

            Item { Layout.fillWidth: true }
        }

        // Project Filter Chips
        Flow {
            Layout.fillWidth: true
            spacing: 6

            M3Chip {
                text: "All Projects"
                selected: root.filterProject === ""
                onClicked: { root.filterProject = ""; root.applyFilters() }
            }
            M3Chip {
                text: "No Project"
                selected: root.filterProject === "__none__"
                onClicked: { root.filterProject = "__none__"; root.applyFilters() }
            }
            Repeater {
                model: appController.projects
                delegate: M3Chip {
                    text: "📁 " + modelData
                    selected: root.filterProject === modelData
                    onClicked: { root.filterProject = modelData; root.applyFilters() }
                }
            }
        }

        // Todo List
        ListView {
            id: todoListView
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 8
            model: appController.todos

            delegate: M3Card {
                width: todoListView.width
                height: 62
                elevation: modelData.completed ? 0 : 1

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 14
                    anchors.rightMargin: 14
                    spacing: 12

                    // Completion toggle
                    Rectangle {
                        width: 24; height: 24; radius: 7
                        color: modelData.completed ? theme.primary : "transparent"
                        border.width: 2
                        border.color: modelData.completed ? theme.primary : theme.outline
                        Text {
                            anchors.centerIn: parent
                            visible: modelData.completed
                            text: "✓"
                            font.pixelSize: 13
                            font.weight: Font.Bold
                            color: theme.onPrimary
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: appController.toggleTodo(modelData.uuid)
                        }
                    }

                    // ID badge
                    Rectangle {
                        height: 24
                        width: idTxt.implicitWidth + 14
                        radius: 8
                        color: theme.primaryContainer
                        Text {
                            id: idTxt
                            anchors.centerIn: parent
                            text: modelData.display_id
                            font.pixelSize: 11
                            font.weight: Font.Bold
                            color: theme.onPrimaryContainer
                        }
                    }

                    // Title + source note
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Text {
                            Layout.fillWidth: true
                            text: modelData.title
                            elide: Text.ElideRight
                            font.pixelSize: 14
                            font.strikeout: modelData.completed
                            color: modelData.completed ? theme.onSurfaceVariant : theme.onSurface
                        }
                        Text {
                            visible: modelData.source_note !== ""
                            text: "↗ " + modelData.source_note
                            font.pixelSize: 11
                            color: theme.primary
                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: root.openNoteRequested(modelData.source_note)
                            }
                        }
                    }

                    // Project pill / reassignment
                    M3Chip {
                        text: modelData.project ? ("📁 " + modelData.project) : "No Project"
                        onClicked: {
                            root.editingUuid = modelData.uuid
                            editTitleInput.text = modelData.title
                            var opts = ["No Project"].concat(appController.projects)
                            editProjCombo.model = opts
                            var idx = opts.indexOf(modelData.project || "No Project")
                            editProjCombo.currentIndex = idx >= 0 ? idx : 0
                            editTodoDialog.open()
                        }
                    }

                    M3Button {
                        text: "Edit"
                        variant: "text"
                        compact: true
                        onClicked: {
                            root.editingUuid = modelData.uuid
                            editTitleInput.text = modelData.title
                            var opts = ["No Project"].concat(appController.projects)
                            editProjCombo.model = opts
                            var idx = opts.indexOf(modelData.project || "No Project")
                            editProjCombo.currentIndex = idx >= 0 ? idx : 0
                            editTodoDialog.open()
                        }
                    }

                    M3Button {
                        text: "Delete"
                        variant: "danger"
                        compact: true
                        onClicked: appController.deleteTodo(modelData.uuid)
                    }
                }
            }
        }
    }

    // Edit Todo Dialog
    Dialog {
        id: editTodoDialog
        title: "Edit Todo"
        anchors.centerIn: parent
        modal: true
        width: 400
        background: M3Card { elevation: 3 }

        ColumnLayout {
            anchors.fill: parent
            spacing: 12

            M3TextField {
                id: editTitleInput
                Layout.fillWidth: true
                placeholderText: "Todo title"
            }

            ComboBox {
                id: editProjCombo
                Layout.fillWidth: true
                implicitHeight: 38
                model: ["No Project"].concat(appController.projects)
                contentItem: Text {
                    leftPadding: 12
                    text: "Project: " + editProjCombo.displayText
                    font.pixelSize: 13
                    color: theme.onSurface
                    verticalAlignment: Text.AlignVCenter
                }
                background: Rectangle {
                    radius: 12
                    color: theme.surfaceContainerHighest
                    border.width: 1
                    border.color: theme.outlineVariant
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                M3Button { text: "Cancel"; variant: "text"; onClicked: editTodoDialog.close() }
                M3Button {
                    text: "Save"
                    variant: "filled"
                    onClicked: {
                        var proj = editProjCombo.currentText === "No Project" ? "" : editProjCombo.currentText
                        appController.updateTodo(root.editingUuid, editTitleInput.text, proj)
                        editTodoDialog.close()
                    }
                }
            }
        }
    }
}
