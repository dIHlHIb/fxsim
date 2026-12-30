function name = build()
%BUILD Build the loom pattern card encoder as a discrete Simulink model and return its name.
%  Root Inport: notch (fixdt(1,5,0), 0.25 s). Root Outports, in order:
%  dwell fixdt(0,13,6) ms, offset fixdt(1,12,6) mm, timeBits fixdt(0,6,0), shiftBits fixdt(0,6,0), all 0.25 s.
%  The model contains no stimulus; the caller feeds notch through the root Inport.
name = 'loom_pattern_encoder';
if bdIsLoaded(name), close_system(name, 0); end
new_system(name);
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.25', ...
    'SolverMode', 'SingleTasking', 'StartTime', '0', 'StopTime', '9.75', ...
    'SimulationMode', 'normal', 'ReturnWorkspaceOutputs', 'on', 'SignalInfNanChecking', 'none', ...
    'IntegerOverflowMsg', 'none', 'IntegerSaturationMsg', 'none', 'ParameterOverflowMsg', 'error', ...
    'ParameterPrecisionLossMsg', 'none', 'BlockReduction', 'off', ...
    'ProdHWDeviceType', 'Intel->x86-64 (Windows64)', 'SaveOutput', 'on', 'OutputSaveName', 'yout', ...
    'SaveFormat', 'Dataset', 'SaveTime', 'off', 'LimitDataPoints', 'off', 'SaveState', 'off', ...
    'SaveFinalState', 'off', 'SignalLogging', 'off', 'LoadExternalInput', 'off', 'LoadInitialState', 'off');

% blocks
add_block('simulink/Sources/In1', [name '/notch'], 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(1,5,0)', 'PortDimensions', '1', 'SampleTime', '0.25');
add_block('simulink/Lookup Tables/1-D Lookup Table', [name '/dLut'], 'BreakpointsForDimension1', '[-4 -3 -2 -1 0 1 2 3 4]', 'ExtrapMethod', 'Clip', 'InterpMethod', 'Flat', 'OutDataTypeStr', 'fixdt(0,8,3)', 'SaturateOnIntegerOverflow', 'off', 'Table', '[30.0 22.25 15.0 12.25 10.875 11.625 12.625 18.5 23.5]', 'TableDataTypeStr', 'fixdt(0,8,3)');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/dCast'], 'OutDataTypeStr', 'fixdt(0,13,6)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Lookup Tables/1-D Lookup Table', [name '/oLut'], 'BreakpointsForDimension1', '[-4 -3 -2 -1 0 1 2 3 4]', 'ExtrapMethod', 'Clip', 'InterpMethod', 'Flat', 'OutDataTypeStr', 'fixdt(1,7,3)', 'SaturateOnIntegerOverflow', 'off', 'Table', '[-7.25 -4.5 -2.0 -1.0 0.0 1.375 2.5 4.125 7.125]', 'TableDataTypeStr', 'fixdt(1,7,3)');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/oCast'], 'OutDataTypeStr', 'fixdt(1,12,6)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Lookup Tables/1-D Lookup Table', [name '/tb'], 'BreakpointsForDimension1', '[-4 -3 -2 -1 0 1 2 3 4]', 'ExtrapMethod', 'Clip', 'InterpMethod', 'Flat', 'OutDataTypeStr', 'fixdt(0,6,0)', 'SaturateOnIntegerOverflow', 'off', 'Table', '[8 8 8 8 8 8 8 8 8]', 'TableDataTypeStr', 'fixdt(0,6,0)');
add_block('simulink/Lookup Tables/1-D Lookup Table', [name '/sb'], 'BreakpointsForDimension1', '[-4 -3 -2 -1 0 1 2 3 4]', 'ExtrapMethod', 'Clip', 'InterpMethod', 'Flat', 'OutDataTypeStr', 'fixdt(0,6,0)', 'SaturateOnIntegerOverflow', 'off', 'Table', '[7 7 7 7 7 7 7 7 7]', 'TableDataTypeStr', 'fixdt(0,6,0)');
add_block('simulink/Sinks/Out1', [name '/dwell']);
add_block('simulink/Sinks/Out1', [name '/offset']);
add_block('simulink/Sinks/Out1', [name '/timeBits']);
add_block('simulink/Sinks/Out1', [name '/shiftBits']);

% lines
add_line(name, 'notch/1', 'dLut/1', 'autorouting', 'on');
add_line(name, 'dLut/1', 'dCast/1', 'autorouting', 'on');
add_line(name, 'dCast/1', 'dwell/1', 'autorouting', 'on');
add_line(name, 'notch/1', 'oLut/1', 'autorouting', 'on');
add_line(name, 'oLut/1', 'oCast/1', 'autorouting', 'on');
add_line(name, 'oCast/1', 'offset/1', 'autorouting', 'on');
add_line(name, 'notch/1', 'tb/1', 'autorouting', 'on');
add_line(name, 'tb/1', 'timeBits/1', 'autorouting', 'on');
add_line(name, 'notch/1', 'sb/1', 'autorouting', 'on');
add_line(name, 'sb/1', 'shiftBits/1', 'autorouting', 'on');

end
