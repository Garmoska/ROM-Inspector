// Deterministic export of Ghidra analysis results for the ROM Inspector PoC.
// Runs as an analyzeHeadless postScript after importing the flat PRG image.
// Usage: -postScript NesRomExport.java <export_directory>
// @category ROMInspector

import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStreamWriter;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressFactory;
import ghidra.program.model.address.AddressSpace;
import ghidra.program.model.listing.Data;
import ghidra.program.model.lang.Language;
import ghidra.program.model.listing.DataIterator;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.listing.Program;
import ghidra.program.model.mem.MemoryBlock;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceIterator;
import ghidra.program.model.symbol.ReferenceManager;
import ghidra.program.model.symbol.Symbol;
import ghidra.program.model.symbol.SymbolIterator;
import ghidra.program.model.symbol.SymbolTable;

public class NesRomExport extends GhidraScript {

	private static final int MAX_FUNCTIONS = 5000;
	private static final int MAX_SYMBOLS = 5000;
	private static final int MAX_STRINGS = 500;

	private Gson gson;

	@Override
	public void run() throws Exception {
		String[] args = getScriptArgs();
		if (args.length < 1) {
			printerr("NesRomExport: missing export directory argument");
			return;
		}
		File outDir = new File(args[0]);
		if (!outDir.isDirectory() && !outDir.mkdirs()) {
			printerr("NesRomExport: cannot create export directory " + outDir);
			return;
		}
		gson = new GsonBuilder().setPrettyPrinting().serializeNulls().create();
		Program program = currentProgram;
		println("NesRomExport: exporting " + program.getName() + " to " + outDir);

		writeProgramInfo(program, outDir);
		writeSegments(program, outDir);
		List<Map<String, Object>> functions = writeFunctions(program, outDir);
		writeSymbols(program, outDir);
		writeStrings(program, outDir);
		writeHardwareXrefs(program, outDir);
		Object callGraph = writeCallGraph(program, outDir, functions);
		writeListing(program, outDir);
		writeMemoryBlocksBytes(program, outDir, "ghidra_flat32k_memory.bin");
		println("NesRomExport: done (functions=" + functions.size() + ", callgraph=" + callGraph + ")");
	}

	private void writeJson(File outDir, String fileName, Object value) throws Exception {
		File file = new File(outDir, fileName);
		try (Writer writer = new OutputStreamWriter(new FileOutputStream(file), StandardCharsets.UTF_8)) {
			gson.toJson(value, writer);
		}
	}

	private String hexBytes(byte[] bytes) {
		StringBuilder sb = new StringBuilder();
		int limit = Math.min(bytes.length, 12);
		for (int i = 0; i < limit; i++) {
			if (i > 0) {
				sb.append(' ');
			}
			sb.append(String.format("%02X", bytes[i] & 0xFF));
		}
		return sb.toString();
	}

	private void writeProgramInfo(Program program, File outDir) throws Exception {
		Map<String, Object> info = new LinkedHashMap<>();
		Language lang = program.getLanguage();
		info.put("name", program.getName());
		info.put("executable_path", program.getExecutablePath());
		info.put("executable_format", program.getExecutableFormat());
		info.put("language_id", lang.getLanguageID().toString());
		info.put("compiler_spec", program.getCompilerSpec().getCompilerSpecID().toString());
		info.put("processor", lang.getProcessor().toString());
		info.put("endian", lang.isBigEndian() ? "big" : "little");
		info.put("pointer_size", program.getDefaultPointerSize());
		info.put("image_base", program.getImageBase().toString());
		info.put("min_address", program.getMinAddress() != null ? program.getMinAddress().toString() : null);
		info.put("max_address", program.getMaxAddress() != null ? program.getMaxAddress().toString() : null);
		info.put("memory_size", program.getMemory().getSize());
		info.put("md5", program.getExecutableMD5());
		info.put("sha256", program.getExecutableSHA256());

		List<String> entryPoints = new ArrayList<>();
		var it = program.getSymbolTable().getExternalEntryPointIterator();
		while (it.hasNext() && entryPoints.size() < 64) {
			entryPoints.add(it.next().toString());
		}
		info.put("entry_points", entryPoints);

		Map<String, Integer> counts = new LinkedHashMap<>();
		counts.put("functions", countFunctions(program));
		counts.put("instructions", countInstructions(program));
		counts.put("symbols", countSymbols(program));
		counts.put("defined_data", countDefinedData(program));
		info.put("counts", counts);
		writeJson(outDir, "ghidra_program_info.json", info);
	}

	private int countFunctions(Program program) {
		int n = 0;
		FunctionIterator it = program.getFunctionManager().getFunctions(true);
		while (it.hasNext()) {
			it.next();
			n++;
		}
		return n;
	}

	private int countInstructions(Program program) {
		int n = 0;
		InstructionIterator it = program.getListing().getInstructions(true);
		while (it.hasNext()) {
			it.next();
			n++;
		}
		return n;
	}

	private int countSymbols(Program program) {
		int n = 0;
		SymbolIterator it = program.getSymbolTable().getAllSymbols(true);
		while (it.hasNext()) {
			it.next();
			n++;
		}
		return n;
	}

	private int countDefinedData(Program program) {
		int n = 0;
		DataIterator it = program.getListing().getDefinedData(true);
		while (it.hasNext()) {
			it.next();
			n++;
		}
		return n;
	}

	private void writeSegments(Program program, File outDir) throws Exception {
		List<Map<String, Object>> segments = new ArrayList<>();
		for (MemoryBlock block : program.getMemory().getBlocks()) {
			Map<String, Object> entry = new LinkedHashMap<>();
			entry.put("name", block.getName());
			entry.put("start", block.getStart().toString());
			entry.put("end", block.getEnd().toString());
			entry.put("size", block.getSize());
			entry.put("initialized", block.isInitialized());
			entry.put("read", block.isRead());
			entry.put("write", block.isWrite());
			entry.put("execute", block.isExecute());
			entry.put("source", block.getSourceName());
			segments.add(entry);
		}
		writeJson(outDir, "ghidra_segments.json", segments);
	}

	private List<Map<String, Object>> writeFunctions(Program program, File outDir) throws Exception {
		List<Map<String, Object>> functions = new ArrayList<>();
		FunctionManager fm = program.getFunctionManager();
		FunctionIterator it = fm.getFunctions(true);
		while (it.hasNext() && functions.size() < MAX_FUNCTIONS) {
			Function f = it.next();
			Map<String, Object> entry = new LinkedHashMap<>();
			entry.put("name", f.getName());
			entry.put("entry", f.getEntryPoint().toString());
			entry.put("body_min", f.getBody().getMinAddress() != null ? f.getBody().getMinAddress().toString() : null);
			entry.put("body_max", f.getBody().getMaxAddress() != null ? f.getBody().getMaxAddress().toString() : null);
			entry.put("body_size", f.getBody().getNumAddresses());
			entry.put("namespace", f.getParentNamespace() != null ? f.getParentNamespace().getName(true) : "");
			entry.put("calling_convention", f.getCallingConventionName());
			entry.put("is_thunk", f.isThunk());
			entry.put("is_external", f.isExternal());
			entry.put("parameter_count", f.getParameterCount());
			entry.put("has_varargs", f.hasVarArgs());
			entry.put("is_no_return", f.hasNoReturn());
			functions.add(entry);
		}
		writeJson(outDir, "ghidra_functions.json", functions);
		return functions;
	}

	private void writeSymbols(Program program, File outDir) throws Exception {
		List<Map<String, Object>> symbols = new ArrayList<>();
		SymbolTable table = program.getSymbolTable();
		SymbolIterator it = table.getAllSymbols(true);
		while (it.hasNext() && symbols.size() < MAX_SYMBOLS) {
			Symbol s = it.next();
			Map<String, Object> entry = new LinkedHashMap<>();
			entry.put("name", s.getName());
			entry.put("address", s.getAddress().toString());
			entry.put("type", s.getSymbolType().toString());
			entry.put("namespace", s.getParentNamespace() != null ? s.getParentNamespace().getName(true) : "");
			entry.put("source", s.getSource().toString());
			entry.put("is_primary", s.isPrimary());
			entry.put("is_external", s.isExternal());
			symbols.add(entry);
		}
		writeJson(outDir, "ghidra_symbols.json", symbols);
	}

	private void writeStrings(Program program, File outDir) throws Exception {
		List<Map<String, Object>> strings = new ArrayList<>();
		DataIterator it = program.getListing().getDefinedData(true);
		while (it.hasNext() && strings.size() < MAX_STRINGS) {
			Data d = it.next();
			if (d.hasStringValue() && d.getValue() instanceof String) {
				Map<String, Object> entry = new LinkedHashMap<>();
				entry.put("address", d.getAddress().toString());
				entry.put("value", d.getValue());
				entry.put("type", d.getDataType().getName());
				entry.put("length", d.getLength());
				strings.add(entry);
			}
		}
		writeJson(outDir, "ghidra_strings.json", strings);
	}

	private void writeHardwareXrefs(Program program, File outDir) throws Exception {
		List<Map<String, Object>> refs = new ArrayList<>();
		ReferenceManager rm = program.getReferenceManager();
		FunctionManager fm = program.getFunctionManager();
		AddressSpace space = program.getAddressFactory().getDefaultAddressSpace();
		for (int addrValue = 0x2000; addrValue <= 0x401F; addrValue++) {
			Address target = space.getAddress(addrValue);
			ReferenceIterator it = rm.getReferencesTo(target);
			while (it.hasNext()) {
				Reference ref = it.next();
				Map<String, Object> entry = new LinkedHashMap<>();
				entry.put("to", target.toString());
				entry.put("from", ref.getFromAddress().toString());
				entry.put("type", ref.getReferenceType().toString());
				Function fromFn = fm.getFunctionContaining(ref.getFromAddress());
				entry.put("from_function", fromFn != null ? fromFn.getName() : null);
				entry.put("from_function_entry", fromFn != null ? fromFn.getEntryPoint().toString() : null);
				refs.add(entry);
			}
		}
		writeJson(outDir, "ghidra_hardware_xrefs.json", refs);
	}

	private Object writeCallGraph(Program program, File outDir, List<Map<String, Object>> functions) throws Exception {
		List<Map<String, Object>> graph = new ArrayList<>();
		FunctionManager fm = program.getFunctionManager();
		for (Map<String, Object> fnEntry : functions) {
			String entryText = (String) fnEntry.get("entry");
			Address entryAddr = program.getAddressFactory().getDefaultAddressSpace().getAddress(entryText);
			Function f = fm.getFunctionAt(entryAddr);
			if (f == null) {
				continue;
			}
			Map<String, Object> node = new LinkedHashMap<>();
			node.put("name", f.getName());
			node.put("entry", f.getEntryPoint().toString());
			List<Map<String, String>> callees = new ArrayList<>();
			Set<Function> called = f.getCalledFunctions(monitor);
			for (Function c : called) {
				if (callees.size() >= 100) {
					break;
				}
				Map<String, String> item = new LinkedHashMap<>();
				item.put("name", c.getName());
				item.put("entry", c.getEntryPoint().toString());
				callees.add(item);
			}
			List<Map<String, String>> callers = new ArrayList<>();
			Set<Function> calling = f.getCallingFunctions(monitor);
			for (Function c : calling) {
				if (callers.size() >= 100) {
					break;
				}
				Map<String, String> item = new LinkedHashMap<>();
				item.put("name", c.getName());
				item.put("entry", c.getEntryPoint().toString());
				callers.add(item);
			}
			node.put("callees", callees);
			node.put("callers", callers);
			graph.add(node);
		}
		writeJson(outDir, "ghidra_callgraph.json", graph);
		return graph.size();
	}

	private void writeListing(Program program, File outDir) throws Exception {
		Listing listing = program.getListing();
		AddressSpace space = program.getAddressFactory().getDefaultAddressSpace();
		StringBuilder sb = new StringBuilder();
		sb.append("; Ghidra listing export - flat 32 KiB PRG image, CPU $8000-$FFFF\n");
		sb.append("; $8000-$BFFF: PRG bank 0 (power-on bank) | $C000-$FFFF: fixed last PRG bank\n");
		sb.append("; Generated by NesRomExport.java (Ghidra ").append(ghidra.framework.Application.getApplicationVersion()).append(")\n\n");
		int addrValue = 0x8000;
		while (addrValue <= 0xFFFF) {
			Address a = space.getAddress(addrValue);
			Instruction ins = listing.getInstructionAt(a);
			if (ins != null) {
				sb.append(String.format("%04X: %-11s %s%n", addrValue, hexBytes(ins.getBytes()), ins.toString()));
				addrValue += ins.getLength();
				continue;
			}
			Data data = listing.getDefinedDataAt(a);
			if (data != null && data.getLength() > 0) {
				String repr;
				try {
					repr = data.getDefaultValueRepresentation();
				}
				catch (Exception e) {
					repr = "?";
				}
				sb.append(String.format("%04X: %-11s %s  ; %s%n", addrValue, hexBytes(data.getBytes()), repr,
					data.getDataType().getName()));
				addrValue += data.getLength();
				continue;
			}
			// gather raw undefined bytes (up to 16 per line)
			int runStart = addrValue;
			List<String> bytes = new ArrayList<>();
			while (addrValue <= 0xFFFF && bytes.size() < 16) {
				Address b = space.getAddress(addrValue);
				if (listing.getInstructionAt(b) != null || listing.getDefinedDataAt(b) != null) {
					break;
				}
				byte value;
				try {
					value = program.getMemory().getByte(b);
				}
				catch (Exception e) {
					break;
				}
				bytes.add(String.format("$%02X", value & 0xFF));
				addrValue++;
			}
			if (bytes.isEmpty()) {
				addrValue++;
				continue;
			}
			sb.append(String.format("%04X: .byte %s%n", runStart, String.join(",", bytes)));
		}
		File file = new File(outDir, "ghidra_fixed_bank_listing.asm");
		try (Writer writer = new OutputStreamWriter(new FileOutputStream(file), StandardCharsets.UTF_8)) {
			writer.write(sb.toString());
		}
	}

	private void writeMemoryBlocksBytes(Program program, File outDir, String fileName) throws Exception {
		// Dump the entire 32 KiB image ($8000-$FFFF) from Ghidra memory so the imported bytes can be verified.
		AddressSpace space = program.getAddressFactory().getDefaultAddressSpace();
		byte[] buffer = new byte[0x8000];
		for (int i = 0; i < buffer.length; i++) {
			buffer[i] = program.getMemory().getByte(space.getAddress(0x8000 + i));
		}
		File file = new File(outDir, fileName);
		try (FileOutputStream fos = new FileOutputStream(file)) {
			fos.write(buffer);
		}
	}
}
