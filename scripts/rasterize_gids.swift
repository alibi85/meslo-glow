import CoreText
import CoreGraphics
import Foundation

let args = CommandLine.arguments
let fontPath = args[1]
let outPath = args[2]
let ppems = args[3].split(separator: ",").map { Int($0)! }

let desc = (CTFontManagerCreateFontDescriptorsFromURL(URL(fileURLWithPath: fontPath) as CFURL) as! [CTFontDescriptor])[0]
let probeFont = CTFontCreateWithFontDescriptor(desc, 24.0, nil)

let ops = [
    "!=", "!==", ":=", "==", "===", "<=", ">=", "<-", "->", "<->", "=>", "<=>",
    "&&", "||", "...", "..", "++", "--", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=",
    "<<", ">>", "<<=", ">>=", "::", ":::", "/*", "*/", "//", "///", "~=", "!~", "??", "?.",
    "<|", "|>", "=~", "<>"
]

var gidSet = Set<UInt16>()
for scalar in 0x21...0x7E {
    var ch = UniChar(scalar)
    var g: CGGlyph = 0
    if CTFontGetGlyphsForCharacters(probeFont, &ch, &g, 1) && g != 0 {
        gidSet.insert(g)
    }
}
for op in ops {
    let attr = NSAttributedString(string: op, attributes: [kCTFontAttributeName as NSAttributedString.Key: probeFont])
    let line = CTLineCreateWithAttributedString(attr)
    for run in CTLineGetGlyphRuns(line) as! [CTRun] {
        let n = CTRunGetGlyphCount(run)
        var arr = [CGGlyph](repeating: 0, count: n)
        CTRunGetGlyphs(run, CFRangeMake(0, n), &arr)
        for g in arr where g != 0 { gidSet.insert(g) }
    }
}
let gids = gidSet.sorted()

var out = Data()
func appendU32(_ v: UInt32) { var x = v.littleEndian; out.append(Data(bytes: &x, count: 4)) }
func appendI32(_ v: Int32)  { var x = v.littleEndian; out.append(Data(bytes: &x, count: 4)) }

appendU32(UInt32(ppems.count))
appendU32(UInt32(gids.count))

let rgbSpace = CGColorSpaceCreateDeviceRGB()
let bmInfo = CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue

for ppem in ppems {
    appendU32(UInt32(ppem))
    let font = CTFontCreateWithFontDescriptor(desc, CGFloat(ppem), nil)
    // Extra padding (2.0x ppem, min 48px) so wide weight-900 halos (outer_r=0.50, gain=1.65) reach 0/255 with zero box clipping
    let pad = max(48, Int(round(Double(ppem) * 2.0)))
    let cw = ppem + pad * 2 + 12
    let ch = Int(round(Double(ppem) * 1.5)) + pad * 2
    let ox = pad + 4
    let oy = pad + Int(round(Double(ppem) * 0.45))

    var rgbBuf = [UInt8](repeating: 0, count: cw * ch * 4)
    var grayBuf = [UInt8](repeating: 0, count: cw * ch)

    for gid in gids {
        rgbBuf.withUnsafeMutableBytes { ptr in
            _ = memset(ptr.baseAddress!, 0, cw * ch * 4)
        }
        let ctx = CGContext(
            data: &rgbBuf, width: cw, height: ch,
            bitsPerComponent: 8, bytesPerRow: cw * 4,
            space: rgbSpace,
            bitmapInfo: bmInfo
        )!
        ctx.setFillColor(red: 0.0, green: 0.0, blue: 0.0, alpha: 1.0)
        ctx.fill(CGRect(x: 0, y: 0, width: cw, height: ch))
        ctx.setShouldAntialias(true)
        ctx.setAllowsAntialiasing(true)
        ctx.setAllowsFontSmoothing(true)
        ctx.setShouldSmoothFonts(true)
        ctx.setFillColor(red: 1.0, green: 1.0, blue: 1.0, alpha: 1.0)
        var g = gid
        var pos = CGPoint(x: CGFloat(ox), y: CGFloat(oy))
        CTFontDrawGlyphs(font, &g, &pos, 1, ctx)

        for i in 0..<(cw * ch) {
            let b = Int(rgbBuf[i * 4])
            let gr = Int(rgbBuf[i * 4 + 1])
            let r = Int(rgbBuf[i * 4 + 2])
            grayBuf[i] = UInt8((r + gr + b + 1) / 3)
        }

        appendU32(UInt32(gid))
        appendI32(Int32(cw))
        appendI32(Int32(ch))
        appendI32(Int32(ox))
        appendI32(Int32(ch - oy))
        out.append(contentsOf: grayBuf)
    }
}

try! out.write(to: URL(fileURLWithPath: outPath))
print("Rasterized \(gids.count) GPUI-smoothed GIDs across \(ppems.count) strikes -> \(out.count / 1024) KB")
