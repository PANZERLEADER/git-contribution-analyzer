import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtCharts

ColumnLayout {
    required property var appWindow
    spacing: 14
    Layout.margins: 28
    Label { text: qsTr("Trends"); font.pixelSize: 24; font.bold: true }
    Loader {
        active: gca.chartsEnabled
        visible: active
        Layout.fillWidth: true
        Layout.preferredHeight: active ? 280 : 0
        sourceComponent: Component {
            ChartView {
                antialiasing: true
                legend.alignment: Qt.AlignBottom
                backgroundColor: palette.base
                plotAreaColor: palette.base

                ValueAxis { id: trendXAxis; min: 1; max: 24; tickCount: 7; labelFormat: "%d" }
                ValueAxis { id: trendYAxis; min: 0; max: Math.max(10, gca.completedItems + gca.pendingItems); tickCount: 6 }

                LineSeries {
                    id: completedSeries
                    name: qsTr("Completed")
                    axisX: trendXAxis
                    axisY: trendYAxis
                }
                LineSeries {
                    id: pendingSeries
                    name: qsTr("Pending")
                    axisX: trendXAxis
                    axisY: trendYAxis
                }
                VXYModelMapper {
                    model: gca.trendsModel
                    series: completedSeries
                    xColumn: 0
                    yColumn: 2
                }
                VXYModelMapper {
                    model: gca.trendsModel
                    series: pendingSeries
                    xColumn: 0
                    yColumn: 3
                }
            }
        }
    }
    ListView {
        model: gca.trendsModel
        clip: true
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: 1
        delegate: Rectangle {
            required property var model
            width: ListView.view.width
            height: 48
            color: index % 2 ? palette.alternateBase : palette.base
            RowLayout {
                anchors.fill: parent
                anchors.margins: 10
                Label { text: model.label || ""; Layout.preferredWidth: 180; font.bold: true }
                Label { text: qsTr("Completed %1").arg(model.completedItems || 0); Layout.fillWidth: true }
                Label { text: qsTr("Pending %1").arg(model.pendingItems || 0); Layout.fillWidth: true }
                Label { text: qsTr("Commits %1").arg(model.commits || 0); Layout.fillWidth: true }
            }
        }
    }
}
