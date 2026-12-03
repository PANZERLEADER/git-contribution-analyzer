import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtCharts

ColumnLayout {
    required property var appWindow
    spacing: 14
    Layout.margins: 28
    RowLayout {
        Layout.fillWidth: true
        Label { text: qsTr("Verified Outcomes Ledger"); font.pixelSize: 24; font.bold: true; Layout.fillWidth: true }
        Button { text: qsTr("Refresh"); enabled: gca.workspaceInitialized; onClicked: gca.refreshOutcomes() }
    }
    GridLayout {
        columns: width < 780 ? 1 : 2
        Layout.fillWidth: true
        TextField { id: outcomeText; placeholderText: qsTr("Verified metric / outcome text"); Layout.fillWidth: true }
        TextField { id: outcomeSource; placeholderText: qsTr("Source document (e.g. benchmark-2026.md)"); Layout.fillWidth: true }
        TextField { id: outcomeVerifier; placeholderText: qsTr("Verified by (e.g. tech-lead)"); Layout.fillWidth: true }
        TextField { id: outcomeEvidence; placeholderText: qsTr("Evidence IDs (comma-separated EV-xxx)"); Layout.fillWidth: true }
    }
    RowLayout {
        CheckBox { id: outcomeVerifyEv; text: qsTr("Verify evidence IDs exist"); checked: true }
        Item { Layout.fillWidth: true }
        Button {
            text: qsTr("Add Outcome")
            enabled: gca.workspaceInitialized && !gca.busy
            onClicked: gca.addOutcome({
                text: outcomeText.text,
                source: outcomeSource.text,
                verifiedBy: outcomeVerifier.text,
                evidenceIds: outcomeEvidence.text,
                verifyEvidence: outcomeVerifyEv.checked
            })
        }
    }
    ListView {
        model: gca.outcomesModel
        clip: true
        Layout.fillWidth: true
        Layout.fillHeight: true
        delegate: Rectangle {
            required property var model
            width: ListView.view.width
            height: 54
            color: index % 2 ? palette.alternateBase : palette.base
            RowLayout {
                anchors.fill: parent
                anchors.margins: 8
                Label { text: model.id || ""; font.bold: true; Layout.preferredWidth: 80 }
                Label { text: model.text || ""; elide: Text.ElideRight; Layout.fillWidth: true }
                Label { text: model.evidenceSummary || ""; color: palette.mid; Layout.preferredWidth: 150; elide: Text.ElideRight }
                Button { text: qsTr("Remove"); onClicked: gca.removeOutcome(model.id || "") }
            }
        }
    }
}
