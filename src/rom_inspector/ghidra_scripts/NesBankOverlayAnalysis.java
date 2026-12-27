// Phase 2 bank-aware Ghidra overlay analysis driver (mapper 71, 16 KiB banks).
// Populates overlay blocks bank00..bank14 at $8000-$BFFF using the verified
// createInitializedBlock(..., overlay=true) pattern, explicitly disassembles
// and creates functions for resolved cross-bank targets, adds explicit
// cross-bank references (keeping default physical references intact), and
// exports JSON evidence for the Python report layer.
//
// Usage: -postScript NesBankOverlayAnalysis.java <prg_file> <sites_tsv> <export_dir>
// @category ROMInspector.Phase2

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;

import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.app.cmd.function.CreateFunctionCmd;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressSetView;
import ghidra.program.model.address.AddressSpace;
import ghidra.program.model.listing.CommentType;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.listing.Program;
import ghidra.program.model.mem.Memory;
import ghidra.program.model.mem.MemoryBlock;
import ghidra.program.model.symbol.RefType;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceManager;
import ghidra.program.model.symbol.SourceType;

public class NesBankOverlayAnalysis extends GhidraScript {

	private Gson gson;
	private Program program;
	private Memory mem;
	private Listing listing;
	private FunctionManager fm;
	private ReferenceManager rm;
	private AddressSpace ram;
	private AddressSpace factoryDefault;
	private File exportDir;
	private final List<String> notes = new ArrayList<>();
	private final List<String> errors = new ArrayList<>();

	private String hex4(int v) { return String.format("%04X", v & 0xFFFF); }
	private String hex6(int v) { return String.format("%06X", v & 0xFFFFFF); }

	private void out(String s) {
		println(s);
	}

	private int parseHexOrDec(String text) {
		String t = text.trim();
		if (t.startsWith("0x") || t.startsWith("0X")) t = t.substring(2);
		return Integer.parseInt(t, 16);
	}

	private void writeJson(String name, Object value) throws Exception {
		File f = new File(exportDir, name);
		try (OutputStreamWriter w = new OutputStreamWriter(new FileOutputStream(f), StandardCharsets.UTF_8)) {
			gson.toJson(value, w);
		}
		out("Wrote " + f.getAbsolutePath());
	}

	private void writeText(String name, String content) throws Exception {
		File f = new File(exportDir, name);
		try (OutputStreamWriter w = new OutputStreamWriter(new FileOutputStream(f), StandardCharsets.UTF_8)) {
			w.write(content);
		}
	}

	private String hexBytes(Memory memory, Address addr, int len) {
		try {
			byte[] b = new byte[len];
			int n = memory.getBytes(addr, b);
			StringBuilder sb = new StringBuilder();
			for (int i = 0; i < n; i++) {
				if (i > 0) sb.append(' ');
				sb.append(String.format("%02X", b[i] & 0xFF));
			}
			return sb.toString();
		}
		catch (Exception e) {
			return "ERROR:" + e.getMessage();
		}
	}

	private String decompile(Function f, Map<String, Object> info) {
		DecompInterface ifc = new DecompInterface();
		try {
			if (!ifc.openProgram(program)) {
				info.put("decompile_completed", false);
				info.put("decompile_error", "openProgram returned false");
				return "";
			}
			DecompileResults res = ifc.decompileFunction(f, 60, monitor);
			boolean ok = res != null && res.decompileCompleted();
			info.put("decompile_completed", ok);
			info.put("decompile_error", res == null ? "null results" : String.valueOf(res.getErrorMessage()));
			if (ok && res.getDecompiledFunction() != null) {
				return res.getDecompiledFunction().getC();
			}
			return "";
		}
		catch (Throwable t) {
			info.put("decompile_completed", false);
			info.put("decompile_error", t.getClass().getName() + ": " + t.getMessage());
			return "";
		}
		finally {
			ifc.dispose();
		}
	}

	private String refSpaceName(Reference r) {
		return r.getToAddress().getAddressSpace().getName();
	}

	private List<Map<String, Object>> refsFrom(Address from) {
		List<Map<String, Object>> outList = new ArrayList<>();
		for (Reference r : rm.getReferencesFrom(from)) {
			Map<String, Object> m = new LinkedHashMap<>();
			m.put("to_address", r.getToAddress().toString());
			m.put("to_space", refSpaceName(r));
			m.put("type", r.getReferenceType().toString());
			m.put("source", r.getSource().toString());
			Function tf = fm.getFunctionAt(r.getToAddress());
			if (tf == null) tf = fm.getFunctionContaining(r.getToAddress());
			m.put("to_function", tf == null ? null : tf.getName());
			outList.add(m);
		}
		return outList;
	}

	private List<Map<String, Object>> refsTo(Address to) {
		List<Map<String, Object>> outList = new ArrayList<>();
		for (Reference r : rm.getReferencesTo(to)) {
			Map<String, Object> m = new LinkedHashMap<>();
			m.put("from_address", r.getFromAddress().toString());
			m.put("from_space", r.getFromAddress().getAddressSpace().getName());
			m.put("type", r.getReferenceType().toString());
			m.put("source", r.getSource().toString());
			outList.add(m);
		}
		return outList;
	}

	private List<Map<String, Object>> callees(Function f) {
		List<Map<String, Object>> outList = new ArrayList<>();
		if (f == null) return outList;
		try {
			Set<Function> called = f.getCalledFunctions(monitor);
			for (Function c : called) {
				Map<String, Object> m = new LinkedHashMap<>();
				m.put("name", c.getName());
				m.put("entry", c.getEntryPoint().toString());
				m.put("space", c.getEntryPoint().getAddressSpace().getName());
				outList.add(m);
			}
		}
		catch (Throwable t) {
			errors.add("callees failed: " + t);
		}
		return outList;
	}

	private static class SiteRow {
		String siteId;
		int callerBank;
		int callerCpu;
		int instructionCpu;
		int targetCpu;
		String callKind;
		String status;
		int selectedBank;
		String note;
	}

	private List<SiteRow> readSites(File tsv) throws Exception {
		List<SiteRow> rows = new ArrayList<>();
		List<String> lines = Files.readAllLines(tsv.toPath(), StandardCharsets.UTF_8);
		for (String line : lines) {
			if (line.trim().isEmpty() || line.startsWith("#") || line.startsWith("site_id\t")) continue;
			String[] p = line.split("\t", -1);
			if (p.length < 9) continue;
			SiteRow r = new SiteRow();
			r.siteId = p[0];
			r.callerBank = Integer.parseInt(p[1]);
			r.callerCpu = parseHexOrDec(p[2]);
			r.instructionCpu = parseHexOrDec(p[3]);
			r.targetCpu = p[4].trim().isEmpty() ? -1 : parseHexOrDec(p[4]);
			r.callKind = p[5].trim();
			r.status = p[6].trim();
			r.selectedBank = p[7].trim().isEmpty() ? -1 : Integer.parseInt(p[7]);
			r.note = p[8];
			rows.add(r);
		}
		return rows;
	}

	@Override
	public void run() throws Exception {
		String[] args = getScriptArgs();
		if (args.length < 3) {
			printerr("NesBankOverlayAnalysis: usage <prg_file> <sites_tsv> <export_dir>");
			return;
		}
		File prgFile = new File(args[0]);
		File tsvFile = new File(args[1]);
		exportDir = new File(args[2]);
		if (!exportDir.isDirectory() && !exportDir.mkdirs()) {
			printerr("cannot create export dir " + exportDir);
			return;
		}
		gson = new GsonBuilder().setPrettyPrinting().serializeNulls().create();
		program = currentProgram;
		mem = program.getMemory();
		listing = program.getListing();
		fm = program.getFunctionManager();
		rm = program.getReferenceManager();
		factoryDefault = program.getAddressFactory().getDefaultAddressSpace();
		ram = factoryDefault;
		byte[] prg = Files.readAllBytes(prgFile.toPath());
		out("NesBankOverlayAnalysis: program=" + program.getName() + " defaultSpace=" + ram.getName() + " PRG=" + prg.length);

		// ------------------------------------------------------------------
		// 1. Create overlay blocks bank00..bank14 at $8000-$BFFF
		// ------------------------------------------------------------------
		List<Map<String, Object>> blockInfo = new ArrayList<>();
		int overlaysCreated = 0;
		for (int bank = 0; bank <= 14; bank++) {
			String name = String.format("bank%02d", bank);
			Map<String, Object> info = new LinkedHashMap<>();
			info.put("name", name);
			info.put("physical_bank", bank);
			int tx = program.startTransaction("Create overlay " + name);
			boolean commit = false;
			try {
				AddressSpace existing = program.getAddressFactory().getAddressSpace(name);
				MemoryBlock existingBlock = existing == null ? null : mem.getBlock(existing.getAddress(0x8000L));
				if (existingBlock == null) {
					byte[] chunk = Arrays.copyOfRange(prg, bank * 0x4000, (bank + 1) * 0x4000);
					MemoryBlock blk = mem.createInitializedBlock(name, ram.getAddress(0x8000L),
						new ByteArrayInputStream(chunk), 0x4000L, monitor, true);
					overlaysCreated++;
					info.put("status", "created");
					info.put("block_name", blk.getName());
					info.put("space", blk.getStart().getAddressSpace().getName());
					info.put("start", blk.getStart().toString());
					info.put("end", blk.getEnd().toString());
					info.put("size", blk.getSize());
					info.put("is_overlay", blk.isOverlay());
					info.put("first_bytes", hexBytes(mem, blk.getStart(), 16));
					info.put("bytes_verified", hexBytes(mem, blk.getStart(), 16)
						.equals(String.format("%02X %02X %02X %02X %02X %02X %02X %02X %02X %02X %02X %02X %02X %02X %02X %02X",
							chunk[0] & 0xFF, chunk[1] & 0xFF, chunk[2] & 0xFF, chunk[3] & 0xFF,
							chunk[4] & 0xFF, chunk[5] & 0xFF, chunk[6] & 0xFF, chunk[7] & 0xFF,
							chunk[8] & 0xFF, chunk[9] & 0xFF, chunk[10] & 0xFF, chunk[11] & 0xFF,
							chunk[12] & 0xFF, chunk[13] & 0xFF, chunk[14] & 0xFF, chunk[15] & 0xFF)));
					commit = true;
				}
				else {
					info.put("status", "already_exists");
					info.put("block_name", existingBlock.getName());
					info.put("space", existingBlock.getStart().getAddressSpace().getName());
					info.put("start", existingBlock.getStart().toString());
					info.put("end", existingBlock.getEnd().toString());
					info.put("size", existingBlock.getSize());
					info.put("is_overlay", existingBlock.isOverlay());
				}
			}
			catch (Throwable t) {
				info.put("status", "error");
				info.put("error", t.getClass().getName() + ": " + t.getMessage());
				errors.add("overlay " + name + ": " + t);
			}
			finally {
				program.endTransaction(tx, commit);
			}
			blockInfo.add(info);
		}

		// Address parsing checks
		List<Map<String, Object>> parseChecks = new ArrayList<>();
		for (String spec : new String[] { "bank11:bbb6", "bank08:92b2", "bank11:8000" }) {
			Map<String, Object> c = new LinkedHashMap<>();
			c.put("input", spec);
			try {
				Address a = program.getAddressFactory().getAddress(spec);
				c.put("resolved", a == null ? null : a.toString());
				c.put("space", a == null ? null : a.getAddressSpace().getName());
				c.put("bytes", a == null ? null : hexBytes(mem, a, 8));
			}
			catch (Throwable t) {
				c.put("error", t.getClass().getName() + ": " + t.getMessage());
			}
			parseChecks.add(c);
		}

		Map<String, Object> overlaysDoc = new LinkedHashMap<>();
		overlaysDoc.put("overlay_count_requested", 15);
		overlaysDoc.put("overlays_created_this_run", overlaysCreated);
		overlaysDoc.put("blocks", blockInfo);
		overlaysDoc.put("address_parse_checks", parseChecks);
		overlaysDoc.put("default_space", ram.getName());
		overlaysDoc.put("notes", Arrays.asList(
			"Overlay spaces created with Memory.createInitializedBlock(name, RAM:$8000, bytes, 0x4000, monitor, true); overlay address space name equals block name.",
			"Ghidra auto-analysis does not populate overlay blocks (Phase 1.5 measurement); explicit DisassembleCommand/CreateFunctionCmd are used below.",
			"Default physical references in RAM ($8000-$BFFF bank-0 snapshot) are preserved alongside explicit overlay references."));
		writeJson("ghidra_bank_overlays.json", overlaysDoc);

		// ------------------------------------------------------------------
		// 2. Read resolution sites TSV
		// ------------------------------------------------------------------
		List<SiteRow> rows = readSites(tsvFile);
		List<SiteRow> processable = new ArrayList<>();
		List<Map<String, Object>> skipped = new ArrayList<>();
		for (SiteRow r : rows) {
			boolean canProcess = (r.status.equals("CONFIRMED") || r.status.equals("INFERRED"))
				&& r.selectedBank >= 0 && r.selectedBank <= 14 && r.targetCpu >= 0x8000 && r.targetCpu <= 0xBFFF;
			if (canProcess) {
				processable.add(r);
			}
			else {
				Map<String, Object> s = new LinkedHashMap<>();
				s.put("site_id", r.siteId);
				s.put("status", r.status);
				s.put("selected_bank", r.selectedBank < 0 ? null : r.selectedBank);
				s.put("reason", "preserved without speculative overlay target (status not CONFIRMED/INFERRED or no concrete target)");
				skipped.add(s);
			}
		}

		// Determine unique caller functions for before/after callee/decompile snapshots
		Map<Long, Map<String, Object>> callerSnapshots = new LinkedHashMap<>();
		for (SiteRow r : processable) {
			Address callerAddr = addressFor(r.callerBank, r.callerCpu);
			if (callerAddr == null) continue;
			Function cf = fm.getFunctionContaining(callerAddr);
			if (cf == null) cf = fm.getFunctionAt(callerAddr);
			if (cf == null) continue;
			long key = cf.getEntryPoint().getOffset();
			if (!callerSnapshots.containsKey(key)) {
				Map<String, Object> snap = new LinkedHashMap<>();
				snap.put("name", cf.getName());
				snap.put("entry", cf.getEntryPoint().toString());
				snap.put("entry_offset", cf.getEntryPoint().getOffset());
				snap.put("space", cf.getEntryPoint().getAddressSpace().getName());
				snap.put("callees_before", callees(cf));
				Map<String, Object> decInfo = new LinkedHashMap<>();
				String code = decompile(cf, decInfo);
				snap.put("decompile_before", decInfo);
				callerSnapshots.put(key, snap);
				writeText("decompile_" + cf.getName() + "_before.c", "/* " + decInfo + " */\n" + code);
			}
		}

		// ------------------------------------------------------------------
		// 3. Explicit overlay disassembly, functions, references
		// ------------------------------------------------------------------
		List<Map<String, Object>> siteResults = new ArrayList<>();
		int refsAdded = 0;
		int functionsCreated = 0;
		int disassembledCount = 0;
		for (SiteRow r : processable) {
			Map<String, Object> siteOut = new LinkedHashMap<>();
			siteOut.put("site_id", r.siteId);
			siteOut.put("status", r.status);
			siteOut.put("call_kind", r.callKind);
			siteOut.put("selected_bank", r.selectedBank);
			siteOut.put("caller_bank", r.callerBank);
			siteOut.put("caller_cpu", hex4(r.callerCpu));
			siteOut.put("instruction_cpu", hex4(r.instructionCpu));
			siteOut.put("target_cpu", hex4(r.targetCpu));
			siteOut.put("target_space", String.format("bank%02d", r.selectedBank));
			Address callerAddr = addressFor(r.callerBank, r.callerCpu);
			AddressSpace targetSpace = program.getAddressFactory().getAddressSpace(String.format("bank%02d", r.selectedBank));
			if (callerAddr == null || targetSpace == null) {
				siteOut.put("error", "caller or target overlay address space unavailable");
				errors.add("site " + r.siteId + ": address space unavailable");
				siteResults.add(siteOut);
				continue;
			}
			Address targetAddr = targetSpace.getAddress(r.targetCpu);
			siteOut.put("caller_ghidra_address", callerAddr.toString());
			siteOut.put("target_ghidra_address", targetAddr.toString());
			siteOut.put("refs_from_caller_before", refsFrom(callerAddr));
			siteOut.put("refs_to_target_before", refsTo(targetAddr));

			int tx = program.startTransaction("Bank-aware annotate " + r.siteId);
			boolean commit = false;
			try {
				// Disassemble target explicitly if not yet disassembled
				Instruction existingIns = listing.getInstructionAt(targetAddr);
				if (existingIns == null) {
					DisassembleCommand dcmd = new DisassembleCommand(targetAddr, null, true);
					boolean applied = dcmd.applyTo(program, monitor);
					siteOut.put("disassemble_applied", applied);
					if (applied) disassembledCount++;
				}
				else {
					siteOut.put("disassemble_applied", false);
					siteOut.put("already_disassembled", true);
				}
				Instruction targetIns = listing.getInstructionAt(targetAddr);
				siteOut.put("target_instruction", targetIns == null ? null : targetIns.toString());

				// Create function explicitly if absent
				Function tf = fm.getFunctionAt(targetAddr);
				if (tf == null) {
					String fnName = String.format("bank%02d_FUN_%04x", r.selectedBank, r.targetCpu);
					CreateFunctionCmd ccmd = new CreateFunctionCmd(fnName, targetAddr, (AddressSetView) null, SourceType.USER_DEFINED);
					boolean applied = ccmd.applyTo(program, monitor);
					siteOut.put("function_create_applied", applied);
					if (applied) functionsCreated++;
					tf = fm.getFunctionAt(targetAddr);
				}
				else {
					siteOut.put("function_create_applied", false);
					siteOut.put("function_already_existed", true);
				}
				if (tf != null) {
					siteOut.put("function_name", tf.getName());
					siteOut.put("function_entry", tf.getEntryPoint().toString());
					siteOut.put("function_body_min", tf.getBody().getMinAddress() == null ? null : tf.getBody().getMinAddress().toString());
					siteOut.put("function_body_max", tf.getBody().getMaxAddress() == null ? null : tf.getBody().getMaxAddress().toString());
					siteOut.put("function_body_size", tf.getBody().getNumAddresses());
				}

				// Add explicit cross-bank reference (skip if identical USER_DEFINED ref exists)
				RefType refType = r.callKind.equals("JSR") ? RefType.UNCONDITIONAL_CALL : RefType.UNCONDITIONAL_JUMP;
				Reference existingRef = null;
				for (Reference ref : rm.getReferencesFrom(callerAddr)) {
					if (ref.getToAddress().equals(targetAddr) && ref.getReferenceType() == refType
						&& ref.getSource() == SourceType.USER_DEFINED) {
						existingRef = ref;
						break;
					}
				}
				Reference added;
				if (existingRef != null) {
					added = existingRef;
					siteOut.put("reference_already_existed", true);
				}
				else {
					added = rm.addMemoryReference(callerAddr, targetAddr, refType, SourceType.USER_DEFINED, 0);
					siteOut.put("reference_already_existed", false);
					if (added != null) refsAdded++;
				}
				if (added == null) {
					siteOut.put("reference_added", null);
				}
				else {
					Map<String, Object> refInfo = new LinkedHashMap<>();
					refInfo.put("to", added.getToAddress().toString());
					refInfo.put("space", added.getToAddress().getAddressSpace().getName());
					refInfo.put("type", added.getReferenceType().toString());
					refInfo.put("source", added.getSource().toString());
					siteOut.put("reference_added", refInfo);
				}
				String comment = String.format("bank-aware: bank %d -> %s [%s]", r.selectedBank, targetAddr.toString(), r.status);
				listing.setComment(callerAddr, CommentType.EOL, comment);
				siteOut.put("comment", comment);
				commit = true;
			}
			catch (Throwable t) {
				StringWriter sw = new StringWriter();
				t.printStackTrace(new PrintWriter(sw));
				siteOut.put("error", t.getClass().getName() + ": " + t.getMessage());
				errors.add("site " + r.siteId + ": " + t);
			}
			finally {
				program.endTransaction(tx, commit);
			}
			siteOut.put("refs_from_caller_after", refsFrom(callerAddr));
			siteOut.put("refs_to_target_after", refsTo(targetAddr));
			siteResults.add(siteOut);
		}

		// ------------------------------------------------------------------
		// 4. After snapshots + overlay functions + decompilations
		// ------------------------------------------------------------------
		List<Map<String, Object>> callerFunctions = new ArrayList<>();
		for (Map.Entry<Long, Map<String, Object>> e : callerSnapshots.entrySet()) {
			Map<String, Object> snap = e.getValue();
			String entryStr = (String) snap.get("entry");
			Address entryAddr = ram.getAddress(((Number) snap.get("entry_offset")).longValue());
			Function cf = fm.getFunctionAt(entryAddr);
			Map<String, Object> after = new LinkedHashMap<>();
			after.put("name", snap.get("name"));
			after.put("entry", entryStr);
			after.put("space", snap.get("space"));
			after.put("callees_before", snap.get("callees_before"));
			after.put("decompile_before", snap.get("decompile_before"));
			if (cf != null) {
				after.put("callees_after", callees(cf));
				Map<String, Object> decInfoAfter = new LinkedHashMap<>();
				String codeAfter = decompile(cf, decInfoAfter);
				after.put("decompile_after", decInfoAfter);
				writeText("decompile_" + cf.getName() + "_after.c", "/* " + decInfoAfter + " */\n" + codeAfter);
			}
			callerFunctions.add(after);
		}

		List<Map<String, Object>> overlayFunctions = new ArrayList<>();
		for (Function f : fm.getFunctions(true)) {
			Address entry = f.getEntryPoint();
			AddressSpace sp = entry.getAddressSpace();
			if (!sp.isOverlaySpace()) continue;
			Map<String, Object> info = new LinkedHashMap<>();
			info.put("name", f.getName());
			info.put("entry", entry.toString());
			info.put("space", sp.getName());
			info.put("bank_name", sp.getName());
			info.put("entry_cpu", hex4((int) entry.getOffset()));
			info.put("body_min", f.getBody().getMinAddress() == null ? null : f.getBody().getMinAddress().toString());
			info.put("body_max", f.getBody().getMaxAddress() == null ? null : f.getBody().getMaxAddress().toString());
			info.put("body_size", f.getBody().getNumAddresses());
			Map<String, Object> decInfo = new LinkedHashMap<>();
			String code = decompile(f, decInfo);
			info.put("decompile", decInfo);
			info.put("callees", callees(f));
			overlayFunctions.add(info);
			writeText("decompile_" + f.getName() + ".c", "/* " + decInfo + " */\n" + code);
		}

		// Decompiler limitation snapshot: first processed caller before/after are in callerFunctions.

		Map<String, Object> sitesDoc = new LinkedHashMap<>();
		sitesDoc.put("sites", siteResults);
		sitesDoc.put("skipped_sites", skipped);
		writeJson("ghidra_bank_sites.json", sitesDoc);
		Map<String, Object> functionsDoc = new LinkedHashMap<>();
		functionsDoc.put("overlay_functions", overlayFunctions);
		functionsDoc.put("caller_functions", callerFunctions);
		writeJson("ghidra_bank_functions.json", functionsDoc);
		Map<String, Object> summaryDoc = new LinkedHashMap<>();
		summaryDoc.put("program_name", program.getName());
		summaryDoc.put("language_id", program.getLanguageID().toString());
		summaryDoc.put("compiler_spec", program.getCompilerSpec().getCompilerSpecID().toString());
		summaryDoc.put("overlay_count_created", overlaysCreated);
		summaryDoc.put("sites_total", rows.size());
		summaryDoc.put("sites_processed", processable.size());
		summaryDoc.put("sites_skipped", skipped.size());
		summaryDoc.put("disassembled_targets", disassembledCount);
		summaryDoc.put("functions_created", functionsCreated);
		summaryDoc.put("references_added", refsAdded);
		summaryDoc.put("overlay_function_count", overlayFunctions.size());
		summaryDoc.put("errors", errors);
		summaryDoc.put("notes", notes);
		writeJson("ghidra_bank_summary.json", summaryDoc);

		out("NesBankOverlayAnalysis done: overlaysCreated=" + overlaysCreated + " sitesProcessed=" + processable.size()
			+ " functionsCreated=" + functionsCreated + " refsAdded=" + refsAdded + " overlayFunctions=" + overlayFunctions.size()
			+ " errors=" + errors.size());
	}

	private Address addressFor(int bank, int cpu) {
		if (bank == 15) {
			// fixed bank lives in physical RAM space
			if (cpu < 0xC000 || cpu > 0xFFFF) return null;
			return ram.getAddress(cpu);
		}
		AddressSpace sp = program.getAddressFactory().getAddressSpace(String.format("bank%02d", bank));
		if (sp == null) return null;
		if (cpu < 0x8000 || cpu > 0xBFFF) return null;
		return sp.getAddress(cpu);
	}
}
