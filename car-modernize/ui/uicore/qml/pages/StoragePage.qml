import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 24
        spacing: 12

        Label {
            text: "Storage"
            font.pixelSize: 32
        }

        Button {
            text: "Refresh"
            onClicked: storageSnapshotModel.refreshNow()
        }

        Label {
            text: `Telemetry samples: ${storageSnapshotModel.telemetrySamples}`
            font.pixelSize: 18
        }

        Label {
            text: `Alerts: ${storageSnapshotModel.alerts}`
            font.pixelSize: 18
        }

        Label {
            text: `Trips: ${storageSnapshotModel.trips} (active: ${storageSnapshotModel.activeTrips})`
            font.pixelSize: 18
        }

        Label {
            text: `Retention (days) - telemetry: ${storageSnapshotModel.telemetryRetentionDays}, trips: ${storageSnapshotModel.tripRetentionDays}, alerts: ${storageSnapshotModel.alertRetentionDays}`
            font.pixelSize: 16
            color: "#94a3b8"
            wrapMode: Text.Wrap
        }

        Rectangle {
            Layout.fillWidth: true
            radius: 6
            color: "#152238"
            implicitHeight: 76

            Column {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 4
                Label {
                    text: `Last alert code: ${storageSnapshotModel.lastAlertCode}`
                    color: "#f1f5f9"
                }
                Label {
                    text: storageSnapshotModel.lastAlertMessage || "No recent alerts"
                    color: "#94a3b8"
                    wrapMode: Text.Wrap
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            radius: 6
            color: "#152238"
            implicitHeight: 76

            Column {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 4
                Label {
                    text: `Latest trip: ${storageSnapshotModel.lastTripId}`
                    color: "#f1f5f9"
                }
                Label {
                    text: `Distance: ${storageSnapshotModel.lastTripDistanceMiles.toFixed(2)} mi (${storageSnapshotModel.lastTripActive ? "active" : "closed"})`
                    color: "#94a3b8"
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            radius: 6
            color: "#0f172a"
            implicitHeight: 180

            Column {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 6

                Label {
                    text: "Recent alerts"
                    color: "#f1f5f9"
                }

                Repeater {
                    model: storageSnapshotModel.recentAlertLines
                    delegate: Label {
                        width: parent.width
                        text: `- ${modelData}`
                        color: "#94a3b8"
                        wrapMode: Text.Wrap
                    }
                }

                Label {
                    visible: storageSnapshotModel.recentAlertLines.length === 0
                    text: "No recent alerts"
                    color: "#64748b"
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            radius: 6
            color: "#0f172a"
            implicitHeight: 180

            Column {
                anchors.fill: parent
                anchors.margins: 12
                spacing: 6

                Label {
                    text: "Recent trips"
                    color: "#f1f5f9"
                }

                Repeater {
                    model: storageSnapshotModel.recentTripLines
                    delegate: Label {
                        width: parent.width
                        text: `- ${modelData}`
                        color: "#94a3b8"
                        wrapMode: Text.Wrap
                    }
                }

                Label {
                    visible: storageSnapshotModel.recentTripLines.length === 0
                    text: "No recent trips"
                    color: "#64748b"
                }
            }
        }
    }
}
