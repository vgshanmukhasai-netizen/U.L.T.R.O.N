import SwiftUI

enum UltronTheme {
    static let oledBlack = Color.black
    static let panelDark = Color(red: 10 / 255, green: 10 / 255, blue: 15 / 255).opacity(0.86)
    static let glassBorder = Color(red: 1.0, green: 200 / 255, blue: 110 / 255).opacity(0.24)

    static let gold = Color(red: 1.0, green: 166 / 255, blue: 43 / 255)          // #FFA62B
    static let goldBright = Color(red: 1.0, green: 202 / 255, blue: 100 / 255)   // #FFCA64
    static let amber = Color(red: 217 / 255, green: 126 / 255, blue: 24 / 255)   // #D97E18
    static let crimson = Color(red: 200 / 255, green: 40 / 255, blue: 50 / 255)  // #C82832
    static let crimsonBright = Color(red: 232 / 255, green: 42 / 255, blue: 56 / 255) // #E82A38

    static let textPrimary = Color(red: 242 / 255, green: 236 / 255, blue: 225 / 255)   // #F2ECE1
    static let textSecondary = Color(red: 152 / 255, green: 143 / 255, blue: 130 / 255) // #988F82

    static let dialGradient = AngularGradient(
        gradient: Gradient(colors: [gold, amber, crimson, goldBright, gold]),
        center: .center
    )
}
