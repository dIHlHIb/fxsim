function name = build()
%BUILD Builds the dye scanner archive conversion model and returns its name.
%   The model is left loaded (not saved). Root Inport 'sample' (fixdt(0,11,7), 4 elements,
%   0.0625 s), root Outports 'density' (fixdt(1,18,10), 3 elements) and 'widths' (fixdt(0,6,1), 3 elements).
name = 'dye_convert';
if bdIsLoaded(name), close_system(name, 0); end
new_system(name);
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.0625', ...
    'SolverMode', 'SingleTasking', 'StartTime', '0', 'StopTime', '10', 'SimulationMode', 'normal', ...
    'SignalInfNanChecking', 'none', 'IntegerOverflowMsg', 'none', 'IntegerSaturationMsg', 'none', ...
    'ParameterOverflowMsg', 'error', 'ParameterPrecisionLossMsg', 'none', 'BlockReduction', 'off', ...
    'ProdHWDeviceType', 'Intel->x86-64 (Windows64)');
add_block('simulink/Sources/In1', [name '/sample'], 'Port', '1', 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(0,11,7)', 'PortDimensions', '4', 'SampleTime', '0.0625');
add_block('simulink/Signal Routing/Demux', [name '/b2'], 'Outputs', '4');
add_block('simulink/Math Operations/Sum', [name '/b3'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,16,7)', 'OutDataTypeStr', 'fixdt(1,16,7)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Sum', [name '/b4'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,16,7)', 'OutDataTypeStr', 'fixdt(1,16,7)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Sum', [name '/b5'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,16,7)', 'OutDataTypeStr', 'fixdt(1,16,7)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [name '/b6'], 'Gain', '0.25', 'OutDataTypeStr', 'fixdt(1,16,9)', 'ParamDataTypeStr', 'fixdt(1,8,4)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Sum', [name '/b7'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,18,9)', 'OutDataTypeStr', 'fixdt(1,18,9)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Sum', [name '/b8'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,16,7)', 'OutDataTypeStr', 'fixdt(1,16,7)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [name '/b9'], 'Gain', '0.125', 'OutDataTypeStr', 'fixdt(1,18,10)', 'ParamDataTypeStr', 'fixdt(1,8,4)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [name '/b10'], 'Gain', '0.5', 'OutDataTypeStr', 'fixdt(1,18,10)', 'ParamDataTypeStr', 'fixdt(1,8,4)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Sum', [name '/b11'], 'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,18,10)', 'OutDataTypeStr', 'fixdt(1,18,10)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Sum', [name '/b12'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,16,7)', 'OutDataTypeStr', 'fixdt(1,16,7)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [name '/b13'], 'Gain', '0.25', 'OutDataTypeStr', 'fixdt(1,18,9)', 'ParamDataTypeStr', 'fixdt(1,8,4)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [name '/b14'], 'Gain', '2', 'OutDataTypeStr', 'fixdt(1,18,9)', 'ParamDataTypeStr', 'fixdt(1,8,4)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Sum', [name '/b15'], 'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,18,9)', 'OutDataTypeStr', 'fixdt(1,18,9)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/b16'], 'OutDataTypeStr', 'fixdt(1,11,5)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/b17'], 'OutDataTypeStr', 'fixdt(1,12,7)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/b18'], 'OutDataTypeStr', 'fixdt(1,13,6)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/b19'], 'OutDataTypeStr', 'fixdt(1,18,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/b20'], 'OutDataTypeStr', 'fixdt(1,18,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/b21'], 'OutDataTypeStr', 'fixdt(1,18,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Routing/Mux', [name '/b22'], 'Inputs', '3');
add_block('simulink/Sources/Constant', [name '/b24'], 'OutDataTypeStr', 'fixdt(0,6,1)', 'Value', '[11 12 13]', 'SampleTime', '0.0625');
add_block('simulink/Sinks/Out1', [name '/density'], 'Port', '1');
add_block('simulink/Sinks/Out1', [name '/widths'], 'Port', '2');
add_line(name, 'sample/1', 'b2/1', 'autorouting', 'off');
add_line(name, 'b2/1', 'b3/1', 'autorouting', 'off');
add_line(name, 'b2/4', 'b3/2', 'autorouting', 'off');
add_line(name, 'b2/2', 'b4/1', 'autorouting', 'off');
add_line(name, 'b2/4', 'b4/2', 'autorouting', 'off');
add_line(name, 'b2/3', 'b5/1', 'autorouting', 'off');
add_line(name, 'b2/4', 'b5/2', 'autorouting', 'off');
add_line(name, 'b4/1', 'b6/1', 'autorouting', 'off');
add_line(name, 'b3/1', 'b7/1', 'autorouting', 'off');
add_line(name, 'b6/1', 'b7/2', 'autorouting', 'off');
add_line(name, 'b5/1', 'b8/1', 'autorouting', 'off');
add_line(name, 'b3/1', 'b8/2', 'autorouting', 'off');
add_line(name, 'b8/1', 'b9/1', 'autorouting', 'off');
add_line(name, 'b4/1', 'b10/1', 'autorouting', 'off');
add_line(name, 'b10/1', 'b11/1', 'autorouting', 'off');
add_line(name, 'b9/1', 'b11/2', 'autorouting', 'off');
add_line(name, 'b4/1', 'b12/1', 'autorouting', 'off');
add_line(name, 'b3/1', 'b12/2', 'autorouting', 'off');
add_line(name, 'b12/1', 'b13/1', 'autorouting', 'off');
add_line(name, 'b5/1', 'b14/1', 'autorouting', 'off');
add_line(name, 'b14/1', 'b15/1', 'autorouting', 'off');
add_line(name, 'b13/1', 'b15/2', 'autorouting', 'off');
add_line(name, 'b7/1', 'b16/1', 'autorouting', 'off');
add_line(name, 'b11/1', 'b17/1', 'autorouting', 'off');
add_line(name, 'b15/1', 'b18/1', 'autorouting', 'off');
add_line(name, 'b16/1', 'b19/1', 'autorouting', 'off');
add_line(name, 'b17/1', 'b20/1', 'autorouting', 'off');
add_line(name, 'b18/1', 'b21/1', 'autorouting', 'off');
add_line(name, 'b19/1', 'b22/1', 'autorouting', 'off');
add_line(name, 'b20/1', 'b22/2', 'autorouting', 'off');
add_line(name, 'b21/1', 'b22/3', 'autorouting', 'off');
add_line(name, 'b22/1', 'density/1', 'autorouting', 'off');
add_line(name, 'b24/1', 'widths/1', 'autorouting', 'off');
end
