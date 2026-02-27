import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    Component.onCompleted: headlightControlModel.refreshStatus()

    Timer {
        interval: 1200
        repeat: true
        running: true
        onTriggered: headlightControlModel.refreshStatus()
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 24
        spacing: 12

        Label {
            text: "Headlight Bench Control"
            font.pixelSize: 32
        }

        Rectangle {
            Layout.fillWidth: true
            radius: 8
            color: headlightControlModel.faultActive ? "#3f1d1d" : (headlightControlModel.oemOverrideActive ? "#1e293b" : "#153728")
            border.color: headlightControlModel.faultActive ? "#ef4444" : (headlightControlModel.oemOverrideActive ? "#93c5fd" : "#34d399")
            border.width: 1
            implicitHeight: 96

            Column {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 4
                Label {
                    text: `State: ${headlightControlModel.state}`
                    color: "#f8fafc"
                    font.pixelSize: 20
                }
                Label {
                    text: `OEM override: ${headlightControlModel.oemOverrideActive ? "active" : "off"}  Fault: ${headlightControlModel.faultActive ? headlightControlModel.faultCode : "none"}`
                    color: "#cbd5e1"
                    font.pixelSize: 14
                }
                Label {
                    text: `Last update: ${headlightControlModel.lastUpdateMs > 0 ? headlightControlModel.lastUpdateMs : "n/a"}`
                    color: "#94a3b8"
                    font.pixelSize: 13
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            radius: 8
            color: "#111827"
            border.color: "#334155"
            border.width: 1
            implicitHeight: 168

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 8

                Label {
                    text: "Bench Commands"
                    color: "#f8fafc"
                    font.pixelSize: 16
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    Button {
                        text: "UP"
                        enabled: !headlightControlModel.commandInFlight
                        onClicked: headlightControlModel.commandUp()
                    }
                    Button {
                        text: "DOWN"
                        enabled: !headlightControlModel.commandInFlight
                        onClicked: headlightControlModel.commandDown()
                    }
                    Button {
                        text: "FLASH"
                        enabled: !headlightControlModel.commandInFlight
                        onClicked: headlightControlModel.commandFlash()
                    }
                    Button {
                        text: "AUTO"
                        enabled: !headlightControlModel.commandInFlight
                        onClicked: headlightControlModel.commandAuto()
                    }
                    Button {
                        text: "Refresh"
                        enabled: !headlightControlModel.commandInFlight
                        onClicked: headlightControlModel.refreshStatus()
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        text: "OEM override mode"
                        color: "#e2e8f0"
                        Layout.fillWidth: true
                    }
                    Switch {
                        checked: headlightControlModel.oemOverrideActive
                        enabled: !headlightControlModel.commandInFlight
                        onToggled: headlightControlModel.setOemOverride(checked)
                    }
                }

                Label {
                    Layout.fillWidth: true
                    text: `Result: ${headlightControlModel.lastResultText}`
                    color: headlightControlModel.lastCommandOk ? "#86efac" : "#fda4af"
                    wrapMode: Text.Wrap
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            radius: 8
            color: "#0f172a"
            border.color: "#334155"
            border.width: 1
            implicitHeight: 82

            Column {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 3
                Label {
                    text: "Safety note"
                    color: "#f8fafc"
                }
                Label {
                    text: "This page is bench-only. Keep OEM override hardware switch accessible during all physical testing."
                    color: "#94a3b8"
                    wrapMode: Text.Wrap
                }
            }
        }
    }
}
