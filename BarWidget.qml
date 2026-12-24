import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Model.js" as Model

// Editais TI: lights up when a concurso with IT positions publishes its edital.
//
// The panel is built around a map of Brazil, as the world clock is around its
// globe. Small, the map sits in the title with the states that have open IT
// editais lit; clicking it opens map mode, and clicking a state there filters
// the list to it. Each edital is a ticket whose stub counts down the days left
// to sign up.
//
// bin/editais.py does the work: once a day (and at the first start after a
// missed day) it reads PCI Concursos, picks the editais with IT positions,
// notifies, and writes ~/.local/state/omarchy-editais-ti/state.json, which this
// widget watches. It is the only writer: marking read and dismissing go
// through it too. Several bars (one per monitor) may ask at once; the
// collector's lock and its own due check keep it to one run.
BarWidget {
  id: root
  moduleName: "io.github.rlimapro.editais-ti"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  readonly property bool autoCheck: setting("autoCheck", true) !== false
  readonly property int checkHour: Math.max(0, Math.min(23, Number(setting("checkHour", 9)) || 0))

  // ------------------------------------------------------------ state
  readonly property string home: Quickshell.env("HOME") || ""
  readonly property string stateDir: (Quickshell.env("XDG_STATE_HOME") || home + "/.local/state") + "/omarchy-editais-ti"
  readonly property string script: Qt.resolvedUrl("bin/editais.py").toString().replace(/^file:\/\//, "")

  WatchedFile {
    id: stateFile
    path: root.home ? root.stateDir + "/state.json" : ""
  }
  readonly property var store: Model.parseState(stateFile.text)
  // Local edits shown at once, before the collector writes them back.
  property var hidden: ({})
  property bool readLocally: false

  property double nowTick: Date.now() / 1000
  readonly property double lastCheck: store.lastSuccess
  readonly property bool neverChecked: store.lastSuccess === 0
  readonly property var editais: store.editais
    .filter(function(e) { return !root.hidden[e.id] && Model.isOpen(e, root.nowTick) })
    .map(function(e) { return root.readLocally && e.unread ? Object.assign({}, e, { unread: false }) : e })

  readonly property bool collecting: collector.running
  readonly property bool failed: store.error !== "" && !collecting
  readonly property int unseen: Model.unreadCount(editais)
  readonly property var states: Model.byState(editais)
  readonly property var formatLocale: Qt.locale(Commons.I18n.formatLocale)

  readonly property color fg: Commons.Color.popups.text
  readonly property color dim: Qt.darker(fg, 1.55)
  readonly property color fainter: Qt.darker(fg, 2.1)

  onStoreChanged: {
    // The file caught up with what was done here.
    if (readLocally && Model.unreadCount(store.editais) === 0) readLocally = false
    schedule()
  }

  // ------------------------------------------------------------ collector
  Process {
    id: collector
    property bool forced: false
    command: ["python3", "-I", root.script, "collect", "--hour", String(root.checkHour),
              "--lang", Commons.I18n.language].concat(forced ? ["--force"] : [])
    stderr: StdioCollector { id: collectorErrors }
    onExited: function(code) {
      forced = false
      var err = String(collectorErrors.text).trim()
      if (code !== 0 && err) console.warn("editais-ti:", err)
      root.nowTick = Date.now() / 1000
      root.schedule()
    }
  }

  // mark-read and dismiss, one at a time, in order.
  property var pending: []
  Process {
    id: writer
    stderr: StdioCollector { id: writerErrors }
    onExited: function(code) {
      if (code !== 0) console.warn("editais-ti:", String(writerErrors.text).trim())
      Qt.callLater(root.flush)
    }
  }
  function send(args) {
    pending = pending.concat([args])
    flush()
  }
  function flush() {
    if (writer.running || pending.length === 0) return
    writer.command = ["python3", "-I", script].concat(pending[0])
    pending = pending.slice(1)
    writer.running = true
  }

  function refresh() {
    if (collecting) return
    collector.forced = true
    collector.running = true
  }

  // One timer, armed for the next moment the collector is due: the daily
  // slot, the end of an hour's pause after a failure, or now at startup when a
  // slot was missed. Checked at least hourly, so a suspend cannot push it far.
  Timer {
    id: dueTimer
    repeat: false
    onTriggered: root.checkDue()
  }
  function checkDue() {
    nowTick = Date.now() / 1000
    if (!autoCheck) { schedule(); return }
    if (!home || collecting) return
    if (Model.isDue(store, nowTick, checkHour)) collector.running = true
    else schedule()
  }
  function schedule() {
    if (collecting) { dueTimer.stop(); return }
    var now = Date.now() / 1000
    // Wake at midnight too, when editais that closed yesterday leave the list.
    var s = Model.secondsToMidnight(now)
    if (autoCheck) s = Math.min(s, Model.secondsUntilDue(store, now, checkHour))
    dueTimer.interval = Math.max(1000, Math.min(s * 1000 + 1000, 3600000))
    dueTimer.restart()
  }
  onAutoCheckChanged: schedule()
  onCheckHourChanged: schedule()
  // Give the file a moment to be read before the first look.
  Component.onCompleted: Qt.callLater(function() { root.checkDue() })

  // ------------------------------------------------------------ actions
  function markAllRead() {
    if (unseen === 0) return
    readLocally = true
    send(["mark-read"])
  }
  function dismiss(id) {
    var h = Object.assign({}, hidden); h[id] = true; hidden = h
    send(["dismiss", id])
  }
  function openEdital(e) {
    Util.execArgv(["xdg-open", e.url])
    close()
  }

  // ------------------------------------------------------------ panel state
  property bool popupOpen: false
  readonly property bool opened: popupOpen
  // "list" or "map".
  property string mode: "list"
  // One number drives the way between them, as in the world clock: 0 is the
  // list, 1 the map. The map grows out of the little one in the title while the
  // tickets are knocked aside; heavy on the way out, brisk on the way back.
  property real zoom: mode === "map" ? 1 : 0
  property int zoomDuration: 800
  property int zoomEasing: Easing.OutQuart
  readonly property real bigMapOpacity: Util.clamp(zoom / 0.12, 0, 1)
  Behavior on zoom {
    NumberAnimation {
      duration: Style.duration(root.zoomDuration)
      easing.type: root.zoomEasing
    }
  }
  // The timing is set before the mode flips, so the animation never reads a stale one.
  function setMode(next) {
    zoomDuration = next === "map" ? 800 : 500
    zoomEasing = next === "map" ? Easing.OutQuart : Easing.InOutCubic
    mode = next
  }
  // The state the list is narrowed to, "" for all.
  property string region: ""
  // Which fact the arched caption tells; a click moves on to the next.
  property int factIndex: 0

  function open() {
    nowTick = Date.now() / 1000
    factIndex = 0
    var last = bar ? bar.popoutCardFor(root) : null
    popupOpen = true
    if (last && popup.popoutSwitching && popup.screen && popup.screen.name === last.screen)
      popup.morphFrom = Qt.rect(last.x, last.y, last.width, last.height)
  }
  function close() {
    if (!popupOpen) return
    popupOpen = false
    setMode("list")
    region = ""
    // Seen once the card has faded, so the dots don't vanish while it's on screen.
    if (!popup.visible) markAllRead()
  }
  function toggle() { if (popupOpen) close(); else open() }

  property bool popoutSwitchClosing: false
  function closeForPopoutSwitch() {
    popoutSwitchClosing = true
    close()
    Qt.callLater(function() { popoutSwitchClosing = false })
  }

  function pickState(uf) {
    region = region === uf ? "" : uf
    setMode("list")
  }

  function stateName(uf) {
    if (uf === "BR") return strings.t("map.national")
    return uf
  }

  readonly property var shown: {
    var list = Model.sorted(editais, nowTick)
    if (region === "") return list
    return list.filter(function(e) { return e.uf === root.region })
  }

  // ------------------------------------------------------------ words
  function timeOf(ts) {
    var d = new Date(ts * 1000)
    var today = new Date(nowTick * 1000).toDateString() === d.toDateString()
    var time = d.toLocaleTimeString(formatLocale, Locale.ShortFormat)
    return today ? strings.t("when.today").arg(time) : d.toLocaleDateString(formatLocale, "d MMM") + " " + time
  }

  // What the arched caption can say, most useful first.
  readonly property var facts: {
    const _ = strings.language
    if (collecting) return [strings.t("fact.collecting")]
    if (failed) return [strings.t("fact.error")]
    if (neverChecked) return [strings.t("fact.never")]
    if (editais.length === 0) return [strings.t("fact.none"), strings.t("fact.checked").arg(timeOf(lastCheck))]
    var out = []
    if (unseen > 0) out.push(strings.tn("fact.new", unseen).arg(Commons.I18n.formatNumber(unseen)))
    else out.push(strings.t("fact.quiet"))
    var closing = Model.closingThisWeek(editais, nowTick)
    if (closing > 0) out.push(strings.tn("fact.closing", closing).arg(Commons.I18n.formatNumber(closing)))
    var vac = Model.totalVacancies(editais)
    out.push(strings.tn("fact.vacancies", vac).arg(Commons.I18n.formatNumber(vac)))
    out.push(strings.t("fact.checked").arg(timeOf(lastCheck)))
    return out
  }
  readonly property string caption: facts[factIndex % facts.length]

  readonly property string footerText: {
    const _ = strings.language
    if (!autoCheck) return strings.t("footer.off")
    var next = new Date(nowTick * 1000)
    if (next.getHours() >= checkHour) next.setDate(next.getDate() + 1)
    next.setHours(checkHour, 0, 0, 0)
    return strings.t("footer").arg(next.toLocaleDateString(formatLocale, "ddd") + " " + next.toLocaleTimeString(formatLocale, Locale.ShortFormat))
  }

  // ------------------------------------------------------------ bar icon
  readonly property string glyph: failed ? "󰀨" : unseen > 0 ? "󰨭" : "󰱂"

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.unseen > 0 && !root.vertical
      ? root.glyph + " " + Commons.I18n.formatNumber(Math.min(root.unseen, 99))
      : root.glyph
    active: root.unseen > 0
    tooltipText: root.collecting ? strings.t("fact.collecting")
      : root.failed ? strings.t("fact.error")
      : root.unseen > 0 ? strings.tn("fact.new", root.unseen).arg(Commons.I18n.formatNumber(root.unseen))
      : strings.t("tooltip.none")
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.RightButton) root.markAllRead()
      else root.toggle()
    }
  }

  KeyboardPanel {
    id: popup
    anchorItem: button
    bar: root.bar
    owner: root
    open: root.popupOpen
    focusTarget: popup.loadedContent
    contentWidth: popup.fittedContentWidth(Style.space(380))
    contentHeight: popup.fittedContentHeight(popup.loadedContentHeight)
    onVisibleChanged: if (!visible && !root.popupOpen) root.markAllRead()

    mask: Region {
      readonly property bool upright: popup.barPos === "left" || popup.barPos === "right"
      x: popup.barPos === "left" ? popup.barThickness : 0
      y: popup.barPos === "top" ? popup.barThickness : 0
      width: popup.screenW - (upright ? popup.barThickness : 0)
      height: popup.screenH - (upright ? 0 : popup.barThickness)
    }

    content: PanelKeyCatcher {
      implicitHeight: column.implicitHeight
      anchors.fill: parent

      onMoveRequested: function(dx, dy) {
        var end = Math.max(0, flick.contentHeight - flick.height)
        flick.contentY = Math.max(0, Math.min(end, flick.contentY + dy * Style.space(60)))
      }
      onCloseRequested: root.mode === "map" ? root.setMode("list") : root.close()
      onTabRequested: function(direction) { if (root.bar) root.bar.switchPanelFrom(root, direction) }

      Column {
        id: column
        width: parent.width
        spacing: Style.space(12)

        // ---- hero: the arched caption over "Editais [map] TI"
        Column {
          width: parent.width
          spacing: Style.space(2)

          ArcText {
            width: parent.width
            text: root.caption
            rise: Style.space(6)
            color: root.failed ? Commons.Color.urgent : captionMouse.containsMouse ? root.fg : root.dim
            fontFamily: Style.font.family
            pixelSize: Style.font.caption

            MouseArea {
              id: captionMouse
              anchors.fill: parent
              hoverEnabled: true
              enabled: root.facts.length > 1
              cursorShape: Qt.PointingHandCursor
              onClicked: root.factIndex = (root.factIndex + 1) % root.facts.length
            }
          }

          Row {
            id: heroRow
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Style.space(9)

            TitleWord { text: strings.t("title.left") }

            Item {
              id: heroMap
              anchors.verticalCenter: parent.verticalCenter
              width: Math.round(Style.font.display * 1.35)
              height: width

              BrazilMap {
                id: littleMap
                anchors.fill: parent
                lit: root.states
                picked: root.region
                foreground: root.fg
                solid: true
                scanning: root.collecting
                lineWidth: 0.5
                opacity: 1 - root.bigMapOpacity
              }

              // In map mode the little map becomes the way back.
              Text {
                anchors.centerIn: parent
                textFormat: Text.PlainText
                text: "\u00d7"
                color: heroMouse.containsMouse ? root.fg : root.dim
                font.family: Style.font.family
                font.pixelSize: Math.round(heroMap.width * 0.8)
                opacity: Util.clamp((root.zoom - 0.2) / 0.35, 0, 1)
                visible: opacity > 0
              }

              MouseArea {
                id: heroMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.setMode(root.mode === "map" ? "list" : "map")
              }

              PanelToolTip {
                visible: heroMouse.containsMouse
                text: root.mode === "map" ? strings.t("map.back") : strings.t("map.open")
              }
            }

            TitleWord { text: strings.t("title.right") }
          }
        }

        // ---- stage
        // The list and the map share it; its height follows the zoom. Not
        // clipped, so the map can start from the title above it.
        Item {
          id: stage
          width: parent.width
          height: listWrap.implicitHeight + (mapStage.height - listWrap.implicitHeight) * root.zoom

          // Clipped, so knocked tickets fall out of the panel.
          Item {
            anchors.fill: parent
            clip: root.zoom > 0

            // ---- list mode
            Column {
              id: listWrap
              width: parent.width
              spacing: Style.space(10)
              visible: root.zoom < 1
              enabled: root.mode === "list"
              // What isn't a ticket just makes way.
              readonly property real restOpacity: Util.clamp(1 - root.zoom / 0.4, 0, 1)

              // The state the list is narrowed to.
              Rectangle {
                visible: root.region !== ""
                opacity: listWrap.restOpacity
                anchors.horizontalCenter: parent.horizontalCenter
                width: regionRow.implicitWidth + Style.space(16)
                height: regionRow.implicitHeight + Style.space(6)
                radius: height / 2
                color: Util.alpha(Commons.Color.accent, regionMouse.containsMouse ? 0.3 : 0.18)

                Row {
                  id: regionRow
                  anchors.centerIn: parent
                  spacing: Style.space(6)
                  Text {
                    textFormat: Text.PlainText
                    text: strings.t("region.only").arg(root.stateName(root.region))
                    color: root.fg
                    font.family: Style.font.family
                    font.pixelSize: Style.font.caption
                  }
                  Text {
                    textFormat: Text.PlainText
                    text: "󰅖"
                    color: root.fg
                    font.family: Style.font.family
                    font.pixelSize: Style.font.caption
                  }
                }

                MouseArea {
                  id: regionMouse
                  anchors.fill: parent
                  hoverEnabled: true
                  cursorShape: Qt.PointingHandCursor
                  onClicked: root.region = ""
                }
              }

              Rectangle {
                width: parent.width
                visible: root.failed
                opacity: listWrap.restOpacity
                height: visible ? errorText.implicitHeight + Style.space(10) * 2 : 0
                radius: Style.cornerRadius
                color: Util.alpha(Commons.Color.urgent, 0.16)

                Text {
                  id: errorText
                  x: Style.space(12)
                  width: parent.width - Style.space(24)
                  anchors.verticalCenter: parent.verticalCenter
                  textFormat: Text.PlainText
                  wrapMode: Text.Wrap
                  text: strings.t(root.store.error === "parse" ? "error.parse" : "error.network")
                  color: root.fg
                  font.family: Style.font.family
                  font.pixelSize: Style.font.bodySmall
                }
              }

              Text {
                width: parent.width
                visible: root.shown.length === 0
                opacity: listWrap.restOpacity
                topPadding: Style.space(14)
                bottomPadding: Style.space(14)
                horizontalAlignment: Text.AlignHCenter
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                text: root.neverChecked ? strings.t("empty.never") : strings.t("empty")
                color: root.dim
                lineHeight: 1.4
                font.family: Style.font.family
                font.pixelSize: Style.font.body
              }

              Flickable {
                id: flick
                width: parent.width
                visible: root.shown.length > 0
                height: Math.min(list.implicitHeight, Style.space(470))
                contentWidth: width
                contentHeight: list.implicitHeight
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                interactive: contentHeight > height

                // The topmost ticket in view: the knock starts from it, wherever
                // the list is scrolled to.
                readonly property int firstInView: {
                  for (var i = 0; i < tickets.count; i++) {
                    var t = tickets.itemAt(i)
                    if (t && t.y + t.height > contentY) return i
                  }
                  return 0
                }
                readonly property real knockFall: height + Style.space(220)

                WheelScroll { flickable: flick; stepHeight: Style.space(40) }

                Column {
                  id: list
                  width: flick.width
                  spacing: Style.space(8)

                  Repeater {
                    id: tickets
                    model: root.shown

                    EditalCard {
                      id: ticket
                      required property var modelData
                      required property int index
                      readonly property int slot: Math.max(0, index - flick.firstInView)
                      width: list.width
                      // Transforms leave the list's layout alone.
                      transform: [
                        Rotation {
                          origin.x: ticket.width / 2
                          origin.y: ticket.height / 2
                          angle: Model.knockTilt(ticket.slot, root.zoom)
                        },
                        Scale {
                          origin.x: ticket.width / 2
                          origin.y: ticket.height / 2
                          xScale: Model.knockShrink(ticket.slot, root.zoom)
                          yScale: Model.knockShrink(ticket.slot, root.zoom)
                        },
                        Translate {
                          x: Model.knockX(ticket.slot, root.zoom, Style.space(95))
                          y: Model.knockY(ticket.slot, root.zoom, flick.knockFall)
                        }
                      ]
                      entry: modelData
                      flying: root.zoom > 0
                      tr: strings
                      now: root.nowTick
                      foreground: root.fg
                      dim: root.dim
                      fainter: root.fainter
                      onActivated: root.openEdital(entry)
                      onRemoved: root.dismiss(entry.id)
                    }
                  }
                }
              }
            }
          }

          // ---- map mode
          Item {
            id: mapStage
            width: parent.width
            height: bigMap.height + mapInfo.implicitHeight + Style.space(8)
            // Drawn unseen while the pointer is on the little map, so the first
            // flight has a map to show.
            visible: root.zoom > 0 || heroMouse.containsMouse
            enabled: root.mode === "map"
            opacity: root.bigMapOpacity

            // The little map's center in here, where the big one grows from. The
            // unused sum makes it recompute when the layout above moves.
            readonly property point heroCenter: {
              var _ = heroRow.x + heroRow.y + heroRow.parent.y + heroMap.x + heroMap.y + heroMap.width + stage.y + stage.width
              return heroMap.mapToItem(stage, heroMap.width / 2, heroMap.height / 2)
            }

            BrazilMap {
              id: bigMap
              width: parent.width
              height: width * 0.9
              lit: root.states
              picked: root.region
              labels: true
              interactive: true
              nationalLabel: strings.t("map.national")
              scanning: root.collecting
              lineWidth: 1
              onStatePicked: function(uf) { if (root.states[uf]) root.pickState(uf) }

              // Scaled about its center, then carried from the little map.
              readonly property real startScale: side > 0 ? littleMap.side / side : 0.1
              transform: [
                Scale {
                  origin.x: bigMap.width / 2
                  origin.y: bigMap.height / 2
                  xScale: bigMap.startScale + (1 - bigMap.startScale) * root.zoom
                  yScale: bigMap.startScale + (1 - bigMap.startScale) * root.zoom
                },
                Translate {
                  x: (mapStage.heroCenter.x - bigMap.width / 2) * (1 - root.zoom)
                  y: (mapStage.heroCenter.y - bigMap.height / 2) * (1 - root.zoom)
                }
              ]
            }

            // What is under the pointer, or how to read the map.
            Text {
              id: mapInfo
              // Arrives once the map has landed.
              opacity: Util.clamp((root.zoom - 0.74) / 0.26, 0, 1)
              anchors.top: bigMap.bottom
              anchors.topMargin: Style.space(8)
              width: parent.width
              horizontalAlignment: Text.AlignHCenter
              textFormat: Text.PlainText
              wrapMode: Text.Wrap
              text: {
                const _ = strings.language
                var uf = bigMap.hovered
                if (uf === "") return strings.t("map.hint")
                var s = root.states[uf]
                if (!s) return strings.t("map.noneIn").arg(uf)
                return strings.tn("map.stateEditais", s.count).arg(uf).arg(Commons.I18n.formatNumber(s.count))
                  + "  ·  " + strings.tn("row.vacancies", s.vacancies).arg(Commons.I18n.formatNumber(s.vacancies))
              }
              color: bigMap.hovered !== "" ? root.fg : root.dim
              font.family: Style.font.family
              font.pixelSize: Style.font.bodySmall
            }
          }
        }

        // ---- collect now, the way the world clock adds a city
        Rectangle {
          width: parent.width
          height: collectRow.implicitHeight + Style.space(14)
          radius: Style.cornerRadius
          color: collectMouse.containsMouse && !root.collecting ? Util.alpha(root.fg, 0.08) : "transparent"
          border.width: 1
          border.color: Util.alpha(root.fg, 0.35)

          Row {
            id: collectRow
            anchors.centerIn: parent
            spacing: Style.space(8)

            Text {
              id: collectIcon
              textFormat: Text.PlainText
              text: "󰑐"
              color: root.fg
              font.family: Style.font.family
              font.pixelSize: Style.font.bodySmall
              RotationAnimation on rotation {
                running: root.collecting
                from: 0; to: 360
                duration: Style.duration(1000)
                loops: Animation.Infinite
                onStopped: collectIcon.rotation = 0
              }
            }
            Text {
              textFormat: Text.PlainText
              text: root.collecting ? strings.t("action.collecting") : strings.t("action.refresh")
              color: root.fg
              font.family: Style.font.family
              font.pixelSize: Style.font.bodySmall
            }
          }

          MouseArea {
            id: collectMouse
            anchors.fill: parent
            hoverEnabled: true
            enabled: !root.collecting
            cursorShape: Qt.PointingHandCursor
            onClicked: root.refresh()
          }
        }

        Text {
          width: parent.width
          topPadding: -Style.space(4)
          horizontalAlignment: Text.AlignHCenter
          textFormat: Text.PlainText
          elide: Text.ElideRight
          text: root.footerText
          color: root.fainter
          font.family: Style.font.family
          font.pixelSize: Style.font.caption
        }
      }
    }
  }

  component TitleWord: Text {
    anchors.verticalCenter: parent.verticalCenter
    textFormat: Text.PlainText
    color: root.fg
    font.family: Style.font.family
    font.pixelSize: Style.font.title
    font.weight: Font.DemiBold
  }

  ShellIpc {
    target: "io.github.rlimapro.editais-ti"
    function open(): void { root.open() }
    function close(): void { root.close() }
    function toggle(): void { root.toggle() }
    function map(): void { root.open(); root.setMode("map") }
    function refresh(): void { root.refresh() }
    function unread(): string { return String(root.unseen) }
  }
}
