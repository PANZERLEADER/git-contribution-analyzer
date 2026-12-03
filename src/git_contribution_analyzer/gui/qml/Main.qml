import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtCharts
import "pages"

ApplicationWindow {
    id: window
    width: 1280
    height: 820
    minimumWidth: 760
    minimumHeight: 560
    visible: true
    title: window.tr("Git Contribution Analyzer")
    color: palette.window

    property int pageIndex: 0
    property string exportRunId: gca.currentRunId
    property string exportFormat: "markdown"
    property string transientMessage: ""

    function tr(text) { return gca.translate(text, gca.effectiveUiLanguage) }
    function openRepositoryDialog() { repositoryDialog.open() }
    function openPortfolioDialog() { portfolioDialog.open() }
    function openExportDialog() { exportDialog.open() }

    function splitValues(value) {
        return value.split(",").map(item => item.trim()).filter(item => item.length > 0)
    }

    Connections {
        target: gca
        function onNotification(message) {
            transientMessage = message
            notificationTimer.restart()
        }
    }

    Timer {
        id: notificationTimer
        interval: 3500
        onTriggered: transientMessage = ""
    }

    FolderDialog {
        id: repositoryDialog
        title: window.tr("Open Git repository")
        onAccepted: gca.openRepository(selectedFolder.toString())
    }

    FolderDialog {
        id: portfolioDialog
        title: window.tr("Open Portfolio directory")
        onAccepted: gca.openPortfolio(selectedFolder.toString())
    }

    FileDialog {
        id: exportDialog
        title: window.tr("Export report")
        fileMode: FileDialog.SaveFile
        nameFilters: exportFormat === "html"
            ? [qsTr("HTML files (*.html)")]
            : exportFormat === "csv"
              ? [qsTr("CSV files (*.csv)")]
              : exportFormat === "json"
                ? [qsTr("JSON files (*.json)")]
                : [qsTr("Markdown files (*.md)")]
        onAccepted: gca.exportRun(exportRunId, exportFormat, selectedFile.toString(), false, false)
    }

    header: ToolBar {
        height: 58

        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 16
            anchors.rightMargin: 16
            spacing: 12

            ToolButton {
                text: "GCA"
                font.pixelSize: 18
                font.bold: true
                onClicked: pageIndex = 0
                Accessible.name: qsTr("Open overview")
            }

            Rectangle {
                width: 1
                height: 26
                color: palette.midlight
            }

            ColumnLayout {
                spacing: 0
                Layout.fillWidth: true

                Label {
                    text: gca.repositoryName
                    font.bold: true
                    elide: Text.ElideMiddle
                    Layout.fillWidth: true
                }

                Label {
                    text: gca.repositoryPath
                    visible: gca.repositoryPath.length > 0
                    color: palette.mid
                    font.pixelSize: 11
                    elide: Text.ElideMiddle
                    Layout.fillWidth: true
                }
            }

            RowLayout {
                visible: gca.busy
                spacing: 8

                BusyIndicator {
                    running: gca.busy
                    implicitWidth: 28
                    implicitHeight: 28
                }

                Label {
                    text: gca.taskMessage
                    elide: Text.ElideRight
                    Layout.maximumWidth: 220
                }

                Button {
                    text: window.tr("Cancel")
                    onClicked: gca.cancelTask("")
                    Accessible.name: text
                }
            }

            Button {
                text: window.tr("Sync")
                enabled: gca.workspaceInitialized && !gca.busy
                onClicked: gca.syncRepository()
                Accessible.name: text
            }

            Button {
                text: window.tr("Open")
                onClicked: repositoryDialog.open()
                Accessible.name: window.tr("Open repository")
            }
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Pane {
            id: navigation
            Layout.preferredWidth: window.width < 900 ? 64 : 210
            Layout.fillHeight: true
            padding: 10

            ColumnLayout {
                anchors.fill: parent
                spacing: 3

                Repeater {
                    model: [
                        {label: window.tr("Overview"), shortLabel: "O"},
                        {label: window.tr("Portfolio"), shortLabel: "PF"},
                        {label: window.tr("Structure"), shortLabel: "ST"},
                        {label: window.tr("Assessment"), shortLabel: "A"},
                        {label: window.tr("Trends"), shortLabel: "T"},
                        {label: window.tr("People"), shortLabel: "P"},
                        {label: window.tr("Work items"), shortLabel: "W"},
                        {label: window.tr("Runs"), shortLabel: "R"},
                        {label: window.tr("Resume"), shortLabel: "CV"},
                        {label: window.tr("Recap & Brag"), shortLabel: "RB"},
                        {label: window.tr("Outcomes"), shortLabel: "OC"},
                        {label: window.tr("Claim Audit"), shortLabel: "AU"},
                        {label: window.tr("Wrapped & Spotlight"), shortLabel: "WS"},
                        {label: window.tr("Settings"), shortLabel: "S"}
                    ]

                    delegate: Button {
                        required property var modelData
                        required property int index
                        text: navigation.width < 100 ? modelData.shortLabel : modelData.label
                        flat: true
                        highlighted: pageIndex === index
                        Layout.fillWidth: true
                        Layout.preferredHeight: 42
                        onClicked: pageIndex = index
                        ToolTip.visible: hovered && navigation.width < 100
                        ToolTip.text: modelData.label
                        Accessible.name: modelData.label
                    }
                }

                Item { Layout.fillHeight: true }

                Label {
                    text: "v" + gca.appVersion
                    color: palette.mid
                    Layout.alignment: Qt.AlignHCenter
                }
            }
        }

        Rectangle {
            width: 1
            Layout.fillHeight: true
            color: palette.midlight
        }

        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true

            ColumnLayout {
                anchors.fill: parent
                spacing: 0

                Rectangle {
                    visible: gca.errorMessage.length > 0
                    color: palette.alternateBase
                    Layout.fillWidth: true
                    implicitHeight: errorRow.implicitHeight + 20

                    RowLayout {
                        id: errorRow
                        anchors.fill: parent
                        anchors.margins: 10

                        Label {
                            text: gca.errorMessage
                            color: "#b42318"
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }

                        ToolButton {
                            text: "X"
                            onClicked: gca.clearError()
                            Accessible.name: qsTr("Dismiss error")
                        }
                    }
                }

                StackLayout {
                    currentIndex: pageIndex
                    Layout.fillWidth: true
                    Layout.fillHeight: true

                    OverviewPage { appWindow: window }
                    PortfolioPage { appWindow: window }
                    StructurePage { appWindow: window }
                    AssessmentPage { appWindow: window }
                    TrendsPage { appWindow: window }
                    PeoplePage { appWindow: window }
                    WorkItemsPage { appWindow: window }
                    RunsPage { appWindow: window }
                    ResumePage { appWindow: window }
                    RecapBragPage { appWindow: window }
                    OutcomesPage { appWindow: window }
                    ClaimAuditPage { appWindow: window }
                    WrappedSpotlightPage { appWindow: window }
                    SettingsPage { appWindow: window }
                }

                Label {
                    visible: transientMessage.length > 0
                    text: transientMessage
                    color: palette.highlightedText
                    background: Rectangle { color: palette.highlight; radius: 4 }
                    padding: 10
                    Layout.alignment: Qt.AlignHCenter
                    Layout.bottomMargin: 10
                }
            }
        }
    }
}
