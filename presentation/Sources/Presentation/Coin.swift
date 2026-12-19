import SwiftUI

/// The landing page's `Coin3D`, in SwiftUI: a coin with real thickness that holds the
/// logo still, then turns once. Drawn as a stack of thin discs projected by hand.
struct Coin: View {
    var size: CGFloat = 380
    /// Seconds per cycle: logo forward for ~45 %, then one turn.
    var cycle: Double = 5.5
    /// Never pauses: a steady turn, `cycle` seconds per revolution.
    var continuous = false
    @Environment(\.exporting) private var exporting

    var body: some View {
        if exporting {
            CoinShape(angle: 0.0, size: size)
        } else {
            TimelineView(.animation) { tl in
                let p = tl.date.timeIntervalSinceReferenceDate.truncatingRemainder(dividingBy: cycle) / cycle
                if continuous {
                    CoinShape(angle: p * 2 * .pi, size: size)
                } else {
                    let hold = 0.45
                    let k = p < hold ? 0 : (p - hold) / (1 - hold)
                    let eased = k < 0.5 ? 4 * k * k * k : 1 - pow(-2 * k + 2, 3) / 2
                    CoinShape(angle: eased * 2 * .pi, size: size)
                }
            }
        }
    }
}

struct CoinShape: View {
    let angle: Double
    let size: CGFloat

    private let layers = 16
    private var depth: CGFloat { size * 0.104 }

    var body: some View {
        let face = bundled("logo_square", "png").map { Image(nsImage: $0) }
        Canvas { ctx, sz in
            let c = CGPoint(x: sz.width / 2, y: sz.height / 2)
            let co = CGFloat(cos(angle)), s = CGFloat(sin(angle))
            let r = size / 2

            let rim = Gradient(colors: [Color(red: 1, green: 0.75, blue: 0.38),
                                        Color(red: 1, green: 0.58, blue: 0),
                                        Color(red: 0.73, green: 0.40, blue: 0.02)])
            // Rim discs, farthest first. A disc seen edge-on keeps a minimum width so the rim stays solid.
            let zs = (0..<layers).map { (CGFloat($0) / CGFloat(layers - 1) - 0.5) * depth }
            for z in zs.sorted(by: { $0 * co < $1 * co }) {
                let w = max(size * abs(co), 3.5)
                let rect = CGRect(x: c.x + z * s - w / 2, y: c.y - r, width: w, height: size)
                ctx.fill(Path(ellipseIn: rect),
                         with: .linearGradient(rim, startPoint: CGPoint(x: rect.minX, y: rect.minY),
                                               endPoint: CGPoint(x: rect.maxX, y: rect.maxY)))
            }

            // The face turned towards the viewer.
            let zFace = (co >= 0 ? 0.5 : -0.5) * depth
            var f = ctx
            f.translateBy(x: c.x + zFace * s, y: c.y)
            f.scaleBy(x: max(abs(co), 0.001), y: 1)
            let disc = Path(ellipseIn: CGRect(x: -r, y: -r, width: size, height: size))
            f.fill(disc, with: .radialGradient(
                Gradient(colors: [Color(red: 1, green: 0.83, blue: 0.54),
                                  Color(red: 1, green: 0.58, blue: 0),
                                  Color(red: 0.87, green: 0.49, blue: 0.02)]),
                center: CGPoint(x: -r * 0.36, y: -r * 0.48), startRadius: 0, endRadius: size * 0.95))
            if let face {
                let side = size * 0.76
                f.draw(f.resolve(face), in: CGRect(x: -side / 2, y: -side * 0.475, width: side, height: side * 0.95))
            }
            f.fill(disc, with: .radialGradient(
                Gradient(colors: [.white.opacity(0.42), .clear]),
                center: CGPoint(x: -r * 0.36, y: -r * 0.48), startRadius: 0, endRadius: size * 0.55))
        }
        .frame(width: size, height: size)
        .shadow(color: Color(red: 0.73, green: 0.40, blue: 0.02).opacity(0.35), radius: 40, y: 26)
    }
}
