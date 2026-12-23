import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

Item {
    id: root
    signal jumpToTodosRequested()
    signal openSearchRequested()

    property bool _suppressEditorSync: false
    property bool todoPopupVisible: false
    property int todoTriggerStart: -1
    property string todoQuery: ""
    property var todoSuggestions: []

    property string renameAudioRel: ""
    property string renameSpeakerKey: ""

    function syncFromController() {
        if (editor.text !== appController.currentNoteContent) {
            _suppressEditorSync = true
            editor.text = appController.currentNoteContent
            _suppressEditorSync = false
        }
        if (titleField.text !== appController.currentNoteTitle && !titleField.activeFocus) {
            titleField.text = appController.currentNoteTitle
        }
    }

    Connections {
        target: appController
        function onCurrentNoteChanged() { root.syncFromController() }
        function onJumpToLineRequested(lineNum) {
            if (lineNum <= 0) return
            var lines = editor.text.split("\n")
            var pos = 0
            for (var i = 0; i < Math.min(lineNum - 1, lines.length); i++) {
                pos += lines[i].length + 1
            }
            editor.forceActiveFocus()
            editor.cursorPosition = Math.min(pos, editor.text.length)
        }
    }

    Component.onCompleted: syncFromController()

    Timer {
        id: autoSaveTimer
        interval: 450
        onTriggered: appController.saveCurrentNote(editor.text)
    }

    function detectInlineTodoTrigger() {
        var cur = editor.cursorPosition
        var before = editor.text.substring(0, cur)
        var idx = before.lastIndexOf("@TODO(")
        if (idx === -1) {
            todoPopupVisible = false
            return
        }
        var tail = before.substring(idx + 6)
        if (tail.indexOf(")") !== -1 || tail.indexOf("\n") !== -1) {
            todoPopupVisible = false
            return
        }
        todoTriggerStart = idx
        todoQuery = tail
        todoSuggestions = appController.todoAutocompleteSuggestions(tail)
        todoPopupVisible = true
    }

    function applyTodoInsertion(refText) {
        if (todoTriggerStart < 0) return
        var cur = editor.cursorPosition
        var full = editor.text
        var next = full.substring(0, todoTriggerStart) + refText + full.substring(cur)
        editor.text = next
        editor.cursorPosition = todoTriggerStart + refText.length
        todoPopupVisible = false
        todoTriggerStart = -1
        autoSaveTimer.restart()
        editor.forceActiveFocus()
    }

    function formatElapsed(sec) {
        var s = Math.floor(sec)
        var m = Math.floor(s / 60)
        var r = s % 60
        return (m < 10 ? "0" : "") + m + ":" + (r < 10 ? "0" : "") + r
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // -------- Projects & Notes Sidebar --------
        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: 280
            color: theme.surfaceContainerLow

            Behavior on color { ColorAnimation { duration: 180 } }

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 12

                // Top quick search + new buttons
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    M3Button {
                        Layout.fillWidth: true
                        text: "⌕  Search (Ctrl+K)"
                        variant: "outlined"
                        compact: true
                        onClicked: root.openSearchRequested()
                    }
                    M3Button {
                        text: "+ Note"
                        variant: "filled"
                        compact: true
                        onClicked: appController.createNote("Untitled", appController.selectedProject)
                    }
                }

                // Projects header
                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        text: "PROJECTS"
                        font.pixelSize: 11
                        font.weight: Font.Bold
                        font.letterSpacing: 0.8
                        color: theme.onSurfaceVariant
                    }
                    Item { Layout.fillWidth: true }
                    M3Button {
                        text: "+ Project"
                        variant: "text"
                        compact: true
                        onClicked: newProjectDialog.open()
                    }
                }

                // Project filter chips
                Flow {
                    Layout.fillWidth: true
                    spacing: 6

                    M3Chip {
                        text: "All"
                        selected: appController.selectedProject === ""
                        onClicked: appController.selectProject("")
                    }
                    M3Chip {
                        text: "No Project"
                        selected: appController.selectedProject === "__root__"
                        onClicked: appController.selectProject("__root__")
                    }
                    Repeater {
                        model: appController.projects
                        delegate: M3Chip {
                            text: modelData
                            selected: appController.selectedProject === modelData
                            onClicked: appController.selectProject(modelData)
                        }
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    height: 1
                    color: theme.outlineVariant
                }

                // Notes list
                ListView {
                    id: notesList
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    spacing: 6
                    model: appController.notes

                    delegate: Rectangle {
                        width: notesList.width
                        height: 58
                        radius: 12
                        property bool isCurrent: modelData.rel_path === appController.currentNotePath
                        color: isCurrent ? theme.primaryContainer
                             : noteMouse.containsMouse ? theme.surfaceContainerHigh
                             : "transparent"

                        Behavior on color { ColorAnimation { duration: 120 } }

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 8
                            spacing: 6

                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                Text {
                                    Layout.fillWidth: true
                                    text: modelData.title
                                    elide: Text.ElideRight
                                    font.pixelSize: 13
                                    font.weight: isCurrent ? Font.DemiBold : Font.Medium
                                    color: isCurrent ? theme.onPrimaryContainer : theme.onSurface
                                }
                                Text {
                                    Layout.fillWidth: true
                                    text: modelData.project ? ("📁 " + modelData.project) : "Vault Root"
                                    elide: Text.ElideRight
                                    font.pixelSize: 11
                                    color: isCurrent ? theme.onPrimaryContainer : theme.onSurfaceVariant
                                    opacity: 0.85
                                }
                            }

                            Text {
                                visible: noteMouse.containsMouse
                                text: "✕"
                                font.pixelSize: 12
                                color: theme.onSurfaceVariant
                                MouseArea {
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: appController.deleteNote(modelData.rel_path)
                                }
                            }
                        }

                        MouseArea {
                            id: noteMouse
                            anchors.fill: parent
                            anchors.rightMargin: 24
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: appController.openNote(modelData.rel_path, 0)
                        }
                    }
                }

                // RAG index status pill
                Text {
                    Layout.fillWidth: true
                    text: "● " + appController.ragStatus
                    font.pixelSize: 11
                    color: theme.onSurfaceVariant
                    elide: Text.ElideRight
                }
            }
        }

        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: 1
            color: theme.outlineVariant
        }

        // -------- Active Note Editor Area --------
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            // Top Note Toolbar
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 60
                color: theme.surface

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 20
                    anchors.rightMargin: 20
                    spacing: 10

                    TextField {
                        id: titleField
                        Layout.fillWidth: true
                        text: appController.currentNoteTitle
                        placeholderText: "Note title…"
                        font.pixelSize: 19
                        font.weight: Font.DemiBold
                        color: theme.onSurface
                        background: Item {}
                        onEditingFinished: {
                            if (text.trim() && text.trim() !== appController.currentNoteTitle) {
                                appController.renameCurrentNote(text.trim())
                            }
                        }
                    }

                    // Project reassignment dropdown
                    ComboBox {
                        id: noteProjectCombo
                        implicitWidth: 148
                        implicitHeight: 34
                        model: ["No Project"].concat(appController.projects)
                        currentIndex: {
                            var idx = model.indexOf(appController.currentNoteProject || "No Project")
                            return idx >= 0 ? idx : 0
                        }
                        onActivated: function(index) {
                            var chosen = model[index]
                            appController.moveCurrentNote(chosen === "No Project" ? "" : chosen)
                        }
                        contentItem: Text {
                            leftPadding: 10
                            text: "📁 " + noteProjectCombo.displayText
                            font.pixelSize: 12
                            color: theme.onSurface
                            verticalAlignment: Text.AlignVCenter
                            elide: Text.ElideRight
                        }
                        background: Rectangle {
                            radius: 10
                            color: theme.surfaceContainerHigh
                            border.width: 1
                            border.color: theme.outlineVariant
                        }
                    }

                    // Voice record button
                    M3Button {
                        text: appController.isRecording ? "■ Stop Rec" : "🎙 Record"
                        variant: appController.isRecording ? "danger" : "tonal"
                        compact: true
                        onClicked: {
                            if (appController.isRecording) appController.stopRecording()
                            else appController.startRecording()
                        }
                    }

                    // Save status badge
                    Rectangle {
                        height: 26
                        width: saveLbl.implicitWidth + 18
                        radius: 13
                        color: theme.surfaceContainerHigh
                        Text {
                            id: saveLbl
                            anchors.centerIn: parent
                            text: appController.saveStatus
                            font.pixelSize: 11
                            color: theme.onSurfaceVariant
                        }
                    }
                }
            }

            // Live Voice Recording Bar
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: appController.isRecording ? 52 : 0
                visible: appController.isRecording
                color: theme.errorContainer
                clip: true

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 20
                    anchors.rightMargin: 20
                    spacing: 14

                    Text {
                        text: appController.isPaused ? "⏸ Paused" : "● Recording"
                        font.pixelSize: 13
                        font.weight: Font.Bold
                        color: theme.onErrorContainer
                    }
                    Text {
                        text: root.formatElapsed(appController.recordingElapsed)
                        font.pixelSize: 13
                        font.family: "monospace"
                        color: theme.onErrorContainer
                    }

                    // Audio level meter
                    Rectangle {
                        Layout.fillWidth: true
                        height: 10
                        radius: 5
                        color: theme.surfaceContainerHighest
                        Rectangle {
                            width: parent.width * Math.max(0.03, Math.min(1.0, appController.audioLevel))
                            height: parent.height
                            radius: 5
                            color: theme.primary
                            Behavior on width { NumberAnimation { duration: 70 } }
                        }
                    }

                    M3Button {
                        text: appController.isPaused ? "Resume" : "Pause"
                        variant: "outlined"
                        compact: true
                        onClicked: appController.togglePauseRecording()
                    }
                    M3Button {
                        text: "Stop & Save"
                        variant: "filled"
                        compact: true
                        onClicked: appController.stopRecording()
                    }
                }
            }

            // Linked @TODO chips strip (clickable to toggle or jump)
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: appController.currentNoteTodoRefs.length > 0 ? 44 : 0
                visible: appController.currentNoteTodoRefs.length > 0
                color: theme.surfaceContainerLow

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 20
                    anchors.rightMargin: 20
                    spacing: 8

                    Text {
                        text: "LINKED TODOS:"
                        font.pixelSize: 11
                        font.weight: Font.Bold
                        color: theme.onSurfaceVariant
                    }

                    Flickable {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        contentWidth: todoChipsRow.implicitWidth
                        clip: true
                        Row {
                            id: todoChipsRow
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 6
                            Repeater {
                                model: appController.currentNoteTodoRefs
                                delegate: M3Chip {
                                    text: (modelData.completed ? "☑ " : "☐ ") + modelData.display_id + ": " + modelData.title
                                    selected: modelData.completed
                                    onClicked: appController.toggleTodoByDisplayId(modelData.display_id)
                                }
                            }
                        }
                    }

                    M3Button {
                        text: "All Todos →"
                        variant: "text"
                        compact: true
                        onClicked: root.jumpToTodosRequested()
                    }
                }
            }

            // Co-located Voice Audio Cards Strip
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: appController.currentNoteAudioItems.length > 0 ? 64 : 0
                visible: appController.currentNoteAudioItems.length > 0
                color: theme.surfaceContainer

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 20
                    anchors.rightMargin: 20
                    spacing: 10

                    Flickable {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        contentWidth: audioRow.implicitWidth
                        clip: true
                        Row {
                            id: audioRow
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 10
                            Repeater {
                                model: appController.currentNoteAudioItems
                                delegate: Rectangle {
                                    height: 46
                                    width: cardRow.implicitWidth + 20
                                    radius: 12
                                    color: theme.surfaceContainerHigh
                                    border.width: 1
                                    border.color: theme.outlineVariant

                                    RowLayout {
                                        id: cardRow
                                        anchors.centerIn: parent
                                        spacing: 8

                                        Text {
                                            text: "🎙 " + modelData.filename
                                            font.pixelSize: 12
                                            font.weight: Font.Medium
                                            color: theme.onSurface
                                        }

                                        M3Button {
                                            text: appController.transcribingFile === modelData.filename
                                                  ? "Transcribing…"
                                                  : (modelData.has_transcript ? "Re-Transcribe" : "Transcribe")
                                            variant: "tonal"
                                            compact: true
                                            enabled: appController.transcribingFile === ""
                                            onClicked: appController.transcribeAudio(modelData.filename)
                                        }

                                        Repeater {
                                            model: modelData.speakers
                                            delegate: M3Chip {
                                                text: "👤 " + modelData.name
                                                onClicked: {
                                                    root.renameAudioRel = parent.parent.parent.modelData ? parent.parent.parent.modelData.audio_rel_path : modelData.audio_rel_path
                                                    root.renameSpeakerKey = modelData.key
                                                    speakerNameInput.text = modelData.name
                                                    renameSpeakerDialog.open()
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }

                    Text {
                        visible: appController.voiceStatus !== ""
                        text: appController.voiceStatus
                        font.pixelSize: 12
                        color: theme.primary
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                height: 1
                color: theme.outlineVariant
            }

            // Markdown Plain-Text Editor + Inline @TODO Autocomplete Popup
            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true

                ScrollView {
                    anchors.fill: parent
                    anchors.margins: 16
                    clip: true

                    TextArea {
                        id: editor
                        wrapMode: TextArea.Wrap
                        font.pixelSize: 15
                        font.family: "Inter, Noto Sans, sans-serif"
                        color: theme.onSurface
                        selectionColor: theme.primaryContainer
                        selectedTextColor: theme.onPrimaryContainer
                        placeholderText: "Start writing in Markdown…  Type @TODO( to link or create a todo."
                        placeholderTextColor: theme.onSurfaceVariant
                        background: Item {}
                        leftPadding: 12
                        rightPadding: 12
                        topPadding: 8
                        bottomPadding: 120

                        onTextChanged: {
                            if (root._suppressEditorSync) return
                            autoSaveTimer.restart()
                            root.detectInlineTodoTrigger()
                        }
                        onCursorPositionChanged: {
                            if (root.todoPopupVisible) root.detectInlineTodoTrigger()
                        }
                        Keys.onEscapePressed: {
                            if (root.todoPopupVisible) root.todoPopupVisible = false
                        }
                    }
                }

                // Inline @TODO(...) Autocomplete Popup
                M3Card {
                    id: todoPopup
                    visible: root.todoPopupVisible
                    elevation: 3
                    width: Math.min(460, parent.width - 48)
                    height: Math.min(300, popupCol.implicitHeight + 20)
                    anchors.left: parent.left
                    anchors.leftMargin: 28
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: 24
                    z: 100

                    ColumnLayout {
                        id: popupCol
                        anchors.fill: parent
                        anchors.margins: 10
                        spacing: 6

                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                text: "Link or Create @TODO"
                                font.pixelSize: 12
                                font.weight: Font.Bold
                                color: theme.primary
                            }
                            Item { Layout.fillWidth: true }
                            Text {
                                text: appController.currentNoteProject
                                      ? ("Auto-tag: " + appController.currentNoteProject)
                                      : "No Project"
                                font.pixelSize: 11
                                color: theme.onSurfaceVariant
                            }
                        }

                        // Quick Create Option (always shown)
                        Rectangle {
                            Layout.fillWidth: true
                            height: 38
                            radius: 10
                            color: createTodoMouse.containsMouse ? theme.primaryContainer : theme.secondaryContainer

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 12
                                anchors.rightMargin: 12
                                Text {
                                    Layout.fillWidth: true
                                    elide: Text.ElideRight
                                    text: "+ Create new todo: \"" + (root.todoQuery.trim() || "New task") + "\""
                                    font.pixelSize: 13
                                    font.weight: Font.DemiBold
                                    color: theme.onPrimaryContainer
                                }
                            }
                            MouseArea {
                                id: createTodoMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    var title = root.todoQuery.trim() || "New task"
                                    var created = appController.createInlineTodoForCurrentNote(title)
                                    if (created && created.ref_text) {
                                        root.applyTodoInsertion(created.ref_text)
                                    }
                                }
                            }
                        }

                        // Matching existing todos from SQLite
                        ListView {
                            Layout.fillWidth: true
                            Layout.preferredHeight: Math.min(180, contentHeight)
                            clip: true
                            spacing: 4
                            model: root.todoSuggestions

                            delegate: Rectangle {
                                width: parent ? parent.width : 400
                                height: 34
                                radius: 8
                                color: itemMouse.containsMouse ? theme.surfaceContainerHigh : "transparent"

                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 10
                                    anchors.rightMargin: 10
                                    spacing: 8
                                    Text {
                                        text: modelData.display_id
                                        font.pixelSize: 11
                                        font.weight: Font.Bold
                                        color: theme.primary
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        text: (modelData.completed ? "✓ " : "") + modelData.title
                                        elide: Text.ElideRight
                                        font.pixelSize: 13
                                        color: theme.onSurface
                                    }
                                    Text {
                                        text: modelData.project || "No Project"
                                        font.pixelSize: 11
                                        color: theme.onSurfaceVariant
                                    }
                                }
                                MouseArea {
                                    id: itemMouse
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: root.applyTodoInsertion(modelData.ref_text)
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // -------- New Project Dialog --------
    Dialog {
        id: newProjectDialog
        title: "New Project Folder"
        anchors.centerIn: parent
        modal: true
        width: 360
        background: M3Card { elevation: 3 }

        ColumnLayout {
            anchors.fill: parent
            spacing: 12
            Text {
                text: "Create a new project subfolder in your vault:"
                font.pixelSize: 13
                color: theme.onSurfaceVariant
            }
            M3TextField {
                id: newProjectInput
                Layout.fillWidth: true
                placeholderText: "e.g. Work, Research, Personal"
                onAccepted: {
                    if (text.trim()) {
                        appController.createProject(text.trim())
                        text = ""
                        newProjectDialog.close()
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                M3Button { text: "Cancel"; variant: "text"; onClicked: newProjectDialog.close() }
                M3Button {
                    text: "Create"
                    variant: "filled"
                    onClicked: {
                        if (newProjectInput.text.trim()) {
                            appController.createProject(newProjectInput.text.trim())
                            newProjectInput.text = ""
                            newProjectDialog.close()
                        }
                    }
                }
            }
        }
    }

    // -------- Rename Speaker Dialog --------
    Dialog {
        id: renameSpeakerDialog
        title: "Rename Speaker"
        anchors.centerIn: parent
        modal: true
        width: 360
        background: M3Card { elevation: 3 }

        ColumnLayout {
            anchors.fill: parent
            spacing: 12
            Text {
                text: "Label for " + root.renameSpeakerKey + ":"
                font.pixelSize: 13
                color: theme.onSurfaceVariant
            }
            M3TextField {
                id: speakerNameInput
                Layout.fillWidth: true
                placeholderText: "e.g. Alice"
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                M3Button { text: "Cancel"; variant: "text"; onClicked: renameSpeakerDialog.close() }
                M3Button {
                    text: "Save"
                    variant: "filled"
                    onClicked: {
                        if (speakerNameInput.text.trim()) {
                            appController.renameSpeaker(root.renameAudioRel, root.renameSpeakerKey, speakerNameInput.text.trim())
                            renameSpeakerDialog.close()
                        }
                    }
                }
            }
        }
    }
}
