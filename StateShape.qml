import QtQuick
import qs.Commons
import "Brazil.js" as Brazil

// One state's silhouette, fitted to the box; "BR" draws the whole country.
Canvas {
  id: shape

  property string uf: ""
  property color color: "white"

  renderStrategy: Canvas.Cooperative
  onUfChanged: requestPaint()
  onColorChanged: requestPaint()
  onWidthChanged: requestPaint()
  onHeightChanged: requestPaint()

  readonly property var rings: {
    if (uf === "BR") {
      var all = []
      for (var k in Brazil.states) all = all.concat(Brazil.states[k].rings)
      return all
    }
    return Brazil.states[uf] ? Brazil.states[uf].rings : []
  }

  onPaint: {
    var ctx = getContext("2d")
    ctx.reset()
    if (rings.length === 0) return
    var x0 = 1, y0 = 1, x1 = 0, y1 = 0
    for (var r = 0; r < rings.length; r++)
      for (var i = 0; i < rings[r].length; i++) {
        var p = rings[r][i]
        x0 = Math.min(x0, p[0]); y0 = Math.min(y0, p[1])
        x1 = Math.max(x1, p[0]); y1 = Math.max(y1, p[1])
      }
    var s = Math.min(width / (x1 - x0), height / (y1 - y0))
    var ox = (width - (x1 - x0) * s) / 2 - x0 * s
    var oy = (height - (y1 - y0) * s) / 2 - y0 * s
    ctx.beginPath()
    for (r = 0; r < rings.length; r++) {
      var ring = rings[r]
      ctx.moveTo(ox + ring[0][0] * s, oy + ring[0][1] * s)
      for (i = 1; i < ring.length; i++) ctx.lineTo(ox + ring[i][0] * s, oy + ring[i][1] * s)
      ctx.closePath()
    }
    ctx.fillStyle = shape.color
    ctx.fill()
  }
}
