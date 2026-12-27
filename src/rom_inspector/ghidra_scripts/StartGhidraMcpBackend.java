// Hosts the installed GhidraMCP Java backend (from the GhidraMCP extension) on a
// loopback port while this script keeps the analyzed program open headlessly.
// This lets the already-configured ghidra-mcp MCP bridge (127.0.0.1:8080) query
// the loaded program through the normal MCP tools without a GUI session.
//
// Usage: -process <program> -noanalysis -postScript StartGhidraMcpBackend.java <port> [stop_file]
// @category ROMInspector

import java.io.File;

import com.lauriewired.ghidramcp.headless.HeadlessBackend;

import ghidra.app.script.GhidraScript;

public class StartGhidraMcpBackend extends GhidraScript {

	@Override
	public void run() throws Exception {
		String[] args = getScriptArgs();
		int port = args.length > 0 ? Integer.parseInt(args[0]) : 8080;
		String stopFile = args.length > 1 ? args[1] : null;
		HeadlessBackend.start(currentProgram, port);
		println("GHIDRA_MCP_BACKEND_READY port=" + port + " program=" + currentProgram.getName()
			+ " language=" + currentProgram.getLanguageID());
		long deadline = System.currentTimeMillis() + 3_600_000L;
		while (System.currentTimeMillis() < deadline) {
			if (stopFile != null && new File(stopFile).exists()) {
				break;
			}
			Thread.sleep(500);
		}
		println("GHIDRA_MCP_BACKEND_STOPPING");
	}
}
