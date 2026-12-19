#!/bin/sh
# Build (if needed) and run the pitch deck.  ⌘F full screen · ←/→ or space to navigate
# Export to PDF:  PRESENTATION_EXPORT=$PWD/Dirham_pitch.pdf ./present.sh
cd "$(dirname "$0")" && swift build -c release -q && ./.build/release/Presentation
