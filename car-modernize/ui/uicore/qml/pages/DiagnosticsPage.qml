import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    function detailValue(details, key, fallbackValue) {
        const prefix = key + "="
        const parts = details.split("; ")
        for (let i = 0; i < parts.length; i++) {
            if (parts[i].startsWith(prefix)) {
                return parts[i].slice(prefix.length)
            }
        }
        return fallbackValue
    }

    function boolText(value) {
        if (value === "true" || value === true) {
            return "on"
        }
        if (value === "false" || value === false) {
            return "off"
        }
        return `${value}`
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 24
        spacing: 10

        Label {
            text: "Diagnostics"
            font.pixelSize: 32
        }

        Button {
            text: "Refresh"
            onClicked: serviceHealthModel.refreshNow()
        }

        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 8
            model: serviceHealthModel

            delegate: Rectangle {
                required property string serviceName
                required property string status
                required property string details
                required property double ageMs

                property bool isVoice: serviceName === "voiced"
                property bool isLighting: serviceName === "lightingd"
                property bool isHeadlight: serviceName === "headlightd"
                property bool isTelemetry: serviceName === "telemetryd"

                width: ListView.view.width
                height: isVoice ? 110 : (isLighting ? 98 : (isHeadlight ? 102 : (isTelemetry ? 132 : 62)))
                radius: 6
                color: "#152238"

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 4

                    RowLayout {
                        Layout.fillWidth: true
                        Label {
                            text: serviceName
                            color: "#f1f5f9"
                            Layout.preferredWidth: 180
                        }
                        Label {
                            text: status
                            color: status === "ok" ? "#34d399" : (status === "stale" ? "#fbbf24" : "#fb7185")
                            Layout.preferredWidth: 90
                        }
                        Label {
                            text: ageMs >= 0 ? `${Math.round(ageMs)} ms` : "n/a"
                            color: "#cbd5e1"
                            Layout.preferredWidth: 120
                        }
                        Label {
                            text: details
                            visible: !isVoice && !isLighting && !isHeadlight && !isTelemetry
                            color: "#94a3b8"
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                        }
                    }

                    RowLayout {
                        visible: isVoice
                        Layout.fillWidth: true
                        spacing: 12
                        Label {
                            text: `PTT ${detailValue(details, "ptt_ok_count", "0")}/${detailValue(details, "ptt_error_count", "0")}`
                            color: "#93c5fd"
                        }
                        Label {
                            text: `intent ${detailValue(details, "last_intent_name", "none")}`
                            color: "#93c5fd"
                        }
                        Label {
                            text: `mic ${boolText(detailValue(details, "mic_muted", "false"))}`
                            color: detailValue(details, "mic_muted", "false") === "true" ? "#fb7185" : "#34d399"
                        }
                        Label {
                            text: `privacy ${boolText(detailValue(details, "privacy_mode", "true"))}`
                            color: "#93c5fd"
                        }
                        Label {
                            text: `cloud ${boolText(detailValue(details, "cloud_enabled", "false"))}`
                            color: "#93c5fd"
                        }
                        Label {
                            text: `stt ${detailValue(details, "last_stt_backend", "none")}`
                            color: "#93c5fd"
                        }
                        Label {
                            text: `tts ${detailValue(details, "last_tts_backend", "none")}`
                            color: "#93c5fd"
                        }
                    }

                    Label {
                        visible: isVoice
                        Layout.fillWidth: true
                        text: `last=${detailValue(details, "last_command_result", "none")} source=${detailValue(details, "voice_state_source", "config")}`
                        color: "#94a3b8"
                        elide: Text.ElideRight
                    }

                    RowLayout {
                        visible: isLighting
                        Layout.fillWidth: true
                        spacing: 12

                        Label {
                            text: `link ${detailValue(details, "transport_link_state", "unknown")}`
                            color: "#93c5fd"
                        }
                        Label {
                            text: `ack ${detailValue(details, "transport_ack_count", "0")}`
                            color: "#93c5fd"
                        }
                        Label {
                            text: `err ${detailValue(details, "transport_error_count", "0")}`
                            color: detailValue(details, "transport_error_count", "0") === "0" ? "#34d399" : "#fb7185"
                        }
                        Label {
                            text: `retry ${detailValue(details, "transport_next_retry_ms", "0")} ms`
                            color: "#93c5fd"
                        }
                        Label {
                            text: `backend ${detailValue(details, "transport_backend", "disabled")}`
                            color: "#93c5fd"
                        }
                    }

                    Label {
                        visible: isLighting
                        Layout.fillWidth: true
                        text: `last=${detailValue(details, "transport_last_error", "none")} safety=${detailValue(details, "last_safety_reason", "none")} moving=${boolText(detailValue(details, "vehicle_moving", "unknown"))}`
                        color: "#94a3b8"
                        elide: Text.ElideRight
                    }

                    RowLayout {
                        visible: isHeadlight
                        Layout.fillWidth: true
                        spacing: 12

                        Label {
                            text: `state ${detailValue(details, "headlight_state", "DOWN")}`
                            color: "#93c5fd"
                        }
                        Label {
                            text: `oem ${boolText(detailValue(details, "oem_override_active", "false"))}`
                            color: detailValue(details, "oem_override_active", "false") === "true" ? "#fbbf24" : "#34d399"
                        }
                        Label {
                            text: `fault ${boolText(detailValue(details, "fault_active", "false"))}`
                            color: detailValue(details, "fault_active", "false") === "true" ? "#fb7185" : "#34d399"
                        }
                        Label {
                            text: `cmd ${detailValue(details, "last_command_result", "none")}`
                            color: "#93c5fd"
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                        }
                    }

                    Label {
                        visible: isHeadlight
                        Layout.fillWidth: true
                        text: `fault_code=${detailValue(details, "fault_code", "none")} ignition=${boolText(detailValue(details, "ignition_on", "true"))} retract_req=${boolText(detailValue(details, "down_requested_on_ignition_off", "false"))}`
                        color: "#94a3b8"
                        elide: Text.ElideRight
                    }

                    RowLayout {
                        visible: isTelemetry
                        Layout.fillWidth: true
                        spacing: 10
                        Label {
                            text: `rpm ${detailValue(details, "latest_rpm", "0")}`
                            color: "#93c5fd"
                        }
                        Label {
                            text: `coolant ${detailValue(details, "latest_coolant_c", "0")} C`
                            color: "#93c5fd"
                        }
                        Label {
                            text: `battery ${detailValue(details, "latest_battery_v", "0")} V`
                            color: "#93c5fd"
                        }
                        Label {
                            text: `fuel ${detailValue(details, "latest_fuel_pct", "0")}%`
                            color: "#93c5fd"
                        }
                        Label {
                            text: `alerts ${detailValue(details, "pending_alert_count", "0")}`
                            color: detailValue(details, "pending_alert_count", "0") === "0" ? "#34d399" : "#fbbf24"
                        }
                    }

                    Label {
                        visible: isTelemetry
                        Layout.fillWidth: true
                        text: `analog=${boolText(detailValue(details, "analog_frontend_enabled", "false"))} obd=${boolText(detailValue(details, "obd_source_enabled", "false"))} fuel_clamp=${boolText(detailValue(details, "fuel_jump_clamped", "false"))} last_alert=${detailValue(details, "last_alert_code", "none")}`
                        color: "#94a3b8"
                        elide: Text.ElideRight
                    }

                    RowLayout {
                        visible: isTelemetry
                        Layout.fillWidth: true
                        spacing: 10
                        Label {
                            text: `obd_link ${detailValue(details, "obd_link_state", "disabled")}`
                            color: detailValue(details, "obd_connected", "false") === "true" ? "#34d399" : "#fbbf24"
                        }
                        Label {
                            text: `lat ${detailValue(details, "obd_last_poll_latency_ms", "0")} ms`
                            color: "#93c5fd"
                        }
                        Label {
                            text: `speed_age ${detailValue(details, "obd_pid_speed_age_ms", "-1")} ms`
                            color: "#93c5fd"
                        }
                        Label {
                            text: `rpm_age ${detailValue(details, "obd_pid_rpm_age_ms", "-1")} ms`
                            color: "#93c5fd"
                        }
                        Label {
                            text: `retry ${detailValue(details, "obd_reconnect_attempts", "0")}`
                            color: "#93c5fd"
                        }
                    }
                }
            }
        }
    }
}
