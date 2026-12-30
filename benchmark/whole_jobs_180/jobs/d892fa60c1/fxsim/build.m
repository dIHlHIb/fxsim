function name = build()
% BUILD  Builds the dye recipe card model and returns its name (left loaded).
%   Shade (fixdt(0,3,0), 0.25 s) selects a row by zero-based address.
%   Amber / Blue: Direct Lookup Table (n-D) of the rounded nominal words
%   (words / 2^8 mL, fixdt(0,10,8)). Widths: AmberBits = 7, BlueBits = 8.
%   Rounding: Amber to multiples of 8 words, Blue to multiples of 4 words.
%   Worst shortfall sum 7 words (limit 9); bit cost 6*(7+8) = 90 (limit 90).
%   No stimulus, no check: the checker drives the root Inport.
name = 'dye_recipe';
if bdIsLoaded(name), close_system(name, 0); end
new_system(name);
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.25', 'SolverMode', 'SingleTasking', 'StartTime', '0', ...
    'StopTime', '10', 'ProdHWDeviceType', 'Intel->x86-64 (Windows64)', ...
    'IntegerOverflowMsg', 'none', 'IntegerSaturationMsg', 'none', ...
    'ParameterOverflowMsg', 'error', 'ParameterPrecisionLossMsg', 'none', ...
    'BlockReduction', 'off');

p = @(b) [name '/' b];
add_block('simulink/Sources/In1', p('Shade'), 'Interpolate', 'off', ...
    'OutDataTypeStr', 'fixdt(0,3,0)', 'PortDimensions', '1', 'SampleTime', '0.25');
lut = sprintf('simulink/Lookup\nTables/Direct Lookup\nTable (n-D)');
add_block(lut, p('AmberTab'), 'NumberOfTableDimensions', '1', ...
    'DiagnosticForOutOfRangeInput', 'None', 'InputsSelectThisObjectFromTable', 'Element', ...
    'Table', '[0.1875 0.5 1.03125 1.46875 2.5 3.125]', 'TableDataTypeStr', 'fixdt(0,10,8)');
add_block(lut, p('BlueTab'), 'NumberOfTableDimensions', '1', ...
    'DiagnosticForOutOfRangeInput', 'None', 'InputsSelectThisObjectFromTable', 'Element', ...
    'Table', '[0.375 1.0 1.640625 1.984375 2.734375 3.625]', 'TableDataTypeStr', 'fixdt(0,10,8)');
add_block('simulink/Sources/Constant', p('AmberBitsC'), 'Value', '7', ...
    'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', '0.25');
add_block('simulink/Sources/Constant', p('BlueBitsC'), 'Value', '8', ...
    'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', '0.25');
add_block('simulink/Sinks/Out1', p('Amber'), 'OutDataTypeStr', 'fixdt(0,10,8)');
add_block('simulink/Sinks/Out1', p('Blue'), 'OutDataTypeStr', 'fixdt(0,10,8)');
add_block('simulink/Sinks/Out1', p('AmberBits'), 'OutDataTypeStr', 'fixdt(0,5,0)');
add_block('simulink/Sinks/Out1', p('BlueBits'), 'OutDataTypeStr', 'fixdt(0,5,0)');

add_line(name, 'Shade/1', 'AmberTab/1', 'autorouting', 'on');
add_line(name, 'Shade/1', 'BlueTab/1', 'autorouting', 'on');
add_line(name, 'AmberTab/1', 'Amber/1', 'autorouting', 'on');
add_line(name, 'BlueTab/1', 'Blue/1', 'autorouting', 'on');
add_line(name, 'AmberBitsC/1', 'AmberBits/1', 'autorouting', 'on');
add_line(name, 'BlueBitsC/1', 'BlueBits/1', 'autorouting', 'on');
end
