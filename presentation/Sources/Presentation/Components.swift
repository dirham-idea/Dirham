import AppKit
import SwiftUI

// MARK: - Palette (brand amber from the logo, dark ink on light glass)

extension Color {
    static let ink    = Color(red: 0.06, green: 0.09, blue: 0.15)
    static let ink2   = Color(red: 0.30, green: 0.33, blue: 0.40)
    static let amber  = Color(red: 1.00, green: 0.71, blue: 0.29)   // logo #FFB54B
    static let orange = Color(red: 1.00, green: 0.58, blue: 0.00)   // coin #FF9500
    static let deep   = Color(red: 0.73, green: 0.40, blue: 0.02)   // text-safe amber
    static let sea    = Color(red: 0.10, green: 0.42, blue: 0.75)
    static let leaf   = Color(red: 0.13, green: 0.55, blue: 0.32)
    static let blood  = Color(red: 0.80, green: 0.16, blue: 0.20)
}

func bundled(_ name: String, _ ext: String) -> NSImage? {
    guard let url = Bundle.module.url(forResource: name, withExtension: ext) else { return nil }
    return NSImage(contentsOf: url)
}

// MARK: - Background: a white plane with the Dirham mark, heavily blurred

struct DirhamBackground: View {
    var index: Int = 0
    // The blurred mark drifts a little from slide to slide.
    private static let spots: [(x: CGFloat, y: CGFloat, s: CGFloat)] = [
        (0, 0, 1.0), (380, 170, 1.15), (-420, 120, 1.0), (300, -190, 1.2),
        (-300, -140, 1.1), (440, 120, 1.0), (-380, 160, 1.2), (260, 150, 1.05),
    ]

    var body: some View {
        let spot = Self.spots[index % Self.spots.count]
        GeometryReader { g in
            ZStack {
                Color.white
                if let img = bundled("logo_square", "png") {
                    Image(nsImage: img)
                        .resizable().scaledToFit()
                        .frame(width: g.size.height * 1.25 * spot.s)
                        .blur(radius: 60)
                        .opacity(0.85)
                        .offset(x: spot.x * g.size.width / canvas.width,
                                y: spot.y * g.size.height / canvas.height)
                        .animation(.easeInOut(duration: 1.1), value: index)
                }
                Color.white.opacity(0.28)
            }
            .frame(width: g.size.width, height: g.size.height)
            .clipped()
        }
        .ignoresSafeArea()
    }
}

// MARK: - Liquid glass surfaces

extension View {
    func card(_ radius: CGFloat = 28, opacity: Double = 0.62) -> some View {
        self
            .background(Color.white.opacity(opacity * 0.5), in: .rect(cornerRadius: radius))
            .glassEffect(.regular.tint(.white.opacity(opacity * 0.5)), in: .rect(cornerRadius: radius))
    }
    func tinted(_ color: Color, _ radius: CGFloat = 28) -> some View {
        self
            .background(Color.white.opacity(0.35), in: .rect(cornerRadius: radius))
            .glassEffect(.regular.tint(color.opacity(0.30)), in: .rect(cornerRadius: radius))
            .overlay { RoundedRectangle(cornerRadius: radius).strokeBorder(color.opacity(0.9), lineWidth: 2.5) }
    }
}

// MARK: - Slide template (kept light: kicker, title, content, one takeaway)

struct Slide<Content: View>: View {
    var kicker: String? = nil
    let title: String
    @ViewBuilder var content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 10) {
                if let kicker {
                    Text(kicker.uppercased())
                        .font(.system(size: 15, weight: .bold)).tracking(3)
                        .foregroundStyle(Color.deep)
                }
                Text(title)
                    .font(.system(size: 54, weight: .bold, design: .rounded))
                    .foregroundStyle(Color.ink)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 16)
            HStack { Spacer(); content; Spacer() }
            Spacer(minLength: 16)
            Spacer().frame(height: 66)   // room for the progress indicator
        }
        .padding(.horizontal, 90)
        .padding(.top, 58)
        .frame(width: canvas.width, height: canvas.height, alignment: .topLeading)
    }
}

struct Pill: View {
    let text: String
    var color: Color = .deep
    var body: some View {
        Text(text)
            .font(.system(size: 14, weight: .bold)).tracking(1.4)
            .foregroundStyle(color)
            .padding(.horizontal, 14).padding(.vertical, 6)
            .background(color.opacity(0.14), in: .capsule)
    }
}

/// A team photo from `Resources/<name>.(jpg|jpeg|png|webp|heic)`, if one has been added.
func bundledAny(_ name: String) -> NSImage? {
    for ext in ["jpg", "jpeg", "png", "webp", "heic"] { if let i = bundled(name, ext) { return i } }
    return nil
}

/// A bank's logo if `Resources/<file>.png` exists, otherwise its name set in type.
struct BankLogo: View {
    let file: String
    let fallback: String
    var height: CGFloat = 86
    var body: some View {
        if let img = bundled(file, "png") {
            Image(nsImage: img).resizable().scaledToFit().frame(height: height)
        } else {
            Text(fallback)
                .font(.system(size: 34, weight: .heavy, design: .serif))
                .foregroundStyle(Color.ink)
                .frame(height: height)
        }
    }
}
