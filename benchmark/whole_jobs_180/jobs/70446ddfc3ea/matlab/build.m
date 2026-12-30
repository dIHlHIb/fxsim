function name = build()
% Builds the vibration separation model in memory and returns its name.
% Layout: L = 13 (floor code, I=6), D = 12 (local codes, I=7), [L,D] = [13,12].
% Budget: L + 2D + 10 = 13 + 24 + 10 = 47 bits per frame.
name = 'vibration_split';
if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);
sys = name;
Ts = '0.015625';
set_param(sys, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts);


% ---- root inport: probe (2-vector, fixdt(1,11,6), mm/s) ----
inP = add_block('simulink/Sources/In1', [sys '/probe'], 'Port', '1', ...
    'PortDimensions', '[2]', 'OutDataTypeStr', 'fixdt(1,11,6)', 'SampleTime', Ts);
toD = add_block('simulink/Signal Attributes/Data Type Conversion', [sys '/probeD'], ...
    'OutDataTypeStr', 'double');
dm  = add_block('simulink/Signal Routing/Demux', [sys '/demux'], 'Outputs', '2');
toW = add_block('simulink/Math Operations/Gain', [sys '/toWords'], 'Gain', '64');
add_line(sys, 'probe/1', 'probeD/1');
add_line(sys, 'probeD/1', 'toWords/1');
add_line(sys, 'toWords/1', 'demux/1');   % stored words w = 64 * value in mm/s

% ---- stored-word sums and history (units: stored words of both probes) ----
sumS = add_block('simulink/Math Operations/Sum', [sys '/s'], 'Inputs', '++');
add_line(sys, 'demux/1', 's/1');
add_line(sys, 'demux/2', 's/2');
z1 = add_block('simulink/Discrete/Unit Delay', [sys '/z1'], ...
    'InitialCondition', '0', 'SampleTime', Ts);
z2 = add_block('simulink/Discrete/Unit Delay', [sys '/z2'], ...
    'InitialCondition', '0', 'SampleTime', Ts);
add_line(sys, 's/1', 'z1/1');
add_line(sys, 'z1/1', 'z2/1');
g2 = add_block('simulink/Math Operations/Gain', [sys '/g2'], 'Gain', '2');
add_line(sys, 'z1/1', 'g2/1');

% floor in 1/512 mm/s: F = s_n + 2 s_(n-1) + s_(n-2)
sF = add_block('simulink/Math Operations/Sum', [sys '/F'], 'Inputs', '+++');
add_line(sys, 's/1', 'F/1');
add_line(sys, 'g2/1', 'F/2');
add_line(sys, 'z2/1', 'F/3');

% ---- floor code: round(F * 2^(L-15)) = round(F/4), saturate to 13-bit range ----
gF = add_block('simulink/Math Operations/Gain', [sys '/floorScale'], 'Gain', '1/4');
bF = add_block('simulink/Math Operations/Bias', [sys '/floorHalf'], 'Bias', '0.5');
fF = add_block('simulink/Math Operations/Rounding Function', [sys '/floorRnd'], 'Operator', 'floor');
satF = add_block('simulink/Discontinuities/Saturation', [sys '/floorSat'], ...
    'UpperLimit', '4095', 'LowerLimit', '-4096');
cF = add_block('simulink/Signal Attributes/Data Type Conversion', [sys '/floorCnv'], ...
    'OutDataTypeStr', 'fixdt(1,15,0)');
add_line(sys, 'F/1', 'floorScale/1');
add_line(sys, 'floorScale/1', 'floorHalf/1');
add_line(sys, 'floorHalf/1', 'floorRnd/1');
add_line(sys, 'floorRnd/1', 'floorSat/1');
add_line(sys, 'floorSat/1', 'floorCnv/1');

% ---- local lanes: x_i = 8 w_i - F, code = round(x_i / 16) saturated to 12-bit range ----
for i = 1:2
    nm = sprintf('%d', i);
    g8 = add_block('simulink/Math Operations/Gain', [sys '/g8_' nm], 'Gain', '8');
    xs = add_block('simulink/Math Operations/Sum', [sys '/x_' nm], 'Inputs', '+-');
    gq = add_block('simulink/Math Operations/Gain', [sys '/locScale_' nm], 'Gain', '1/16');
    bq = add_block('simulink/Math Operations/Bias', [sys '/locHalf_' nm], 'Bias', '0.5');
    fq = add_block('simulink/Math Operations/Rounding Function', [sys '/locRnd_' nm], 'Operator', 'floor');
    sq = add_block('simulink/Discontinuities/Saturation', [sys '/locSat_' nm], ...
        'UpperLimit', '2047', 'LowerLimit', '-2048');
    cq = add_block('simulink/Signal Attributes/Data Type Conversion', [sys '/locCnv_' nm], ...
        'OutDataTypeStr', 'fixdt(1,15,0)');
    add_line(sys, ['demux/' nm], ['g8_' nm '/1']);
    add_line(sys, ['g8_' nm '/1'], ['x_' nm '/1']);
    add_line(sys, 'F/1', ['x_' nm '/2']);
    add_line(sys, ['x_' nm '/1'], ['locScale_' nm '/1']);
    add_line(sys, ['locScale_' nm '/1'], ['locHalf_' nm '/1']);
    add_line(sys, ['locHalf_' nm '/1'], ['locRnd_' nm '/1']);
    add_line(sys, ['locRnd_' nm '/1'], ['locSat_' nm '/1']);
    add_line(sys, ['locSat_' nm '/1'], ['locCnv_' nm '/1']);
end
mx = add_block('simulink/Signal Routing/Mux', [sys '/localMux'], 'Inputs', '2');
add_line(sys, 'locCnv_1/1', 'localMux/1');
add_line(sys, 'locCnv_2/1', 'localMux/2');

% ---- layout constant: [L; D] = [13; 12], fixdt(0,5,0) ----
lay = add_block('simulink/Sources/Constant', [sys '/layoutConst'], ...
    'Value', '[13;12]', 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', Ts);

% ---- root outports ----
o1 = add_block('simulink/Sinks/Out1', [sys '/floorCode'], 'Port', '1', ...
    'OutDataTypeStr', 'fixdt(1,15,0)');
o2 = add_block('simulink/Sinks/Out1', [sys '/localCode'], 'Port', '2', ...
    'OutDataTypeStr', 'fixdt(1,15,0)');
o3 = add_block('simulink/Sinks/Out1', [sys '/layout'], 'Port', '3', ...
    'OutDataTypeStr', 'fixdt(0,5,0)');
add_line(sys, 'floorCnv/1', 'floorCode/1');
add_line(sys, 'localMux/1', 'localCode/1');
add_line(sys, 'layoutConst/1', 'layout/1');

end
