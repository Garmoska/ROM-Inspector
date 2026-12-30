# T02 Handler Semantics (v0.18.0)

- **Handler 1** `$929A` (bank1:$929A-$9362): 2-byte state [y,dir]; visibility margin 8; RNG-driven direction; 2x2 $D7DD draw; $F81A hazard overlap with meter add $32.
- **Handler 4** `$9462` (bank1:$942F-$95AD): 4-byte state [xlo,xhi,y,phase]; 8-direction vector table; x/y clamps; $D8D8 draw; meter add 1 hazard overlap.
- **Handler 7** `$985F` (bank1:$985F-$9921): 1-byte state length; table [wx_lo,wx_hi,y_base,state_init,attr]; proximity window; $D7BF chain+cap draw; trigger sub $14/anim 9/meter add $61; ride branch anim 9.
- **Handler 11** `$9DF6` (bank1:$9D5C-$9F10): 4-byte state [xlo,xhi,dir,timer]; table [xmin,xmax,y,attr,timer_limit,meter_add]; $D8D8/$D931 draw; $F81A hazard overlap; ROM inverted-order init clamp preserved.





All 59 previously unmodeled T02 entries were replaced; 0 unmodeled remain.


Handler 7 is differential-validated against MesenCE controlled-entry capture


(`evidence/differential_comparison.json`): post-trigger ticks 553--640 match exact on


room/world_x/screen_y/anim/state_04ED/mode/meter/display/timer (88/88).


