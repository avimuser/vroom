import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"

Item {
    id: root

    property var draft: ({})
    property string activeFileField: ""

    function loadDraft() {
        var s = appController.settings
        var copy = {}
        for (var k in s) copy[k] = s[k]
        draft = copy
    }

    function setField(key, val) {
        var copy = {}
        for (var k in draft) copy[k] = draft[k]
        copy[key] = val
        draft = copy
    }

    function saveAll() {
        appController.updateSettings(draft)
    }

    function pickFile(fieldKey, titleStr, filters) {
        activeFileField = fieldKey
        fileDialog.title = titleStr
        fileDialog.nameFilters = filters
        fileDialog.open()
    }

    function pickFolder(fieldKey, titleStr) {
        activeFileField = fieldKey
        folderDialog.title = titleStr
        folderDialog.open()
    }

    function urlToLocal(u) {
        var s = u.toString()
        if (s.startsWith("file://")) return decodeURIComponent(s.substring(7))
        return s
    }

    Component.onCompleted: loadDraft()

    Connections {
        target: appController
        function onSettingsChanged() { root.loadDraft() }
    }

    FileDialog {
        id: fileDialog
        onAccepted: {
            if (root.activeFileField) {
                root.setField(root.activeFileField, root.urlToLocal(selectedFile))
            }
        }
    }

    FolderDialog {
        id: folderDialog
        onAccepted: {
            if (root.activeFileField) {
                root.setField(root.activeFileField, root.urlToLocal(selectedFolder))
            }
        }
    }

    ScrollView {
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth

        ColumnLayout {
            width: Math.min(860, parent.width - 48)
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.topMargin: 24
            anchors.bottomMargin: 40
            spacing: 18

            Item { Layout.preferredHeight: 10 }

            // Header + Save button
            RowLayout {
                Layout.fillWidth: true
                ColumnLayout {
                    spacing: 2
                    Text {
                        text: "Settings"
                        font.pixelSize: 24
                        font.weight: Font.Bold
                        color: theme.onSurface
                    }
                    Text {
                        text: "Configure local GGUF models, vault storage, Silero VAD, P2P todo sync, and Material You theme."
                        font.pixelSize: 12
                        color: theme.onSurfaceVariant
                    }
                }
                Item { Layout.fillWidth: true }
                M3Button {
                    text: "Save Settings"
                    variant: "filled"
                    onClicked: root.saveAll()
                }
            }

            // -------- 1. Appearance (Material You) --------
            M3Card {
                Layout.fillWidth: true
                implicitHeight: appearCol.implicitHeight + 32
                elevation: 1

                ColumnLayout {
                    id: appearCol
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 12

                    Text { text: "Appearance (Material You)"; font.pixelSize: 15; font.weight: Font.Bold; color: theme.onSurface }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10
                        Text { text: "Seed Color:"; font.pixelSize: 13; color: theme.onSurfaceVariant }
                        Repeater {
                            model: ["#6750A4", "#386A20", "#006874", "#984061", "#8B5000", "#3B5BA9"]
                            delegate: Rectangle {
                                width: 28; height: 28; radius: 14
                                color: modelData
                                border.width: root.draft.seed_color === modelData ? 3 : 1
                                border.color: root.draft.seed_color === modelData ? theme.onSurface : theme.outlineVariant
                                MouseArea {
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        root.setField("seed_color", modelData)
                                        theme.apply(modelData, !!root.draft.dark_mode)
                                    }
                                }
                            }
                        }
                        M3TextField {
                            Layout.preferredWidth: 110
                            text: root.draft.seed_color || "#6750A4"
                            onTextEdited: {
                                root.setField("seed_color", text)
                                if (text.length === 7 && text.startsWith("#")) theme.apply(text, !!root.draft.dark_mode)
                            }
                        }
                        Item { Layout.fillWidth: true }
                        M3Chip {
                            text: root.draft.dark_mode ? "☾ Dark Mode" : "☀ Light Mode"
                            selected: !!root.draft.dark_mode
                            onClicked: {
                                var next = !root.draft.dark_mode
                                root.setField("dark_mode", next)
                                theme.apply(root.draft.seed_color || "#6750A4", next)
                            }
                        }
                    }
                }
            }

            // -------- 2. General & Storage --------
            M3Card {
                Layout.fillWidth: true
                implicitHeight: storageCol.implicitHeight + 32
                elevation: 1

                ColumnLayout {
                    id: storageCol
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 10

                    Text { text: "General & Storage"; font.pixelSize: 15; font.weight: Font.Bold; color: theme.onSurface }

                    Text { text: "Vault / Notes Root Folder"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                    RowLayout {
                        Layout.fillWidth: true
                        M3TextField {
                            Layout.fillWidth: true
                            text: root.draft.vault_path || ""
                            onTextEdited: root.setField("vault_path", text)
                        }
                        M3Button {
                            text: "Browse…"
                            variant: "outlined"
                            compact: true
                            onClicked: root.pickFolder("vault_path", "Select Notes Vault Folder")
                        }
                    }

                    Text { text: "Unified SQLite Database Path"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                    RowLayout {
                        Layout.fillWidth: true
                        M3TextField {
                            Layout.fillWidth: true
                            text: root.draft.db_path || ""
                            onTextEdited: root.setField("db_path", text)
                        }
                        M3Button {
                            text: "Browse…"
                            variant: "outlined"
                            compact: true
                            onClicked: root.pickFile("db_path", "Select SQLite Database", ["SQLite DB (*.db *.sqlite)", "All files (*)"])
                        }
                    }
                }
            }

            // -------- 3. LLM Model (llama.cpp) --------
            M3Card {
                Layout.fillWidth: true
                implicitHeight: llmCol.implicitHeight + 32
                elevation: 1

                ColumnLayout {
                    id: llmCol
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 10

                    Text { text: "Local LLM (llama.cpp)"; font.pixelSize: 15; font.weight: Font.Bold; color: theme.onSurface }

                    Text { text: "LLM GGUF Model Path"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                    RowLayout {
                        Layout.fillWidth: true
                        M3TextField {
                            Layout.fillWidth: true
                            text: root.draft.llm_model_path || ""
                            onTextEdited: root.setField("llm_model_path", text)
                        }
                        M3Button {
                            text: "Pick GGUF…"
                            variant: "outlined"
                            compact: true
                            onClicked: root.pickFile("llm_model_path", "Select LLM GGUF Model", ["GGUF Models (*.gguf)", "All files (*)"])
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        ColumnLayout {
                            Layout.fillWidth: true
                            Text { text: "GPU Layers (-ngl)"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                            M3TextField {
                                Layout.fillWidth: true
                                text: String(root.draft.llm_gpu_layers !== undefined ? root.draft.llm_gpu_layers : 99)
                                onTextEdited: root.setField("llm_gpu_layers", parseInt(text) || 0)
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Text { text: "Context Size (-c)"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                            M3TextField {
                                Layout.fillWidth: true
                                text: String(root.draft.llm_ctx_size || 8192)
                                onTextEdited: root.setField("llm_ctx_size", parseInt(text) || 4096)
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Text { text: "Threads (-t)"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                            M3TextField {
                                Layout.fillWidth: true
                                text: String(root.draft.llm_threads || 8)
                                onTextEdited: root.setField("llm_threads", parseInt(text) || 4)
                            }
                        }
                    }
                }
            }

            // -------- 4. ASR / Transcription Model (Qwen3-ASR) --------
            M3Card {
                Layout.fillWidth: true
                implicitHeight: asrCol.implicitHeight + 32
                elevation: 1

                ColumnLayout {
                    id: asrCol
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 10

                    Text { text: "ASR / Transcription Model (Qwen3-ASR)"; font.pixelSize: 15; font.weight: Font.Bold; color: theme.onSurface }

                    Text { text: "ASR GGUF Model Path"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                    RowLayout {
                        Layout.fillWidth: true
                        M3TextField {
                            Layout.fillWidth: true
                            text: root.draft.asr_model_path || ""
                            onTextEdited: root.setField("asr_model_path", text)
                        }
                        M3Button {
                            text: "Pick GGUF…"
                            variant: "outlined"
                            compact: true
                            onClicked: root.pickFile("asr_model_path", "Select ASR GGUF Model", ["GGUF Models (*.gguf)", "All files (*)"])
                        }
                    }

                    Text { text: "Audio Projector (mmproj GGUF, optional if using custom CLI)"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                    RowLayout {
                        Layout.fillWidth: true
                        M3TextField {
                            Layout.fillWidth: true
                            text: root.draft.asr_mmproj_path || ""
                            placeholderText: "Path to mmproj-*.gguf"
                            onTextEdited: root.setField("asr_mmproj_path", text)
                        }
                        M3Button {
                            text: "Pick mmproj…"
                            variant: "outlined"
                            compact: true
                            onClicked: root.pickFile("asr_mmproj_path", "Select ASR mmproj GGUF", ["GGUF Models (*.gguf)", "All files (*)"])
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        ColumnLayout {
                            Layout.fillWidth: true
                            Text { text: "Backend (llama-server | llama-mtmd-cli | custom)"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                            M3TextField {
                                Layout.fillWidth: true
                                text: root.draft.asr_backend || "llama-server"
                                onTextEdited: root.setField("asr_backend", text)
                            }
                        }
                        ColumnLayout {
                            Layout.preferredWidth: 100
                            Text { text: "Language"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                            M3TextField {
                                Layout.fillWidth: true
                                text: root.draft.asr_language || "en"
                                onTextEdited: root.setField("asr_language", text)
                            }
                        }
                        ColumnLayout {
                            Layout.preferredWidth: 90
                            Text { text: "Threads"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                            M3TextField {
                                Layout.fillWidth: true
                                text: String(root.draft.asr_threads || 8)
                                onTextEdited: root.setField("asr_threads", parseInt(text) || 4)
                            }
                        }
                    }
                }
            }

            // -------- 5. Speaker Diarization Model (Nemotron-3-Diarization) --------
            M3Card {
                Layout.fillWidth: true
                implicitHeight: diarCol.implicitHeight + 32
                elevation: 1

                ColumnLayout {
                    id: diarCol
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 10

                    Text { text: "Speaker Diarization (Nemotron-3-Diarization)"; font.pixelSize: 15; font.weight: Font.Bold; color: theme.onSurface }

                    Text { text: "Diarization GGUF Model Path"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                    RowLayout {
                        Layout.fillWidth: true
                        M3TextField {
                            Layout.fillWidth: true
                            text: root.draft.diar_model_path || ""
                            onTextEdited: root.setField("diar_model_path", text)
                        }
                        M3Button {
                            text: "Pick GGUF…"
                            variant: "outlined"
                            compact: true
                            onClicked: root.pickFile("diar_model_path", "Select Diarization GGUF", ["GGUF Models (*.gguf)", "All files (*)"])
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        ColumnLayout {
                            Layout.fillWidth: true
                            Text { text: "Backend (builtin | custom)"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                            M3TextField {
                                Layout.fillWidth: true
                                text: root.draft.diar_backend || "builtin"
                                onTextEdited: root.setField("diar_backend", text)
                            }
                        }
                        ColumnLayout {
                            Layout.preferredWidth: 140
                            Text { text: "Speaker Sensitivity (0.1–0.9)"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                            M3TextField {
                                Layout.fillWidth: true
                                text: String(root.draft.diar_threshold !== undefined ? root.draft.diar_threshold : 0.5)
                                onTextEdited: root.setField("diar_threshold", parseFloat(text) || 0.5)
                            }
                        }
                    }
                }
            }

            // -------- 6. Embedding Model (RAG) --------
            M3Card {
                Layout.fillWidth: true
                implicitHeight: embCol.implicitHeight + 32
                elevation: 1

                ColumnLayout {
                    id: embCol
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 10

                    Text { text: "RAG Embedding Model"; font.pixelSize: 15; font.weight: Font.Bold; color: theme.onSurface }

                    Text { text: "Embedding GGUF Model Path (blank = FTS5-only mode)"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                    RowLayout {
                        Layout.fillWidth: true
                        M3TextField {
                            Layout.fillWidth: true
                            text: root.draft.embed_model_path || ""
                            onTextEdited: root.setField("embed_model_path", text)
                        }
                        M3Button {
                            text: "Pick GGUF…"
                            variant: "outlined"
                            compact: true
                            onClicked: root.pickFile("embed_model_path", "Select Embedding GGUF", ["GGUF Models (*.gguf)", "All files (*)"])
                        }
                    }
                }
            }

            // -------- 7. Voice & Silero VAD --------
            M3Card {
                Layout.fillWidth: true
                implicitHeight: vadCol.implicitHeight + 32
                elevation: 1

                ColumnLayout {
                    id: vadCol
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 10

                    Text { text: "Voice Input & Silero VAD"; font.pixelSize: 15; font.weight: Font.Bold; color: theme.onSurface }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        ColumnLayout {
                            Layout.fillWidth: true
                            Text { text: "Microphone Input Device"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                            ComboBox {
                                id: micCombo
                                Layout.fillWidth: true
                                implicitHeight: 38
                                model: appController.inputDevices
                                textRole: "name"
                                currentIndex: {
                                    var dev = root.draft.mic_device || ""
                                    for (var i = 0; i < model.length; i++) {
                                        if (model[i].id === dev) return i
                                    }
                                    return 0
                                }
                                onActivated: function(idx) {
                                    root.setField("mic_device", model[idx].id)
                                }
                                contentItem: Text {
                                    leftPadding: 12
                                    text: micCombo.displayText
                                    font.pixelSize: 13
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
                        }

                        ColumnLayout {
                            Layout.preferredWidth: 160
                            Text { text: "VAD Threshold (" + Number(root.draft.vad_threshold || 0.5).toFixed(2) + ")"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                            Slider {
                                Layout.fillWidth: true
                                from: 0.1
                                to: 0.95
                                value: root.draft.vad_threshold !== undefined ? root.draft.vad_threshold : 0.5
                                onMoved: root.setField("vad_threshold", Math.round(value * 100) / 100)
                            }
                        }
                    }

                    Text { text: "Silero VAD ONNX Path"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                    RowLayout {
                        Layout.fillWidth: true
                        M3TextField {
                            Layout.fillWidth: true
                            text: root.draft.vad_model_path || ""
                            onTextEdited: root.setField("vad_model_path", text)
                        }
                        M3Button {
                            text: "Pick ONNX…"
                            variant: "outlined"
                            compact: true
                            onClicked: root.pickFile("vad_model_path", "Select Silero VAD ONNX", ["ONNX Models (*.onnx)", "All files (*)"])
                        }
                    }
                }
            }

            // -------- 8. Peer-to-Peer Todo Sync --------
            M3Card {
                Layout.fillWidth: true
                implicitHeight: syncCol.implicitHeight + 32
                elevation: 1

                ColumnLayout {
                    id: syncCol
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 10

                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: "Peer-to-Peer Todo Sync (Todos Only)"; font.pixelSize: 15; font.weight: Font.Bold; color: theme.onSurface }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: "Local server: " + appController.syncServerStatus
                            font.pixelSize: 12
                            color: theme.onSurfaceVariant
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        ColumnLayout {
                            Layout.preferredWidth: 130
                            Text { text: "Local Sync Port"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                            M3TextField {
                                Layout.fillWidth: true
                                text: String(root.draft.sync_port || 8765)
                                onTextEdited: root.setField("sync_port", parseInt(text) || 8765)
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Text { text: "Peer Device URL"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                            M3TextField {
                                Layout.fillWidth: true
                                text: root.draft.sync_peer_url || ""
                                placeholderText: "http://192.168.1.42:8765"
                                onTextEdited: root.setField("sync_peer_url", text)
                            }
                        }
                        ColumnLayout {
                            Layout.preferredWidth: 180
                            Text { text: "Shared Token (Optional)"; font.pixelSize: 12; color: theme.onSurfaceVariant }
                            M3TextField {
                                Layout.fillWidth: true
                                echoMode: TextInput.Password
                                text: root.draft.sync_token || ""
                                placeholderText: "Optional secret"
                                onTextEdited: root.setField("sync_token", text)
                            }
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        M3Button {
                            text: appController.syncBusy ? "Syncing…" : "↻ Sync Now"
                            variant: "tonal"
                            enabled: !appController.syncBusy
                            onClicked: {
                                root.saveAll()
                                appController.syncNow()
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            text: appController.syncStatus
                            font.pixelSize: 12
                            color: theme.onSurfaceVariant
                            elide: Text.ElideRight
                        }
                    }
                }
            }

            Item { Layout.preferredHeight: 20 }
        }
    }
}
