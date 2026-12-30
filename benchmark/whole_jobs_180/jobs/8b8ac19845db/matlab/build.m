function mdl = build()
% Focus slide encoder: dial (fixdt(1,13,6), V, 0..24) -> travel (mm) on a
% signed 8-bit field (I=4, F=4), plus travelBits = 8.
%
% Exact chain (all intermediate values are dyadic rationals, exact in double):
%   v      = dial value                     (1/64 V grid)
%   t      = 0.375*(v - 4.5)                (ideal travel, mm)
%   tc     = min(max(t,-4),4)               (mechanical stroke clip)
%   code   = floor(16*tc + 1/2)             (nearest field code, ties to +inf)
%   travel = code/16                        (decoded field value, mm)
% Field W=8, I=4 -> scale 2^-4; codes within [-64,64] after the stroke clip,
% so no further saturation is needed. Max error 1/32 mm = 32/1024 (limit).
% Payload: 3 copies x 8 bits = 24 <= 27 bits per tick.

mdl = 'focus_slide_encoder';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125', 'StopTime', '1');

Ts = '0.125';

% Root inport
add_block('simulink/Sources/In1', [mdl '/dial'], 'Position', [30 60 60 74]);
set_param([mdl '/dial'], 'OutDataTypeStr', 'fixdt(1,13,6)', ...
    'SampleTime', Ts, 'PortDimensions', '1');

add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/toDouble'], ...
    'Position', [100 55 150 80]);
set_param([mdl '/toDouble'], 'OutDataTypeStr', 'double');

add_block('simulink/Math Operations/Bias', [mdl '/offset'], 'Position', [190 55 240 80]);
set_param([mdl '/offset'], 'Bias', '-4.5');

add_block('simulink/Math Operations/Gain', [mdl '/slope'], 'Position', [280 55 330 80]);
set_param([mdl '/slope'], 'Gain', '0.375');

add_block('simulink/Discontinuities/Saturation', [mdl '/stroke'], 'Position', [370 50 420 85]);
set_param([mdl '/stroke'], 'UpperLimit', '4', 'LowerLimit', '-4');

add_block('simulink/Math Operations/Gain', [mdl '/toCode'], 'Position', [460 55 510 80]);
set_param([mdl '/toCode'], 'Gain', '16');

add_block('simulink/Math Operations/Bias', [mdl '/half'], 'Position', [550 55 600 80]);
set_param([mdl '/half'], 'Bias', '0.5');

add_block('simulink/Math Operations/Rounding Function', [mdl '/floor'], ...
    'Position', [640 55 690 80]);
set_param([mdl '/floor'], 'Operator', 'floor');

add_block('simulink/Math Operations/Gain', [mdl '/toMm'], 'Position', [730 55 780 80]);
set_param([mdl '/toMm'], 'Gain', '1/16');

% exact cast of the decoded field value onto the travel port type
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/toTravelType'], ...
    'Position', [800 55 850 80]);
set_param([mdl '/toTravelType'], 'OutDataTypeStr', 'fixdt(1,18,10)');

% Root outport: travel
add_block('simulink/Sinks/Out1', [mdl '/travel'], 'Position', [890 55 920 71]);
set_param([mdl '/travel'], 'OutDataTypeStr', 'fixdt(1,18,10)', ...
    'SampleTime', Ts, 'PortDimensions', '1');

% travelBits: constant 8 on fixdt(0,7,1)
add_block('simulink/Sources/Constant', [mdl '/bitsConst'], 'Position', [100 150 150 175]);
set_param([mdl '/bitsConst'], 'Value', '8', 'OutDataTypeStr', 'fixdt(0,7,1)', ...
    'SampleTime', Ts, 'VectorParams1D', 'off');

add_block('simulink/Sinks/Out1', [mdl '/travelBits'], 'Position', [890 145 920 161]);
set_param([mdl '/travelBits'], 'OutDataTypeStr', 'fixdt(0,7,1)', ...
    'SampleTime', Ts, 'PortDimensions', '1');

chain = {'dial','toDouble','offset','slope','stroke','toCode','half','floor','toMm','toTravelType','travel'};
for k = 1:numel(chain)-1
    add_line(mdl, [chain{k} '/1'], [chain{k+1} '/1'], 'autorouting', 'on');
end
add_line(mdl, 'bitsConst/1', 'travelBits/1', 'autorouting', 'on');
end
