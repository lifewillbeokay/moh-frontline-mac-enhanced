// Build-time only. Read the local disc-derived key through stdin, never argv.
import CryptoKit
import Foundation

enum PackError: Error { case badRequest }

func process() throws -> Data {
    let input = FileHandle.standardInput.readDataToEndOfFile()
    guard input.count > 32, CommandLine.arguments.count == 2 else {
        throw PackError.badRequest
    }
    let key = SymmetricKey(data: input.prefix(32))
    let payload = input.dropFirst(32)
    switch CommandLine.arguments[1] {
    case "seal":
        guard let sealed = try AES.GCM.seal(payload, using: key).combined else {
            throw PackError.badRequest
        }
        return sealed
    case "open":
        let box = try AES.GCM.SealedBox(combined: payload)
        return try AES.GCM.open(box, using: key)
    default:
        throw PackError.badRequest
    }
}

do {
    FileHandle.standardOutput.write(try process())
} catch {
    FileHandle.standardError.write(Data("Cannot process English captions for this disc.\n".utf8))
    exit(1)
}
