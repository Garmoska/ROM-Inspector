# T02 Handler Analysis

- **Handler 1** (`$929A`, bank1:$929A-$9362): 3 entries, kind `oscillating_object_h1`. 2-byte state [y,dir]; visibility margin 8; RNG-driven direction; 2x2 $D7DD draw; $F81A hazard overlap with meter add $32.
- **Handler 4** (`$9462`, bank1:$942F-$95AD): 22 entries, kind `wandering_object_h4`. 4-byte state [xlo,xhi,y,phase]; 8-direction vector table; x/y clamps; $D8D8 draw; meter add 1 hazard overlap.
- **Handler 7** (`$985F`, bank1:$985F-$9921): 7 entries, kind `falling_object_h7`. 1-byte state length; table [wx_lo,wx_hi,y_base,state_init,attr]; proximity window; $D7BF chain+cap draw; trigger sub $14/anim 9/meter add $61; ride branch anim 9.
- **Handler 11** (`$9DF6`, bank1:$9D5C-$9F10): 27 entries, kind `moving_object_h11`. 4-byte state [xlo,xhi,dir,timer]; table [xmin,xmax,y,attr,timer_limit,meter_add]; $D8D8/$D931 draw; $F81A hazard overlap; ROM inverted-order init clamp preserved.

Unmodeled T02 handlers remaining: 0.
