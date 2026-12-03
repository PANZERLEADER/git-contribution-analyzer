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
        Label { text: qsTr("People"); font.pixelSize: 24; font.bold: true; Layout.fillWidth: true }
        Button { text: qsTr("Refresh"); onClicked: gca.refreshIdentities() }
    }
    TextField {
        placeholderText: qsTr("Filter people")
        onTextChanged: gca.peopleModel.set_filter(text)
        Layout.fillWidth: true
    }
    ListView {
        model: gca.peopleModel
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
                anchors.margins: 10
                Label { text: model.name || ""; font.bold: true; Layout.fillWidth: true }
                Label { text: model.email || ""; Layout.fillWidth: true }
                Label { text: model.kind || ""; Layout.preferredWidth: 90 }
                Label { text: model.confirmed ? qsTr("Confirmed") : qsTr("Unresolved"); Layout.preferredWidth: 100 }
            }
        }
    }
    RowLayout {
        TextField { id: aliasName; placeholderText: qsTr("Alias name"); Layout.fillWidth: true }
        TextField { id: aliasEmail; placeholderText: qsTr("Alias email"); Layout.fillWidth: true }
        TextField { id: personName; placeholderText: qsTr("Person name"); Layout.fillWidth: true }
        TextField { id: personEmail; placeholderText: qsTr("Person email"); Layout.fillWidth: true }
        Button { text: qsTr("Map"); onClicked: gca.mapIdentity(aliasName.text, aliasEmail.text, personName.text, personEmail.text) }
    }
    RowLayout {
        TextField { id: mergeSources; placeholderText: qsTr("Source selectors"); Layout.fillWidth: true }
        TextField { id: mergeTarget; placeholderText: qsTr("Target selector"); Layout.fillWidth: true }
        Button { text: qsTr("Preview merge"); onClicked: gca.mergeIdentities(mergeSources.text, mergeTarget.text, true) }
        Button { text: qsTr("Merge"); onClicked: mergeConfirm.open() }
    }
    RowLayout {
        TextField { id: unmergeId; placeholderText: qsTr("Merge event ID"); Layout.fillWidth: true }
        Button { text: qsTr("Merge history"); onClicked: gca.listIdentityMerges("ALL") }
        Button { text: qsTr("Undo merge"); onClicked: gca.unmergeIdentity(unmergeId.text) }
    }
    Dialog {
        id: mergeConfirm
        title: qsTr("Confirm identity merge")
        standardButtons: Dialog.Ok | Dialog.Cancel
        onAccepted: gca.mergeIdentities(mergeSources.text, mergeTarget.text, false)
        Label { text: qsTr("Merge selected source identities into the target?"); wrapMode: Text.WordWrap }
    }
}
