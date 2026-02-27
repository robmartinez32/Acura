import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 24
        spacing: 14

        Label {
            text: "Now Driving"
            font.pixelSize: 34
        }

        Label {
            text: `Speed: ${Math.round(telemetrySnapshotModel.speedMph)} mph`
            font.pixelSize: 52
        }

        Label {
            text: `Confidence: ${Math.round(telemetrySnapshotModel.speedConfidence * 100)}%`
            font.pixelSize: 18
        }

        Label {
            text: `Sources: ${telemetrySnapshotModel.sourceSummary}`
            font.pixelSize: 18
        }

        Label {
            text: `RPM: ${Math.round(telemetrySnapshotModel.engineRpm)} (${Math.round(telemetrySnapshotModel.engineRpmConfidence * 100)}%)`
            font.pixelSize: 18
        }

        Label {
            text: `Coolant: ${telemetrySnapshotModel.coolantTempC.toFixed(1)} C (${Math.round(telemetrySnapshotModel.coolantTempConfidence * 100)}%)`
            font.pixelSize: 18
        }

        Label {
            text: `Battery: ${telemetrySnapshotModel.batteryVoltageV.toFixed(2)} V (${Math.round(telemetrySnapshotModel.batteryVoltageConfidence * 100)}%)`
            font.pixelSize: 18
        }

        Label {
            text: `Fuel: ${telemetrySnapshotModel.fuelLevelPct.toFixed(1)}% (${Math.round(telemetrySnapshotModel.fuelLevelConfidence * 100)}%)`
            font.pixelSize: 18
        }

        Label {
            text: `OBD: ${telemetrySnapshotModel.obdLinkState} (${telemetrySnapshotModel.obdConnected ? "connected" : "disconnected"})`
            font.pixelSize: 18
        }

        Label {
            text: `OBD latency: ${telemetrySnapshotModel.obdLastPollLatencyMs.toFixed(1)} ms | speed age: ${telemetrySnapshotModel.obdSpeedPidAgeMs} ms | rpm age: ${telemetrySnapshotModel.obdRpmPidAgeMs} ms`
            font.pixelSize: 18
        }

        Label {
            text: `Trip: ${telemetrySnapshotModel.tripActive ? "active" : "idle"}`
            font.pixelSize: 18
        }

        Label {
            text: `Trip distance: ${telemetrySnapshotModel.tripDistanceMiles.toFixed(2)} mi`
            font.pixelSize: 18
        }

        Label {
            text: `Trip duration: ${telemetrySnapshotModel.tripDurationMinutes.toFixed(1)} min`
            font.pixelSize: 18
        }

        Button {
            text: "Refresh Telemetry"
            onClicked: telemetrySnapshotModel.refreshNow()
        }
    }
}
