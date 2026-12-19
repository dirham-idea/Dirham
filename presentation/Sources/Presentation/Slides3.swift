import SwiftUI

// MARK: Vision · an ecosystem for the law, with two screens of Dirham Avocat
// Tokens copied from lawyer/src/styles.css (avPaper, avSheet, ink, gold, highlight kinds).

private let avPaper = Color(red: 0.961, green: 0.949, blue: 0.918)
private let avSheet = Color(red: 1.0, green: 0.992, blue: 0.973)
private let inkL = Color(red: 0.082, green: 0.094, blue: 0.118)
private let avSoft = Color(red: 0.357, green: 0.373, blue: 0.408)
private let avLine = Color(red: 0.890, green: 0.867, blue: 0.816)
private let goldB = Color(red: 0.788, green: 0.635, blue: 0.353)
private let goldT = Color(red: 0.541, green: 0.416, blue: 0.172)

private struct Kind { let bg: Color; let fg: Color }
private let avParty = Kind(bg: Color(red: 0.902, green: 0.925, blue: 0.969), fg: Color(red: 0.137, green: 0.290, blue: 0.549))
private let avDate = Kind(bg: Color(red: 0.965, green: 0.918, blue: 0.824), fg: Color(red: 0.478, green: 0.310, blue: 0.020))
private let avAmount = Kind(bg: Color(red: 0.890, green: 0.941, blue: 0.894), fg: Color(red: 0.122, green: 0.365, blue: 0.173))
private let avClaim = Kind(bg: Color(red: 0.965, green: 0.882, blue: 0.863), fg: Color(red: 0.541, green: 0.169, blue: 0.090))

private struct Phone<Content: View>: View {
    @ViewBuilder var content: Content
    var body: some View {
        content
            .frame(width: 300, height: 610)
            .background(avPaper)
            .clipShape(.rect(cornerRadius: 38))
            .overlay { RoundedRectangle(cornerRadius: 38).strokeBorder(inkL, lineWidth: 8) }
            .overlay(alignment: .top) { Capsule().fill(inkL).frame(width: 90, height: 22).padding(.top, 12) }
            .shadow(color: .black.opacity(0.18), radius: 28, y: 16)
    }
}

private func pill(_ t: String, _ k: Kind) -> some View {
    Text(t).font(.system(size: 11, weight: .semibold)).foregroundStyle(k.fg).lineLimit(1).fixedSize()
        .padding(.horizontal, 8).padding(.vertical, 4).background(k.bg, in: Capsule())
}

private struct CasesScreen: View {
    private let rows: [(String, String, String, Kind)] = [
        ("Sabrina Khelifi", "Licenciement · il y a 2 h", "Entretien", avDate),
        ("Batimed SPA", "Sous-traitance BTP · hier", "Dossier ouvert", avAmount),
        ("Karim Haddad", "Mise en demeure · il y a 3 j", "Dossier ouvert", avAmount),
        ("Nadia Cherif", "Divorce · il y a 5 j", "Lecture…", avParty),
    ]
    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Dossiers").font(.system(size: 30, weight: .semibold, design: .serif)).foregroundStyle(inkL).padding(.top, 52)
            ForEach(rows, id: \.0) { n, s, p, k in
                HStack {
                    VStack(alignment: .leading, spacing: 3) {
                        Text(n).font(.system(size: 16, weight: .semibold)).foregroundStyle(inkL)
                        Text(s).font(.system(size: 12)).foregroundStyle(avSoft)
                        pill(p, k).padding(.top, 4)
                    }
                    Spacer()
                    Image(systemName: "chevron.right").font(.system(size: 12, weight: .semibold)).foregroundStyle(avSoft)
                }
                .padding(14).background(avSheet, in: .rect(cornerRadius: 22))
                .overlay { RoundedRectangle(cornerRadius: 22).strokeBorder(avLine, lineWidth: 1) }
            }
            Spacer()
            HStack(spacing: 10) {
                Image(systemName: "mic.fill").foregroundStyle(goldB)
                Text("Nouvel entretien").font(.system(size: 16, weight: .semibold)).foregroundStyle(.white)
            }
            .frame(maxWidth: .infinity).frame(height: 52).background(inkL, in: Capsule()).padding(.bottom, 20)
        }
        .padding(.horizontal, 18)
    }
}

private struct NotesScreen: View {
    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 22) {
                Text("Points clés").font(.system(size: 14, weight: .bold)).foregroundStyle(inkL)
                    .overlay(alignment: .bottom) { Rectangle().fill(goldB).frame(height: 2).offset(y: 6) }
                Text("Faits").font(.system(size: 14, weight: .medium)).foregroundStyle(avSoft)
            }.padding(.top, 54)
            Text("Sabrina Khelifi").font(.system(size: 24, weight: .semibold, design: .serif)).foregroundStyle(inkL)
            Text("6 points relevés").font(.system(size: 12)).foregroundStyle(avSoft)
            HStack(spacing: 6) { pill("Parties", avParty); pill("Dates", avDate); pill("Montants", avAmount); pill("Demande", avClaim) }
            note.padding(16).background(avSheet, in: .rect(cornerRadius: 22))
                .overlay { RoundedRectangle(cornerRadius: 22).strokeBorder(avLine, lineWidth: 1) }
            Spacer()
            Text("Ouvrir le dossier").font(.system(size: 16, weight: .semibold)).foregroundStyle(.white)
                .frame(maxWidth: .infinity).frame(height: 52).background(inkL, in: Capsule()).padding(.bottom, 20)
        }
        .padding(.horizontal, 18)
    }

    private var note: some View {
        (Text("").font(.system(size: 14)) + hl("Mme Sabrina Khelifi", avParty) + t(", employée chez ") + hl("Batimed SPA", avParty)
         + t(", a été licenciée le ") + hl("14 mars 2026", avDate) + t(" sans préavis. Salaire de ") + hl("62 000 DA", avAmount)
         + t(" par mois. Elle ") + hl("demande la requalification en licenciement abusif", avClaim) + t(". Audience prévue le ") + hl("2 avril 2026", avDate) + t("."))
            .lineSpacing(5)
    }
    private func t(_ s: String) -> Text { Text(s).font(.system(size: 14)).foregroundColor(inkL) }
    private func hl(_ s: String, _ k: Kind) -> Text { Text(s).font(.system(size: 14, weight: .semibold)).foregroundColor(k.fg) }
}

struct EcosystemSlide: View {
    private let chain: [(String, String)] = [("Meeting", "Dirham Avocat"), ("Case", "opened in Dirham"), ("Contract", "checked against the law"), ("Law", "kept up to date")]
    var body: some View {
        Slide(kicker: "Vision", title: "An ecosystem for the law") {
            HStack(spacing: 60) {
                VStack(alignment: .leading, spacing: 26) {
                    Text("Not one tool. A family of legal products that work as a pack, each feeding the next.")
                        .font(.system(size: 29, weight: .medium)).foregroundStyle(Color.ink2).fixedSize(horizontal: false, vertical: true)
                    VStack(alignment: .leading, spacing: 0) {
                        ForEach(Array(chain.enumerated()), id: \.offset) { i, c in
                            HStack(alignment: .top, spacing: 18) {
                                VStack(spacing: 0) {
                                    Circle().fill(Color.orange).frame(width: 18, height: 18)
                                    if i < chain.count - 1 { Rectangle().fill(Color.ink.opacity(0.15)).frame(width: 3, height: 40) }
                                }
                                HStack(spacing: 10) {
                                    Text(c.0).font(.system(size: 28, weight: .bold, design: .rounded)).foregroundStyle(Color.ink)
                                    Text(c.1).font(.system(size: 22)).foregroundStyle(Color.ink2)
                                }.offset(y: -6)
                            }
                        }
                    }
                    Text("Mobile first: it starts in the first meeting.")
                        .font(.system(size: 22, weight: .semibold, design: .rounded)).foregroundStyle(Color.deep)
                }
                .frame(width: 520, alignment: .leading)
                HStack(spacing: 30) {
                    Phone { CasesScreen() }
                    Phone { NotesScreen() }.offset(y: 30)
                }
            }
        }
    }
}
