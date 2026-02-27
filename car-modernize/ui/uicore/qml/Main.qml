import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: root
    width: 1280
    height: 720
    visible: true
    title: "RetroCAR"

    property int pageIndex: 0

    header: ToolBar {
        RowLayout {
            anchors.fill: parent
            anchors.margins: 8
            Label {
                text: "RetroCAR"
                font.pixelSize: 22
                Layout.fillWidth: true
            }
            Button {
                text: "Home"
                onClicked: root.pageIndex = 0
            }
            Button {
                text: "Diagnostics"
                onClicked: root.pageIndex = 1
            }
            Button {
                text: "Lighting"
                onClicked: root.pageIndex = 2
            }
            Button {
                text: "Headlights"
                onClicked: root.pageIndex = 3
            }
            Button {
                text: "Storage"
                onClicked: root.pageIndex = 4
            }
        }
    }

    StackLayout {
        anchors.fill: parent
        currentIndex: root.pageIndex

        HomePage {}
        DiagnosticsPage {}
        LightingPage {}
        HeadlightPage {}
        StoragePage {}
    }
}
