import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtCharts

ScrollView {
    required property var appWindow
    contentWidth: availableWidth
    ColumnLayout {
        width: parent.width
        spacing: 14
        anchors.margins: 28
        Label { text: qsTr("Anti-Hallucination Claim Audit"); font.pixelSize: 24; font.bold: true }
        GridLayout {
            columns: width < 780 ? 1 : 2
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Person (blank = local git user)") }
                TextField { id: auditPerson; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Language") }
                ComboBox { id: auditLanguage; model: ["zh-CN", "en-US"]; Layout.fillWidth: true }
            }
        }
        Label { text: qsTr("Paste resume bullets, Brag items, or weekly update draft") }
        TextArea {
            id: auditDraftInput
            placeholderText: qsTr("- Implemented checkout retry guard [EV-001]\n- Led platform redesign cutting latency by 50%")
            wrapMode: TextEdit.Wrap
            font.family: "monospace"
            Layout.fillWidth: true
            Layout.preferredHeight: 160
        }
        RowLayout {
            CheckBox { id: auditOpenHtml; text: qsTr("Export & open HTML report"); checked: true }
            Label {
                text: gca.auditSummary
                font.bold: true
                color: gca.auditPassed ? "#15803d" : "#b42318"
                Layout.fillWidth: true
            }
            Button {
                text: qsTr("Audit Claims")
                enabled: gca.workspaceInitialized && !gca.busy && auditDraftInput.text.trim().length > 0
                onClicked: gca.auditClaims({
                    markdownText: auditDraftInput.text,
                    person: auditPerson.text,
                    language: auditLanguage.currentText,
                    exportHtml: auditOpenHtml.checked,
                    openHtml: auditOpenHtml.checked
                })
            }
            Button {
                text: qsTr("Open Audit HTML")
                enabled: gca.lastAuditHtmlPath.length > 0
                onClicked: gca.openLocalReport(gca.lastAuditHtmlPath)
            }
        }
        TextArea {
            text: gca.auditMarkdown
            readOnly: true
            wrapMode: TextEdit.Wrap
            font.family: "monospace"
            Layout.fillWidth: true
            Layout.preferredHeight: 280
        }
    }
}
