function name = build()
% BUILD  Builds the overhead-reader orientation model in memory and returns its name.
%
% Signal path (all combinational, so zero latency; every tick is independent):
%   motion -> double -> Demux -> x, y
%   x1 = mirror ~= 0 ? -x : x                      (exact: gain -1 in double)
%   quarter turn CCW by k = mount (0..3), index = k + 1:
%     horizontal candidates [x1, -y, -x1,  y]
%     vertical   candidates [ y, x1, -y, -x1]
%   each lane saturated to [-32, 31.96875] (after the exact negation, so -(-32)=32
%   is clipped to 31.96875), then converted to fixdt(1,11,5) (exact on the 1/32 grid).

name = 'orientation_design';
if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);

Ts = 0.0078125;
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', num2str(Ts));

% ---- root inports ----------------------------------------------------------
inM = addBlk(name, 'simulink/Sources/In1', 'motion', [30 40 60 54]);
set_param(inM, 'Port', '1', 'OutDataTypeStr', 'fixdt(1,11,5)', ...
    'PortDimensions', '2', 'SampleTime', num2str(Ts));
inK = addBlk(name, 'simulink/Sources/In1', 'mount', [30 150 60 164]);
set_param(inK, 'Port', '2', 'OutDataTypeStr', 'fixdt(0,2,0)', ...
    'PortDimensions', '1', 'SampleTime', num2str(Ts));
inF = addBlk(name, 'simulink/Sources/In1', 'mirror', [30 250 60 264]);
set_param(inF, 'Port', '3', 'OutDataTypeStr', 'fixdt(0,2,0)', ...
    'PortDimensions', '1', 'SampleTime', num2str(Ts));

% ---- inputs to double (exact) ---------------------------------------------
cM = addBlk(name, 'simulink/Signal Attributes/Data Type Conversion', 'motion_to_double', [100 40 140 60]);
set_param(cM, 'OutDataTypeStr', 'double');
cK = addBlk(name, 'simulink/Signal Attributes/Data Type Conversion', 'mount_to_double', [100 150 140 170]);
set_param(cK, 'OutDataTypeStr', 'double');
cF = addBlk(name, 'simulink/Signal Attributes/Data Type Conversion', 'mirror_to_double', [100 250 140 270]);
set_param(cF, 'OutDataTypeStr', 'double');

dm = addBlk(name, 'simulink/Signal Routing/Demux', 'Demux_xy', [180 40 185 80]);
set_param(dm, 'Outputs', '2');

% ---- mirror: x1 = mirror ? -x : x -------------------------------------------
gX = addBlk(name, 'simulink/Math Operations/Gain', 'neg_x', [240 20 280 50]);
set_param(gX, 'Gain', '-1');
swF = addBlk(name, 'simulink/Signal Routing/Switch', 'mirror_switch', [320 30 350 70]);
set_param(swF, 'Criteria', 'u2 ~= 0');

% ---- negations used by the quarter-turn selectors --------------------------
gY = addBlk(name, 'simulink/Math Operations/Gain', 'neg_y', [240 110 280 140]);
set_param(gY, 'Gain', '-1');
gX1 = addBlk(name, 'simulink/Math Operations/Gain', 'neg_x1', [400 20 440 50]);
set_param(gX1, 'Gain', '-1');

% ---- index = mount + 1 ----------------------------------------------------
bI = addBlk(name, 'simulink/Math Operations/Bias', 'index_plus1', [190 250 230 270]);
set_param(bI, 'Bias', '1');

% ---- quarter-turn selectors (port 1 = index, ports 2..5 = candidates) ------
msH = addBlk(name, 'simulink/Signal Routing/Multiport Switch', 'select_horizontal', [500 40 530 120]);
set_param(msH, 'Inputs', '4');
msV = addBlk(name, 'simulink/Signal Routing/Multiport Switch', 'select_vertical', [500 150 530 230]);
set_param(msV, 'Inputs', '4');

% ---- output saturation -----------------------------------------------------
satH = addBlk(name, 'simulink/Discontinuities/Saturation', 'sat_horizontal', [580 50 620 80]);
set_param(satH, 'UpperLimit', '31.96875', 'LowerLimit', '-32');
satV = addBlk(name, 'simulink/Discontinuities/Saturation', 'sat_vertical', [580 160 620 190]);
set_param(satV, 'UpperLimit', '31.96875', 'LowerLimit', '-32');

mx = addBlk(name, 'simulink/Signal Routing/Mux', 'Mux_out', [660 60 665 180]);
set_param(mx, 'Inputs', '2');
cO = addBlk(name, 'simulink/Signal Attributes/Data Type Conversion', 'out_to_fixdt', [700 100 740 140]);
set_param(cO, 'OutDataTypeStr', 'fixdt(1,11,5)');

outL = addBlk(name, 'simulink/Sinks/Out1', 'local', [800 105 830 125]);
set_param(outL, 'Port', '1', 'OutDataTypeStr', 'fixdt(1,11,5)', 'SampleTime', num2str(Ts));

% ---- wiring ----------------------------------------------------------------
L = @(s, d) add_line(name, s, d, 'autorouting', 'on');
L('motion/1', 'motion_to_double/1');
L('mount/1', 'mount_to_double/1');
L('mirror/1', 'mirror_to_double/1');
L('motion_to_double/1', 'Demux_xy/1');

% x path: x1 = mirror ? -x : x
L('Demux_xy/1', 'neg_x/1');
L('Demux_xy/1', 'mirror_switch/3');
L('neg_x/1', 'mirror_switch/1');
L('mirror_to_double/1', 'mirror_switch/2');

% y and negations
L('Demux_xy/2', 'neg_y/1');
L('mirror_switch/1', 'neg_x1/1');

% index
L('mount_to_double/1', 'index_plus1/1');

% horizontal selector: [x1, -y, -x1, y]
L('index_plus1/1', 'select_horizontal/1');
L('mirror_switch/1', 'select_horizontal/2');
L('neg_y/1', 'select_horizontal/3');
L('neg_x1/1', 'select_horizontal/4');
L('Demux_xy/2', 'select_horizontal/5');

% vertical selector: [y, x1, -y, -x1]
L('index_plus1/1', 'select_vertical/1');
L('Demux_xy/2', 'select_vertical/2');
L('mirror_switch/1', 'select_vertical/3');
L('neg_y/1', 'select_vertical/4');
L('neg_x1/1', 'select_vertical/5');

% saturation, mux, conversion, outport
L('select_horizontal/1', 'sat_horizontal/1');
L('select_vertical/1', 'sat_vertical/1');
L('sat_horizontal/1', 'Mux_out/1');
L('sat_vertical/1', 'Mux_out/2');
L('Mux_out/1', 'out_to_fixdt/1');
L('out_to_fixdt/1', 'local/1');
end

function b = addBlk(model, src, name, pos)
% Add a library block at position pos and name it.
b = [model '/' name];
add_block(src, b, 'Position', pos, 'MakeNameUnique', 'off');
end
