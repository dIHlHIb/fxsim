function name = build()
% Slide gauge split: Sensor (fixdt(1,17,12), V) -> calibrated c = 0.75*Sensor - 0.25 mm.
% Coarse: c floored to 2^-4 mm grid, 8-bit signed word with 4 integer bits, saturated.
% Fine:   residual c - Coarse rounded to nearest (ties toward +inf) on 2^-11 mm grid,
%         9-bit unsigned word, saturated.  ScaleBits = 8, FineBits = 9 (cost 17).
% Discrete fixed-step, period 0.125 s, no delays: each output is a pure function of the
% current sample.  Returns the name of the loaded model.
name = 'gauge_split';
if bdIsLoaded(name), close_system(name, 0); end
new_system(name);
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125', 'SolverMode', 'SingleTasking', 'StartTime', '0', ...
    'SimulationMode', 'normal', 'ReturnWorkspaceOutputs', 'on', ...
    'SaveOutput', 'on', 'OutputSaveName', 'yout', 'SaveFormat', 'Dataset', ...
    'SaveTime', 'off', 'SignalLogging', 'off', 'SignalInfNanChecking', 'none', ...
    'IntegerOverflowMsg', 'none', 'IntegerSaturationMsg', 'none', ...
    'ParameterPrecisionLossMsg', 'none', 'BlockReduction', 'off', ...
    'SaveState', 'off', 'SaveFinalState', 'off', 'LoadExternalInput', 'off', ...
    'LoadInitialState', 'off');

m = name;
% root inputs and outputs, in port order
add_block('simulink/Sources/In1', [m '/Sensor'], 'Interpolate', 'off', ...
    'OutDataTypeStr', 'fixdt(1,17,12)', 'PortDimensions', '1', 'SampleTime', '0.125');

% calibrated value, exact: 0.75 has 2 fraction bits, Sensor 12 -> 14 fraction bits
add_block('simulink/Math Operations/Gain', [m '/g_gain'], 'Gain', '0.75', ...
    'OutDataTypeStr', 'fixdt(1,20,14)', 'ParamDataTypeStr', 'fixdt(1,4,2)', ...
    'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Sources/Constant', [m '/c_bias'], ...
    'OutDataTypeStr', 'fixdt(1,20,14)', 'Value', '-0.25');
add_block('simulink/Math Operations/Sum', [m '/c_sum'], 'Inputs', '++', ...
    'AccumDataTypeStr', 'fixdt(1,20,14)', 'OutDataTypeStr', 'fixdt(1,20,14)', ...
    'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');

% Coarse: floor to 2^-4 grid, signed 8 bits with 4 integer bits, saturate
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/qc'], ...
    'OutDataTypeStr', 'fixdt(1,8,4)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/qc_back'], ...
    'OutDataTypeStr', 'fixdt(1,20,14)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');

% residual c - Coarse, exact and nonnegative
add_block('simulink/Math Operations/Sum', [m '/r_sum'], 'Inputs', '+-', ...
    'AccumDataTypeStr', 'fixdt(1,20,14)', 'OutDataTypeStr', 'fixdt(1,20,14)', ...
    'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');

% Fine: nearest on 2^-11 grid, ties toward +inf, unsigned 9 bits, saturate
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/qf'], ...
    'OutDataTypeStr', 'fixdt(0,9,11)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');

% widen exactly to the root port types
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/Coarse_w'], ...
    'OutDataTypeStr', 'fixdt(1,15,10)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Sinks/Out1', [m '/Coarse'], 'OutDataTypeStr', 'fixdt(1,15,10)');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/Fine_w'], ...
    'OutDataTypeStr', 'fixdt(0,14,13)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Sinks/Out1', [m '/Fine'], 'OutDataTypeStr', 'fixdt(0,14,13)');

% width indicators (constants)
add_block('simulink/Sources/Constant', [m '/cs'], 'OutDataTypeStr', 'fixdt(0,6,1)', 'Value', '8', 'SampleTime', '0.125');
add_block('simulink/Sources/Constant', [m '/cf'], 'OutDataTypeStr', 'fixdt(0,6,1)', 'Value', '9', 'SampleTime', '0.125');
add_block('simulink/Sinks/Out1', [m '/ScaleBits'], 'OutDataTypeStr', 'fixdt(0,6,1)');
add_block('simulink/Sinks/Out1', [m '/FineBits'], 'OutDataTypeStr', 'fixdt(0,6,1)');

% wiring
add_line(m, 'Sensor/1', 'g_gain/1');
add_line(m, 'g_gain/1', 'c_sum/1');
add_line(m, 'c_bias/1', 'c_sum/2');
add_line(m, 'c_sum/1', 'qc/1');
add_line(m, 'qc/1', 'qc_back/1');
add_line(m, 'c_sum/1', 'r_sum/1');
add_line(m, 'qc_back/1', 'r_sum/2');
add_line(m, 'r_sum/1', 'qf/1');
add_line(m, 'qc/1', 'Coarse_w/1');
add_line(m, 'Coarse_w/1', 'Coarse/1');
add_line(m, 'qf/1', 'Fine_w/1');
add_line(m, 'Fine_w/1', 'Fine/1');
add_line(m, 'cs/1', 'ScaleBits/1');
add_line(m, 'cf/1', 'FineBits/1');
end
