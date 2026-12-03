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
        Label { text: qsTr("Recap & Brag Document"); font.pixelSize: 24; font.bold: true }
        GridLayout {
            columns: width < 780 ? 1 : 2
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Person (blank = local git user)") }
                TextField { id: recapPerson; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Recap window") }
                ComboBox {
                    id: recapWindow
                    model: ["today", "yesterday", "7d", "14d", "30d", "week", "month", "quarter"]
                    currentIndex: 2
                    Layout.fillWidth: true
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Brag year / quarter (e.g. 2026 or 2026-Q3)") }
                TextField { id: bragPeriodInput; placeholderText: "2026"; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Language") }
                ComboBox { id: recapLanguage; model: ["zh-CN", "en-US"]; Layout.fillWidth: true }
            }
        }
        RowLayout {
            CheckBox { id: recapOpenHtml; text: qsTr("Export & open interactive HTML"); checked: true }
            Item { Layout.fillWidth: true }
            Button {
                text: qsTr("Generate Recap")
                enabled: gca.workspaceInitialized && !gca.busy
                onClicked: gca.generateRecap({
                    person: recapPerson.text,
                    window: recapWindow.currentText,
                    language: recapLanguage.currentText,
                    exportHtml: recapOpenHtml.checked,
                    openHtml: recapOpenHtml.checked
                })
            }
            Button {
                text: qsTr("Generate Brag Doc")
                enabled: gca.workspaceInitialized && !gca.busy
                onClicked: {
                    var pText = bragPeriodInput.text.trim()
                    var isQuarter = pText.indexOf("-Q") !== -1 || pText.indexOf("-q") !== -1
                    gca.generateBrag({
                        person: recapPerson.text,
                        year: isQuarter ? "" : pText,
                        quarter: isQuarter ? pText : "",
                        language: recapLanguage.currentText,
                        exportHtml: recapOpenHtml.checked,
                        openHtml: recapOpenHtml.checked
                    })
                }
            }
            Button {
                text: qsTr("Open Last HTML")
                enabled: gca.lastHtmlReportPath.length > 0
                onClicked: gca.openLocalReport(gca.lastHtmlReportPath)
            }
        }
        TextArea {
            text: gca.recapMarkdown
            readOnly: true
            wrapMode: TextEdit.Wrap
            font.family: "monospace"
            Layout.fillWidth: true
            Layout.preferredHeight: 380
        }
    }
}
