import QtQuick
import qs.Commons
import qs.Commons as Commons
import "Brazil.js" as Brazil
import "Model.js" as Model

// Brazil, state by state. A state with open IT editais is lit, brighter when
// one of them is new; the picked state is outlined. Small, it is the icon in
// the title; large, it is the map mode, with each lit state's count on it.
Item {
  id: map

  // Per state: { count, vacancies, fresh }, from Model.byState.
  property var lit: ({})
  property string picked: ""
  property bool labels: false
  property bool interactive: false
  // A sweep across the country while the collector runs.
  property bool scanning: false
  property color foreground: Commons.Color.popups.text
  property color accent: Commons.Color.accent
  property real lineWidth: 1
  // Icon size: unlit states drawn solid enough to read as a country.
  property bool solid: false
  property string nationalLabel: "BR"

  readonly property string hovered: hoverPoint.hovered ? hoverUf : ""
  property string hoverUf: ""

  signal statePicked(string uf)

  // The country is about square; keep it so whatever the box.
  readonly property real side: Math.min(width, height / Brazil.aspect)
  readonly property real ox: (width - side) / 2
  readonly property real oy: (height - side * Brazil.aspect) / 2

  onLitChanged: canvas.requestPaint()
  onPickedChanged: canvas.requestPaint()
  onHoveredChanged: canvas.requestPaint()
  onForegroundChanged: canvas.requestPaint()
  onAccentChanged: canvas.requestPaint()
  onSolidChanged: canvas.requestPaint()

  Canvas {
    id: canvas
    anchors.fill: parent
    renderStrategy: Canvas.Cooperative

    onPaint: {
      var ctx = getContext("2d")
      ctx.reset()
      ctx.lineJoin = "round"
      var s = map.side, ox = map.ox, oy = map.oy
      for (var uf in Brazil.states) {
        var st = Brazil.states[uf]
        var info = map.lit[uf]
        ctx.beginPath()
        for (var r = 0; r < st.rings.length; r++) {
          var ring = st.rings[r]
          ctx.moveTo(ox + ring[0][0] * s, oy + ring[0][1] * s)
          for (var i = 1; i < ring.length; i++) ctx.lineTo(ox + ring[i][0] * s, oy + ring[i][1] * s)
          ctx.closePath()
        }
        var hot = uf === map.hovered || uf === map.picked
        ctx.fillStyle = info
          ? Util.alpha(map.accent, map.solid ? 1 : info.fresh ? (hot ? 0.95 : 0.8) : (hot ? 0.6 : 0.42))
          : Util.alpha(map.foreground, map.solid ? 0.55 : hot ? 0.16 : 0.07)
        ctx.fill()
        ctx.lineWidth = uf === map.picked ? map.lineWidth * 2 : map.lineWidth
        ctx.strokeStyle = uf === map.picked ? map.foreground
          : map.solid ? Commons.Color.popups.background
          : Util.alpha(map.foreground, info ? 0.5 : 0.22)
        ctx.stroke()
      }
    }
  }

  // Nationwide editais get a tag out in the Atlantic, off the coast.
  Rectangle {
    readonly property var info: map.lit["BR"]
    visible: !!info && map.labels
    x: map.ox + map.side - width
    y: map.oy + map.side * 0.86
    width: brRow.implicitWidth + Style.space(12)
    height: brRow.implicitHeight + Style.space(4)
    radius: height / 2
    color: map.picked === "BR" || brMouse.containsMouse ? Util.alpha(map.accent, 0.3) : Commons.Color.popups.background
    border.width: 1
    border.color: info && info.fresh ? map.accent : Util.alpha(map.foreground, 0.4)

    Row {
      id: brRow
      anchors.centerIn: parent
      spacing: Style.space(5)
      StateShape {
        anchors.verticalCenter: parent.verticalCenter
        width: Style.space(11)
        height: width
        uf: "BR"
        color: map.accent
      }
      Text {
        textFormat: Text.PlainText
        text: map.nationalLabel + " " + (parent.parent.info ? Commons.I18n.formatNumber(parent.parent.info.count) : "")
        color: map.foreground
        font.family: Style.font.family
        font.pixelSize: Style.font.caption
      }
    }

    MouseArea {
      id: brMouse
      anchors.fill: parent
      hoverEnabled: true
      cursorShape: Qt.PointingHandCursor
      onClicked: map.statePicked("BR")
    }
  }

  // The scan: a soft band that crosses the map from west to east, constant
  // speed, for as long as the collector runs.
  Item {
    anchors.fill: parent
    clip: true
    visible: map.scanning

    Rectangle {
      id: band
      width: Math.max(2, map.side * 0.18)
      height: parent.height
      gradient: Gradient {
        orientation: Gradient.Horizontal
        GradientStop { position: 0; color: "transparent" }
        GradientStop { position: 0.85; color: Util.alpha(map.accent, 0.35) }
        GradientStop { position: 1; color: Util.alpha(map.accent, 0.9) }
      }
      NumberAnimation on x {
        running: map.scanning
        from: map.ox - band.width
        to: map.ox + map.side
        duration: Style.duration(1400)
        loops: Animation.Infinite
      }
    }
  }

  // Each lit state's count, on the state.
  Repeater {
    model: map.labels ? Object.keys(map.lit).filter(function(uf) { return uf !== "BR" && Brazil.states[uf] }) : []

    Rectangle {
      required property var modelData
      readonly property var st: Brazil.states[modelData]
      readonly property var info: map.lit[modelData]
      width: Math.max(height, tag.implicitWidth + Style.space(8))
      height: tag.implicitHeight + Style.space(2)
      radius: height / 2
      x: map.ox + st.cx * map.side - width / 2
      y: map.oy + st.cy * map.side - height / 2
      color: Commons.Color.popups.background
      border.width: 1
      border.color: info.fresh ? map.accent : Util.alpha(map.foreground, 0.4)

      Text {
        id: tag
        anchors.centerIn: parent
        textFormat: Text.PlainText
        text: parent.modelData + " " + Commons.I18n.formatNumber(parent.info.count)
        color: map.foreground
        font.family: Style.font.family
        font.pixelSize: Style.font.caption
        font.bold: parent.info.fresh
      }
    }
  }

  HoverHandler {
    id: hoverPoint
    enabled: map.interactive
    cursorShape: map.hoverUf !== "" ? Qt.PointingHandCursor : Qt.ArrowCursor
    onPointChanged: {
      var p = point.position
      map.hoverUf = Model.stateAt(Brazil.states, (p.x - map.ox) / map.side, (p.y - map.oy) / map.side)
    }
  }

  TapHandler {
    enabled: map.interactive
    onTapped: function(point) {
      var p = point.position
      var uf = Model.stateAt(Brazil.states, (p.x - map.ox) / map.side, (p.y - map.oy) / map.side)
      if (uf !== "") map.statePicked(uf)
    }
  }
}
