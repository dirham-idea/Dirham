// swift-tools-version: 6.2
import PackageDescription

let package = Package(
    name: "Presentation",
    platforms: [.macOS(.v26)],
    targets: [
        .executableTarget(name: "Presentation", path: "Sources/Presentation",
                          resources: [.process("Resources")])
    ]
)
