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
        spacing: 12
        Label {
            text: appWindow.tr("Interface language")
            font.pixelSize: 18
            font.bold: true
            Layout.fillWidth: true
        }
        ComboBox {
            id: languageCombo
            model: [
                { value: "auto", label: appWindow.tr("Follow system (Auto)") },
                { value: "zh-CN", label: appWindow.tr("Simplified Chinese (zh-CN)") },
                { value: "en-US", label: appWindow.tr("English (en-US)") }
            ]
            textRole: "label"
            currentIndex: gca.uiLanguage === "zh-CN" ? 1 : (gca.uiLanguage === "en-US" ? 2 : 0)
            onActivated: function(idx) {
                if (idx === 1) {
                    gca.setUiLanguage("zh-CN")
                } else if (idx === 2) {
                    gca.setUiLanguage("en-US")
                } else {
                    gca.setUiLanguage("auto")
                }
            }
        }
    }

    Rectangle { height: 1; color: palette.midlight; Layout.fillWidth: true }

    RowLayout {
        Layout.fillWidth: true
        Label { text: appWindow.tr("Providers"); font.pixelSize: 24; font.bold: true; Layout.fillWidth: true }
        Button { text: appWindow.tr("Refresh"); onClicked: gca.refreshProviders() }
        Button { text: appWindow.tr("Test selected"); onClicked: gca.testProvider() }
    }
    ListView {
        model: gca.providersModel
        clip: true
        Layout.fillWidth: true
        Layout.preferredHeight: 240
        delegate: Rectangle {
            required property var model
            width: ListView.view.width
            height: 48
            color: index % 2 ? palette.alternateBase : palette.base
            RowLayout {
                anchors.fill: parent
                anchors.margins: 10
                Label { text: model.id || ""; font.bold: true; Layout.fillWidth: true }
                Label { text: model.selected ? appWindow.tr("Selected") : appWindow.tr("Available"); Layout.preferredWidth: 100 }
                Label { text: model.localExecution ? appWindow.tr("Local") : appWindow.tr("Remote"); Layout.preferredWidth: 90 }
                Label { text: model.requiresApiKey ? appWindow.tr("API key required") : appWindow.tr("No API key"); Layout.preferredWidth: 130 }
            }
        }
    }
    Rectangle { height: 1; color: palette.midlight; Layout.fillWidth: true }
    Label { text: appWindow.tr("Recent repositories"); font.pixelSize: 18; font.bold: true }
    Repeater {
        model: gca.recentRepositories
        delegate: Label { required property string modelData; text: modelData; elide: Text.ElideMiddle; Layout.fillWidth: true }
    }
    Button { text: appWindow.tr("Clear recent repositories"); onClicked: gca.clearRecentRepositories(); Layout.alignment: Qt.AlignLeft }
}
