import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

ScrollView {
    required property var appWindow
    contentWidth: availableWidth

    ColumnLayout {
        width: parent.width
        spacing: 16
        anchors.margins: 28

        RowLayout {
            Layout.fillWidth: true
            spacing: 12

            Label {
                text: appWindow.tr("Multi-Repository Portfolio")
                font.pixelSize: 24
                font.bold: true
                Layout.fillWidth: true
            }

            Button {
                text: appWindow.tr("Choose portfolio")
                onClicked: appWindow.openPortfolioDialog()
            }

            Button {
                text: appWindow.tr("Sync Portfolio")
                enabled: gca.portfolioPath.length > 0 && !gca.busy
                onClicked: gca.syncPortfolio(false, 2)
            }
        }

        Pane {
            visible: gca.portfolioPath.length === 0
            Layout.fillWidth: true
            ColumnLayout {
                width: parent.width
                spacing: 10
                Label {
                    text: appWindow.tr("No portfolio open")
                    font.pixelSize: 16
                    font.bold: true
                }
                Button {
                    text: appWindow.tr("Choose portfolio")
                    onClicked: appWindow.openPortfolioDialog()
                }
                Label {
                    text: appWindow.tr("Recent portfolios")
                    visible: gca.recentPortfolios.length > 0
                    font.bold: true
                }
                Repeater {
                    model: gca.recentPortfolios
                    delegate: Button {
                        required property string modelData
                        text: modelData
                        flat: true
                        onClicked: gca.openPortfolio(modelData)
                    }
                }
            }
        }

        Pane {
            visible: gca.portfolioPath.length > 0
            Layout.fillWidth: true
            ColumnLayout {
                width: parent.width
                spacing: 6
                Label {
                    text: gca.portfolioName
                    font.pixelSize: 18
                    font.bold: true
                }
                Label {
                    text: gca.portfolioPath
                    color: palette.mid
                    elide: Text.ElideMiddle
                    Layout.fillWidth: true
                }
                Label {
                    text: gca.portfolioSummary
                    visible: gca.portfolioSummary.length > 0
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }
            }
        }

        Label {
            text: appWindow.tr("Configured repositories")
            visible: gca.portfolioPath.length > 0
            font.pixelSize: 16
            font.bold: true
        }

        ListView {
            visible: gca.portfolioPath.length > 0
            model: gca.portfolioReposModel
            clip: true
            Layout.fillWidth: true
            Layout.preferredHeight: 160
            delegate: Rectangle {
                required property var model
                width: ListView.view.width
                height: 40
                color: index % 2 ? palette.alternateBase : palette.base
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 8
                    Label { text: model.repoKey || ""; font.bold: true; Layout.fillWidth: true }
                    Label { text: model.group || ""; Layout.preferredWidth: 140 }
                    Label {
                        text: model.workspaceInitialized ? "OK" : "NOT INIT"
                        Layout.preferredWidth: 90
                    }
                    Label { text: String(model.indexedCommits || 0); Layout.preferredWidth: 70 }
                }
            }
        }

        GridLayout {
            visible: gca.portfolioPath.length > 0
            columns: 2
            columnSpacing: 12
            rowSpacing: 8
            Layout.fillWidth: true

            Label { text: appWindow.tr("Person selector (name or email)") }
            TextField { id: portfolioPerson; placeholderText: "Alice / alice@example.com"; Layout.fillWidth: true }

            Label { text: appWindow.tr("Target role") }
            TextField { id: portfolioRole; placeholderText: "Senior Backend Engineer"; Layout.fillWidth: true }

            Label { text: appWindow.tr("Language") }
            ComboBox { id: portfolioLang; model: ["zh-CN", "en-US"] }

            Label { text: appWindow.tr("Style") }
            ComboBox { id: portfolioStyle; model: ["star", "xyz", "concise"] }

            Label { text: appWindow.tr("Resume markdown file (optional)") }
            TextField { id: portfolioResumeFile; placeholderText: "portfolio-resume.md"; Layout.fillWidth: true }
        }

        RowLayout {
            visible: gca.portfolioPath.length > 0
            spacing: 10
            Button {
                text: appWindow.tr("Assess Portfolio")
                enabled: !gca.busy
                onClicked: gca.assessPortfolio({
                    person: portfolioPerson.text,
                    language: portfolioLang.currentText,
                    openHtml: false
                })
            }
            Button {
                text: appWindow.tr("Generate Portfolio Resume")
                enabled: !gca.busy
                onClicked: gca.generatePortfolioResume({
                    person: portfolioPerson.text,
                    targetRole: portfolioRole.text,
                    language: portfolioLang.currentText,
                    style: portfolioStyle.currentText,
                    openHtml: false
                })
            }
            Button {
                text: appWindow.tr("Verify Citations")
                enabled: !gca.busy
                onClicked: gca.verifyPortfolio({
                    resumeFile: portfolioResumeFile.text
                })
            }
            Button {
                text: appWindow.tr("Open HTML Preview")
                enabled: gca.lastPortfolioHtmlPath.length > 0
                onClicked: gca.openLocalReport(gca.lastPortfolioHtmlPath)
            }
        }

        Label {
            text: appWindow.tr("Portfolio output")
            visible: gca.portfolioOutput.length > 0
            font.pixelSize: 16
            font.bold: true
        }

        TextArea {
            visible: gca.portfolioOutput.length > 0
            text: gca.portfolioOutput
            readOnly: true
            wrapMode: TextEdit.Wrap
            Layout.fillWidth: true
            Layout.preferredHeight: 240
        }
    }
}
