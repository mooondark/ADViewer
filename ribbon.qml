import QtQuick
import QtQuick.Controls.Basic

Rectangle {
    id: root
    property var th: bridge.theme
    property int cur: 0
    color: th.panel
    radius: 12
    border.color: th.border

    Column {
        anchors.fill: parent
        anchors.margins: 6
        spacing: 4

        Row {
            spacing: 4
            Repeater {
                model: bridge.model
                delegate: Rectangle {
                    width: tabText.implicitWidth + 24
                    height: 24
                    radius: 12
                    color: root.cur === index ? th.accent : (tabMa.containsMouse ? th.hover : "transparent")
                    Text {
                        id: tabText
                        anchors.centerIn: parent
                        text: modelData.title
                        font.family: "Be Vietnam Pro"; font.pixelSize: 13; font.bold: true
                        color: root.cur === index ? "white" : th.fg
                    }
                    MouseArea { id: tabMa; anchors.fill: parent; hoverEnabled: true; onClicked: root.cur = index }
                }
            }
        }

        Row {
            objectName: "body"
            height: parent.height - 28
            spacing: 0
            Repeater {
                model: bridge.model[root.cur].groups
                delegate: Row {
                    height: parent.height
                    spacing: 4
                    leftPadding: index > 0 ? 4 : 0
                    Rectangle {
                        visible: index > 0
                        width: 1; height: parent.height - 4
                        color: th.border
                    }
                    Column {
                        spacing: 2
                        Row {
                            spacing: 2
                            Repeater {
                                model: modelData.items
                                delegate: Item {
                                    id: cell
                                    property bool isSlider: !!modelData.slider
                                    property bool isCheck: !!modelData.check
                                    property bool isRadios: !!modelData.radios
                                    property bool plain: !isSlider && !isCheck && !isRadios
                                    width: isSlider ? 170 : (isRadios ? modelData.w : isCheck ? chkText.implicitWidth + 44 : Math.max(54, Math.min(lblM.width, 80) + 10))
                                    height: 70
                                    TextMetrics { id: lblM; text: !cell.plain ? "" : modelData.label; font.family: "Be Vietnam Pro"; font.pixelSize: 12 }

                                    // --- bouton ---
                                    Rectangle {
                                        id: btn
                                        visible: cell.plain
                                        anchors.fill: parent
                                        property bool on: !cell.plain ? false : bridge.checked(modelData.id, bridge.rev)
                                        property bool ok: !cell.plain ? true : bridge.enabled(modelData.id, bridge.rev)
                                        radius: 8
                                        opacity: ok ? 1 : 0.35
                                        color: on ? th.active : (ma.containsMouse && ok ? th.hover : "transparent")
                                        Image {
                                            anchors.horizontalCenter: parent.horizontalCenter
                                            y: 6
                                            width: 28; height: 28
                                            sourceSize: Qt.size(56, 56)
                                            smooth: true
                                            source: !cell.plain ? "" : "image://ribbon/" + modelData.id + "?" + bridge.iconRev
                                        }
                                        Text {
                                            id: lbl
                                            anchors.horizontalCenter: parent.horizontalCenter
                                            y: 36
                                            width: Math.min(lblM.width + 6, 80)
                                            wrapMode: Text.WordWrap
                                            horizontalAlignment: Text.AlignHCenter
                                            text: !cell.plain ? "" : modelData.label
                                            font.family: "Be Vietnam Pro"; font.pixelSize: 12
                                            color: btn.on ? th.accent : th.fg
                                        }
                                        MouseArea {
                                            id: ma
                                            anchors.fill: parent
                                            hoverEnabled: true
                                            enabled: btn.ok && cell.plain
                                            onClicked: bridge.trigger(modelData.id)
                                        }
                                        ToolTip.visible: ma.containsMouse
                                        ToolTip.delay: 600
                                        ToolTip.text: !cell.plain ? "" : bridge.tip(modelData.id, bridge.rev)
                                    }

                                    // --- colonne de boutons radio ---
                                    Column {
                                        visible: cell.isRadios
                                        y: 9
                                        Repeater {
                                            model: cell.isRadios ? modelData.radios : []
                                            delegate: Rectangle {
                                                property bool on: bridge.checked(modelData.id, bridge.rev)
                                                property bool ok: bridge.enabled(modelData.id, bridge.rev)
                                                width: cell.width; height: 26; radius: 8
                                                opacity: ok ? 1 : 0.35
                                                color: rMa.containsMouse && ok ? th.hover : "transparent"
                                                Rectangle {
                                                    x: 8; anchors.verticalCenter: parent.verticalCenter
                                                    width: 16; height: 16; radius: 8
                                                    color: "transparent"
                                                    border.color: parent.on ? th.accent : th.dim
                                                    border.width: 1.5
                                                    Rectangle { anchors.centerIn: parent; width: 8; height: 8; radius: 4; color: th.accent; visible: parent.parent.on }
                                                }
                                                Text {
                                                    x: 32; anchors.verticalCenter: parent.verticalCenter
                                                    text: modelData.label
                                                    font.family: "Be Vietnam Pro"; font.pixelSize: 12
                                                    color: th.fg
                                                }
                                                MouseArea { id: rMa; anchors.fill: parent; hoverEnabled: true; enabled: parent.ok; onClicked: bridge.trigger(modelData.id) }
                                            }
                                        }
                                    }

                                    // --- case a cocher ---
                                    Rectangle {
                                        id: chk
                                        visible: cell.isCheck
                                        property bool on: cell.isCheck ? bridge.checked(modelData.id, bridge.rev) : false
                                        property bool ok: cell.isCheck ? bridge.enabled(modelData.id, bridge.rev) : true
                                        y: 14
                                        width: parent.width; height: 32
                                        radius: 8
                                        opacity: ok ? 1 : 0.35
                                        color: chkMa.containsMouse && ok ? th.hover : "transparent"
                                        Rectangle {
                                            x: 8; anchors.verticalCenter: parent.verticalCenter
                                            width: 18; height: 18; radius: 4
                                            color: chk.on ? th.accent : "transparent"
                                            border.color: chk.on ? th.accent : th.dim
                                            border.width: 1.5
                                            Text { anchors.centerIn: parent; visible: chk.on; text: "✓"; color: "white"; font.pixelSize: 13; font.bold: true }
                                        }
                                        Text {
                                            id: chkText
                                            x: 34; anchors.verticalCenter: parent.verticalCenter
                                            text: cell.isCheck ? modelData.label : ""
                                            font.family: "Be Vietnam Pro"; font.pixelSize: 12
                                            color: th.fg
                                        }
                                        MouseArea {
                                            id: chkMa
                                            anchors.fill: parent
                                            hoverEnabled: true
                                            enabled: chk.ok
                                            onClicked: bridge.trigger(modelData.id)
                                        }
                                    }

                                    // --- slider ---
                                    Column {
                                        id: sl
                                        visible: cell.isSlider
                                        property bool ok: cell.isSlider ? bridge.enabled(modelData.id, bridge.rev) : true
                                        opacity: ok ? 1 : 0.35
                                        property int val: cell.isSlider ? bridge.value(modelData.id, bridge.rev) : 0
                                        property int lo: cell.isSlider ? modelData.min : 0
                                        property int hi: cell.isSlider ? modelData.max : 1
                                        y: 4
                                        Text {
                                            text: cell.isSlider ? modelData.label : ""
                                            font.family: "Be Vietnam Pro"; font.pixelSize: 11
                                            color: th.dim
                                        }
                                        Row {
                                            spacing: 8
                                            Item {
                                                id: track
                                                width: 116; height: 22
                                                Rectangle {
                                                    anchors.verticalCenter: parent.verticalCenter
                                                    width: parent.width; height: 4; radius: 2
                                                    color: th.border
                                                    Rectangle { width: handle.x + 7; height: 4; radius: 2; color: th.accent }
                                                }
                                                Rectangle {
                                                    id: handle
                                                    width: 14; height: 14; radius: 7
                                                    anchors.verticalCenter: parent.verticalCenter
                                                    x: (track.width - 14) * (sl.val - sl.lo) / (sl.hi - sl.lo)
                                                    color: th.accent
                                                }
                                                MouseArea {
                                                    anchors.fill: parent
                                                    enabled: sl.ok
                                                    function setFrom(mx) {
                                                        var f = Math.max(0, Math.min(1, (mx - 7) / (track.width - 14)))
                                                        bridge.setValue(modelData.id, Math.round(sl.lo + f * (sl.hi - sl.lo)))
                                                    }
                                                    onPressed: (m) => setFrom(m.x)
                                                    onPositionChanged: (m) => { if (pressed) setFrom(m.x) }
                                                }
                                            }
                                            Text {
                                                anchors.verticalCenter: parent.verticalCenter
                                                text: sl.val + " %"
                                                font.family: "Be Vietnam Pro"; font.pixelSize: 11
                                                color: th.fg
                                            }
                                        }
                                    }
                                }
                            }
                        }
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: modelData.title.toUpperCase()
                            font.family: "Be Vietnam Pro"; font.pixelSize: 10
                            color: th.dim
                        }
                    }
                }
            }
        }
    }
}
