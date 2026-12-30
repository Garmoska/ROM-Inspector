# Room 0x10 Anomaly Analysis

{
  "aux_pointer_1": "$BD92",
  "aux_pointer_2": "$8001",
  "aux_pointer_2_interpretation": "$8001 is not a bank-1 room script stream pointer (streams live in $A004-$B9xx); treated as invalid/not a stream",
  "classification": "unreferenced_data_only_room_record_no_incoming_reference_no_gameplay_payload",
  "decision": "Not promoted to playable coverage; no artificial gameplay, exits or destinations invented; preserved as extracted static scene with unresolved aux_pointer_2 field.",
  "evidence": [
    "phase7:room_descriptor_inventory.json#room_headers[16,45]",
    "direct ROM bank2/bank3/bank1 byte comparison",
    "IR v0.18 scenes[16]",
    "world graph scan"
  ],
  "header_pointer": "$B919",
  "incoming_world_graph_refs": [],
  "raw_header_hex": "0800009db553c856c80392bdacbd2fb964b6018093ab",
  "room_id": 16,
  "scene_presence": {
    "inline_chr_refs": 0,
    "scripted_transitions": 0,
    "stream_entries": 0,
    "t02_handlers": 0,
    "t13_objects": 0
  },
  "schema": "rom-inspector-phase32-35-room0x10/1",
  "shared_with_0x2D": {
    "aux_pointer_1_equal": true,
    "description_pointer_equal": true,
    "descriptor_bytes_equal": false,
    "exit_list_pointers_equal": true,
    "map16_bytes_hex": "000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f202122232425262728292a2b2c2d2e2f",
    "map16_sha256": "4dbdc2b2b62cb00749785bc84202236dbc3777d74660611b8e58812f0cfde6c3",
    "map_bytes_equal": false,
    "note": "0x10 map payload is the identity block sequence 00..2F (48 bytes), not equal to 0x2D map bytes; shared pointers are aux_pointer_1, exit lists and description pointer. Palette/descriptor blocks differ.",
    "palette_block_equal": false,
    "width_blocks": {
      "0x10": 8,
      "0x2D": 60
    }
  },
  "special_entry_targets_forwarding_to_16": []
}
