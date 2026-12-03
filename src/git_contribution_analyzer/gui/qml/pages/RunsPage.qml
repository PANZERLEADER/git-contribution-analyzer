import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtCharts

ColumnLayout {
    required property var appWindow
    spacing: 12
    Layout.margins: 28
    RowLayout {
        Layout.fillWidth: true
        Label { text: qsTr("Runs"); font.pixelSize: 24; font.bold: true; Layout.fillWidth: true }
        Button { text: qsTr("Refresh"); onClicked: gca.refreshRuns() }
    }
    TextField { placeholderText: qsTr("Filter runs"); onTextChanged: gca.runsModel.set_filter(text); Layout.fillWidth: true }
    ListView {
        model: gca.runsModel
        clip: true
        Layout.fillWidth: true
        Layout.fillHeight: true
        delegate: Rectangle {
            required property var model
            width: ListView.view.width
            height: 52
            color: index % 2 ? palette.alternateBase : palette.base
            RowLayout {
                anchors.fill: parent
                anchors.margins: 8
                Label { text: model.id || ""; font.family: "monospace"; Layout.fillWidth: true; elide: Text.ElideRight }
                Label { text: model.runType || ""; Layout.preferredWidth: 180 }
                Label { text: model.status || ""; Layout.preferredWidth: 100 }
                Button { text: qsTr("Open"); enabled: model.status === "COMPLETED" || model.status === "PARTIAL"; onClicked: gca.loadRun(model.id) }
            }
        }
    }
    RowLayout {
        TextField { id: baseRun; placeholderText: qsTr("Base run ID"); Layout.fillWidth: true }
        TextField { id: targetRun; placeholderText: qsTr("Target run ID"); Layout.fillWidth: true }
        Button { text: qsTr("Compare"); onClicked: gca.compareRuns(baseRun.text, targetRun.text) }
    }
    RowLayout {
        TextField { id: exportId; placeholderText: qsTr("Run ID"); text: gca.currentRunId; Layout.fillWidth: true }
        ComboBox { id: exportType; model: ["html", "markdown", "json", "csv"] }
        Button {
            text: qsTr("Export")
            onClicked: {
                appWindow.exportRunId = exportId.text
                appWindow.exportFormat = exportType.currentText
                appWindow.openExportDialog()
            }
        }
    }
    TextArea {
        text: gca.currentReportJson
        readOnly: true
        visible: text.length > 0
        wrapMode: TextEdit.NoWrap
        font.family: "monospace"
        Layout.fillWidth: true
        Layout.preferredHeight: 180
    }
}
