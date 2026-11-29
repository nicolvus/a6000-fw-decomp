// Aplica los 83 nombres de analysis/dfe/dfe-names.txt a dfe.bin cargado como ARM:LE:32:v7 en 0x01000000.
// Origen de los nombres: RafalB82/sony-a6000-re (MIT), docs/en/05-dfe.md. Ver analysis/dfe/README.md.
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.SourceType;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.Locale;

public class ApplyDfeNames extends GhidraScript {
    private static final long BASE = 0x01000000L;
    private static final String SHA256 = "fc4e314db24a72d584bd8795bd8f1144b003c97c390cb143d09b840b38bf9fcd";

    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 1) throw new IllegalArgumentException("uso: ApplyDfeNames.java NAMES [RESULT_JSON]");
        Path names = Path.of(args[0]);
        Path result = args.length > 1 ? Path.of(args[1]) : null;

        Address base = toAddr(BASE);
        var block = currentProgram.getMemory().getBlock(base);
        if (block == null || !block.getStart().equals(base) || block.getSize() != 0x10000)
            throw new IllegalArgumentException("dfe.bin debe estar cargado en 0x01000000 con 64 KiB");
        byte[] bytes = new byte[0x10000];
        currentProgram.getMemory().getBytes(base, bytes);
        String sha = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        if (!SHA256.equals(sha)) throw new IllegalArgumentException("SHA-256 inesperado: " + sha);

        int applied = 0, created = 0, missing = 0;
        for (String raw : Files.readAllLines(names)) {
            String line = raw.strip();
            if (line.isEmpty() || line.startsWith("#")) continue;
            String[] parts = line.split("\\t");
            if (parts.length < 2) continue;
            Address address = toAddr(Long.decode(parts[0].trim()));
            String name = parts[1].trim();
            Function function = getFunctionAt(address);
            if (function == null) {
                disassemble(address);
                function = createFunction(address, name);
                created++;
            }
            if (function == null) {
                missing++;
                continue;
            }
            createLabel(address, name, true);
            function.setName(name, SourceType.USER_DEFINED);
            applied++;
        }

        String summary = String.format(Locale.ROOT,
            "{\"sha256\":\"%s\",\"applied\":%d,\"created\":%d,\"missing\":%d}\n",
            sha, applied, created, missing);
        println(summary.strip());
        if (result != null) Files.writeString(result, summary);
        if (missing != 0) throw new IllegalStateException("nombres sin función: " + missing);
    }
}
