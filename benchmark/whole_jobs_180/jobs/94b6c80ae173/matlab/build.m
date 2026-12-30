function mdl = build()
% Builds the bow / flutter transmitter model and returns its name.
% Bow target   = C/4 + C(-1)/2 + C(-2)/4,  C = (L+R)/2
% Flutter tgt  = D/4 - D(-2)/4,            D = L-R
% Each target is multiplied by 2^(w-4), rounded half-up (floor(x+0.5)),
% saturated to the w-bit signed range, and sent as an integer code.
mdl = 'bowFlutterDesign';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
Ts = 0.03125;
TsS = num2str(Ts);
bowBits = 9;      % bow word width (6..12), error bound 1/64 needs >= 9
flutterBits = 8;  % flutter word width (6..12), error bound 1/32 needs >= 8

new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', TsS, 'StopTime', '1');

% ---- root inputs / outputs --------------------------------------------
inE = addb(mdl, 'simulink/Sources/In1', 'edges', [30 100 60 114], ...
    'Port', '1', 'PortDimensions', '[2]', 'OutDataTypeStr', 'fixdt(1,13,7)', ...
    'SampleTime', TsS);
toD = addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'edgesToDouble', ...
    [100 100 140 114], 'OutDataTypeStr', 'double');
dmx = addb(mdl, 'simulink/Signal Routing/Demux', 'split', [170 95 175 125], ...
    'Outputs', '2');
wire(mdl, inE, 1, toD, 1);
wire(mdl, toD, 1, dmx, 1);

% ---- centre C and difference D ----------------------------------------
sumC = addb(mdl, 'simulink/Math Operations/Sum', 'sumLR', [210 60 230 90], ...
    'Inputs', '++');
gC = addb(mdl, 'simulink/Math Operations/Gain', 'halfC', [250 60 280 90], ...
    'Gain', '0.5');
sumD = addb(mdl, 'simulink/Math Operations/Sum', 'sumLmR', [210 150 230 180], ...
    'Inputs', '+-');
wire(mdl, dmx, 1, sumC, 1);
wire(mdl, dmx, 2, sumC, 2);
wire(mdl, sumC, 1, gC, 1);
wire(mdl, dmx, 1, sumD, 1);
wire(mdl, dmx, 2, sumD, 2);

% ---- bow path ----------------------------------------------------------
uC1 = addb(mdl, 'simulink/Discrete/Unit Delay', 'C_z1', [300 20 330 50], ...
    'InitialCondition', '0', 'SampleTime', TsS);
uC2 = addb(mdl, 'simulink/Discrete/Unit Delay', 'C_z2', [300 80 330 110], ...
    'InitialCondition', '0', 'SampleTime', TsS);
wire(mdl, gC, 1, uC1, 1);
wire(mdl, uC1, 1, uC2, 1);
gB0 = addb(mdl, 'simulink/Math Operations/Gain', 'bowW0', [300 -10 330 10], ...
    'Gain', '0.25');
gB1 = addb(mdl, 'simulink/Math Operations/Gain', 'bowW1', [370 20 400 50], ...
    'Gain', '0.5');
gB2 = addb(mdl, 'simulink/Math Operations/Gain', 'bowW2', [370 80 400 110], ...
    'Gain', '0.25');
sumB = addb(mdl, 'simulink/Math Operations/Sum', 'bowSum', [430 40 450 90], ...
    'Inputs', '+++');
wire(mdl, gC, 1, gB0, 1);
wire(mdl, uC1, 1, gB1, 1);
wire(mdl, uC2, 1, gB2, 1);
wire(mdl, gB0, 1, sumB, 1);
wire(mdl, gB1, 1, sumB, 2);
wire(mdl, gB2, 1, sumB, 3);
qB = quantChain(mdl, 'bow', sumB, bowBits, [480 50], TsS);

% ---- flutter path ------------------------------------------------------
uD2 = addb(mdl, 'simulink/Discrete/Unit Delay', 'D_z1', [300 160 330 190], ...
    'InitialCondition', '0', 'SampleTime', TsS);
uD4 = addb(mdl, 'simulink/Discrete/Unit Delay', 'D_z2', [300 220 330 250], ...
    'InitialCondition', '0', 'SampleTime', TsS);
wire(mdl, sumD, 1, uD2, 1);
wire(mdl, uD2, 1, uD4, 1);
gF0 = addb(mdl, 'simulink/Math Operations/Gain', 'flutW0', [300 140 330 170], ...
    'Gain', '0.25');
gF2 = addb(mdl, 'simulink/Math Operations/Gain', 'flutW2', [370 220 400 250], ...
    'Gain', '0.25');
sumF = addb(mdl, 'simulink/Math Operations/Sum', 'flutSum', [430 170 450 210], ...
    'Inputs', '+-');
wire(mdl, sumD, 1, gF0, 1);
wire(mdl, uD4, 1, gF2, 1);
wire(mdl, gF0, 1, sumF, 1);
wire(mdl, gF2, 1, sumF, 2);
qF = quantChain(mdl, 'flutter', sumF, flutterBits, [480 180], TsS);

% ---- static width constants -------------------------------------------
cB = addb(mdl, 'simulink/Sources/Constant', 'bowBitsConst', [480 300 510 330], ...
    'Value', num2str(bowBits), 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', TsS);
cF = addb(mdl, 'simulink/Sources/Constant', 'flutterBitsConst', [480 360 510 390], ...
    'Value', num2str(flutterBits), 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', TsS);
oBB = addb(mdl, 'simulink/Sinks/Out1', 'bowBits', [560 300 590 314], ...
    'Port', '3', 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', TsS);
oFB = addb(mdl, 'simulink/Sinks/Out1', 'flutterBits', [560 360 590 374], ...
    'Port', '4', 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', TsS);
wire(mdl, cB, 1, oBB, 1);
wire(mdl, cF, 1, oFB, 1);

% ---- root outputs bow / flutter ----------------------------------------
oB = addb(mdl, 'simulink/Sinks/Out1', 'bow', [620 50 650 64], ...
    'Port', '1', 'OutDataTypeStr', 'fixdt(1,15,0)', 'SampleTime', TsS);
oF = addb(mdl, 'simulink/Sinks/Out1', 'flutter', [620 180 650 194], ...
    'Port', '2', 'OutDataTypeStr', 'fixdt(1,15,0)', 'SampleTime', TsS);
wire(mdl, qB, 1, oB, 1);
wire(mdl, qF, 1, oF, 1);
end

function out = quantChain(mdl, tag, src, w, pos, TsS)
% scale by 2^(w-4), round half up, saturate to w-bit signed, int code
x = pos(1); y = pos(2);
g = addb(mdl, 'simulink/Math Operations/Gain', [tag 'Scale'], [x y x+30 y+30], ...
    'Gain', num2str(2^(w-4)));
b = addb(mdl, 'simulink/Math Operations/Bias', [tag 'Half'], [x+50 y x+80 y+30], ...
    'Bias', '0.5');
f = addb(mdl, 'simulink/Math Operations/Rounding Function', [tag 'Floor'], ...
    [x+100 y x+130 y+30], 'Operator', 'floor');
s = addb(mdl, 'simulink/Discontinuities/Saturation', [tag 'Sat'], ...
    [x+150 y x+180 y+30], 'UpperLimit', num2str(2^(w-1)-1), ...
    'LowerLimit', num2str(-2^(w-1)));
c = addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', [tag 'Code'], ...
    [x+200 y x+230 y+30], 'OutDataTypeStr', 'fixdt(1,15,0)');
wire(mdl, src, 1, g, 1);
wire(mdl, g, 1, b, 1);
wire(mdl, b, 1, f, 1);
wire(mdl, f, 1, s, 1);
wire(mdl, s, 1, c, 1);
out = c;
end

function b = addb(mdl, lib, nm, pos, varargin)
b = [mdl '/' nm];
add_block(lib, b, 'Position', pos);
for k = 1:2:numel(varargin)
    set_param(b, varargin{k}, varargin{k+1});
end
end

function wire(mdl, src, sp, dst, dp)
n = numel(mdl) + 2;
add_line(mdl, [src(n:end) '/' num2str(sp)], [dst(n:end) '/' num2str(dp)], 'autorouting', 'on');
end
