function mdl = build()
%BUILD  Stitch-recipe lookup model (fixed step 0.5 s, discrete).
%   Returns the name of the loaded Simulink model.
%
%   Root Inport : Recipe   fixdt(0,5,1)  scalar  0.5 s
%   Root Outport: Shift    fixdt(1,14,10) scalar  0.5 s  (mm)
%                 Dwell    fixdt(0,15,10) scalar  0.5 s  (ms)
%                 ShiftBits fixdt(0,6,1) scalar  0.5 s  (= 9)
%                 TimeBits  fixdt(0,6,1) scalar  0.5 s  (= 10)
%
%   Stored fields: Shift  signed 9 bits, 3 integer bits, 6 fraction bits  (fixdt(1,9,6))
%                  Dwell  unsigned 10 bits, 4 integer bits, 6 fraction bits (fixdt(0,10,6))
%   Cost: 8*9 + 8*10 = 152 bits.

mdl = 'StitchRecipes';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.5', 'SimulationMode', 'normal');

% ---- stored fields, index 0..7 (value = stored integer / 64) ----
shiftInt = [0, 64, -32, -1, 25, -16, 192, -128];          % fixdt(1,9,6)
dwellInt = [704, 608, 736, 798, 735, 407, 744, 575];      % fixdt(0,10,6)
shiftBits = 9;
timeBits  = 10;

% ---- root ports ----
add_block('simulink/Sources/In1', [mdl '/Recipe'], 'Port', '1', ...
    'OutDataTypeStr', 'fixdt(0,5,1)', 'SampleTime', '0.5', 'PortDimensions', '1');
add_block('simulink/Sinks/Out1', [mdl '/Shift'],     'Port', '1');
add_block('simulink/Sinks/Out1', [mdl '/Dwell'],     'Port', '2');
add_block('simulink/Sinks/Out1', [mdl '/ShiftBits'], 'Port', '3');
add_block('simulink/Sinks/Out1', [mdl '/TimeBits'],  'Port', '4');

% ---- index cast: recipe (0..7, exact integer) -> uint8 selector ----
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/IdxCast'], ...
    'OutDataTypeStr', 'uint8', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');

% ---- four 8-way selectors, zero-based, selector on IdxCast ----
selNames = {'SelShift', 'SelDwell', 'SelShiftBits', 'SelTimeBits'};
for s = 1:numel(selNames)
    add_block('simulink/Signal Routing/Multiport Switch', [mdl '/' selNames{s}], ...
        'Inputs', '8', 'DataPortOrder', 'Zero-based contiguous');
end

% ---- widening to the named output types (exact) ----
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/WidenShift'], ...
    'OutDataTypeStr', 'fixdt(1,14,10)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/WidenDwell'], ...
    'OutDataTypeStr', 'fixdt(0,15,10)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');

% ---- constant table entries ----
for k = 0:7
    add_block('simulink/Sources/Constant', sprintf('%s/ShiftK%d', mdl, k), ...
        'Value', sprintf('%.17g', shiftInt(k+1)/64), 'OutDataTypeStr', 'fixdt(1,9,6)');
    add_block('simulink/Sources/Constant', sprintf('%s/DwellK%d', mdl, k), ...
        'Value', sprintf('%.17g', dwellInt(k+1)/64), 'OutDataTypeStr', 'fixdt(0,10,6)');
    add_block('simulink/Sources/Constant', sprintf('%s/ShiftBitsK%d', mdl, k), ...
        'Value', sprintf('%d', shiftBits), 'OutDataTypeStr', 'fixdt(0,6,1)');
    add_block('simulink/Sources/Constant', sprintf('%s/TimeBitsK%d', mdl, k), ...
        'Value', sprintf('%d', timeBits), 'OutDataTypeStr', 'fixdt(0,6,1)');
end

% ---- wiring ----
add_line(mdl, 'Recipe/1', 'IdxCast/1', 'autorouting', 'on');
for s = 1:numel(selNames)
    add_line(mdl, 'IdxCast/1', [selNames{s} '/1'], 'autorouting', 'on');
end
for k = 0:7
    add_line(mdl, sprintf('ShiftK%d/1', k),     sprintf('SelShift/%d', k+2),     'autorouting', 'on');
    add_line(mdl, sprintf('DwellK%d/1', k),     sprintf('SelDwell/%d', k+2),     'autorouting', 'on');
    add_line(mdl, sprintf('ShiftBitsK%d/1', k), sprintf('SelShiftBits/%d', k+2), 'autorouting', 'on');
    add_line(mdl, sprintf('TimeBitsK%d/1', k),  sprintf('SelTimeBits/%d', k+2),  'autorouting', 'on');
end
add_line(mdl, 'SelShift/1',     'WidenShift/1', 'autorouting', 'on');
add_line(mdl, 'SelDwell/1',     'WidenDwell/1', 'autorouting', 'on');
add_line(mdl, 'WidenShift/1',   'Shift/1',      'autorouting', 'on');
add_line(mdl, 'WidenDwell/1',   'Dwell/1',      'autorouting', 'on');
add_line(mdl, 'SelShiftBits/1', 'ShiftBits/1',  'autorouting', 'on');
add_line(mdl, 'SelTimeBits/1',  'TimeBits/1',   'autorouting', 'on');
end
