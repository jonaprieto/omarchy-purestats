pragma ComponentBehavior: Bound
import QtQuick
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "jonaprieto.purearch"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight
  readonly property string helper: Qt.resolvedUrl("monitor.py").toString().replace(/^file:\/\//, "")
  property bool popupOpen: false
  property var stats: null
  property var target: null
  property string pending: ""
  property bool failed: false
  function close() { popupOpen = false; target = null }
  function refresh() {
    if (popupOpen && !reader.running && !action.running && !target) reader.running = true
  }
  function act(kind, row) {
    if (!row || action.running) return
    failed = false
    pending = row.key
    action.command = ["python3", helper, kind, row.key]
    action.running = true
    target = null
  }
  function num(n, d = 0) { return Commons.I18n.formatNumber(n, d) }
  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }
  Process {
    id: reader
    command: ["python3", root.helper]
    stdout: StdioCollector {
      onStreamFinished: {
        if (text.trim() && !root.target) root.stats = JSON.parse(text)
      }
    }
    onExited: code => { if (code !== 0) root.stats = null }
  }
  Process {
    id: action
    onExited: code => { root.failed = code !== 0; root.refresh() }
  }
  Timer { interval: 2000; running: root.popupOpen && !root.target; repeat: true; onTriggered: root.refresh() }
  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "󰓅"
    tooltipText: "PureArch v1.0.0"
    onPressed: {
      if (root.popupOpen) root.close()
      else { root.popupOpen = true; root.refresh() }
    }
  }
  component Label: Text {
    textFormat: Text.PlainText
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
    elide: Text.ElideRight
  }
  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(500))
    contentHeight: popup.fittedContentHeight(body.implicitHeight)
    Column {
      id: body
      width: parent.width
      spacing: Style.space(10)
      Label { text: "PureArch   v1.0.0"; font.bold: true; font.pixelSize: Style.font.subtitle }
      Row {
        width: parent.width
        spacing: Style.space(10)
        Repeater {
          model: root.stats ? [
            ["CPU", root.stats.cpu, 100],
            ["RAM", root.stats.ram, root.stats.memory],
            [strings.t("disk"), root.stats.used, root.stats.disk]
          ] : []
          delegate: Column {
            required property var modelData
            required property int index
            width: (body.width - Style.space(20)) / 3
            spacing: Style.space(5)
            Label { text: modelData[0]; opacity: 0.7 }
            Label {
              width: parent.width
              text: root.num(modelData[1], 1) + (index ? " / " + root.num(modelData[2]) + " GiB" : "%")
              font.bold: true
            }
            Rectangle {
              width: parent.width
              height: Style.space(4)
              color: Qt.alpha(Commons.Color.popups.text, 0.15)
              radius: height / 2
              Rectangle {
                width: parent.width * Math.min(1, modelData[1] / modelData[2])
                height: parent.height
                radius: parent.radius
                color: Commons.Color.accent
              }
            }
          }
        }
      }
      Label {
        text: root.stats ? strings.t("apps") + "  " + root.num(root.stats.rows.length) : reader.running ? strings.t("loading") : strings.t("error")
        font.bold: true
      }
      Label { visible: root.failed; text: strings.t("error"); width: parent.width }
      Column {
        visible: !!root.target
        width: parent.width
        spacing: Style.space(6)
        Label { width: parent.width; text: root.target?.name ?? ""; font.bold: true }
        Label { width: parent.width; wrapMode: Text.Wrap; text: strings.t("warn").arg(root.target?.pid ?? "") }
        Row {
          Button { text: strings.t("cancel"); onClicked: root.target = null }
          Button { text: strings.t("force"); bordered: true; onClicked: root.act("force", root.target) }
        }
      }
      ListView {
        id: list
        visible: !root.target
        width: parent.width
        height: Math.min(contentHeight, Style.space(372))
        clip: true
        model: root.stats?.rows.length ?? 0
        WheelScroll { flickable: list }
        delegate: Item {
          id: item
          required property int index
          readonly property var entry: root.stats?.rows[index] ?? null
          width: list.width
          height: Style.space(74)
          Column {
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - actions.width - Style.space(8)
            Label { width: parent.width; font.bold: true; text: item.entry?.name ?? "" }
            Label { width: parent.width; opacity: 0.65; text: item.entry?.title ?? "" }
            Label {
              width: parent.width
              text: item.entry ? strings.t(root.pending === item.entry.key ? "pending" : item.entry.status)
                + "   " + root.num(item.entry.cpu, 1) + "% CPU   " + root.num(item.entry.rss) + " MiB" : ""
            }
          }
          Row {
            id: actions
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            enabled: !action.running
            Button { text: strings.t("close"); onClicked: root.act("close", item.entry) }
            Button { text: strings.t("force"); onClicked: root.target = item.entry }
          }
        }
      }
    }
  }
}
