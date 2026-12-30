function mdl = build()
% Loom pattern card encoder: notch (fixdt(1,5,0)) -> dwell, offset, timeBits, shiftBits.
% Pure Simulink discrete model, sample period 0.25 s, no latency, no test stimulus.

mdl = 'loom_pattern_encoder';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.25', 'StopTime', '10');

% Ideal targets in root output words, detents -4..4.
dwellWords  = [1921 1420 959 788 699 745 810 1187 1505];
offsetWords = [-462 -285 -130 -64 0 88 163 261 456];

% Field payloads (grid chosen so every field value is exact):
%   dwell  : fixdt(0,8,3)  -> stored n, value n*2^-3 ms, root word = 8n
%   offset : fixdt(1,7,3)  -> stored n, value n*2^-3 mm, root word = 8n
dwellN  = round(dwellWords / 8);     % nearest grid point (error <= 4 words)
offsetN = round(offsetWords / 8);    % nearest grid point (error <= 4 words)
dwellTab  = dwellN / 8;              % exact in fixdt(0,8,3)
offsetTab = offsetN / 8;             % exact in fixdt(1,7,3)

% Root inport
inp = add_block('simulink/Sources/In1', [mdl '/notch'], ...
    'Port', '1', 'OutDataTypeStr', 'fixdt(1,5,0)', 'PortDimensions', '1', ...
    'SampleTime', '0.25');

% Dwell lookup (flat, exact at breakpoints)
lutD = add_block('simulink/Lookup Tables/n-D Lookup Table', [mdl '/dwellLUT']);
set_param(lutD, 'NumberOfTableDimensions', '1', ...
    'BreakpointsForDimension1', mat2str(-4:4), ...
    'Table', mat2str(dwellTab), ...
    'InterpMethod', 'Flat', 'ExtrapMethod', 'Clip', ...
    'OutDataTypeStr', 'fixdt(0,8,3)');

% Offset lookup
lutO = add_block('simulink/Lookup Tables/n-D Lookup Table', [mdl '/offsetLUT']);
set_param(lutO, 'NumberOfTableDimensions', '1', ...
    'BreakpointsForDimension1', mat2str(-4:4), ...
    'Table', mat2str(offsetTab), ...
    'InterpMethod', 'Flat', 'ExtrapMethod', 'Clip', ...
    'OutDataTypeStr', 'fixdt(1,7,3)');

% Casts from field formats to root port formats (exact)
castD = add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/toDwellRoot'], ...
    'OutDataTypeStr', 'fixdt(0,13,6)');
castO = add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/toOffsetRoot'], ...
    'OutDataTypeStr', 'fixdt(1,12,6)');

% Frame width indicators (constants): dwell field 8 bits, offset field 7 bits
cTime = add_block('simulink/Sources/Constant', [mdl '/timeBitsConst'], ...
    'Value', '8', 'OutDataTypeStr', 'fixdt(0,6,0)', 'SampleTime', '0.25');
cShift = add_block('simulink/Sources/Constant', [mdl '/shiftBitsConst'], ...
    'Value', '7', 'OutDataTypeStr', 'fixdt(0,6,0)', 'SampleTime', '0.25');

% Root outports in specified order
o1 = add_block('simulink/Sinks/Out1', [mdl '/dwell'], ...
    'Port', '1', 'OutDataTypeStr', 'fixdt(0,13,6)', 'SampleTime', '0.25');
o2 = add_block('simulink/Sinks/Out1', [mdl '/offset'], ...
    'Port', '2', 'OutDataTypeStr', 'fixdt(1,12,6)', 'SampleTime', '0.25');
o3 = add_block('simulink/Sinks/Out1', [mdl '/timeBits'], ...
    'Port', '3', 'OutDataTypeStr', 'fixdt(0,6,0)', 'SampleTime', '0.25');
o4 = add_block('simulink/Sinks/Out1', [mdl '/shiftBits'], ...
    'Port', '4', 'OutDataTypeStr', 'fixdt(0,6,0)', 'SampleTime', '0.25');

% Wiring
add_line(mdl, 'notch/1', 'dwellLUT/1', 'autorouting', 'on');
add_line(mdl, 'notch/1', 'offsetLUT/1', 'autorouting', 'on');
add_line(mdl, 'dwellLUT/1', 'toDwellRoot/1', 'autorouting', 'on');
add_line(mdl, 'offsetLUT/1', 'toOffsetRoot/1', 'autorouting', 'on');
add_line(mdl, 'toDwellRoot/1', 'dwell/1', 'autorouting', 'on');
add_line(mdl, 'toOffsetRoot/1', 'offset/1', 'autorouting', 'on');
add_line(mdl, 'timeBitsConst/1', 'timeBits/1', 'autorouting', 'on');
add_line(mdl, 'shiftBitsConst/1', 'shiftBits/1', 'autorouting', 'on');

end
