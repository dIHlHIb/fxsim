function name = build()
% Bridge heave and twist split, built as a discrete fixed-point Simulink model.
%   Left, Right : fixdt(1,13,8) mm, period 0.03125 s
%   Level       : (L_k + L_k-1 + R_k + R_k-1)/4, recorded as fixdt(1,9,5) (4 integer bits), widened to fixdt(1,16,10)
%   Kick        : (D_k - D_k-1)/2 with D = Left - Right, recorded as fixdt(1,11,6) (5 integer bits), widened to fixdt(1,16,10)
%   LevelBits   : 9  (fixdt(0,6,1) constant)
%   KickBits    : 11 (fixdt(0,6,1) constant)
% Each record rounds to nearest (ties toward +inf) and saturates; the exact targets are formed without rounding.
% The model contains no stimulus: the checker drives the root Inports.
name = 'bridge_split';
T = '0.03125';
if bdIsLoaded(name), close_system(name, 0); end
load_system('simulink');
new_system(name);
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', T, ...
    'SolverMode', 'SingleTasking', 'StartTime', '0', ...
    'SimulationMode', 'normal', 'ReturnWorkspaceOutputs', 'on', 'SignalInfNanChecking', 'none', ...
    'IntegerOverflowMsg', 'none', 'IntegerSaturationMsg', 'none', 'ParameterOverflowMsg', 'error', ...
    'ParameterPrecisionLossMsg', 'none', 'BlockReduction', 'off', 'ProdHWDeviceType', 'Intel->x86-64 (Windows64)', ...
    'SaveOutput', 'on', 'OutputSaveName', 'yout', 'SaveFormat', 'Dataset', 'SaveTime', 'off', ...
    'LimitDataPoints', 'off', 'Decimation', '1', 'SaveState', 'off', 'SaveFinalState', 'off', ...
    'SignalLogging', 'off', 'LoadExternalInput', 'off', 'LoadInitialState', 'off');

% root inports (in order)
add_block('simulink/Sources/In1', [name '/Left'], 'Interpolate', 'off', ...
    'OutDataTypeStr', 'fixdt(1,13,8)', 'PortDimensions', '1', 'SampleTime', T);
add_block('simulink/Sources/In1', [name '/Right'], 'Interpolate', 'off', ...
    'OutDataTypeStr', 'fixdt(1,13,8)', 'PortDimensions', '1', 'SampleTime', T);

% exact sums of the readings
add_block('simulink/Math Operations/Sum', [name '/S'], 'Inputs', '++', ...
    'AccumDataTypeStr', 'fixdt(1,15,8)', 'OutDataTypeStr', 'fixdt(1,15,8)');
add_block('simulink/Math Operations/Sum', [name '/D'], 'Inputs', '+-', ...
    'AccumDataTypeStr', 'fixdt(1,15,8)', 'OutDataTypeStr', 'fixdt(1,15,8)');
add_block('simulink/Discrete/Unit Delay', [name '/S_was'], 'InitialCondition', '0');
add_block('simulink/Discrete/Unit Delay', [name '/D_was'], 'InitialCondition', '0');

% exact Level and Kick targets
add_block('simulink/Math Operations/Sum', [name '/Ssum'], 'Inputs', '++', ...
    'AccumDataTypeStr', 'fixdt(1,16,8)', 'OutDataTypeStr', 'fixdt(1,16,8)');
add_block('simulink/Math Operations/Gain', [name '/LevelExact'], 'Gain', '0.25', ...
    'OutDataTypeStr', 'fixdt(1,16,10)', 'ParamDataTypeStr', 'fixdt(1,8,4)', ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Sum', [name '/Ddiff'], 'Inputs', '+-', ...
    'AccumDataTypeStr', 'fixdt(1,16,8)', 'OutDataTypeStr', 'fixdt(1,16,8)');
add_block('simulink/Math Operations/Gain', [name '/KickExact'], 'Gain', '0.5', ...
    'OutDataTypeStr', 'fixdt(1,16,9)', 'ParamDataTypeStr', 'fixdt(1,8,4)', ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');

% records: round to nearest (ties toward +inf), saturate, then widen exactly
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/LevelField'], ...
    'OutDataTypeStr', 'fixdt(1,9,5)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/KickField'], ...
    'OutDataTypeStr', 'fixdt(1,11,6)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/LevelWide'], ...
    'OutDataTypeStr', 'fixdt(1,16,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/KickWide'], ...
    'OutDataTypeStr', 'fixdt(1,16,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');

% width indicators
add_block('simulink/Sources/Constant', [name '/LevelBitsC'], 'Value', '9', 'OutDataTypeStr', 'fixdt(0,6,1)');
add_block('simulink/Sources/Constant', [name '/KickBitsC'], 'Value', '11', 'OutDataTypeStr', 'fixdt(0,6,1)');

% root outports (in order)
add_block('simulink/Sinks/Out1', [name '/Level']);
add_block('simulink/Sinks/Out1', [name '/Kick']);
add_block('simulink/Sinks/Out1', [name '/LevelBits']);
add_block('simulink/Sinks/Out1', [name '/KickBits']);

% wiring
add_line(name, 'Left/1', 'S/1');
add_line(name, 'Right/1', 'S/2');
add_line(name, 'Left/1', 'D/1');
add_line(name, 'Right/1', 'D/2');
add_line(name, 'S/1', 'S_was/1');
add_line(name, 'D/1', 'D_was/1');
add_line(name, 'S/1', 'Ssum/1');
add_line(name, 'S_was/1', 'Ssum/2');
add_line(name, 'Ssum/1', 'LevelExact/1');
add_line(name, 'D/1', 'Ddiff/1');
add_line(name, 'D_was/1', 'Ddiff/2');
add_line(name, 'Ddiff/1', 'KickExact/1');
add_line(name, 'LevelExact/1', 'LevelField/1');
add_line(name, 'KickExact/1', 'KickField/1');
add_line(name, 'LevelField/1', 'LevelWide/1');
add_line(name, 'KickField/1', 'KickWide/1');
add_line(name, 'LevelWide/1', 'Level/1');
add_line(name, 'KickWide/1', 'Kick/1');
add_line(name, 'LevelBitsC/1', 'LevelBits/1');
add_line(name, 'KickBitsC/1', 'KickBits/1');
end
