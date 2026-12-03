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
        Label { text: qsTr("Resume"); font.pixelSize: 24; font.bold: true }
        GridLayout {
            columns: width < 780 ? 1 : 2
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Person") }
                TextField { id: resumePerson; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Target role") }
                TextField { id: resumeRole; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Since") }
                TextField { id: resumeSince; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Until") }
                TextField { id: resumeUntil; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Language") }
                ComboBox { id: resumeLanguage; model: ["zh-CN", "en"]; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Style") }
                ComboBox { id: resumeStyle; model: ["concise", "star", "xyz"]; Layout.fillWidth: true }
            }
        }
        RowLayout {
            CheckBox { id: resumePending; text: qsTr("Include pending") }
            CheckBox { id: resumeLlm; text: qsTr("Use configured LLM"); checked: true }
            Item { Layout.fillWidth: true }
            Button {
                text: qsTr("Generate")
                enabled: gca.workspaceInitialized && !gca.busy
                onClicked: gca.generateResume({
                    person: resumePerson.text,
                    targetRole: resumeRole.text,
                    since: resumeSince.text,
                    until: resumeUntil.text,
                    language: resumeLanguage.currentText,
                    style: resumeStyle.currentText,
                    includePending: resumePending.checked,
                    useLlm: resumeLlm.checked
                })
            }
        }
        TextArea {
            text: gca.currentReportJson
            readOnly: true
            wrapMode: TextEdit.Wrap
            font.family: "monospace"
            Layout.fillWidth: true
            Layout.preferredHeight: 360
        }
    }
}
