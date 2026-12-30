function mdl = build()
%BUILD Construct the wind-tunnel pressure payload model in memory and return its name.
%   Discrete, fixed step 0.0625 s, no delay. Nothing is written to disk.
%
%   Balance payload : signed, 9-bit word (I=5, k=9) -> q = round(6*(Left-Right)), value q*2^-4 kPa
%   Line payload    : unsigned, 9-bit word (I=3, k=9) -> q = round(256+8*(Left+Right)), value q*2^-6 kPa
%   BalBits = 9, LineBits = 9  (packet cost 2*9 + 9 + 4 = 31)

mdl = 'wt_pressure_payload';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
Ts = '0.0625';

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'StopTime', '10', 'SaveOutput', 'on', ...
    'SignalLogging', 'off', 'ReturnWorkspaceOutputs', 'off');

% ---- root inports -------------------------------------------------------
inNames = {'Left', 'Right'};
for i = 1:2
    p = [mdl '/' inNames{i}];
    add_block('simulink/Sources/In1', p, 'Position', [30, 40 + 90*(i-1), 60, 54 + 90*(i-1)]);
    set_param(p, 'OutDataTypeStr', 'fixdt(1,11,6)', 'PortDimensions', '1', ...
        'SampleTime', Ts, 'Port', num2str(i));
end

% ---- inputs to double (exact: values are dyadic multiples of 2^-6) -------
for i = 1:2
    c = [mdl '/ToDbl_' inNames{i}];
    add_block('simulink/Signal Attributes/Data Type Conversion', c, ...
        'Position', [110, 40 + 90*(i-1), 150, 70 + 90*(i-1)]);
    set_param(c, 'OutDataTypeStr', 'double', 'SampleTime', Ts);
    add_line(mdl, [inNames{i} '/1'], ['ToDbl_' inNames{i} '/1'], 'autorouting', 'on');
end

% ---- Balance = 6*(Left-Right) before rounding -----------------------------
add_block('simulink/Math Operations/Sum', [mdl '/Diff'], 'Position', [200, 60, 230, 100]);
set_param([mdl '/Diff'], 'Inputs', '+-', 'OutDataTypeStr', 'double', 'SampleTime', Ts);
add_line(mdl, 'ToDbl_Left/1', 'Diff/1', 'autorouting', 'on');
add_line(mdl, 'ToDbl_Right/1', 'Diff/2', 'autorouting', 'on');

add_block('simulink/Math Operations/Gain', [mdl '/BalGain'], 'Position', [260, 60, 300, 100]);
set_param([mdl '/BalGain'], 'Gain', '6', 'OutDataTypeStr', 'double', 'SampleTime', Ts);
add_line(mdl, 'Diff/1', 'BalGain/1', 'autorouting', 'on');

% Balance stored integer q = round(6*(Left-Right)); value q*2^-4 kPa; 13-bit container
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/BalOut'], ...
    'Position', [330, 60, 370, 100]);
set_param([mdl '/BalOut'], 'OutDataTypeStr', 'fixdt(1,13,0)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'on', 'SampleTime', Ts);
add_line(mdl, 'BalGain/1', 'BalOut/1', 'autorouting', 'on');

% ---- Line = 256 + 8*(Left+Right) ------------------------------------------
add_block('simulink/Math Operations/Sum', [mdl '/Sum'], 'Position', [200, 150, 230, 190]);
set_param([mdl '/Sum'], 'Inputs', '++', 'OutDataTypeStr', 'double', 'SampleTime', Ts);
add_line(mdl, 'ToDbl_Left/1', 'Sum/1', 'autorouting', 'on');
add_line(mdl, 'ToDbl_Right/1', 'Sum/2', 'autorouting', 'on');

add_block('simulink/Math Operations/Gain', [mdl '/LineGain'], 'Position', [260, 150, 300, 190]);
set_param([mdl '/LineGain'], 'Gain', '8', 'OutDataTypeStr', 'double', 'SampleTime', Ts);
add_line(mdl, 'Sum/1', 'LineGain/1', 'autorouting', 'on');

add_block('simulink/Math Operations/Bias', [mdl '/LineBias'], 'Position', [330, 150, 370, 190]);
set_param([mdl '/LineBias'], 'Bias', '256');
add_line(mdl, 'LineGain/1', 'LineBias/1', 'autorouting', 'on');

add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/LineOut'], ...
    'Position', [400, 150, 440, 190]);
set_param([mdl '/LineOut'], 'OutDataTypeStr', 'fixdt(0,13,0)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'on', 'SampleTime', Ts);
add_line(mdl, 'LineBias/1', 'LineOut/1', 'autorouting', 'on');

% ---- width readbacks ------------------------------------------------------
add_block('simulink/Sources/Constant', [mdl '/BalBitsConst'], 'Position', [400, 250, 440, 280]);
set_param([mdl '/BalBitsConst'], 'Value', '9', 'OutDataTypeStr', 'fixdt(0,4,0)', ...
    'SampleTime', Ts);
add_block('simulink/Sources/Constant', [mdl '/LineBitsConst'], 'Position', [400, 300, 440, 330]);
set_param([mdl '/LineBitsConst'], 'Value', '9', 'OutDataTypeStr', 'fixdt(0,4,0)', ...
    'SampleTime', Ts);

% ---- root outports --------------------------------------------------------
outSpecs = { ...
    'Balance', 'BalOut/1',        'fixdt(1,13,0)'; ...
    'Line',    'LineOut/1',       'fixdt(0,13,0)'; ...
    'BalBits', 'BalBitsConst/1',  'fixdt(0,4,0)'; ...
    'LineBits','LineBitsConst/1', 'fixdt(0,4,0)'};
for i = 1:size(outSpecs, 1)
    p = [mdl '/' outSpecs{i,1}];
    add_block('simulink/Sinks/Out1', p, 'Position', [500, 60 + 70*(i-1), 530, 74 + 70*(i-1)]);
    set_param(p, 'Port', num2str(i), 'OutDataTypeStr', outSpecs{i,3}, ...
        'PortDimensions', '1', 'SampleTime', Ts);
    src = outSpecs{i,2};
    add_line(mdl, src, [outSpecs{i,1} '/1'], 'autorouting', 'on');
end

end
