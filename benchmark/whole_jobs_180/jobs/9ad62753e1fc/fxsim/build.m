function mdl = build()
% Wind-tunnel pressure bridge payload: a discrete, stateless, fixed-step design at 0.0625 s.
%   Balance = round(6*(Left-Right))                     9-bit signed, value = q/16 kPa   (3/8*(L-R) kPa)
%   Line    = round(128 + 4*(Left+Right))               8-bit unsigned, value = q/32 kPa (4+(L+R)/8 kPa)
%   BalBits = 9, LineBits = 8 (4-bit unsigned readback)
% Packet: 2*9 + 8 + 4 = 30 bits per tick (<= 31).
% Returns the name of the loaded model. Nothing is saved to a file and no stimulus is included.

mdl = 'wind_bridge_payload';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0625', 'StartTime', '0');

T = '0.0625';
% root inports
add_block('simulink/Sources/In1', [mdl '/Left'], 'Port', '1', 'Interpolate', 'off', ...
    'OutDataTypeStr', 'fixdt(1,11,6)', 'PortDimensions', '1', 'SampleTime', T);
add_block('simulink/Sources/In1', [mdl '/Right'], 'Port', '2', 'Interpolate', 'off', ...
    'OutDataTypeStr', 'fixdt(1,11,6)', 'PortDimensions', '1', 'SampleTime', T);

% Balance path
add_block('simulink/Math Operations/Sum', [mdl '/difLR'], ...
    'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,14,6)', 'OutDataTypeStr', 'fixdt(1,14,6)');
add_block('simulink/Math Operations/Gain', [mdl '/balGain'], ...
    'Gain', '6', 'ParamDataTypeStr', 'fixdt(1,8,0)', 'OutDataTypeStr', 'fixdt(1,16,6)');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/balQ'], ...
    'OutDataTypeStr', 'fixdt(1,13,0)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');

% Line path
add_block('simulink/Math Operations/Sum', [mdl '/sumLR'], ...
    'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,14,6)', 'OutDataTypeStr', 'fixdt(1,14,6)');
add_block('simulink/Math Operations/Gain', [mdl '/lineGain'], ...
    'Gain', '4', 'ParamDataTypeStr', 'fixdt(1,8,0)', 'OutDataTypeStr', 'fixdt(1,16,6)');
add_block('simulink/Sources/Constant', [mdl '/lineOffset'], ...
    'Value', '128', 'OutDataTypeStr', 'fixdt(1,16,6)');
add_block('simulink/Math Operations/Sum', [mdl '/lineSum'], ...
    'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,16,6)', 'OutDataTypeStr', 'fixdt(1,16,6)');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/lineQ'], ...
    'OutDataTypeStr', 'fixdt(0,13,0)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');

% readback widths: constants given their own sample time so they are logged at every tick
add_block('simulink/Sources/Constant', [mdl '/balBitsConst'], ...
    'Value', '9', 'OutDataTypeStr', 'fixdt(0,4,0)', 'SampleTime', T);
add_block('simulink/Sources/Constant', [mdl '/lineBitsConst'], ...
    'Value', '8', 'OutDataTypeStr', 'fixdt(0,4,0)', 'SampleTime', T);

% root outports
add_block('simulink/Sinks/Out1', [mdl '/Balance'], 'Port', '1', 'OutDataTypeStr', 'fixdt(1,13,0)');
add_block('simulink/Sinks/Out1', [mdl '/Line'], 'Port', '2', 'OutDataTypeStr', 'fixdt(0,13,0)');
add_block('simulink/Sinks/Out1', [mdl '/BalBits'], 'Port', '3', 'OutDataTypeStr', 'fixdt(0,4,0)');
add_block('simulink/Sinks/Out1', [mdl '/LineBits'], 'Port', '4', 'OutDataTypeStr', 'fixdt(0,4,0)');

% wiring
add_line(mdl, 'Left/1', 'difLR/1');
add_line(mdl, 'Right/1', 'difLR/2');
add_line(mdl, 'difLR/1', 'balGain/1');
add_line(mdl, 'balGain/1', 'balQ/1');
add_line(mdl, 'balQ/1', 'Balance/1');

add_line(mdl, 'Left/1', 'sumLR/1');
add_line(mdl, 'Right/1', 'sumLR/2');
add_line(mdl, 'sumLR/1', 'lineGain/1');
add_line(mdl, 'lineGain/1', 'lineSum/1');
add_line(mdl, 'lineOffset/1', 'lineSum/2');
add_line(mdl, 'lineSum/1', 'lineQ/1');
add_line(mdl, 'lineQ/1', 'Line/1');

add_line(mdl, 'balBitsConst/1', 'BalBits/1');
add_line(mdl, 'lineBitsConst/1', 'LineBits/1');
end
