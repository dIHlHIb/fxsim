function mdl = build()
% BUILD  Three-channel crop scanner record (Y, U, V) as a combinational
% discrete model. Returns the name of the loaded Simulink model.
%
% Internal arithmetic is exact: inputs are multiples of 1/32 mW, so all
% intermediate values are dyadic rationals representable in double.
% Scaled values: 16*Y = 4(R+2G+B), 8*U = 4(R-B), 8*V = 2(R+B-2G).
% Each channel is rounded to its own grid with floor(x + 1/2), which
% rounds exact halves toward +infinity (including negative ties).
%
% Grids: Y  -> 9-bit unsigned  fixdt(0,9,4)  (step 1/16)
%        U  -> 8-bit signed    fixdt(1,8,3)  (step 1/8)
%        V  -> 8-bit signed    fixdt(1,8,3)  (step 1/8)
% Bits:  [9 8 8]; 2*9 + 8 + 8 = 34 payload bits per pixel.
% Results are carried on the channels port as fixdt(1,14,7).

mdl = 'crop_scanner_record';
if bdIsLoaded(mdl)
    set_param(mdl, 'Dirty', 'off');
    close_system(mdl, 0);
end
new_system(mdl);
Ts = '0.00390625';
set_param(mdl, 'Solver', 'FixedStepDiscrete', 'FixedStep', Ts, ...
    'SolverMode', 'SingleTasking', 'StopTime', 'inf');

% ---- root ports ----
inL = addb(mdl, 'simulink/Sources/In1', 'light', [30 150 60 164]);
set_param(inL, 'OutDataTypeStr', 'fixdt(0,9,5)', 'PortDimensions', '3', ...
    'SampleTime', Ts);

% ---- input split and conversion to exact double ----
dm = addb(mdl, 'simulink/Signal Routing/Demux', 'Demux', [200 100 205 220]);
set_param(dm, 'Outputs', '3');
add_line(mdl, [pn(inL,'1')], [pn(dm,'1')]);
cR = addb(mdl, 'simulink/Commonly Used Blocks/Data Type Conversion', 'R_d', [260 60 320 90]);
cG = addb(mdl, 'simulink/Commonly Used Blocks/Data Type Conversion', 'G_d', [260 110 320 140]);
cB = addb(mdl, 'simulink/Commonly Used Blocks/Data Type Conversion', 'B_d', [260 160 320 190]);
for k = {cR,cG,cB}
    set_param(k{1}, 'OutDataTypeStr', 'double');
end
add_line(mdl, pn(dm,'1'), pn(cR,'1'));
add_line(mdl, pn(dm,'2'), pn(cG,'1'));
add_line(mdl, pn(dm,'3'), pn(cB,'1'));

% ---- Y = floor(4*(R+2G+B) + 1/2)/16 ----
g2 = addb(mdl, 'simulink/Math Operations/Gain', 'twoG', [360 110 400 140]);
set_param(g2, 'Gain', '2');
add_line(mdl, pn(cG,'1'), pn(g2,'1'));
sY = addb(mdl, 'simulink/Math Operations/Sum', 'sumY', [440 60 470 190]);
set_param(sY, 'Inputs', '+++');
add_line(mdl, pn(cR,'1'), pn(sY,'1'));
add_line(mdl, pn(g2,'1'), pn(sY,'2'));
add_line(mdl, pn(cB,'1'), pn(sY,'3'));
gY8 = addb(mdl, 'simulink/Math Operations/Gain', 'Y_div8', [500 60 540 90]);
set_param(gY8, 'Gain', '4');
bY = addb(mdl, 'simulink/Math Operations/Bias', 'Y_half', [560 60 600 90]);
set_param(bY, 'Bias', '0.5');
fY = addb(mdl, 'simulink/Math Operations/Rounding Function', 'Y_floor', [620 60 660 90]);
set_param(fY, 'Operator', 'floor');
gY16 = addb(mdl, 'simulink/Math Operations/Gain', 'Y_grid', [680 60 720 90]);
set_param(gY16, 'Gain', '1/16');
add_line(mdl, pn(sY,'1'), pn(gY8,'1'));
add_line(mdl, pn(gY8,'1'), pn(bY,'1'));
add_line(mdl, pn(bY,'1'), pn(fY,'1'));
add_line(mdl, pn(fY,'1'), pn(gY16,'1'));

% ---- U = floor(4*(R-B) + 1/2)/8 ----
sU = addb(mdl, 'simulink/Math Operations/Sum', 'sumU', [440 230 470 270]);
set_param(sU, 'Inputs', '+-');
add_line(mdl, pn(cR,'1'), pn(sU,'1'));
add_line(mdl, pn(cB,'1'), pn(sU,'2'));
gU8 = addb(mdl, 'simulink/Math Operations/Gain', 'U_div8', [500 230 540 260]);
set_param(gU8, 'Gain', '4');
bU = addb(mdl, 'simulink/Math Operations/Bias', 'U_half', [560 230 600 260]);
set_param(bU, 'Bias', '0.5');
fU = addb(mdl, 'simulink/Math Operations/Rounding Function', 'U_floor', [620 230 660 260]);
set_param(fU, 'Operator', 'floor');
gU = addb(mdl, 'simulink/Math Operations/Gain', 'U_grid', [680 230 720 260]);
set_param(gU, 'Gain', '1/8');
add_line(mdl, pn(sU,'1'), pn(gU8,'1'));
add_line(mdl, pn(gU8,'1'), pn(bU,'1'));
add_line(mdl, pn(bU,'1'), pn(fU,'1'));
add_line(mdl, pn(fU,'1'), pn(gU,'1'));

% ---- V = floor(2*(R+B-2G) + 1/2)/8 ----
sV = addb(mdl, 'simulink/Math Operations/Sum', 'sumV', [440 330 470 400]);
set_param(sV, 'Inputs', '++-');
add_line(mdl, pn(cR,'1'), pn(sV,'1'));
add_line(mdl, pn(cB,'1'), pn(sV,'2'));
add_line(mdl, pn(g2,'1'), pn(sV,'3'));
gV16 = addb(mdl, 'simulink/Math Operations/Gain', 'V_div16', [500 330 540 360]);
set_param(gV16, 'Gain', '2');
bV = addb(mdl, 'simulink/Math Operations/Bias', 'V_half', [560 330 600 360]);
set_param(bV, 'Bias', '0.5');
fV = addb(mdl, 'simulink/Math Operations/Rounding Function', 'V_floor', [620 330 660 360]);
set_param(fV, 'Operator', 'floor');
gV = addb(mdl, 'simulink/Math Operations/Gain', 'V_grid', [680 330 720 360]);
set_param(gV, 'Gain', '1/8');
add_line(mdl, pn(sV,'1'), pn(gV16,'1'));
add_line(mdl, pn(gV16,'1'), pn(bV,'1'));
add_line(mdl, pn(bV,'1'), pn(fV,'1'));
add_line(mdl, pn(fV,'1'), pn(gV,'1'));

% ---- channels output: Y, U, V on fixdt(1,14,7) ----
mx = addb(mdl, 'simulink/Signal Routing/Mux', 'Mux_ch', [770 150 775 290]);
set_param(mx, 'Inputs', '3');
add_line(mdl, pn(gY16,'1'), pn(mx,'1'));
add_line(mdl, pn(gU,'1'), pn(mx,'2'));
add_line(mdl, pn(gV,'1'), pn(mx,'3'));
cc = addb(mdl, 'simulink/Commonly Used Blocks/Data Type Conversion', 'ch_cast', [800 190 860 230]);
set_param(cc, 'OutDataTypeStr', 'fixdt(1,14,7)', 'RndMeth', 'Nearest', ...
    'DoSatur', 'off');
add_line(mdl, pn(mx,'1'), pn(cc,'1'));
outC = addb(mdl, 'simulink/Sinks/Out1', 'channels', [900 190 930 210]);
set_param(outC, 'OutDataTypeStr', 'fixdt(1,14,7)', 'PortDimensions', '3', ...
    'SampleTime', Ts);
add_line(mdl, pn(cc,'1'), pn(outC,'1'));

% ---- bits output: [9; 8; 8] ----
kb = addb(mdl, 'simulink/Sources/Constant', 'bits_const', [800 320 860 360]);
set_param(kb, 'Value', '[9;8;8]', 'OutDataTypeStr', 'fixdt(0,5,0)', ...
    'SampleTime', Ts);
outB = addb(mdl, 'simulink/Sinks/Out1', 'bits', [900 330 930 350]);
set_param(outB, 'OutDataTypeStr', 'fixdt(0,5,0)', 'PortDimensions', '3', ...
    'SampleTime', Ts);
add_line(mdl, pn(kb,'1'), pn(outB,'1'));

end

function p = addb(mdl, src, name, pos)
% add a library block at the root and return its full path
h = add_block(src, [mdl '/' name], 'Position', pos, 'MakeNameUnique', 'on');
p = getfullname(h);
end

function p = pn(path, port)
% block port string for add_line
p = [get_param(path, 'Name') '/' port];
end
