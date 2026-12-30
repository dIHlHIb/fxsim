function mdl = build()
% Builds the flicker/light separation model in memory and returns its name.
% Level  = (x0 + 3x1 + 3x2 + x3)/8                 -> fixdt(1,11,7)  (11 bits)
% Flash  = x1 - Level_exact                         -> fixdt(1,10,5)  (10 bits)  total 21 bits/tick
% x0 = Light[k], x1 = Light[k-1], x2 = Light[k-2], x3 = Light[k-3].
% All internal arithmetic is double (exact: inputs are multiples of 1/64,
% so every intermediate is a multiple of 1/512). Rounding happens only at
% the output casts (nearest, saturating).

Ts = 0.00390625;   % 1/256 s
TsStr = '0.00390625';
mdl = 'light_flicker_separation';
if bdIsLoaded(mdl), close_system(mdl, 0); end
new_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', TsStr, 'StopTime', '10', ...
    'SaveOutput', 'on', 'SaveState', 'off', 'ReturnWorkspaceOutputs', 'on');

% ---- root ports ------------------------------------------------------
inL = addb('simulink/Sources/In1', mdl, 'Light', [30 60 60 74]);
set_param(inL, 'Port', '1', 'OutDataTypeStr', 'fixdt(1,10,6)', ...
    'SampleTime', TsStr, 'PortDimensions', '1', 'Interpolate', 'off');

% ---- input to double -------------------------------------------------
xd = addb('simulink/Signal Attributes/Data Type Conversion', mdl, 'LightDouble', [120 60 160 74]);
set_param(xd, 'OutDataTypeStr', 'double', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_line(mdl, [name(inL) '/1'], [name(xd) '/1']);

% ---- delay line (x1,x2,x3) -------------------------------------------
d1 = unitDelay(mdl, 'Delay1', [200 40 240 60], Ts);
d2 = unitDelay(mdl, 'Delay2', [200 100 240 120], Ts);
d3 = unitDelay(mdl, 'Delay3', [200 160 240 180], Ts);
add_line(mdl, [name(xd) '/1'], [name(d1) '/1']);
add_line(mdl, [name(d1) '/1'], [name(d2) '/1']);
add_line(mdl, [name(d2) '/1'], [name(d3) '/1']);

% ---- Level sum --------------------------------------------------------
g3a = addb('simulink/Math Operations/Gain', mdl, 'Gain3a', [290 35 330 55]);
set_param(g3a, 'Gain', '3');
g3b = addb('simulink/Math Operations/Gain', mdl, 'Gain3b', [290 95 330 115]);
set_param(g3b, 'Gain', '3');
add_line(mdl, [name(d1) '/1'], [name(g3a) '/1']);
add_line(mdl, [name(d2) '/1'], [name(g3b) '/1']);

sumL = addb('simulink/Math Operations/Add', mdl, 'SumLevel', [370 60 390 120]);
set_param(sumL, 'Inputs', '++++', 'IconShape', 'round');
add_line(mdl, [name(xd) '/1'], [name(sumL) '/1']);
add_line(mdl, [name(g3a) '/1'], [name(sumL) '/2']);
add_line(mdl, [name(g3b) '/1'], [name(sumL) '/3']);
add_line(mdl, [name(d3) '/1'], [name(sumL) '/4']);

g8 = addb('simulink/Math Operations/Gain', mdl, 'Div8', [420 75 460 95]);
set_param(g8, 'Gain', '1/8');
add_line(mdl, [name(sumL) '/1'], [name(g8) '/1']);   % exact Level target

% ---- Level output -----------------------------------------------------
cL = addb('simulink/Signal Attributes/Data Type Conversion', mdl, 'LevelCast', [500 70 560 100]);
set_param(cL, 'OutDataTypeStr', 'fixdt(1,11,7)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'on');
add_line(mdl, [name(g8) '/1'], [name(cL) '/1']);
outL = addb('simulink/Sinks/Out1', mdl, 'Level', [600 80 630 94]);
set_param(outL, 'Port', '1', 'SampleTime', TsStr);
add_line(mdl, [name(cL) '/1'], [name(outL) '/1']);

% ---- Flash = x1 - exact Level -----------------------------------------
sumF = addb('simulink/Math Operations/Add', mdl, 'SumFlash', [480 150 500 190]);
set_param(sumF, 'Inputs', '+-', 'IconShape', 'round');
add_line(mdl, [name(d1) '/1'], [name(sumF) '/1']);
add_line(mdl, [name(g8) '/1'], [name(sumF) '/2']);

cF = addb('simulink/Signal Attributes/Data Type Conversion', mdl, 'FlashCast', [540 150 600 180]);
set_param(cF, 'OutDataTypeStr', 'fixdt(1,10,5)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'on');
add_line(mdl, [name(sumF) '/1'], [name(cF) '/1']);
outF = addb('simulink/Sinks/Out1', mdl, 'Flash', [640 160 670 174]);
set_param(outF, 'Port', '2', 'SampleTime', TsStr);
add_line(mdl, [name(cF) '/1'], [name(outF) '/1']);

end

function h = addb(src, mdl, nm, pos)
h = add_block(src, [mdl '/' nm], 'Position', pos, 'MakeNameUnique', 'off');
end

function d = unitDelay(mdl, nm, pos, ~)
d = addb('simulink/Discrete/Unit Delay', mdl, nm, pos);
set_param(d, 'InitialCondition', '0', 'SampleTime', '0.00390625');
end

function n = name(h)
n = get_param(h, 'Name');
end
