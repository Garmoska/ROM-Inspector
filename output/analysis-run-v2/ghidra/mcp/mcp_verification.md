# Ghidra MCP verification — bank-aware project (Phase 2)

Project: `output/analysis-run-v2/ghidra/projects/ROMInspectorBankAware_6bc07e1f`
Program: `fantastic_adventures_of_dizzy_the_usa_al_prg_flat32k.bin`
Backend: existing GhidraMCP extension `HeadlessBackend`, served read-only on `127.0.0.1:8080` via
`analyzeHeadless.bat -process <program> -noanalysis -readOnly -postScript StartGhidraMcpBackend.java 8080 <stop_file>`.
No Ghidra or MCP configuration was modified.

Status: **verified_with_notes**

## Captured MCP responses (verbatim excerpts)

### `get_program_info`

```json
{"name":"fantastic_adventures_of_dizzy_the_usa_al_prg_flat32k.bin","project_path":"/fantastic_adventures_of_dizzy_the_usa_al_prg_flat32k.bin","executable_path":"/C:/Leonov/rom-inspector/output/analysis-run-v2/ghidra/extracted/fantastic_adventures_of_dizzy_the_usa_al_prg_flat32k.bin","executable_format":"Raw Binary","language_id":"6502:LE:16:default","compiler_spec":"default","processor":"6502","endian":"little","pointer_size":2,"image_base":"0000","min_address":"0000","max_address":"bank14::bfff","memory_size":279040,"function_count":278,"external_function_count":0,"entry_points":["fffa","fffc","fffe"],"md5":"5d97aeb58c192445de2f079d607e88ba","sha256":"a054bab5e0bd4e19de2ca390b8f48c227192d1e319cbdeec7329abc870f06d17"}
```

### `list_segments` (overlay blocks)

```text
ZERO_PAGE   0000-00ff              rw-  initialized=false
STACK       0100-01ff              rw-  initialized=false
PRG_32K     8000-ffff              rwx  initialized=true
bank00      bank00::8000-bank00::bfff  r--  initialized=true
...
bank14      bank14::8000-bank14::bfff  r--  initialized=true
```

18 blocks total: 3 default + 15 overlay spaces created by `NesBankOverlayAnalysis.java`.

### `read_memory("bank11:bbb6", 32)`

```json
{"address":"bank11::bbb6","length":32,"hex":"a2 20 bd 98 bc 95 00 e8 d0 f8 8e 00 20 8e 01 20 20 a3 bc 84 13 a5 16 29 bf c9 bf d0 0c a9 0f 85","ascii":". .......... ..  ......)........","gaps":[]}
```

Bank-relative offset `0x3BB6` = PRG offset `0x2FBB6` = file offset `0x02FBC6`; matches runtime opcode bytes `A220` at
bank 11 `$BBB6` (see `traces/cross_bank_runtime_evidence.json`).

### `get_function_by_address("bank11:bbb6")`

```json
{"name":"bank11_FUN_bbb6","address":"bank11::bbb6","signature":"undefined bank11_FUN_bbb6(void)","namespace":"Global","body_start":"bank11::bbb6","body_end":"bank11::bbf8","body_size":67,"calling_convention":"unknown","is_thunk":false,"is_external":false}
```

Note: the driver export (`ghidra/export/ghidra_bank_functions.json`, `ghidra_bank_sites.json`) recorded
`bank11::bbb6`–`bank11::bddc`, 206 bytes at script end; the MCP view of the saved project reports 67 bytes
(`$BBB6`–`$BBF8`). The function exists, is named, and is in the `bank11` overlay space in both views.

### `decompile_function_by_address("bank11:bbb6")` (excerpt)

```c
void bank11_FUN_bbb6(byte param_1)
{
  ...
  DAT_2000 = 0x20;
  do {
    *(code *)(ushort)DAT_2000 = FUN_bank11__bc96[DAT_2000 + 2];
    DAT_2000 = DAT_2000 + 1;
  } while (DAT_2000 != 0);
  ...
  FUN_bank11__bca3();
  ...
  if (DAT_0013 != 0) {
    if ((DAT_0013 & 0xc) == 0) {
      FUN_bank11__bd52();
      return;
    }
    ...
  }
}
```

`truncated=false`. Decompilation succeeds on the overlay function and uses bank-local labels.

### `read_memory("bank12:b500", 16)`

```json
{"address":"bank12::b500","length":16,"hex":"a2 00 8e 00 20 8e 01 20 a0 97 ad fe 07 29 3f c9","ascii":".... .. .....)?.","gaps":[]}
```

### `get_function_by_address("bank12:b500")`

```json
{"name":"bank12_FUN_b500","address":"bank12::b500","signature":"undefined bank12_FUN_b500(void)","namespace":"Global","body_start":"bank12::b500","body_end":"bank12::b679","body_size":378,"calling_convention":"unknown","is_thunk":false,"is_external":false}
```

Body size 378 matches the driver export.

### `read_memory("bank08:92b2", 16)`

```json
{"address":"bank08::92b2","length":16,"hex":"ae 02 20 10 fb a9 01 20 45 fa a9 07 20 1c de a9","ascii":".. .... E... ...","gaps":[]}
```

`AE 02 20` = `LDX $2002`; `10 FB` = `BPL -5`; matches runtime opcode bytes `AE0220` / `10FB` at bank 8 `$92B2`.

### `get_function_by_address("bank08:92aa")`

```json
{"name":"bank08_FUN_92aa","address":"bank08::92aa","signature":"undefined bank08_FUN_92aa(void)","namespace":"Global","body_start":"bank08::92aa","body_end":"bank08::93a1","body_size":248,"calling_convention":"unknown","is_thunk":false,"is_external":false}
```

### Cross-bank references at `$EE73`, `$EE7B`

`get_xrefs_from("ee73")`:

```json
{"items":[{"to":"bbb6","type":"UNCONDITIONAL_CALL","to_function":{"name":"FUN_bbb6","address":"bbb6"},"to_label":"FUN_bbb6"},{"to":"bank11::bbb6","type":"UNCONDITIONAL_CALL","to_function":{"name":"bank11_FUN_bbb6","address":"bank11::bbb6"},"to_label":"bank11_FUN_bbb6"}],"total":2,"has_more":false}
```

`get_xrefs_to("bank11:bbb6")`:

```json
{"items":[{"to":"bbb6","type":"UNCONDITIONAL_CALL","to_function":{"name":"FUN_bbb6","address":"bbb6"},"to_label":"FUN_bbb6"},{"to":"bank11::bbb6","type":"UNCONDITIONAL_CALL","to_function":{"name":"bank11_FUN_bbb6","address":"bank11::bbb6"},"to_label":"bank11_FUN_bbb6"}],"total":2,"has_more":false}
```

`get_xrefs_from("ee7b")`:

```json
{"items":[{"to":"b500","type":"UNCONDITIONAL_CALL","to_function":{"name":"FUN_b500","address":"b500"},"to_label":"FUN_b500"},{"to":"bank12::b500","type":"UNCONDITIONAL_CALL","to_function":{"name":"bank12_FUN_b500","address":"bank12::b500"},"to_label":"bank12_FUN_b500"}],"total":2,"has_more":false}
```

`get_xrefs_to("bank12:b500")` returned only the default reference:

```json
{"items":[{"from":"ee7b","type":"UNCONDITIONAL_CALL","from_function":{"name":"FUN_ee69","address":"ee69"}}],"total":1,"has_more":false}
```

The explicit overlay reference `bank12::b500` is nevertheless returned by `get_xrefs_from("ee7b")` and by the call
graph below; this is recorded as an MCP response-view difference.

### `get_function_calls("ee69", direction="callees", limit=100)`

41 callee entries (default + explicit overlay references), including overlay targets:

```text
bank11::bbb6 (bank11_FUN_bbb6), bank12::b500 (bank12_FUN_b500), bank08::92aa (bank08_FUN_92aa),
bank08::93a2 (bank08_FUN_93a2), bank09::ba89 (bank09_FUN_ba89), bank13::b31f (bank13_FUN_b31f),
bank01::8650 (bank01_FUN_8650), bank00::8001 (bank00_FUN_8001), bank00::874f (bank00_FUN_874f),
bank12::9edb (bank12_FUN_9edb), bank11::a127 (bank11_FUN_a127)
```

### `list_functions(filter="bank11", limit=100)`

48 functions in the `bank11` overlay space: driver-named `bank11_FUN_a127` and `bank11_FUN_bbb6` plus 46 Ghidra
default-named `FUN_bank11__*` functions. The driver export records the 14 explicitly created overlay functions; the
saved project also contains auto-named functions in overlay spaces.

## Shutdown

The stop file `ghidra/mcp_backend.stop` was written; the script printed `GHIDRA_MCP_BACKEND_STOPPING`. The Java
process (PID 32720) was then terminated with `Stop-Process` and TCP port 8080 was confirmed closed.
