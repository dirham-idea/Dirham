import Foundation

// Everything you may need to edit before presenting lives here.

// MARK: - Real: articles imported per law pack (backend/app/law_corpus/dz/*.yaml)
struct LawPack: Identifiable { let id: String; let name: String; let articles: Int }
let lawPacks: [LawPack] = [
    LawPack(id: "90-11", name: "Labour · 90-11", articles: 152),
    LawPack(id: "23-12", name: "Public procurement · 23-12", articles: 113),
    LawPack(id: "15-247", name: "Procurement decree · 15-247", articles: 219),
    LawPack(id: "18-07", name: "Personal data · 18-07", articles: 80),
]

// MARK: - Estimates (bottom-up, seat pricing in DZD). Inputs and sources: ESTIMATES.md.
// Pro = 3,000 DZD per seat per month (36,000 a year). Enterprise = 6,000 (72,000 a year), 20-seat minimum.
let tam = "6.5B DZD"    // Algeria: every bank, company with 10+ staff and lawyer, at seat prices
let sam = "0.9B DZD"    // reachable with today's law packs and sales capacity
let som = "140M DZD"    // year-3 revenue target

// Revenue projection, DZD millions per year (seats × annual seat price).
struct Revenue: Identifiable {
    let id = UUID(); let year: String; let segment: String; let value: Double
}
let revenue: [Revenue] = [
    Revenue(year: "Year 1", segment: "Banks · on-prem", value: 4.3),   //  2 banks × 30 seats × 72,000
    Revenue(year: "Year 1", segment: "Law firms", value: 4.3),         //  120 seats × 36,000
    Revenue(year: "Year 1", segment: "Companies", value: 16.2),        //  150 companies × 3 seats × 36,000
    Revenue(year: "Year 2", segment: "Banks · on-prem", value: 8.6),   //  4 banks
    Revenue(year: "Year 2", segment: "Law firms", value: 14.4),        //  400 seats
    Revenue(year: "Year 2", segment: "Companies", value: 37.8),        //  350 companies
    Revenue(year: "Year 3", segment: "Banks · on-prem", value: 17.3),  //  8 banks
    Revenue(year: "Year 3", segment: "Law firms", value: 36.0),        //  1,000 seats
    Revenue(year: "Year 3", segment: "Companies", value: 86.4),        //  800 companies
]

// MARK: - Closing slide QR code. Change the link to wherever you want people to land.
let qrLink = "https://derham.serveirc.com/"   // live demo from the README
let qrCaption = "Scan to try Dirham"

// MARK: - Team: six people. Photos live in Resources/ under the `photo` name (team_<name>.jpg).
// `role` is the side each person owns (Tech, Design, Business, Law, Marketing); empty hides the tag.
struct Member: Identifiable { let id = UUID(); let name: String; let role: String; let photo: String }
let team: [Member] = [
    Member(name: "Wassim Selama", role: "", photo: "team_wassim"),
    Member(name: "Wail Bentafat", role: "", photo: "team_wail"),
    Member(name: "Yacine Ouled Braham", role: "", photo: "team_yacine"),
    Member(name: "Heddouche Mohamed Amine", role: "", photo: "team_amine"),
    Member(name: "Lamis Geundouz", role: "", photo: "team_lamis"),   // add team_lamis.jpg
    Member(name: "Nidhal Anis Bouzara", role: "", photo: "team_nidhal"),
]
