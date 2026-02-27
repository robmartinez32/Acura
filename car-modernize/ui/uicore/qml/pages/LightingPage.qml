import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    property int selectedR: 40
    property int selectedG: 120
    property int selectedB: 255
    property string selectedMode: "static"

    function applySelected(presetId) {
        lightingControlModel.applyMode(
                    presetId,
                    selectedMode,
                    selectedR,
                    selectedG,
                    selectedB,
                    brightnessSlider.value)
    }

    readonly property bool movingLockout: telemetrySnapshotModel.speedMph > 2.0

    Component.onCompleted: lightingControlModel.refreshStatus()

    Timer {
        interval: 2500
        repeat: true
        running: true
        onTriggered: lightingControlModel.refreshStatus()
    }

    Connections {
        target: lightingControlModel
        function onStatusChanged() {
            if (!brightnessSlider.pressed && lightingControlModel.currentBrightnessPct >= 0) {
                brightnessSlider.value = lightingControlModel.currentBrightnessPct
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 24
        spacing: 12

        Label {
            text: "Lighting Control"
            font.pixelSize: 32
        }

        Rectangle {
            Layout.fillWidth: true
            radius: 8
            color: movingLockout ? "#3f1d1d" : "#153728"
            border.color: movingLockout ? "#ef4444" : "#34d399"
            border.width: 1
            implicitHeight: 74

            Column {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 2
                Label {
                    text: movingLockout ? "Vehicle moving: unsafe effects locked" : "Vehicle parked/slow: normal effects allowed"
                    color: "#f8fafc"
                    font.pixelSize: 17
                }
                Label {
                    text: `Speed source: ${telemetrySnapshotModel.sourceSummary} (${Math.round(telemetrySnapshotModel.speedMph)} mph), mode=${lightingControlModel.currentMode}`
                    color: "#cbd5e1"
                    font.pixelSize: 14
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            radius: 8
            color: "#0f172a"
            border.color: "#334155"
            border.width: 1
            implicitHeight: 144

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 8

                Label {
                    text: "Safety Overrides"
                    color: "#f8fafc"
                    font.pixelSize: 16
                }

                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        text: "Unsafe mode override"
                        color: "#e2e8f0"
                        Layout.fillWidth: true
                    }
                    Switch {
                        id: unsafeOverrideSwitch
                        checked: lightingControlModel.unsafeOverrideUnlocked
                        onToggled: lightingControlModel.unsafeOverrideUnlocked = checked
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        text: "Allow while driving"
                        color: "#e2e8f0"
                        Layout.fillWidth: true
                    }
                    Switch {
                        id: allowWhileDrivingSwitch
                        enabled: unsafeOverrideSwitch.checked
                        checked: lightingControlModel.allowWhileDriving
                        onToggled: lightingControlModel.allowWhileDriving = checked
                    }
                }

                Label {
                    Layout.fillWidth: true
                    text: movingLockout ? "Driving lockout active. Service-side safety gate still enforces downgrade for unsafe requests." : "Override unlock is persisted to settings and sent to LightingService."
                    color: "#94a3b8"
                    wrapMode: Text.Wrap
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            radius: 8
            color: "#111827"
            border.color: "#374151"
            border.width: 1
            implicitHeight: 234

            Column {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 10
                Label {
                    text: "Live LightingService Command"
                    color: "#f8fafc"
                }

                RowLayout {
                    spacing: 10
                    Label {
                        text: "Color"
                        color: "#cbd5e1"
                    }
                    Rectangle {
                        width: 28
                        height: 20
                        radius: 4
                        color: Qt.rgba(selectedR / 255.0, selectedG / 255.0, selectedB / 255.0, 1.0)
                        border.color: "#94a3b8"
                        border.width: 1
                    }
                    Repeater {
                        model: [
                            { "label": "Blue", "r": 30, "g": 144, "b": 255 },
                            { "label": "Red", "r": 255, "g": 80, "b": 80 },
                            { "label": "Amber", "r": 255, "g": 160, "b": 40 },
                            { "label": "Cyan", "r": 40, "g": 220, "b": 220 }
                        ]
                        delegate: Button {
                            required property var modelData
                            text: modelData.label
                            onClicked: {
                                selectedR = modelData.r
                                selectedG = modelData.g
                                selectedB = modelData.b
                            }
                        }
                    }
                }

                RowLayout {
                    spacing: 8
                    Label {
                        text: "Mode"
                        color: "#cbd5e1"
                    }
                    Repeater {
                        model: ["off", "static", "breath", "rainbow", "music"]
                        delegate: Button {
                            required property string modelData
                            text: modelData
                            highlighted: selectedMode === modelData
                            onClicked: selectedMode = modelData
                        }
                    }
                }

                RowLayout {
                    spacing: 8
                    Label {
                        text: `Brightness ${Math.round(brightnessSlider.value)}%`
                        color: "#cbd5e1"
                        Layout.preferredWidth: 210
                    }
                    Slider {
                        id: brightnessSlider
                        from: 0
                        to: 100
                        value: 20
                        stepSize: 1
                        Layout.fillWidth: true
                    }
                    Button {
                        text: "Apply"
                        enabled: !lightingControlModel.commandInFlight
                        onClicked: applySelected(`ui-${selectedMode}`)
                    }
                    Button {
                        text: "Refresh"
                        enabled: !lightingControlModel.commandInFlight
                        onClicked: lightingControlModel.refreshStatus()
                    }
                }

                Label {
                    text: `Result: ${lightingControlModel.lastResultText}`
                    color: lightingControlModel.lastCommandOk ? "#86efac" : "#fda4af"
                    wrapMode: Text.Wrap
                }

                Label {
                    text: `Active: ${lightingControlModel.currentMode} ${lightingControlModel.currentColorHex} @ ${Math.round(lightingControlModel.currentBrightnessPct)}% unsafe=${lightingControlModel.unsafeModeEnabled ? "true" : "false"}`
                    color: "#9ca3af"
                    wrapMode: Text.Wrap
                }
            }
        }
    }
}
