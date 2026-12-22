import QtQuick
import qs.Commons

// What is left of the sign-up window, as a ring that empties clockwise from
// twelve o'clock.
Canvas {
  id: ring

  property real remaining: 1
  property color color: "white"
  property color track: "gray"
  property real thickness: 3

  renderStrategy: Canvas.Cooperative
  onRemainingChanged: requestPaint()
  onColorChanged: requestPaint()
  onTrackChanged: requestPaint()

  onPaint: {
    var ctx = getContext("2d")
    ctx.reset()
    var c = width / 2, rad = c - thickness / 2 - 0.5
    ctx.lineWidth = thickness
    ctx.lineCap = "round"
    ctx.strokeStyle = ring.track
    ctx.beginPath()
    ctx.arc(c, c, rad, 0, Math.PI * 2)
    ctx.stroke()
    var left = Math.max(0, Math.min(1, remaining))
    if (left <= 0) return
    ctx.strokeStyle = ring.color
    ctx.beginPath()
    ctx.arc(c, c, rad, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * left)
    ctx.stroke()
  }
}
