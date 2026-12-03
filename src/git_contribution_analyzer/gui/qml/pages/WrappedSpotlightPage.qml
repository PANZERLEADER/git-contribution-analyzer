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
        Label { text: qsTr("Engineering Wrapped & Release Spotlight"); font.pixelSize: 24; font.bold: true }
        GridLayout {
            columns: width < 780 ? 1 : 3
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Person (Wrapped)") }
                TextField { id: wrappedPerson; placeholderText: qsTr("blank = local git user"); Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Year / Quarter (Wrapped)") }
                TextField { id: wrappedPeriodInput; placeholderText: "2026"; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Privacy mode (Wrapped)") }
                ComboBox { id: wrappedPrivacy; model: ["public", "strict"]; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Since tag (Spotlight)") }
                TextField { id: spotlightSinceTag; placeholderText: qsTr("blank = auto latest 2 tags"); Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Until tag (Spotlight)") }
                TextField { id: spotlightUntilTag; placeholderText: qsTr("blank = auto latest tag"); Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Theme & Language") }
                RowLayout {
                    ComboBox { id: shareableTheme; model: ["dark", "light"]; Layout.fillWidth: true }
                    ComboBox { id: shareableLanguage; model: ["zh-CN", "en-US"]; Layout.fillWidth: true }
                }
            }
        }
        RowLayout {
            CheckBox { id: shareableExportSvg; text: qsTr("Export 1200x630 SVG"); checked: true }
            CheckBox { id: shareableOpenHtml; text: qsTr("Export & open HTML"); checked: true }
            Item { Layout.fillWidth: true }
            Button {
                text: qsTr("Generate Wrapped")
                enabled: gca.workspaceInitialized && !gca.busy
                onClicked: {
                    var pText = wrappedPeriodInput.text.trim()
                    var isQuarter = pText.indexOf("-Q") !== -1 || pText.indexOf("-q") !== -1
                    gca.generateWrapped({
                        person: wrappedPerson.text,
                        year: isQuarter ? "" : pText,
                        quarter: isQuarter ? pText : "",
                        privacy: wrappedPrivacy.currentText,
                        theme: shareableTheme.currentText,
                        language: shareableLanguage.currentText,
                        exportSvg: shareableExportSvg.checked,
                        exportHtml: shareableOpenHtml.checked,
                        openHtml: shareableOpenHtml.checked
                    })
                }
            }
            Button {
                text: qsTr("Generate Spotlight")
                enabled: gca.workspaceInitialized && !gca.busy
                onClicked: gca.generateSpotlight({
                    sinceTag: spotlightSinceTag.text,
                    untilTag: spotlightUntilTag.text,
                    theme: shareableTheme.currentText,
                    language: shareableLanguage.currentText,
                    exportSvg: shareableExportSvg.checked,
                    exportHtml: shareableOpenHtml.checked,
                    openHtml: shareableOpenHtml.checked
                })
            }
            Button {
                text: qsTr("Open SVG")
                enabled: gca.lastSvgReportPath.length > 0
                onClicked: gca.openLocalReport(gca.lastSvgReportPath)
            }
            Button {
                text: qsTr("Open HTML")
                enabled: gca.lastShareableHtmlPath.length > 0
                onClicked: gca.openLocalReport(gca.lastShareableHtmlPath)
            }
        }
        TextArea {
            text: gca.shareableMarkdown
            readOnly: true
            wrapMode: TextEdit.Wrap
            font.family: "monospace"
            Layout.fillWidth: true
            Layout.preferredHeight: 320
        }
    }
}
