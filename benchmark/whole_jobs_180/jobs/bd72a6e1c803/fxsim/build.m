function mdl = build()
% Detent encoder for the slide scanner: detent index (0..15, fixdt(0,4,0), 0.25 s)
% -> focus shift raw code (fixdt(1,15,0), 8-bit signed, raw/2^5 mm) and exposure
% dwell raw code (fixdt(0,15,0), 8-bit unsigned, raw/2^5 ms), plus the constant
% width outputs shiftBits = 8 and dwellBits = 8 (fixdt(0,5,0)).
% Combinational: no delays, so every output is the table value at the same tick.
% Built with add_block/add_line only. No stimulus, no callbacks, no extra files.

mdl = 'detent_scanner_encoder';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);

T = '0.25';
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', T, 'SolverMode', 'SingleTasking', 'StartTime', '0', ...
    'SimulationMode', 'normal', 'SignalInfNanChecking', 'none', ...
    'IntegerOverflowMsg', 'none', 'IntegerSaturationMsg', 'none', ...
    'ParameterOverflowMsg', 'error', 'ParameterPrecisionLossMsg', 'none', ...
    'BlockReduction', 'off');

bp = '[0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15]';
shiftTable = '[0 -32 16 55 -75 3 101 -119 48 -14 87 22 0 0 0 0]';
dwellTable = '[32 64 48 37 123 91 27 194 107 80 239 59 0 0 0 0]';

% root Inport: detent
add_block('simulink/Sources/In1', [mdl '/detent'], ...
    'Port', '1', 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(0,4,0)', ...
    'PortDimensions', '1', 'SampleTime', T);

% focus offset lookup (shift raw code)
add_block('simulink/Lookup Tables/1-D Lookup Table', [mdl '/shift_lookup'], ...
    'NumberOfTableDimensions', '1', 'BreakpointsSpecification', 'Explicit values', ...
    'BreakpointsForDimension1', bp, 'Table', shiftTable, ...
    'ExtrapMethod', 'Clip', 'InterpMethod', 'Flat', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'off', 'OutDataTypeStr', 'fixdt(1,15,0)');

% exposure lookup (dwell raw code)
add_block('simulink/Lookup Tables/1-D Lookup Table', [mdl '/dwell_lookup'], ...
    'NumberOfTableDimensions', '1', 'BreakpointsSpecification', 'Explicit values', ...
    'BreakpointsForDimension1', bp, 'Table', dwellTable, ...
    'ExtrapMethod', 'Clip', 'InterpMethod', 'Flat', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'off', 'OutDataTypeStr', 'fixdt(0,15,0)');

% constant allocation: both fields carry 8 bits
add_block('simulink/Sources/Constant', [mdl '/shiftBits_const'], ...
    'Value', '8', 'OutDataTypeStr', 'fixdt(0,5,0)');
add_block('simulink/Sources/Constant', [mdl '/dwellBits_const'], ...
    'Value', '8', 'OutDataTypeStr', 'fixdt(0,5,0)');

% root Outports, in the listed order
add_block('simulink/Sinks/Out1', [mdl '/shift'], 'Port', '1');
add_block('simulink/Sinks/Out1', [mdl '/dwell'], 'Port', '2');
add_block('simulink/Sinks/Out1', [mdl '/shiftBits'], 'Port', '3');
add_block('simulink/Sinks/Out1', [mdl '/dwellBits'], 'Port', '4');

add_line(mdl, 'detent/1', 'shift_lookup/1', 'autorouting', 'on');
add_line(mdl, 'detent/1', 'dwell_lookup/1', 'autorouting', 'on');
add_line(mdl, 'shift_lookup/1', 'shift/1', 'autorouting', 'on');
add_line(mdl, 'dwell_lookup/1', 'dwell/1', 'autorouting', 'on');
add_line(mdl, 'shiftBits_const/1', 'shiftBits/1', 'autorouting', 'on');
add_line(mdl, 'dwellBits_const/1', 'dwellBits/1', 'autorouting', 'on');
end
