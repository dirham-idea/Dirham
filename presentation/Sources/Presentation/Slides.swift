import Charts
import CoreImage.CIFilterBuiltins
import SwiftUI

enum Deck {
    static var all: [AnyView] {
        [
            AnyView(CoverSlide()),
            AnyView(SectionSlide(title: "The problem", subtitle: "Why contracts hurt")),
            AnyView(PersonaSlide()), AnyView(DaySlide()), AnyView(ToolsSlide()),
            AnyView(PillarsSlide()),
            AnyView(LawProblemSlide()), AnyView(VersionsProblemSlide()),
            AnyView(TeamworkProblemSlide()), AnyView(SecurityProblemSlide()),
            AnyView(OurSolutionSlide()), AnyView(SolutionSlide()),
            AnyView(FeatureGroupsSlide()),
            AnyView(SectionSlide(title: "Demo", subtitle: "See it work")),
            AnyView(SectionSlide(title: "Traction", subtitle: "Who already trusts Dirham")),
            AnyView(TractionSlide()),
            AnyView(SectionSlide(title: "Business model", subtitle: "How Dirham earns")),
            AnyView(BusinessSlide()), AnyView(CustomersSlide()),
            AnyView(SectionSlide(title: "The team", subtitle: "Who is building it")),
            AnyView(TeamSlide()),
            AnyView(SectionSlide(title: "Vision", subtitle: "Beyond contracts")),
            AnyView(EcosystemSlide()), AnyView(RoadmapSlide()),
            AnyView(SectionSlide(title: "Why us", subtitle: "Why Dirham will win")),
            AnyView(ClosingSlide()),
        ]
    }
}

/// Divider before each part of the talk.
struct SectionSlide: View {
    let title: String
    let subtitle: String
    var body: some View {
        VStack(spacing: 22) {
            Capsule().fill(Color.amber).frame(width: 64, height: 7)
            Text(title)
                .font(.system(size: 92, weight: .bold, design: .rounded))
                .foregroundStyle(Color.ink)
            Text(subtitle)
                .font(.system(size: 32, weight: .medium, design: .rounded))
                .foregroundStyle(Color.ink2)
        }
        .padding(.horizontal, 110).padding(.vertical, 70)
        .card(48, opacity: 0.7)
        .frame(width: canvas.width, height: canvas.height)
    }
}

// MARK: Our solution

struct OurSolutionSlide: View {
    var body: some View {
        HStack(spacing: 90) {
            Coin(size: 330)
            VStack(alignment: .leading, spacing: 22) {
                Text("OUR SOLUTION").font(.system(size: 18, weight: .bold)).tracking(5).foregroundStyle(Color.deep)
                Text("Dirham").font(.system(size: 120, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                Text("The legal workspace")
                    .font(.system(size: 44, weight: .semibold, design: .rounded)).foregroundStyle(Color.ink2)
                Text("Every answer cites its source.")
                    .font(.system(size: 30, weight: .semibold, design: .rounded)).foregroundStyle(Color.deep)
            }
        }
        .frame(width: canvas.width, height: canvas.height)
    }
}

// MARK: 1 · Cover

struct CoverSlide: View {
    var body: some View {
        VStack(spacing: 34) {
            Coin(size: 360, cycle: 6, continuous: true)
            if let wm = bundled("wordmark", "png") {
                Image(nsImage: wm).resizable().scaledToFit().frame(width: 430)
            }
            VStack(spacing: 10) {
                Text("DIRHAM").font(.system(size: 22, weight: .bold)).tracking(10).foregroundStyle(Color.deep)
                Text("The legal workspace")
                    .font(.system(size: 32, weight: .medium, design: .rounded))
                    .foregroundStyle(Color.ink2)
            }
        }
        .frame(width: canvas.width, height: canvas.height)
    }
}

// MARK: Problem · one person's story

/// Karim is a composite, built from the legal teams we have worked with.
struct PersonaSlide: View {
    var body: some View {
        HStack(spacing: 90) {
            VStack(alignment: .leading, spacing: 18) {
                Text("MEET KARIM").font(.system(size: 18, weight: .bold)).tracking(5).foregroundStyle(Color.deep)
                Text("14 contracts.").font(.system(size: 104, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                Text("Due Thursday.").font(.system(size: 60, weight: .semibold, design: .rounded)).foregroundStyle(Color.ink2)
                Text("One lawyer.").font(.system(size: 60, weight: .semibold, design: .rounded)).foregroundStyle(Color.deep)
                Text("In-house counsel at a bank, drafting international contracts all day.")
                    .font(.system(size: 24)).foregroundStyle(Color.ink2).frame(width: 560, alignment: .leading).padding(.top, 14)
            }
            ZStack {
                ForEach(0..<5, id: \.self) { i in
                    let k = Double(4 - i)
                    RoundedRectangle(cornerRadius: 22)
                        .fill(Color.white.opacity(0.9))
                        .frame(width: 440, height: 560)
                        .overlay(alignment: .topLeading) {
                            VStack(alignment: .leading, spacing: 12) {
                                if i == 4 {
                                    Text("Loan agreement").font(.system(size: 26, weight: .bold)).foregroundStyle(Color.ink)
                                    Text("International · 64 pages").font(.system(size: 19)).foregroundStyle(Color.ink2)
                                }
                                ForEach(0..<(i == 4 ? 8 : 3), id: \.self) { j in
                                    Capsule().fill(Color.ink.opacity(0.09)).frame(width: j % 3 == 2 ? 220 : 380, height: 9)
                                }
                            }
                            .padding(30)
                        }
                        .overlay(alignment: .bottomTrailing) {
                            if i == 4 { Pill(text: "DUE THU 17:00", color: .blood).padding(26) }
                        }
                        .shadow(color: .black.opacity(0.10), radius: 18, y: 10)
                        .rotationEffect(.degrees((k - 2) * 2.6))
                        .offset(x: CGFloat(k) * 16, y: CGFloat(k) * -14)
                }
            }
            .frame(width: 560, height: 620)
        }
        .frame(width: canvas.width, height: canvas.height)
        .overlay(alignment: .bottomLeading) {
            Text("Composite, built from the legal teams we have worked with")
                .font(.system(size: 15)).foregroundStyle(Color.ink2).padding(.leading, 90).padding(.bottom, 92)
        }
    }
}

struct DaySlide: View {
    private let steps: [(String, String)] = [
        ("Read", "every line, every page"),
        ("Find", "the clause that matters"),
        ("Check the law", "in scanned gazettes"),
        ("Compare", "with the bank's policy"),
        ("Send", "“final_v7_FINAL”"),
    ]
    var body: some View {
        Slide(kicker: "The problem", title: "Karim's day, one contract") {
            ZStack(alignment: .top) {
                Capsule()
                    .fill(LinearGradient(colors: [Color.amber, Color.blood], startPoint: .leading, endPoint: .trailing))
                    .frame(height: 6).padding(.horizontal, 110).padding(.top, 30)
                HStack(alignment: .top, spacing: 0) {
                    ForEach(Array(steps.enumerated()), id: \.offset) { i, step in
                        VStack(spacing: 20) {
                            Circle()
                                .fill(Color.amber.mix(with: Color.blood, by: Double(i) / 4))
                                .frame(width: 66, height: 66)
                                .overlay { Circle().strokeBorder(.white, lineWidth: 5) }
                                .shadow(color: .black.opacity(0.12), radius: 8, y: 4)
                            Text(step.0).font(.system(size: 32, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                            Text(step.1).font(.system(size: 22)).foregroundStyle(Color.ink2).multilineTextAlignment(.center)
                        }
                        .frame(width: 270)
                    }
                }
            }
            .frame(width: 1350)
        }
    }
}

struct LoadSlide: View {
    private struct Point: Identifiable { let id = UUID(); let hour: Double; let arriving: Double; let done: Double }
    private let points: [Point] = (0...9).map { h in
        Point(hour: Double(h), arriving: 3 + Double(h) * 2.1, done: 2 + Double(h) * 0.9)
    }
    var body: some View {
        Slide(kicker: "The problem", title: "The queue never empties") {
            VStack(alignment: .trailing, spacing: 10) {
                Chart {
                    ForEach(points) { p in
                        AreaMark(x: .value("Hour", p.hour), yStart: .value("Done", p.done), yEnd: .value("Arriving", p.arriving))
                            .foregroundStyle(Color.blood.opacity(0.18))
                        LineMark(x: .value("Hour", p.hour), y: .value("n", p.arriving), series: .value("s", "arriving"))
                            .foregroundStyle(Color.blood).lineStyle(StrokeStyle(lineWidth: 6, lineCap: .round))
                        LineMark(x: .value("Hour", p.hour), y: .value("n", p.done), series: .value("s", "done"))
                            .foregroundStyle(Color.leaf).lineStyle(StrokeStyle(lineWidth: 6, lineCap: .round))
                    }
                }
                .chartXAxis(.hidden).chartYAxis(.hidden)
                .chartYScale(domain: 0...26)
                .chartOverlay { _ in
                    ZStack {
                        label("Contracts arriving", .blood).position(x: 960, y: 68)
                        label("Contracts finished", .leaf).position(x: 1000, y: 290)
                        label("Backlog", .ink).position(x: 900, y: 195)
                    }
                }
                .padding(30).frame(width: 1250, height: 440)
                .card(36, opacity: 0.75)
                Text("Illustration, not data. A full legal team drafting all day, and AI tools that could not absorb the volume.")
                    .font(.system(size: 17)).foregroundStyle(Color.ink2)
            }
        }
    }
    private func label(_ t: String, _ c: Color) -> some View {
        Text(t).font(.system(size: 26, weight: .bold, design: .rounded)).foregroundStyle(c)
    }
}

struct CostSlide: View {
    private struct Bar: Identifiable { let id = UUID(); let name: String; let value: Double; let label: String; let color: Color }
    private let bars: [Bar] = [
        Bar(name: "Best performers", value: 3, label: "3%", color: .leaf),
        Bar(name: "Average", value: 9, label: "≈ 9%", color: .orange),
        Bar(name: "Worst", value: 15, label: "15%+", color: .blood),
    ]
    var body: some View {
        Slide(kicker: "The cost", title: "What poor contracts cost") {
            HStack(spacing: 70) {
                VStack(alignment: .leading, spacing: 4) {
                    Text("≈ 9%").font(.system(size: 150, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                    Text("of its value lost every year\nby the average business\nto poor contract management")
                        .font(.system(size: 30, weight: .medium, design: .rounded)).foregroundStyle(Color.ink2)
                    Text("WorldCC, 2025").font(.system(size: 17)).foregroundStyle(Color.ink2).padding(.top, 10)
                }
                Chart(bars) { b in
                    BarMark(x: .value("Loss", b.value), y: .value("Who", b.name))
                        .foregroundStyle(b.color).cornerRadius(10)
                        .annotation(position: .trailing) {
                            Text(b.label).font(.system(size: 26, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                        }
                }
                .chartXAxis(.hidden).chartXScale(domain: 0...19)
                .chartYAxis { AxisMarks { _ in AxisValueLabel().font(.system(size: 24, weight: .semibold)).foregroundStyle(Color.ink) } }
                .padding(36).frame(width: 640, height: 360)
                .card(34, opacity: 0.75)
            }
        }
    }
}

struct ToolsSlide: View {
    private let tools: [(String, String, Color)] = [
        ("Word and email", "No memory of the law.\nNo record of who changed what.", .ink2),
        ("Generic AI", "Sounds certain.\nInvents the article it cites.", .blood),
        ("Legal databases", "Show the text.\nNever read your contract.", .ink2),
    ]
    var body: some View {
        Slide(kicker: "The problem", title: "The tools they have") {
            HStack(spacing: 26) {
                ForEach(tools, id: \.0) { name, line, color in
                    VStack(alignment: .leading, spacing: 22) {
                        Text(name).font(.system(size: 38, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                        Capsule().fill(color.opacity(0.7)).frame(width: 56, height: 6)
                        Text(line).font(.system(size: 27)).foregroundStyle(Color.ink2)
                        Spacer(minLength: 0)
                    }
                    .padding(36).frame(width: 440, height: 330, alignment: .topLeading)
                    .card(32)
                }
            }
        }
    }
}

// MARK: Problem · four pillars

struct PillarsSlide: View {
    private let pillars: [(String, String)] = [
        ("Law", "Hard to find. Amended, repealed, cross-referenced."),
        ("Versions", "Old versions lost. Nobody sees what changed."),
        ("Teamwork", "One contract, many people, no control."),
        ("Security", "Sensitive contracts, with no guarantee where they live."),
    ]
    var body: some View {
        Slide(kicker: "The problem", title: "Four more problems") {
            HStack(spacing: 22) {
                ForEach(pillars, id: \.0) { name, line in
                    VStack(alignment: .leading, spacing: 20) {
                        Capsule().fill(Color.amber).frame(width: 56, height: 6)
                        Text(name).font(.system(size: 46, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                        Text(line).font(.system(size: 25)).foregroundStyle(Color.ink2).fixedSize(horizontal: false, vertical: true)
                        Spacer(minLength: 0)
                    }
                    .padding(30).frame(width: 330, height: 300, alignment: .topLeading)
                    .card(30)
                }
            }
        }
    }
}

// MARK: 4 · Solution

struct SolutionSlide: View {
    var body: some View {
        Slide(kicker: "Inside Contracts", title: "Upload. Understand. Decide.") {
            HStack(spacing: 22) {
                step("Upload", "A PDF, a Word file, a scan.") { uploadVisual }
                connector
                step("Understand", "Clauses, risks, the article behind each.") { clauseVisual }
                connector
                step("Decide", "Review, approve, sign. Recorded.") { decideVisual }
            }
        }
    }

    private var connector: some View {
        Capsule().fill(Color.amber).frame(width: 34, height: 5)
    }

    private func step<V: View>(_ title: String, _ sub: String, @ViewBuilder visual: () -> V) -> some View {
        VStack(spacing: 22) {
            visual().frame(height: 150)
            VStack(spacing: 8) {
                Text(title).font(.system(size: 38, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                Text(sub).font(.system(size: 23)).foregroundStyle(Color.ink2).multilineTextAlignment(.center)
            }
        }
        .padding(30).frame(width: 440, height: 380)
        .card(32)
    }

    private var uploadVisual: some View {
        RoundedRectangle(cornerRadius: 18)
            .strokeBorder(Color.deep.opacity(0.6), style: StrokeStyle(lineWidth: 3, dash: [9, 7]))
            .frame(width: 220, height: 130)
            .overlay { Text("contract.pdf").font(.system(size: 20, weight: .semibold, design: .monospaced)).foregroundStyle(Color.deep) }
    }

    private var clauseVisual: some View {
        VStack(spacing: 9) {
            ForEach(Array([(0.0, Color.ink.opacity(0.12)), (1.0, Color.blood), (0.0, Color.ink.opacity(0.12)),
                           (1.0, Color.orange), (0.0, Color.ink.opacity(0.12))].enumerated()), id: \.offset) { _, row in
                Capsule().fill(row.1).frame(width: 260, height: 18)
            }
        }
    }

    private var decideVisual: some View {
        ZStack {
            Circle().fill(Color.leaf.opacity(0.15)).frame(width: 130, height: 130)
            Circle().strokeBorder(Color.leaf, lineWidth: 5).frame(width: 130, height: 130)
            Text("Approved").font(.system(size: 21, weight: .bold, design: .rounded)).foregroundStyle(Color.leaf)
        }
    }
}

// MARK: 5 · Product

struct ProductSlide: View {
    var body: some View {
        Slide(kicker: "The product", title: "See it work") {
            HStack(spacing: 50) {
                if let img = bundled("product", "jpg") {
                    Image(nsImage: img).resizable().scaledToFit().frame(width: 800)
                        .clipShape(.rect(cornerRadius: 20))
                        .padding(14).card(34, opacity: 0.7)
                }
                VStack(alignment: .leading, spacing: 34) {
                    label("Clauses", "segmented by the contract's own numbering")
                    label("Findings", "scored, each with its source")
                    label("Sign-off", "attributable and tamper-evident")
                }
            }
        }
    }

    private func label(_ head: String, _ sub: String) -> some View {
        HStack(spacing: 18) {
            Capsule().fill(Color.amber).frame(width: 6, height: 56)
            VStack(alignment: .leading, spacing: 4) {
                Text(head).font(.system(size: 38, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                Text(sub).font(.system(size: 24)).foregroundStyle(Color.ink2)
            }
        }
    }
}

// MARK: 6 · Legal engine

struct LegalEngineSlide: View {
    var body: some View {
        Slide(kicker: "The legal engine", title: "It quotes the law, word for word") {
            HStack(spacing: 60) {
                if let img = bundled("jo_page", "png") {
                    Image(nsImage: img).resizable().scaledToFill()
                        .frame(width: 340, height: 450, alignment: .top).clipped()
                        .clipShape(.rect(cornerRadius: 10))
                        .rotationEffect(.degrees(-3))
                        .shadow(color: .black.opacity(0.25), radius: 26, y: 16)
                        .padding(18).card(30, opacity: 0.6)
                }
                VStack(alignment: .leading, spacing: 22) {
                    VStack(alignment: .leading, spacing: 0) {
                        Text("\(lawPacks.reduce(0) { $0 + $1.articles })")
                            .font(.system(size: 110, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                        Text("articles from the Journal Officiel")
                            .font(.system(size: 28, weight: .medium, design: .rounded)).foregroundStyle(Color.ink2)
                            .fixedSize()
                    }
                    Chart(lawPacks) { p in
                        BarMark(x: .value("Articles", p.articles), y: .value("Law", p.name))
                            .foregroundStyle(Color.amber.gradient)
                            .cornerRadius(8)
                    }
                    .chartXAxis(.hidden)
                    .chartYAxis { AxisMarks { _ in AxisValueLabel().font(.system(size: 21)).foregroundStyle(Color.ink) } }
                    .frame(width: 560, height: 230)
                }
                .padding(40).card(34)
            }
        }
    }
}

// MARK: 7 · Traction

struct TractionSlide: View {
    var body: some View {
        Slide(kicker: "Traction", title: "Validated by two banks") {
            HStack(spacing: 34) {
                bank(file: "logo_qdb", logoHeight: 130, name: "Qatar Development Bank",
                     status: "PROOF OF CONCEPT APPROVED", color: .leaf,
                     line: "A government development bank validated Dirham on its own contracts.")
                bank(file: "logo_baei", logoHeight: 100, name: "Bank al Etihad Islamic",
                     status: "ON-PREMISE IMPLEMENTATION", color: .orange,
                     line: "Contracts handled inside the bank's own infrastructure.")
            }
        }
    }

    private func bank(file: String, logoHeight: CGFloat, name: String, status: String, color: Color, line: String) -> some View {
        VStack(spacing: 24) {
            BankLogo(file: file, fallback: name, height: logoHeight).frame(height: 130)
            Pill(text: status, color: color)
            Text(line).font(.system(size: 26)).foregroundStyle(Color.ink2).multilineTextAlignment(.center)
        }
        .padding(40).frame(width: 620, height: 380)
        .card(36, opacity: 0.8)
    }
}

// MARK: 8 · Market

struct MarketSlide: View {
    private let regions: [(String, String, [(String, String)], Bool)] = [
        ("Now", "Algeria", [("21", "commercial banks"), ("1.36M", "registered SMEs"), ("AR · FR", "bilingual law")], true),
        ("Next", "Middle East", [("16", "banks in Qatar"), ("≈ 26", "banks in Syria"), ("10.8%", "yearly growth, CLM software")], true),
        ("Then", "International", [("AR · FR", "Arabic and French-speaking markets"), ("1 engine", "a law pack per country")], false),
    ]
    var body: some View {
        Slide(kicker: "Market", title: "Algeria, the Middle East, then the world") {
            HStack(spacing: 22) {
                ForEach(regions, id: \.1) { tag, name, facts, live in
                    VStack(alignment: .leading, spacing: 18) {
                        HStack {
                            Pill(text: tag.uppercased(), color: live ? .deep : .ink2)
                            Spacer()
                        }
                        Text(name).font(.system(size: 42, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                        Divider().padding(.vertical, 4)
                        ForEach(facts, id: \.1) { n, l in
                            VStack(alignment: .leading, spacing: 2) {
                                Text(n).font(.system(size: 46, weight: .bold, design: .rounded)).foregroundStyle(Color.orange)
                                Text(l).font(.system(size: 21)).foregroundStyle(Color.ink2).fixedSize(horizontal: false, vertical: true)
                            }
                        }
                        Spacer(minLength: 0)
                    }
                    .padding(32).frame(width: 440, height: 500, alignment: .topLeading)
                    .card(32, opacity: live ? 0.85 : 0.4)
                }
            }
        }
    }
}

// MARK: 9 · Competition

struct CompetitionSlide: View {
    struct Dot: Identifiable { let id: String; let x: Double; let y: Double; let hero: Bool }
    private let dots = [
        Dot(id: "Dirham", x: 0.86, y: 0.86, hero: true),
        Dot(id: "Global CLM suites", x: 0.22, y: 0.40, hero: false),
        Dot(id: "General chatbots", x: 0.45, y: 0.10, hero: false),
        Dot(id: "Legal databases", x: 0.72, y: 0.20, hero: false),
    ]
    var body: some View {
        Slide(kicker: "Competition", title: "Alone in the corner that banks need") {
            Chart(dots) { d in
                PointMark(x: .value("Law depth", d.x), y: .value("Sovereignty", d.y))
                    .symbolSize(d.hero ? 1500 : 520)
                    .foregroundStyle(d.hero ? Color.orange : Color.ink.opacity(0.35))
                    .annotation(position: d.hero ? .leading : .top, spacing: 10) {
                        Text(d.id).font(.system(size: d.hero ? 32 : 23, weight: d.hero ? .bold : .medium, design: .rounded))
                            .foregroundStyle(Color.ink)
                    }
                RuleMark(x: .value("m", 0.5)).foregroundStyle(Color.ink.opacity(0.15))
                RuleMark(y: .value("m", 0.5)).foregroundStyle(Color.ink.opacity(0.15))
            }
            .chartXScale(domain: 0...1).chartYScale(domain: 0...1)
            .chartXAxis(.hidden).chartYAxis(.hidden)
            .padding(.horizontal, 40).padding(.top, 56).padding(.bottom, 50)
            .frame(width: 1200, height: 540)
            .overlay(alignment: .topLeading) {
                Text("↑  On-prem · data stays home").font(.system(size: 21, weight: .semibold)).foregroundStyle(Color.ink2).padding(24)
            }
            .overlay(alignment: .bottomTrailing) {
                Text("Arabic + local-law depth  →").font(.system(size: 21, weight: .semibold)).foregroundStyle(Color.ink2).padding(24)
            }
            .card(36, opacity: 0.75)
        }
    }
}

// MARK: 10 · Business model

struct BusinessSlide: View {
    var body: some View {
        Slide(kicker: "Business model", title: "Two ways to buy Dirham") {
            HStack(spacing: 30) {
                plan("Cloud", "Law firms and companies", "Ready in minutes. Updates and new law packs included.",
                     "3,000", "DZD / seat / month", ["Monthly, per seat", "Cancel any time"], false)
                plan("On-premise", "Banks and large organisations", "Runs on your own servers. Your data never leaves.",
                     "Pay once", "for the software licence", ["Then yearly support and updates", "Law updates, fixes, help from our team"], true)
            }
        }
    }

    private func plan(_ name: String, _ who: String, _ what: String, _ price: String, _ unit: String, _ extra: [String], _ hero: Bool) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            Text(who.uppercased()).font(.system(size: 14, weight: .bold)).tracking(3).foregroundStyle(Color.deep)
            Text(name).font(.system(size: 54, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
            Text(what).font(.system(size: 25)).foregroundStyle(Color.ink2).fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
            VStack(alignment: .leading, spacing: 0) {
                Text(price).font(.system(size: 64, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                Text(unit).font(.system(size: 21, weight: .medium)).foregroundStyle(Color.ink2)
            }
            VStack(alignment: .leading, spacing: 8) {
                ForEach(extra, id: \.self) { e in
                    HStack(spacing: 12) {
                        Circle().fill(Color.amber).frame(width: 10, height: 10)
                        Text(e).font(.system(size: 22, weight: .medium)).foregroundStyle(Color.ink2)
                    }
                }
            }
        }
        .padding(38).frame(width: 640, height: 450, alignment: .topLeading)
        .modifier(PlanStyle(hero: hero))
    }
}

private struct PlanStyle: ViewModifier {
    let hero: Bool
    func body(content: Content) -> some View {
        if hero { content.tinted(.orange, 32) } else { content.card(32) }
    }
}

// MARK: 11 · Financials

struct CustomersSlide: View {
    private let who: [(String, String)] = [
        ("Banks", "Hundreds of contracts a month. Data that cannot leave the building."),
        ("Law firms", "Many clients, many drafts, one deadline after another."),
        ("Companies", "Suppliers, staff and partners. A contract every day."),
    ]
    var body: some View {
        Slide(kicker: "Customers", title: "Built for teams that live in contracts") {
            VStack(spacing: 28) {
                HStack(spacing: 24) {
                    ForEach(who, id: \.0) { name, line in
                        VStack(alignment: .leading, spacing: 18) {
                            Capsule().fill(Color.amber).frame(width: 56, height: 6)
                            Text(name).font(.system(size: 46, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                            Text(line).font(.system(size: 25)).foregroundStyle(Color.ink2).fixedSize(horizontal: false, vertical: true)
                            Spacer(minLength: 0)
                        }
                        .padding(32).frame(width: 440, height: 290, alignment: .topLeading)
                        .card(32)
                    }
                }
                Text("Today we focus on organisations that handle a lot of contracts.")
                    .font(.system(size: 28, weight: .semibold, design: .rounded)).foregroundStyle(Color.deep)
            }
        }
    }
}

// MARK: 12 · Team

struct TeamSlide: View {
    var body: some View {
        Slide(kicker: "Team", title: "One team, one vision") {
            HStack(spacing: 18) {
                ForEach(team) { m in
                    VStack(spacing: 18) {
                        avatar(m)
                        Text(m.name).font(.system(size: 24, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                            .multilineTextAlignment(.center).minimumScaleFactor(0.8)
                        if !m.role.isEmpty { Pill(text: m.role.uppercased()) }
                    }
                    .padding(.vertical, 30).padding(.horizontal, 14).frame(width: 222, height: 330)
                    .card(30)
                }
            }
        }
    }

    @ViewBuilder private func avatar(_ m: Member) -> some View {
        if let img = bundledAny(m.photo) {
            Image(nsImage: img).resizable().scaledToFill()
                .frame(width: 150, height: 150).clipShape(Circle())
        } else {
            Circle().fill(Color.amber.opacity(0.4)).frame(width: 150, height: 150)
                .overlay { Text(initials(m.name)).font(.system(size: 46, weight: .bold, design: .rounded)).foregroundStyle(Color.deep) }
        }
    }

    private func initials(_ n: String) -> String {
        n.split(separator: " ").prefix(2).compactMap { $0.first.map(String.init) }.joined()
    }
}

// MARK: 14 · Closing

struct ClosingSlide: View {
    var body: some View {
        HStack(spacing: 120) {
            VStack(spacing: 28) {
                Coin(size: 300)
                Text("Thank you")
                    .font(.system(size: 72, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
            }
            VStack(spacing: 18) {
                QRCode(text: qrLink).frame(width: 300, height: 300)
                    .padding(26).background(.white, in: .rect(cornerRadius: 28))
                    .shadow(color: .black.opacity(0.10), radius: 20, y: 10)
                Text(qrCaption).font(.system(size: 26, weight: .semibold, design: .rounded)).foregroundStyle(Color.ink2)
            }
        }
        .frame(width: canvas.width, height: canvas.height)
    }
}

/// A crisp QR code for `text` (CoreImage, nearest-neighbour scaling).
struct QRCode: View {
    let text: String
    var body: some View {
        if let img = Self.make(text) {
            Image(nsImage: img).resizable().interpolation(.none).scaledToFit()
        }
    }
    static func make(_ text: String) -> NSImage? {
        let f = CIFilter.qrCodeGenerator()
        f.message = Data(text.utf8)
        f.correctionLevel = "M"
        guard let out = f.outputImage else { return nil }
        let rep = NSCIImageRep(ciImage: out.transformed(by: CGAffineTransform(scaleX: 12, y: 12)))
        let img = NSImage(size: rep.size)
        img.addRepresentation(rep)
        return img
    }
}

// MARK: Vision

struct VisionScopeSlide: View {
    private let items: [(String, Double)] = [
        ("Tenders and bids", -90), ("Corporate acts", -30), ("Pleadings", 30),
        ("Notarial deeds", 90), ("Regulations", 150), ("Administrative decisions", 210),
    ]
    var body: some View {
        Slide(kicker: "Vision", title: "Every legal document, not just contracts") {
            ZStack {
                Ellipse().strokeBorder(Color.amber.opacity(0.6), style: StrokeStyle(lineWidth: 3, dash: [3, 9]))
                    .frame(width: 940, height: 430)
                ForEach(items, id: \.0) { name, deg in
                    let r = Double(deg) * .pi / 180
                    Text(name)
                        .font(.system(size: 22, weight: .semibold, design: .rounded)).foregroundStyle(Color.ink)
                        .padding(.horizontal, 20).padding(.vertical, 12)
                        .card(22, opacity: 0.8)
                        .offset(x: cos(r) * 470, y: sin(r) * 215)
                }
                VStack(spacing: 10) {
                    Coin(size: 130)
                    Text("Contracts").font(.system(size: 24, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                    Text("today").font(.system(size: 16, weight: .bold)).tracking(3).foregroundStyle(Color.deep)
                }
            }
            .frame(width: 1250, height: 470)
        }
    }
}

struct RoadmapSlide: View {
    private let stages: [(String, String, [String], Bool)] = [
        ("Today", "Legal workspace", ["Contracts, law-checked", "Ask the law, Dirham Avocat", "Banks, on-premise"], true),
        ("Next", "More tools, same law", ["Law-change alerts", "Drafting from templates", "Tenders and bids"], false),
        ("Later", "Every legal document", ["Deeds, pleadings, decisions", "More laws, more countries"], false),
    ]
    var body: some View {
        Slide(kicker: "Vision", title: "The road ahead") {
            HStack(spacing: 26) {
                ForEach(stages, id: \.0) { when, head, points, now in
                    VStack(alignment: .leading, spacing: 18) {
                        Text(when.uppercased()).font(.system(size: 15, weight: .bold)).tracking(3).foregroundStyle(Color.deep)
                        Text(head).font(.system(size: 36, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                        VStack(alignment: .leading, spacing: 14) {
                            ForEach(points, id: \.self) { p in
                                HStack(alignment: .firstTextBaseline, spacing: 14) {
                                    Circle().fill(Color.amber).frame(width: 12, height: 12)
                                    Text(p).font(.system(size: 25)).foregroundStyle(Color.ink2)
                                }
                            }
                        }
                        Spacer(minLength: 0)
                    }
                    .padding(36).frame(width: 440, height: 360, alignment: .topLeading)
                    .modifier(StageStyle(now: now))
                }
            }
        }
    }
}

private struct StageStyle: ViewModifier {
    let now: Bool
    func body(content: Content) -> some View {
        if now { content.tinted(.orange, 32) } else { content.card(32) }
    }
}
