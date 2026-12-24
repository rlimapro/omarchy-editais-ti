import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Brazil.js" as Brazil
import "Model.js" as Model

// One edital as a ticket: the body says where, who, which IT position and
// what it pays; a perforation tears off the stub, which counts down the days
// left to sign up on a ring that empties as the window runs out. A new edital
// is stamped. Clicking opens the news on PCI Concursos; the × dismisses.
Item {
  id: card

  required property var entry
  required property var tr
  required property double now
  property color foreground: Commons.Color.popups.text
  property color dim: Qt.darker(foreground, 1.55)
  property color fainter: Qt.darker(foreground, 2.1)

  // Knocked aside by the map: opaque, since tickets pass over one another.
  property bool flying: false

  signal activated()
  signal removed()

  readonly property var org: Model.splitOrg(entry.org)
  readonly property int days: Model.daysLeft(entry.deadline, now)
  readonly property bool closing: days >= 0 && days <= 7
  // Sign-up that opens later shows a full ring and when it opens.
  readonly property bool notOpen: entry.opens !== "" && Model.daysLeft(entry.opens, now) > 0
  readonly property bool undated: entry.deadline === ""
  readonly property real remaining: undated ? 0 : notOpen ? 1
    : 1 - Model.windowProgress(Math.max(entry.published, card.dayStart(entry.opens)), entry.deadline, now)
  function dayStart(iso) { var d = Model.parseDay(iso); return d ? d.getTime() / 1000 : 0 }
  readonly property color markColor: closing ? Commons.Color.urgent : Commons.Color.accent
  readonly property var formatLocale: Qt.locale(Commons.I18n.formatLocale)
  readonly property bool hot: hover.hovered

  readonly property real pad: Style.space(12)
  readonly property real stubWidth: Style.space(84)
  readonly property real notch: Style.space(7)

  readonly property string placeName: entry.uf === "BR"
    ? tr.t("map.national")
    : (Brazil.states[entry.uf] ? Brazil.states[entry.uf].name : entry.uf)

  function agoText() {
    const _ = tr.language
    var s = Math.max(0, now - entry.published)
    if (s < 3600) { var m = Math.max(1, Math.floor(s / 60)); return tr.tn("time.minutes", m).arg(Commons.I18n.formatNumber(m)) }
    if (s < 86400) { var h = Math.floor(s / 3600); return tr.tn("time.hours", h).arg(Commons.I18n.formatNumber(h)) }
    var d = Math.floor(s / 86400)
    return tr.tn("time.days", d).arg(Commons.I18n.formatNumber(d))
  }

  function deadlineDate(iso) {
    var d = Model.parseDay(iso || entry.deadline)
    return d ? d.toLocaleDateString(formatLocale, "d MMM").replace(".", "") : ""
  }

  implicitHeight: Math.max(body.implicitHeight, stub.implicitHeight) + pad * 2

  HoverHandler { id: hover }
  MouseArea {
    anchors.fill: parent
    cursorShape: Qt.PointingHandCursor
    onClicked: card.activated()
  }

  // Under the paper while flying, so the ticket below doesn't show through.
  Rectangle {
    anchors.fill: parent
    visible: card.flying
    radius: Style.cornerRadius
    color: Commons.Color.popups.background
  }

  // The paper.
  Rectangle {
    anchors.fill: parent
    radius: Style.cornerRadius
    color: Util.alpha(card.foreground, card.hot ? 0.13 : 0.07)
    Behavior on color { ColorAnimation { duration: Style.duration(120) } }
  }

  // The perforation: a notch bitten out at each end and a dotted tear line.
  readonly property real tearX: width - stubWidth
  Repeater {
    model: 2
    Rectangle {
      required property int index
      width: card.notch * 2
      height: width
      radius: width / 2
      x: card.tearX - card.notch
      y: index === 0 ? -card.notch : card.height - card.notch
      color: Commons.Color.popups.background
    }
  }
  Column {
    x: card.tearX - width / 2
    y: card.notch + Style.space(4)
    spacing: Style.space(4)
    Repeater {
      model: Math.max(0, Math.floor((card.height - card.notch * 2 - Style.space(8)) / Style.space(8)))
      Rectangle {
        width: Math.max(1, Style.space(1.5))
        height: Style.space(4)
        radius: width / 2
        color: Util.alpha(card.foreground, 0.25)
      }
    }
  }

  // ---- body
  Column {
    id: body
    x: card.pad
    y: card.pad
    width: card.tearX - card.pad * 2
    spacing: Style.space(3)

    // Where, and when it came out; clear of the stamp.
    Row {
      id: placeRow
      width: parent.width
      spacing: Style.space(6)
      height: Math.max(place.implicitHeight, Style.space(14))

      StateShape {
        id: placeShape
        anchors.verticalCenter: parent.verticalCenter
        width: Style.space(14)
        height: width
        uf: card.entry.uf
        color: card.entry.unread ? Commons.Color.accent : card.dim
      }

      Text {
        id: place
        anchors.verticalCenter: parent.verticalCenter
        width: Math.min(implicitWidth, placeRow.width - placeShape.width - placeRow.spacing)
        elide: Text.ElideRight
        textFormat: Text.PlainText
        text: card.placeName.toUpperCase() + "  ·  " + card.agoText()
        color: card.dim
        font.family: Style.font.family
        font.pixelSize: Style.font.caption
        font.letterSpacing: 0.6
      }
    }

    Item { width: 1; height: Style.space(2) }

    // Who.
    Row {
      id: nameLine
      width: parent.width
      spacing: Style.space(6)

      Text {
        id: shortName
        width: Math.min(implicitWidth, nameLine.width)
        textFormat: Text.PlainText
        elide: Text.ElideRight
        text: card.org.short
        color: card.foreground
        font.family: Style.font.family
        font.pixelSize: Style.font.subtitle
        font.weight: Font.DemiBold
      }

      Text {
        width: Math.max(0, nameLine.width - shortName.width - nameLine.spacing)
        visible: card.org.long !== "" && width > Style.space(40)
        anchors.baseline: shortName.baseline
        textFormat: Text.PlainText
        elide: Text.ElideRight
        text: card.org.long
        color: card.fainter
        font.family: Style.font.family
        font.pixelSize: Style.font.caption
      }
    }

    // Which IT position.
    Text {
      width: parent.width
      textFormat: Text.PlainText
      elide: Text.ElideRight
      text: card.entry.itPositions[0]
      color: Commons.Color.accent
      font.family: Style.font.family
      font.pixelSize: Style.font.bodySmall
    }
    Text {
      width: parent.width
      visible: card.entry.itPositions.length > 1 || card.entry.otherPositions > 0
      textFormat: Text.PlainText
      elide: Text.ElideRight
      text: card.entry.itPositions.length > 1
        ? card.tr.tn("row.moreIt", card.entry.itPositions.length - 1).arg(Commons.I18n.formatNumber(card.entry.itPositions.length - 1))
        : card.tr.tn("row.otherPositions", card.entry.otherPositions).arg(Commons.I18n.formatNumber(card.entry.otherPositions))
      color: card.fainter
      font.family: Style.font.family
      font.pixelSize: Style.font.caption
    }

    Item { width: 1; height: Style.space(3) }

    // What it pays, and how many.
    Row {
      id: payRow
      width: parent.width
      spacing: Style.space(8)

      Text {
        id: pay
        textFormat: Text.PlainText
        // PCI gives the top pay of the whole edital: with other positions in
        // it, that is a ceiling, not the IT position's pay.
        text: !card.entry.salary ? card.tr.t("row.noSalary")
          : card.entry.otherPositions > 0 || card.entry.itPositions.length > 1
            ? card.tr.t("row.upTo").arg(card.entry.salary) : card.entry.salary
        color: card.foreground
        font.family: Style.font.family
        font.pixelSize: Style.font.bodySmall
        font.weight: Font.DemiBold
      }
      Text {
        anchors.baseline: pay.baseline
        width: Math.max(0, payRow.width - pay.width - payRow.spacing - (card.entry.unread ? stamp.width + Style.space(8) : 0))
        elide: Text.ElideRight
        textFormat: Text.PlainText
        text: card.entry.vacancies > 0
          ? card.tr.tn("row.vacancies", card.entry.vacancies).arg(Commons.I18n.formatNumber(card.entry.vacancies))
          : card.entry.reserve ? card.tr.t("row.reserve") : ""
        color: card.dim
        font.family: Style.font.family
        font.pixelSize: Style.font.caption
      }
    }
  }

  // The stamp on a new edital, a little crooked, as if pressed by hand.
  Rectangle {
    id: stamp
    visible: card.entry.unread
    anchors.right: parent.right
    anchors.rightMargin: card.stubWidth + Style.space(12)
    anchors.bottom: parent.bottom
    anchors.bottomMargin: card.pad - Style.space(1)
    width: stampText.implicitWidth + Style.space(12)
    height: stampText.implicitHeight + Style.space(4)
    radius: Style.space(3)
    rotation: -9
    color: "transparent"
    border.width: Math.max(1, Style.space(1.5))
    border.color: Util.alpha(Commons.Color.accent, 0.85)

    Text {
      id: stampText
      anchors.centerIn: parent
      textFormat: Text.PlainText
      text: card.tr.t(card.entry.reopened ? "stamp.reopened" : "stamp.new")
      color: Util.alpha(Commons.Color.accent, 0.95)
      font.family: Style.font.family
      font.pixelSize: Style.font.caption
      font.bold: true
      font.letterSpacing: 2
    }
  }

  // ---- stub: days left on a ring, and the last day under it
  Column {
    id: stub
    x: card.tearX + (card.stubWidth - width) / 2
    anchors.verticalCenter: parent.verticalCenter
    spacing: Style.space(5)

    Item {
      anchors.horizontalCenter: parent.horizontalCenter
      width: Style.space(50)
      height: width

      CountdownRing {
        anchors.fill: parent
        remaining: card.remaining
        color: card.markColor
        track: Util.alpha(card.foreground, 0.12)
        thickness: Math.max(2, Style.space(3))
      }

      Column {
        anchors.centerIn: parent
        spacing: -Style.space(2)

        Text {
          anchors.horizontalCenter: parent.horizontalCenter
          textFormat: Text.PlainText
          text: card.undated ? "–" : card.days <= 0 ? card.tr.t("row.today") : Commons.I18n.formatNumber(card.days)
          color: card.closing ? Commons.Color.urgent : card.foreground
          font.family: Style.font.family
          font.pixelSize: card.days <= 0 && !card.undated ? Style.font.bodySmall : Style.font.subtitle
          font.weight: Font.DemiBold
        }
        Text {
          anchors.horizontalCenter: parent.horizontalCenter
          visible: card.days > 0
          textFormat: Text.PlainText
          text: card.tr.tn("row.days", card.days)
          color: card.dim
          font.family: Style.font.family
          font.pixelSize: Math.round(Style.font.caption * 0.9)
        }
      }
    }

    Text {
      anchors.horizontalCenter: parent.horizontalCenter
      textFormat: Text.PlainText
      text: card.undated ? card.tr.t(card.entry.suspended ? "row.suspended" : "row.undated")
        : card.notOpen ? card.tr.t("row.opens").arg(card.deadlineDate(card.entry.opens))
        : card.tr.t("row.until").arg(card.deadlineDate())
      color: card.closing ? Commons.Color.urgent : card.dim
      font.family: Style.font.family
      font.pixelSize: Style.font.caption
    }
  }

  Button {
    anchors.top: parent.top
    anchors.right: parent.right
    anchors.topMargin: Style.space(3)
    anchors.rightMargin: Style.space(3)
    iconText: "󰅖"
    iconSize: Style.font.caption
    horizontalPadding: Style.space(3)
    verticalPadding: Style.space(1)
    foreground: card.foreground
    tooltipText: card.tr.t("action.dismiss")
    opacity: card.hot ? 1 : 0
    enabled: card.hot
    Behavior on opacity { NumberAnimation { duration: Style.duration(120); easing.type: Easing.OutCubic } }
    onClicked: card.removed()
  }
}
