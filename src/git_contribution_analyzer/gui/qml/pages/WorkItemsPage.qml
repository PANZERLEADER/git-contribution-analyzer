import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtCharts

SplitView {
    required property var appWindow
    orientation: Qt.Horizontal

    ColumnLayout {
        SplitView.fillWidth: true
        SplitView.minimumWidth: 280
        spacing: 10
        Layout.margins: 20
        Label { text: qsTr("Work items"); font.pixelSize: 22; font.bold: true }
        TextField { placeholderText: qsTr("Filter work items"); onTextChanged: gca.workItemsModel.set_filter(text); Layout.fillWidth: true }
        ListView {
            model: gca.workItemsModel
            clip: true
            Layout.fillWidth: true
            Layout.fillHeight: true
            delegate: ItemDelegate {
                required property var model
                width: ListView.view.width
                text: (model.title || model.id || "") + "  " + (model.difficulty || "")
            }
        }
    }
    ColumnLayout {
        SplitView.fillWidth: true
        SplitView.minimumWidth: 280
        spacing: 10
        Layout.margins: 20
        Label { text: qsTr("Evidence"); font.pixelSize: 22; font.bold: true }
        TextField { placeholderText: qsTr("Filter evidence"); onTextChanged: gca.evidenceModel.set_filter(text); Layout.fillWidth: true }
        ListView {
            model: gca.evidenceModel
            clip: true
            Layout.fillWidth: true
            Layout.fillHeight: true
            delegate: ItemDelegate {
                required property var model
                width: ListView.view.width
                text: (model.id || "") + "  " + (model.summary || "")
            }
        }
    }
}
