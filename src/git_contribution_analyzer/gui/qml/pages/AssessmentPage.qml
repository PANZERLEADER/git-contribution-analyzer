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
        spacing: 16
        anchors.margins: 28

        Label { text: qsTr("Assessment"); font.pixelSize: 24; font.bold: true }

        GridLayout {
            columns: width < 820 ? 1 : 2
            columnSpacing: 18
            rowSpacing: 12
            Layout.fillWidth: true

            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("People (comma separated)") }
                TextField { id: assessPeople; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Exclude people") }
                TextField { id: assessExclude; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Since") }
                TextField { id: assessSince; placeholderText: "2026-01-01"; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Until") }
                TextField { id: assessUntil; placeholderText: "2026-03-31"; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Period") }
                ComboBox { id: assessPeriod; model: [qsTr("None"), "week", "month", "quarter"]; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Time basis") }
                ComboBox { id: assessTimeBasis; model: ["authored", "committed", "merged", "landed", "released"]; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Branch") }
                TextField { id: assessBranch; Layout.fillWidth: true }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Path scope") }
                TextField { id: assessScope; Layout.fillWidth: true }
            }
        }

        RowLayout {
            CheckBox { id: assessAll; text: qsTr("All people") }
            CheckBox { id: assessLlm; text: qsTr("Use configured LLM"); checked: true }
            Item { Layout.fillWidth: true }
            Button {
                text: qsTr("Run assessment")
                enabled: gca.workspaceInitialized && !gca.busy
                onClicked: gca.runAssessment({
                    persons: appWindow.splitValues(assessPeople.text),
                    allPeople: assessAll.checked,
                    excludePersons: appWindow.splitValues(assessExclude.text),
                    since: assessSince.text,
                    until: assessUntil.text,
                    period: assessPeriod.currentIndex === 0 ? "" : assessPeriod.currentText,
                    branch: assessBranch.text,
                    scope: assessScope.text,
                    timeBasis: assessTimeBasis.currentText,
                    useLlm: assessLlm.checked
                })
            }
        }

        Rectangle { height: 1; color: palette.midlight; Layout.fillWidth: true }

        RowLayout {
            spacing: 28
            Label { text: qsTr("Run: %1").arg(gca.currentRunId || "-"); font.bold: true }
            Label { text: qsTr("Completed: %1").arg(gca.completedItems) }
            Label { text: qsTr("Pending: %1").arg(gca.pendingItems) }
        }
    }
}
