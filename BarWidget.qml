pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "jonaprieto.purearch"
  Component.onCompleted: console.info(button.tooltipText + " loaded")
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight
  readonly property string helper: Qt.resolvedUrl("monitor.py").toString().replace(/^file:\/\//, "")
  property bool popupOpen: false
  property var stats: null
  property string view: "apps"
  readonly property bool measured: view !== "plugins"
  property string sortKey: ""
  property bool descending: true
  property string filterKey: "cpu"
  readonly property var displayed: {
    if (!ready) return []
    const rows = view === "all" ? stats.rows.filter(r => r[filterKey] > 0) : stats.rows.slice()
    const field = sortKey
    if (!field) return rows
    const direction = descending ? -1 : 1
    return rows.sort((a, b) => {
      if (a[field] == null || b[field] == null)
        return Number(a[field] == null) - Number(b[field] == null)
      const diff = field === "name" ? a.name.localeCompare(b.name) : a[field] - b[field]
      return direction * diff || a.key.localeCompare(b.key)
    })
  }
  function sortBy(field) {
    descending = sortKey === field ? !descending : field !== "name"
    sortKey = field
    list.positionViewAtBeginning()
  }
  function showConsumers(field) {
    if (target) return
    selectView("all")
    filterKey = field
    sortKey = field
    descending = true
    list.positionViewAtBeginning()
  }
  function arrow(field) {
    return sortKey === field ? (descending ? " ↓" : " ↑") : ""
  }
  readonly property bool ready: stats?.view === view
  function selectView(name) {
    if (view === name) return
    sortKey = ""
    view = name
    list.positionViewAtBeginning()
    refresh()
  }
  property var target: null
  property string pending: ""
  property bool skipSample: false
  property real ramBefore: -1
  property string change: ""
  property bool failed: false
  function close() { popupOpen = false; target = null }
  function refresh() {
    if (popupOpen && !reader.running && !action.running && !target) reader.running = true
  }
  function act(kind, row) {
    if (!row || action.running) return
    failed = false
    pending = kind === "close" ? row.key : ""
    skipSample = reader.running
    action.command = ["python3", helper, kind, row.key]
    action.running = true
    target = null
  }
  function num(n, d = 0) { return Commons.I18n.formatNumber(n, d) }
  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }
  Process {
    id: reader
    command: ["python3", root.helper, root.view]
    stdout: StdioCollector {
      onStreamFinished: {
        if (root.skipSample) { root.skipSample = false; return }
        if (!text.trim() || root.target) return
        const next = JSON.parse(text)
        // Keep existing rows under the same pointer while usage changes.
        if (root.stats?.view === next.view && !root.sortKey && (root.view === "apps" || root.view === "background")) {
          const order = new Map(root.stats.rows.map((r, i) => [r.key, i]))
          next.rows.sort((a,b) => (order.get(a.key) ?? 512) - (order.get(b.key) ?? 512))
        }
        root.stats = next
        if (root.ramBefore >= 0 && !action.running && !root.failed) {
          const diff = Math.round((root.ramBefore - next.ram) * 1024)
          root.change = (diff > 0 ? "+" : "") + root.num(diff)
          root.ramBefore = -1
        }
      }
    }
    onExited: code => {
      if (code !== 0) root.stats = null
      else if (root.stats && !root.ready) Qt.callLater(root.refresh)
    }
  }
  Process {
    id: action
    onExited: code => { root.failed = code !== 0; if (root.failed) root.ramBefore = -1; root.refresh() }
  }
  Timer { interval: 2000; running: root.popupOpen && !root.target; repeat: true; onTriggered: root.refresh() }
  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "󰓅"
    tooltipText: "PureStats v1.7.0"
    onPressed: {
      if (root.popupOpen) root.close()
      else { root.stats = null; root.change = ""; root.popupOpen = true; root.refresh() }
    }
  }
  component Label: Text {
    textFormat: Text.PlainText
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
    elide: Text.ElideRight
  }
  component Muted: Label {
    opacity: 0.72
    font.pixelSize: Style.font.bodySmall
  }
  component Metric: Column {
    id: metric
    property string field: ""
    TapHandler {
      enabled: !!metric.field && !root.target
      onTapped: root.showConsumers(metric.field)
    }
    HoverHandler { enabled: !!metric.field && !root.target; cursorShape: Qt.PointingHandCursor }
    required property string caption
    required property string value
    required property real fraction
    Layout.fillWidth: true
    Layout.preferredWidth: 1
    spacing: Style.space(5)
    Muted { width: parent.width; text: metric.caption; color: metric.field && root.view === "all" && root.filterKey === metric.field ? Commons.Color.accent : Commons.Color.popups.text; font.pixelSize: Style.font.caption }
    Label { text: parent.value; font.bold: true; font.pixelSize: Style.font.title; width: parent.width }
    Rectangle {
      width: parent.width
      height: Style.space(4)
      radius: height / 2
      color: Qt.alpha(Commons.Color.popups.text, 0.12)
      Rectangle {
        width: parent.width * Math.min(1, Math.max(0, parent.parent.fraction))
        height: parent.height
        radius: parent.radius
        color: parent.parent.fraction > 0.9 ? Commons.Color.urgent : Commons.Color.accent
      }
    }
  }
  component Rule: Rectangle {
    width: parent.width
    height: 1
    color: Qt.alpha(Commons.Color.popups.text, 0.13)
  }
  readonly property var desktopIndex: {
    const result = new Map()
    for (const app of DesktopEntries.applications.values) {
      for (const key of [app.id, app.startupClass]) {
        if (key) result.set(key.toLowerCase(), app)
      }
    }
    return result
  }
  function speed(value) {
    if (value == null) return "—"
    return value > 0 && value < 1 ? num(value * 1024) + " KiB/s" : num(value, 1) + " MiB/s"
  }
  function duration(seconds) {
    const minutes = Math.floor(seconds / 60)
    const days = Math.floor(minutes / 1440)
    const hours = Math.floor(minutes / 60) % 24
    if (days) return num(days) + "d " + num(hours) + "h"
    return (hours ? num(hours) + "h " : "") + num(minutes % 60) + "m"
  }
  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(554))
    contentHeight: popup.fittedContentHeight(body.implicitHeight)
    Column {
      id: body
      width: parent.width
      spacing: Style.space(12)
      RowLayout {
        width: parent.width
        spacing: Style.space(8)
        Label { text: "󰓅"; color: Commons.Color.accent; font.pixelSize: Style.space(20) }
        Label { text: "PureStats"; font.bold: true; font.pixelSize: Style.font.title }
        Muted { text: "v1.7.0"; Layout.fillWidth: true }
        Muted { text: root.stats ? strings.t("available").arg(root.num(root.stats.memory - root.stats.ram, 1)) : "" }
        Button {
          visible: !!root.stats?.canReclaim && !root.target
          enabled: !action.running && root.ramBefore < 0
          bordered: true
          foreground: Commons.Color.accent
          tooltipText: strings.t("hint")
          text: strings.t(root.ramBefore >= 0 ? "working" : "purge")
          onClicked: {
            root.failed = false
            root.change = ""
            root.skipSample = reader.running
            root.ramBefore = root.stats.ram
            action.command = ["python3", root.helper, "reclaim"]
            action.running = true
          }
        }
      }
      Label {
        visible: !!root.change || root.failed || action.running
        text: action.running ? strings.t("acting") : root.failed ? strings.t("error") : strings.t("delta").arg(root.change)
        color: root.failed ? Commons.Color.urgent : Commons.Color.accent
      }
      RowLayout {
        width: parent.width
        visible: !!root.stats
        spacing: Style.space(16)
        Metric {
          field: "cpu"
          caption: "CPU ↗"
          value: root.num(root.stats?.cpu ?? 0, 1) + "%"
          fraction: (root.stats?.cpu ?? 0) / 100
        }
        Repeater {
          model: root.stats?.gpus.length ?? 0
          delegate: Metric {
            required property int index
            readonly property var gpu: root.stats?.gpus[index]
            caption: "GPU " + root.num(gpu?.id ?? 0)
            value: gpu?.asleep ? strings.t("sleep") : gpu?.load == null ? "—" : root.num(gpu.load) + "%"
            fraction: (gpu?.load ?? 0) / 100
          }
        }
        Metric {
          field: "rss"
          caption: "RAM ↗ · " + root.num(root.stats?.memory ?? 0) + " GiB"
          value: root.num(root.stats?.ram ?? 0, 1) + " GiB"
          fraction: root.stats ? root.stats.ram / root.stats.memory : 0
        }
        Metric {
          caption: strings.t("disk") + " · " + root.num(root.stats?.disk ?? 0) + " GiB"
          value: root.num(root.stats?.used ?? 0, 1) + " GiB"
          fraction: root.stats ? root.stats.used / root.stats.disk : 0
        }
      }
      Rectangle {
        visible: !!root.stats
        width: parent.width
        height: Style.space(36)
        radius: Style.space(6)
        color: Qt.alpha(Commons.Color.popups.text, 0.055)
        RowLayout {
          anchors.fill: parent
          anchors.leftMargin: Style.space(12)
          anchors.rightMargin: Style.space(12)
          spacing: Style.space(8)
          Label { text: "↓"; color: Commons.Color.accent }
          Muted { text: strings.t("read") }
          Label { text: root.speed(root.stats?.read); Layout.preferredWidth: Style.space(90) }
          Label { text: "↑"; color: Commons.Color.accent }
          Muted { text: strings.t("write") }
          Label { text: root.speed(root.stats?.write); Layout.fillWidth: true }
          Muted { text: strings.t("uptime") }
          Label { text: root.duration(root.stats?.uptime ?? 0) }
        }
      }
      Label {
        visible: !root.stats
        text: reader.running ? strings.t("loading") : strings.t("error")
      }
      Column {
        width: parent.width
        visible: !!root.target
        spacing: Style.space(10)
        Label { width: parent.width; text: root.target?.name ?? ""; font.bold: true }
        Label { width: parent.width; text: root.target?.title ?? ""; opacity: 0.7 }
        Label { width: parent.width; wrapMode: Text.Wrap; text: root.view === "services" ? strings.t("restartWarn").arg(root.target?.key ?? "")
              : strings.t(root.view === "background" ? "processWarn" : "warn").arg(root.target?.pid ?? "") }
        RowLayout {
          width: parent.width
          Item { Layout.fillWidth: true }
          Button { text: strings.t("cancel"); bordered: true; onClicked: root.target = null }
          Button { visible: root.view === "background"; text: strings.t("terminate"); onClicked: root.act("terminate", root.target) }
          Button {
            text: strings.t(root.view === "services" ? "restart" : "force")
            foreground: Commons.Color.urgent
            onClicked: root.act(root.view === "services" ? "restart" : root.view === "background" ? "kill" : "force", root.target)
          }
        }
      }
      RowLayout {
        width: parent.width
        visible: !root.target
        Repeater {
          model: ["apps", "background", "plugins", "services"]
          Button {
            required property string modelData
            Layout.fillWidth: true
            selected: root.view === modelData
            text: strings.t(modelData)
            onClicked: root.selectView(modelData)
          }
        }
      }
      Label {
        width: parent.width
        visible: root.ready && !root.target && root.stats.errors.length > 0
        color: Commons.Color.urgent
        text: visible ? strings.t("unavailable").arg(root.stats.errors.map(k => strings.t(k)).join(", ")) : ""
      }
      RowLayout {
        id: heading
        visible: !!root.stats && !root.target
        width: parent.width
        spacing: Style.space(8)
        Label {
          Layout.fillWidth: true
          readonly property string headingKey: root.view === "all" ? root.filterKey : root.view
          text: !root.ready ? strings.t("loading") : strings.t(headingKey + "Heading").arg(root.num(list.count)) + root.arrow("name")
          font.bold: true
          TapHandler { onTapped: root.sortBy("name") }
          HoverHandler { cursorShape: Qt.PointingHandCursor }
        }
        Muted {
          visible: root.measured
          Layout.preferredWidth: Style.space(65)
          horizontalAlignment: Text.AlignRight
          text: "CPU" + root.arrow("cpu")
          TapHandler { onTapped: root.sortBy("cpu") }
          HoverHandler { cursorShape: Qt.PointingHandCursor }
        }
        Muted {
          visible: root.measured
          Layout.preferredWidth: Style.space(80)
          horizontalAlignment: Text.AlignRight
          text: "RAM" + root.arrow("rss")
          TapHandler { onTapped: root.sortBy("rss") }
          HoverHandler { cursorShape: Qt.PointingHandCursor }
        }
        Item { Layout.preferredWidth: Style.space(root.view === "all" || !root.measured ? 12 : 90) }
      }
      ListView {
        id: list
        visible: !!root.stats && !root.target && count > 0
        width: parent.width
        height: Math.min(contentHeight, Style.space(506), Math.max(Style.space(46), popup.availableCardHeight - popup.verticalContentInset - y))
        clip: true
        model: root.displayed.length
        Controls.ScrollBar.vertical: Controls.ScrollBar {
          id: scrollbar
          policy: list.contentHeight > list.height ? Controls.ScrollBar.AlwaysOn : Controls.ScrollBar.AlwaysOff
          width: Style.space(10)
          padding: Style.space(2)
          contentItem: Rectangle {
            implicitWidth: Style.space(6)
            radius: width / 2
            color: Qt.alpha(Commons.Color.accent, scrollbar.pressed ? 1 : 0.65)
          }
        }
        WheelScroll { flickable: list }
        delegate: Rectangle {
          id: item
          required property int index
          readonly property var entry: root.displayed[index] ?? null
          readonly property string statusKey: root.pending === entry?.key ? "pending" : entry?.status ?? "idle"
          readonly property var desktop: entry && root.view === "apps" ? root.desktopIndex.get(entry.name.toLowerCase()) || DesktopEntries.heuristicLookup(entry.name) : null
          readonly property string iconUrl: {
            for (const name of [desktop?.icon, entry?.name, entry?.name.split(".").pop().toLowerCase()]) {
              if (!name || !/^[A-Za-z0-9_.-]+$/.test(name)) continue
              const icon = Quickshell.iconPath(name, true)
              if (icon) return icon
            }
            return ""
          }
          width: list.width - Style.space(12)
          height: Style.space(46)
          color: hover.hovered ? Qt.alpha(Commons.Color.popups.text, 0.055) : "transparent"
          HoverHandler { id: hover }
          Rule {}
          RowLayout {
            anchors.fill: parent
            spacing: Style.space(8)
            Rectangle {
              Layout.preferredWidth: Style.space(26)
              Layout.preferredHeight: Layout.preferredWidth
              radius: Style.space(6)
              color: logo.status === Image.Ready ? "transparent" : Qt.alpha(Commons.Color.accent, 0.12)
              Image {
                id: logo
                anchors.fill: parent
                fillMode: Image.PreserveAspectFit
                source: item.iconUrl
              }
              Label {
                anchors.centerIn: parent
                visible: logo.status !== Image.Ready
                text: (item.entry?.name || "?").split(".").pop().slice(0, 1).toUpperCase()
                font.bold: true
                color: Commons.Color.accent
              }
            }
            Column {
              Layout.fillWidth: true
              Layout.minimumWidth: 0
              spacing: Style.space(1)
              RowLayout {
                width: parent.width
                Label { Layout.fillWidth: true; Layout.minimumWidth: 0; font.bold: true; text: item.desktop?.name || item.entry?.name || "" }
                Muted {
                  text: strings.t(item.statusKey)
                  color: root.view === "services" || !root.measured || item.statusKey === "idle" ? Commons.Color.popups.text : item.statusKey === "busy" ? Commons.Color.accent : Commons.Color.urgent
                }
              }
              Muted { width: parent.width; text: item.entry?.title ?? "" }
            }
            Label { visible: root.measured; Layout.preferredWidth: Style.space(65); horizontalAlignment: Text.AlignRight; text: item.entry?.cpu == null ? "—" : item.entry.cpu > 0 && item.entry.cpu < 0.05 ? "<0.1%" : root.num(item.entry.cpu, 1) + "%" }
            Label {
              visible: root.measured
              Layout.preferredWidth: Style.space(80)
              horizontalAlignment: Text.AlignRight
              readonly property real rss: item.entry?.rss ?? 0
              text: item.entry?.rss == null ? "—" : rss >= 1024 ? root.num(rss / 1024, 1) + " GiB" : root.num(rss) + " MiB"
            }
            RowLayout {
              Layout.preferredWidth: Style.space(78)
              visible: root.view !== "plugins" && root.view !== "all"
              enabled: !action.running
              spacing: 0
              Button {
                visible: root.view === "services" || (root.view === "background" && !!item.entry?.manageable)
                Layout.fillWidth: true
                bordered: true
                text: strings.t(root.view === "services" ? "restart" : "stop")
                onClicked: root.target = item.entry
              }
              Button { visible: root.view === "apps"; Layout.fillWidth: true; text: "×"; fontSize: Style.font.title; tooltipText: strings.t("close"); onClicked: root.act("close", item.entry) }
              Button { visible: root.view === "apps"; Layout.fillWidth: true; text: "⏻"; tooltipText: strings.t("force"); foreground: Commons.Color.urgent; onClicked: root.target = item.entry }
            }
          }
        }
      }
    }
  }
}
