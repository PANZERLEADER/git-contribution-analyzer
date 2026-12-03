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
        spacing: 22
        anchors.margins: 28

        Label {
            text: qsTr("Overview")
            font.pixelSize: 24
            font.bold: true
        }

        ColumnLayout {
            visible: gca.repositoryPath.length === 0
            Layout.fillWidth: true
            Layout.topMargin: 90
            spacing: 16

            Label {
                text: qsTr("No repository open")
                font.pixelSize: 20
                Layout.alignment: Qt.AlignHCenter
            }

            Button {
                text: qsTr("Choose repository")
                onClicked: appWindow.openRepositoryDialog()
                Layout.alignment: Qt.AlignHCenter
                Accessible.name: text
            }

            Label {
                text: qsTr("Recent repositories")
                visible: gca.recentRepositories.length > 0
                font.bold: true
                Layout.alignment: Qt.AlignHCenter
            }

            Repeater {
                model: gca.recentRepositories
                delegate: Button {
                    required property string modelData
                    text: modelData
                    flat: true
                    Layout.alignment: Qt.AlignHCenter
                    onClicked: gca.openRepository(modelData)
                    Accessible.name: qsTr("Open %1").arg(modelData)
                }
            }
        }

        RowLayout {
            visible: gca.repositoryPath.length > 0
            Layout.fillWidth: true
            spacing: 0

            ColumnLayout {
                Layout.fillWidth: true
                Label { text: qsTr("Commits"); color: palette.mid }
                Label { text: gca.indexedCommits; font.pixelSize: 28; font.bold: true }
            }
            Rectangle { width: 1; height: 52; color: palette.midlight }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 20
                Label { text: qsTr("People"); color: palette.mid }
                Label { text: gca.identityCount; font.pixelSize: 28; font.bold: true }
            }
            Rectangle { width: 1; height: 52; color: palette.midlight }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 20
                Label { text: qsTr("Unresolved"); color: palette.mid }
                Label { text: gca.unresolvedIdentityCount; font.pixelSize: 28; font.bold: true }
            }
            Rectangle { width: 1; height: 52; color: palette.midlight }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 20
                Label { text: qsTr("Index"); color: palette.mid }
                Label { text: gca.indexStatus; font.pixelSize: 18; font.bold: true }
            }
        }

        Rectangle {
            visible: gca.repositoryPath.length > 0
            height: 1
            color: palette.midlight
            Layout.fillWidth: true
        }

        RowLayout {
            visible: gca.repositoryPath.length > 0
            spacing: 10

            Button {
                text: qsTr("Initialize")
                visible: !gca.workspaceInitialized
                enabled: !gca.busy
                onClicked: gca.initializeRepository()
            }
            Button {
                text: qsTr("Sync")
                visible: gca.workspaceInitialized
                enabled: !gca.busy
                onClicked: gca.syncRepository()
            }
            Button {
                text: qsTr("Rebuild index")
                visible: gca.workspaceInitialized
                enabled: !gca.busy
                onClicked: gca.rebuildIndex()
            }
            Button {
                text: qsTr("Doctor")
                enabled: !gca.busy
                onClicked: gca.runDoctor()
            }
        }

        TextArea {
            visible: gca.currentReportJson.length > 0 && appWindow.pageIndex === 0
            text: gca.currentReportJson
            readOnly: true
            wrapMode: TextEdit.NoWrap
            font.family: "monospace"
            Layout.fillWidth: true
            Layout.preferredHeight: 300
        }
    }
}
