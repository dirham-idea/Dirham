import SwiftUI

// MARK: Problem detail slides — one visual and a short text each

struct ProblemFrame<Visual: View>: View {
    let kicker: String
    let title: String
    let points: [String]
    @ViewBuilder var visual: Visual

    var body: some View {
        Slide(kicker: kicker, title: title) {
            HStack(spacing: 70) {
                VStack(alignment: .leading, spacing: 26) {
                    ForEach(points, id: \.self) { p in
                        HStack(alignment: .top, spacing: 16) {
                            Circle().fill(Color.amber).frame(width: 14, height: 14).padding(.top, 12)
                            Text(p).font(.system(size: 29)).foregroundStyle(Color.ink2).fixedSize(horizontal: false, vertical: true)
                        }
                    }
                }
                .frame(width: 520, alignment: .leading)
                visual.frame(width: 680, height: 460).card(36, opacity: 0.8)
            }
        }
    }
}

private func chip(_ t: String, _ c: Color = .ink2, filled: Bool = false) -> some View {
    Text(t).font(.system(size: 19, weight: .semibold, design: .rounded))
        .foregroundStyle(filled ? Color.white : c)
        .padding(.horizontal, 16).padding(.vertical, 9)
        .background(filled ? c : c.opacity(0.12), in: Capsule())
}

struct LawProblemSlide: View {
    var body: some View {
        ProblemFrame(kicker: "Problem · Law", title: "The law is a web, not a list",
                     points: ["Scanned gazettes, in Arabic and French", "Articles are amended, repealed and cross-referenced", "One missed link, one wrong citation"]) {
            ZStack {
                Canvas { ctx, _ in
                    let pts: [(CGFloat, CGFloat)] = [(130, 110), (340, 70), (550, 130), (220, 300), (460, 330)]
                    let links = [(0, 1), (1, 2), (0, 3), (1, 3), (1, 4), (2, 4)]
                    for (a, b) in links {
                        var p = Path(); p.move(to: CGPoint(x: pts[a].0, y: pts[a].1)); p.addLine(to: CGPoint(x: pts[b].0, y: pts[b].1))
                        ctx.stroke(p, with: .color(Color.ink.opacity(0.25)), style: StrokeStyle(lineWidth: 3, dash: [8, 7]))
                    }
                }
                node("Art. 12", 130, 110); node("Art. 45", 340, 70); node("Art. 8", 550, 130, repealed: true)
                node("Art. 31", 220, 300); node("Art. 77", 460, 330)
                chip("amended by", Color.orange).position(x: 235, y: 200)
                chip("repealed", Color.blood, filled: true).position(x: 560, y: 190)
                chip("refers to", Color.sea).position(x: 330, y: 390)
            }
        }
    }
    private func node(_ t: String, _ x: CGFloat, _ y: CGFloat, repealed: Bool = false) -> some View {
        Text(t).font(.system(size: 24, weight: .bold, design: .rounded))
            .strikethrough(repealed).foregroundStyle(repealed ? Color.blood : Color.ink)
            .padding(.horizontal, 22).padding(.vertical, 14)
            .background(.white, in: .rect(cornerRadius: 16))
            .overlay { RoundedRectangle(cornerRadius: 16).strokeBorder(repealed ? Color.blood : Color.amber, lineWidth: 2.5) }
            .position(x: x, y: y)
    }
}

struct VersionsProblemSlide: View {
    private let files = ["contract_v1.docx", "contract_v2_final.docx", "contract_v2_final_REAL.docx", "contract_v3_(copy).docx"]
    var body: some View {
        ProblemFrame(kicker: "Problem · Versions", title: "Which one is the real one?",
                     points: ["Versions travel by email", "Nobody sees what the other side changed", "The earlier text is gone for good"]) {
            VStack(spacing: 16) {
                ForEach(Array(files.enumerated()), id: \.offset) { i, f in
                    HStack(spacing: 14) {
                        Image(systemName: "doc.text").font(.system(size: 26)).foregroundStyle(Color.ink2)
                        Text(f).font(.system(size: 21, weight: .medium, design: .monospaced)).foregroundStyle(Color.ink).lineLimit(1).minimumScaleFactor(0.7)
                        Spacer()
                        if i == files.count - 1 { chip("what changed?", Color.blood) }
                    }
                    .padding(.horizontal, 22).frame(width: 590, height: 64)
                    .background(.white, in: .rect(cornerRadius: 16))
                    .offset(x: CGFloat(i % 2) * 26 - 13)
                }
            }
        }
    }
}

struct TeamworkProblemSlide: View {
    var body: some View {
        ProblemFrame(kicker: "Problem · Teamwork", title: "Many hands, one document",
                     points: ["Several people edit by email", "Edits overwrite each other", "Nobody knows who approved what"]) {
            ZStack(alignment: .topLeading) {
                VStack(alignment: .leading, spacing: 18) {
                    ForEach(0..<6, id: \.self) { i in
                        Capsule().fill(Color.ink.opacity(0.10)).frame(width: i % 3 == 2 ? 330 : 520, height: 16)
                    }
                }
                .padding(50)
                .frame(width: 680, height: 460, alignment: .topLeading)
                label("Sara", Color.sea).position(x: 250, y: 90)
                label("Omar", Color.orange).position(x: 420, y: 90)
                label("Nadia", Color.blood).position(x: 300, y: 180)
                chip("who approved this?", Color.blood).position(x: 480, y: 330)
            }
        }
    }
    private func label(_ n: String, _ c: Color) -> some View {
        HStack(spacing: 0) {
            Rectangle().fill(c).frame(width: 4, height: 34)
            Text(n).font(.system(size: 18, weight: .bold)).foregroundStyle(.white)
                .padding(.horizontal, 10).padding(.vertical, 5).background(c)
        }
    }
}

struct SecurityProblemSlide: View {
    var body: some View {
        ProblemFrame(kicker: "Problem · Security", title: "Where does your contract live?",
                     points: ["Contracts hold prices, terms, secrets", "Uploaded to tools you cannot inspect", "Banks cannot send them outside"]) {
            HStack(spacing: 40) {
                VStack(spacing: 10) {
                    Image(systemName: "doc.text.fill").font(.system(size: 80)).foregroundStyle(Color.ink)
                    Text("Your contract").font(.system(size: 22, weight: .semibold)).foregroundStyle(Color.ink2)
                }
                Image(systemName: "arrow.right").font(.system(size: 36, weight: .bold)).foregroundStyle(Color.amber)
                VStack(spacing: 10) {
                    Image(systemName: "cloud.fill").font(.system(size: 110)).foregroundStyle(Color.ink.opacity(0.25))
                        .overlay { Text("?").font(.system(size: 60, weight: .bold, design: .rounded)).foregroundStyle(Color.blood) }
                    Text("Somewhere").font(.system(size: 22, weight: .semibold)).foregroundStyle(Color.ink2)
                }
            }
        }
    }
}

// MARK: Fix slides

struct SecurityFixSlide: View {
    var body: some View {
        ProblemFrame(kicker: "Fix · Security", title: "Encrypted. Or entirely yours.",
                     points: ["Contracts encrypted at rest", "Or self-host Dirham on-premise", "Your data stays inside your walls"]) {
            HStack(spacing: 34) {
                VStack(spacing: 12) {
                    Image(systemName: "lock.doc.fill").font(.system(size: 76)).foregroundStyle(Color.deep)
                    Text("Encrypted at rest").font(.system(size: 22, weight: .semibold)).foregroundStyle(Color.ink)
                }
                .frame(width: 270, height: 300).card(28, opacity: 0.9)
                VStack(spacing: 12) {
                    Image(systemName: "building.columns.fill").font(.system(size: 76)).foregroundStyle(Color.deep)
                    Text("On-premise").font(.system(size: 22, weight: .semibold)).foregroundStyle(Color.ink)
                    chip("your servers", Color.sea)
                }
                .frame(width: 270, height: 300).card(28, opacity: 0.9)
            }
        }
    }
}

/// A dashboard screenshot in a window frame. Drop `Resources/<file>.png` to fill it.
struct ShotSlide: View {
    let kicker: String, title: String, tab: String, file: String, points: [String]
    var body: some View {
        Slide(kicker: kicker, title: title) {
            HStack(spacing: 50) {
                VStack(alignment: .leading, spacing: 24) {
                    chip(tab.uppercased(), Color.deep)
                    ForEach(points, id: \.self) { p in
                        HStack(alignment: .top, spacing: 14) {
                            Circle().fill(Color.amber).frame(width: 12, height: 12).padding(.top, 11)
                            Text(p).font(.system(size: 26)).foregroundStyle(Color.ink2).fixedSize(horizontal: false, vertical: true)
                        }
                    }
                }
                .frame(width: 330, alignment: .leading)
                frame
            }
        }
    }

    private var frame: some View {
        VStack(spacing: 0) {
            HStack(spacing: 8) {
                ForEach([Color.blood, Color.amber, Color.leaf], id: \.self) { Circle().fill($0).frame(width: 12, height: 12) }
                Spacer()
            }.padding(.horizontal, 16).frame(height: 34).background(Color.white.opacity(0.7))
            if let img = bundledAny(file) {
                Image(nsImage: img).resizable().scaledToFit()
            } else {
                Text("Screenshot: \(file).png").font(.system(size: 22)).foregroundStyle(Color.ink2)
                    .frame(maxWidth: .infinity, maxHeight: .infinity).background(Color.ink.opacity(0.04))
            }
        }
        .frame(width: 960, height: 560)
        .clipShape(.rect(cornerRadius: 20))
        .overlay { RoundedRectangle(cornerRadius: 20).strokeBorder(Color.ink.opacity(0.12), lineWidth: 1.5) }
        .shadow(color: .black.opacity(0.12), radius: 24, y: 12)
    }
}

// MARK: Workspace map: a window with its modules, and the linked phone app

struct WorkspaceSlide: View {
    private let modules: [(String, String)] = [
        ("Contracts", "doc.text"), ("Law library", "books.vertical"), ("Ask the law", "text.bubble"),
        ("Policies", "checkmark.shield"), ("Projects", "folder"), ("Drafting", "square.and.pencil"),
    ]
    var body: some View {
        Slide(kicker: "The workspace", title: "One place for legal work") {
            HStack(spacing: 40) {
                VStack(spacing: 0) {
                    HStack(spacing: 8) {
                        ForEach([Color.blood, Color.amber, Color.leaf], id: \.self) { Circle().fill($0).frame(width: 12, height: 12) }
                        Spacer()
                    }.padding(.horizontal, 16).frame(height: 34).background(Color.white.opacity(0.7))
                    if let img = bundledAny("shot_dashboard") {
                        Image(nsImage: img).resizable().scaledToFit()
                    }
                }
                .frame(width: 940, height: 565)
                .clipShape(.rect(cornerRadius: 22))
                .overlay { RoundedRectangle(cornerRadius: 22).strokeBorder(Color.ink.opacity(0.12), lineWidth: 1.5) }
                .shadow(color: .black.opacity(0.12), radius: 24, y: 12)

                VStack(spacing: 16) {
                    RoundedRectangle(cornerRadius: 34).fill(Color.white)
                        .frame(width: 170, height: 300)
                        .overlay(alignment: .top) {
                            VStack(spacing: 12) {
                                Capsule().fill(Color.ink.opacity(0.15)).frame(width: 60, height: 8).padding(.top, 14)
                                Text("Avocat").font(.system(size: 26, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                                ForEach(0..<3, id: \.self) { _ in
                                    RoundedRectangle(cornerRadius: 10).fill(Color.amber.opacity(0.25)).frame(width: 150, height: 52)
                                }
                            }
                        }
                        .overlay { RoundedRectangle(cornerRadius: 34).strokeBorder(Color.ink.opacity(0.7), lineWidth: 5) }
                        .shadow(color: .black.opacity(0.12), radius: 18, y: 10)
                    Text("Dirham Avocat").font(.system(size: 24, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                    Pill(text: "LINKED APP")
                }
            }
        }
    }
}

// MARK: Features grid

struct FeaturesSlide: View {
    let kicker: String, title: String
    let items: [(String, String)]
    var body: some View {
        Slide(kicker: kicker, title: title) {
            VStack(spacing: 22) {
                ForEach(0..<2, id: \.self) { row in
                    HStack(spacing: 22) {
                        ForEach(0..<3, id: \.self) { col in
                            let it = items[row * 3 + col]
                            VStack(alignment: .leading, spacing: 12) {
                                Capsule().fill(Color.amber).frame(width: 44, height: 5)
                                Text(it.0).font(.system(size: 34, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                                Text(it.1).font(.system(size: 22)).foregroundStyle(Color.ink2).fixedSize(horizontal: false, vertical: true)
                                Spacer(minLength: 0)
                            }
                            .padding(28).frame(width: 440, height: 230, alignment: .topLeading)
                            .card(28)
                        }
                    }
                }
            }
        }
    }
}

struct FeatureGroupsSlide: View {
    private let groups: [(String, String, [String])] = [
        ("Read faster", "Contracts", ["Any file split into clauses", "Every risk scored, your policies applied", "Better wording, shown as a diff"]),
        ("Know the law", "Law", ["Algerian law quoted word for word", "Amended and repealed articles handled", "Ask the law, answers cited"]),
        ("Work together", "Teams", ["Every version kept, every change shown", "Live co-editing and comments", "One approver, a signature, an activity log"]),
        ("Stay in control", "Security", ["Encrypted at rest", "Self-host it on-premise", "Your data stays yours"]),
    ]
    var body: some View {
        Slide(kicker: "Features", title: "What Dirham does") {
            VStack(spacing: 22) {
                ForEach(0..<2, id: \.self) { row in
                    HStack(spacing: 22) {
                        ForEach(0..<2, id: \.self) { col in
                            let g = groups[row * 2 + col]
                            VStack(alignment: .leading, spacing: 16) {
                                HStack(alignment: .firstTextBaseline) {
                                    Text(g.0).font(.system(size: 38, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                                    Spacer()
                                    Pill(text: g.1.uppercased())
                                }
                                ForEach(g.2, id: \.self) { line in
                                    HStack(alignment: .top, spacing: 14) {
                                        Circle().fill(Color.amber).frame(width: 11, height: 11).padding(.top, 11)
                                        Text(line).font(.system(size: 25)).foregroundStyle(Color.ink2)
                                    }
                                }
                                Spacer(minLength: 0)
                            }
                            .padding(30).frame(width: 660, height: 260, alignment: .topLeading)
                            .card(30)
                        }
                    }
                }
            }
        }
    }
}
