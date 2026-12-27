// Isolated Phase 3A GhidraNes evaluation export script.
// Writes a JSON summary of memory blocks, spaces, symbols and functions.
// @category Phase3A

import java.io.File;
import java.io.FileWriter;
import java.io.PrintWriter;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressSpace;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.mem.MemoryBlock;
import ghidra.program.model.symbol.Symbol;

public class ExportNesInfo extends GhidraScript {

    private static String esc(String s) {
        if (s == null) return "null";
        StringBuilder b = new StringBuilder("\"");
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '\\': b.append("\\\\"); break;
                case '"': b.append("\\\""); break;
                case '\n': b.append("\\n"); break;
                case '\r': b.append("\\r"); break;
                case '\t': b.append("\\t"); break;
                default:
                    if (c < 0x20) b.append(String.format("\\u%04x", (int) c));
                    else b.append(c);
            }
        }
        return b.append("\"").toString();
    }

    private static String hex(byte[] data) {
        StringBuilder b = new StringBuilder();
        for (byte x : data) b.append(String.format("%02x", x & 0xff));
        return b.toString();
    }

    private static String sha256(byte[] data) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        return hex(md.digest(data));
    }

    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        File outFile = new File(args.length > 0 ? args[0] : "export_nes_info.json");
        if (outFile.getParentFile() != null) outFile.getParentFile().mkdirs();

        StringBuilder sb = new StringBuilder();
        sb.append("{\n");
        sb.append("  \"program_name\": ").append(esc(currentProgram.getName())).append(",\n");
        sb.append("  \"language_id\": ").append(esc(currentProgram.getLanguageID().toString())).append(",\n");
        sb.append("  \"compiler_spec\": ").append(esc(currentProgram.getCompilerSpec().getCompilerSpecID().toString())).append(",\n");
        sb.append("  \"image_base\": ").append(esc(currentProgram.getImageBase().toString())).append(",\n");

        // Address spaces
        sb.append("  \"address_spaces\": [\n");
        AddressSpace[] spaces = currentProgram.getAddressFactory().getAddressSpaces();
        for (int i = 0; i < spaces.length; i++) {
            AddressSpace sp = spaces[i];
            sb.append("    {\"name\": ").append(esc(sp.getName()))
              .append(", \"type\": ").append(sp.getType())
              .append(", \"size\": ").append(sp.getSize())
              .append(", \"overlay\": ").append(sp.isOverlaySpace())
              .append("}").append(i + 1 < spaces.length ? "," : "").append("\n");
        }
        sb.append("  ],\n");

        // Memory blocks
        sb.append("  \"memory_blocks\": [\n");
        MemoryBlock[] blocks = currentProgram.getMemory().getBlocks();
        for (int i = 0; i < blocks.length; i++) {
            MemoryBlock b = blocks[i];
            sb.append("    {");
            sb.append("\"name\": ").append(esc(b.getName()));
            sb.append(", \"space\": ").append(esc(b.getStart().getAddressSpace().getName()));
            sb.append(", \"start\": ").append(esc(b.getStart().toString()));
            sb.append(", \"end\": ").append(esc(b.getEnd().toString()));
            sb.append(", \"size\": ").append(b.getSize());
            sb.append(", \"overlay\": ").append(b.isOverlay());
            sb.append(", \"initialized\": ").append(b.isInitialized());
            sb.append(", \"read\": ").append(b.isRead());
            sb.append(", \"write\": ").append(b.isWrite());
            sb.append(", \"execute\": ").append(b.isExecute());
            if (b.isInitialized() && b.getSize() <= 0x200000) {
                byte[] data = new byte[(int) b.getSize()];
                try {
                    currentProgram.getMemory().getBytes(b.getStart(), data);
                    sb.append(", \"sha256\": ").append(esc(sha256(data)));
                    sb.append(", \"first_16\": ").append(esc(hex(java.util.Arrays.copyOf(data, Math.min(16, data.length)))));
                    if (b.getSize() >= 4) {
                        byte[] tail = java.util.Arrays.copyOfRange(data, data.length - 4, data.length);
                        sb.append(", \"last_4\": ").append(esc(hex(tail)));
                    }
                } catch (Exception e) {
                    sb.append(", \"bytes_error\": ").append(esc(e.toString()));
                }
            }
            sb.append("}").append(i + 1 < blocks.length ? "," : "").append("\n");
        }
        sb.append("  ],\n");

        // Instructions / functions summary
        int instrCount = 0;
        try {
            InstructionIterator it = currentProgram.getListing().getInstructions(true);
            while (it.hasNext()) { it.next(); instrCount++; }
        } catch (Exception e) {
            sb.append("  \"instruction_error\": ").append(esc(e.toString())).append(",\n");
        }
        sb.append("  \"instruction_count\": ").append(instrCount).append(",\n");

        List<Function> functions = new ArrayList<>();
        currentProgram.getFunctionManager().getFunctions(true).forEachRemaining(functions::add);
        sb.append("  \"function_count\": ").append(functions.size()).append(",\n");
        sb.append("  \"functions\": [\n");
        functions.sort(Comparator.comparing(f -> f.getEntryPoint().toString()));
        int limit = Math.min(functions.size(), 200);
        for (int i = 0; i < limit; i++) {
            Function f = functions.get(i);
            sb.append("    {\"name\": ").append(esc(f.getName()))
              .append(", \"entry\": ").append(esc(f.getEntryPoint().toString()))
              .append(", \"space\": ").append(esc(f.getEntryPoint().getAddressSpace().getName()))
              .append(", \"body_size\": ").append(f.getBody().getNumAddresses())
              .append("}").append(i + 1 < limit ? "," : "").append("\n");
        }
        sb.append("  ],\n");

        // Symbols related to vectors and non-default spaces / labels of interest
        sb.append("  \"symbols\": [\n");
        List<String> symLines = new ArrayList<>();
        try {
            for (Symbol s : currentProgram.getSymbolTable().getAllSymbols(true)) {
                String n = s.getName();
                Address a = s.getAddress();
                String sp = a.getAddressSpace().getName();
                if (n.equalsIgnoreCase("reset") || n.equalsIgnoreCase("vblank") || n.equalsIgnoreCase("irq")
                        || n.equalsIgnoreCase("NMI") || n.equalsIgnoreCase("RES") || n.equalsIgnoreCase("IRQ")
                        || a.getAddressSpace().isOverlaySpace() || sp.equalsIgnoreCase("PRG15")
                        || (a.getOffset() >= 0xFFFA && a.getOffset() <= 0xFFFF)) {
                    if (symLines.size() < 300) {
                        symLines.add("    {\"name\": " + esc(n) + ", \"address\": " + esc(a.toString())
                                + ", \"space\": " + esc(sp) + ", \"type\": " + esc(s.getSymbolType().toString())
                                + ", \"source\": " + esc(s.getSource().toString())
                                + ", \"primary\": " + s.isPrimary() + "}");
                    }
                }
            }
        } catch (Exception e) {
            sb.append("    {\"error\": ").append(esc(e.toString())).append("}\n");
        }
        sb.append(String.join(",\n", symLines)).append("\n");
        sb.append("  ],\n");

        // Entry points
        sb.append("  \"entry_points\": [\n");
        List<String> epLines = new ArrayList<>();
        try {
            java.util.Iterator<Address> epIt = currentProgram.getSymbolTable().getExternalEntryPointIterator();
            while (epIt.hasNext()) {
                epLines.add(esc(epIt.next().toString()));
            }
        } catch (Exception e) {
            epLines.add(esc("error: " + e));
        }
        sb.append("    ").append(String.join(", ", epLines)).append("\n");
        sb.append("  ]\n");
        sb.append("}\n");

        try (PrintWriter pw = new PrintWriter(new FileWriter(outFile))) {
            pw.print(sb.toString());
        }
        println("ExportNesInfo wrote " + outFile.getAbsolutePath());
    }
}
