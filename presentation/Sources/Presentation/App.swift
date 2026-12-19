import AppKit
import SwiftUI

// Design canvas: every slide is laid out at this size, then scaled to fill the window.
let canvas = CGSize(width: 1600, height: 900)

extension EnvironmentValues {
    /// True while rendering the PDF: animations show a still frame.
    @Entry var exporting = false
}

@main
struct PresentationApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var delegate

    var body: some Scene {
        WindowGroup("Dirham: pitch deck") {
            DeckView()
                .frame(minWidth: 960, minHeight: 540)
        }
        .windowStyle(.hiddenTitleBar)
        .defaultSize(width: 1440, height: 810)
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) {
        let env = ProcessInfo.processInfo.environment
        if let out = env["PRESENTATION_EXPORT"] {
            MainActor.assumeIsolated { PDFExport.run(to: out) }
        }
        if let dir = env["PRESENTATION_PNG_DIR"] {
            MainActor.assumeIsolated { PDFExport.png(to: dir) }
        }
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

// MARK: - Deck player

struct DeckView: View {
    @State private var index = Int(ProcessInfo.processInfo.environment["PRESENTATION_SLIDE"] ?? "") ?? 0
    @State private var forward = true
    @State private var monitor: Any?

    private let slides = Deck.all

    var body: some View {
        GeometryReader { geo in
            let scale = min(geo.size.width / canvas.width, geo.size.height / canvas.height)
            ZStack {
                DirhamBackground(index: index)
                ZStack {
                    slides[index]
                        .id(index)
                        .transition(.asymmetric(
                            insertion: .offset(x: forward ? 60 : -60).combined(with: .opacity),
                            removal: .offset(x: forward ? -60 : 60).combined(with: .opacity)))
                }
                .frame(width: canvas.width, height: canvas.height)
                .overlay(alignment: .bottom) { progress }
                .scaleEffect(scale)
                .frame(width: geo.size.width, height: geo.size.height)
            }
        }
        .ignoresSafeArea()
        .environment(\.colorScheme, .light)
        .preferredColorScheme(.light)
        .contentShape(Rectangle())
        .onTapGesture { go(+1) }
        .onAppear(perform: installKeys)
        .onDisappear { if let m = monitor { NSEvent.removeMonitor(m) } }
    }

    private var progress: some View {
        HStack(spacing: 7) {
            ForEach(slides.indices, id: \.self) { i in
                Capsule()
                    .fill(i == index ? Color.ink : Color.ink.opacity(0.22))
                    .frame(width: i == index ? 22 : 6, height: 6)
            }
        }
        .padding(.horizontal, 16).padding(.vertical, 10)
        .glassEffect(.regular.tint(.white.opacity(0.35)), in: .capsule)
        .padding(.bottom, 26)
        .animation(.spring(duration: 0.4), value: index)
    }

    private func go(_ delta: Int) {
        let next = min(max(index + delta, 0), slides.count - 1)
        guard next != index else { return }
        forward = delta > 0
        withAnimation(.spring(duration: 0.55, bounce: 0.12)) { index = next }
    }

    private func installKeys() {
        monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { e in
            switch e.keyCode {
            case 124, 125, 49, 36: go(+1); return nil
            case 123, 126, 51: go(-1); return nil
            case 115: withAnimation { index = 0 }; return nil
            case 119: withAnimation { index = slides.count - 1 }; return nil
            case 3 where e.modifierFlags.contains(.command):
                NSApp.keyWindow?.toggleFullScreen(nil); return nil
            default: return e
            }
        }
    }
}

// MARK: - PDF export (PRESENTATION_EXPORT=/path/slides.pdf)

@MainActor
enum PDFExport {
    /// One PNG per slide (PRESENTATION_PNG_DIR=/dir), handy for checking layout without a screen.
    static func png(to dir: String) {
        for (i, slide) in Deck.all.enumerated() {
            let page = ZStack { DirhamBackground(index: i); slide }
                .frame(width: canvas.width, height: canvas.height)
                .environment(\.colorScheme, .light)
                .environment(\.exporting, true)
            let r = ImageRenderer(content: page)
            r.proposedSize = .init(canvas)
            r.scale = 1
            if let img = r.nsImage, let t = img.tiffRepresentation, let rep = NSBitmapImageRep(data: t),
               let data = rep.representation(using: .png, properties: [:]) {
                try? data.write(to: URL(fileURLWithPath: "\(dir)/s\(String(format: "%02d", i + 1)).png"))
            }
        }
        exit(0)
    }

    static func run(to path: String) {
        let url = URL(fileURLWithPath: path)
        var box = CGRect(origin: .zero, size: canvas)
        guard let ctx = CGContext(url as CFURL, mediaBox: &box, nil) else { exit(1) }
        for (i, slide) in Deck.all.enumerated() {
            let page = ZStack {
                DirhamBackground(index: i)
                slide
            }
            .frame(width: canvas.width, height: canvas.height)
            .environment(\.colorScheme, .light)
            .environment(\.exporting, true)
            // Raster pages: the canvas coin and glass do not survive as vectors.
            let r = ImageRenderer(content: page)
            r.proposedSize = .init(canvas)
            r.scale = 2
            guard let cg = r.cgImage else { continue }
            ctx.beginPDFPage(nil)
            ctx.draw(cg, in: box)
            ctx.endPDFPage()
        }
        ctx.closePDF()
        print("PDF written: \(path) (\(Deck.all.count) pages)")
        exit(0)
    }
}
