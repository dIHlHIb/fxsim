function name = build()
% Printhead registration packet: builds the fixed-point model and returns its name.
% Root Inports: pilot (fixdt(1,13,6)), heads (fixdt(1,13,6), width 3); root Outports: origin, offset, originBits, offsetBits.
% No stimulus, no external files. The model stays loaded; each run is started by the caller.
name = 'printhead_registration';
if bdIsLoaded(name), close_system(name, 0); end
new_system(name);
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.015625', ...
    'SolverMode', 'SingleTasking', 'StartTime', '0', 'SimulationMode', 'normal', ...
    'ReturnWorkspaceOutputs', 'on', 'SignalInfNanChecking', 'none', ...
    'IntegerOverflowMsg', 'none', 'IntegerSaturationMsg', 'none', 'ParameterOverflowMsg', 'error', ...
    'ParameterPrecisionLossMsg', 'none', 'BlockReduction', 'off', ...
    'ProdHWDeviceType', 'Intel->x86-64 (Windows64)', 'SaveOutput', 'on', 'OutputSaveName', 'yout', ...
    'SaveFormat', 'Dataset', 'SaveTime', 'off', 'LimitDataPoints', 'off', 'SaveState', 'off', ...
    'SignalLogging', 'off', 'LoadExternalInput', 'off', 'LoadInitialState', 'off');
add_block('simulink/Sources/In1', [name '/pilot'], 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(1,13,6)', 'PortDimensions', '1', 'SampleTime', '0.015625');
set_param([name '/pilot'], 'Port', '1');
add_block('simulink/Sources/In1', [name '/heads'], 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(1,13,6)', 'PortDimensions', '3', 'SampleTime', '0.015625');
set_param([name '/heads'], 'Port', '2');
add_block('simulink/Signal Routing/Demux', [name '/b3'], 'Outputs', '3');
add_block('simulink/Math Operations/Gain', [name '/b4'], 'Gain', '0.625', 'OutDataTypeStr', 'fixdt(1,20,9)', 'ParamDataTypeStr', 'fixdt(1,4,3)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sources/Constant', [name '/b5'], 'OutDataTypeStr', 'fixdt(1,20,9)', 'Value', '0.03125');
add_block('simulink/Math Operations/Sum', [name '/b6'], 'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,20,9)', 'OutDataTypeStr', 'fixdt(1,20,9)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/b7'], 'OutDataTypeStr', 'fixdt(1,9,5)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/b8'], 'OutDataTypeStr', 'fixdt(1,18,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Sum', [name '/b10'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,14,6)', 'OutDataTypeStr', 'fixdt(1,14,6)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Logic and Bit Operations/Compare To Constant', [name '/b11'], 'const', '0', 'relop', '>=');
add_block('simulink/Math Operations/Gain', [name '/b12'], 'Gain', '0.75', 'OutDataTypeStr', 'fixdt(1,20,14)', 'ParamDataTypeStr', 'fixdt(1,4,3)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Gain', [name '/b13'], 'Gain', '0.5', 'OutDataTypeStr', 'fixdt(1,20,14)', 'ParamDataTypeStr', 'fixdt(1,4,3)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Routing/Switch', [name '/b14'], 'Criteria', 'u2 ~= 0', 'OutDataTypeStr', 'fixdt(1,20,14)');
add_block('simulink/Discontinuities/Saturation', [name '/b15'], 'LowerLimit', '-7', 'OutDataTypeStr', 'fixdt(1,20,14)', 'UpperLimit', '7');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/b16'], 'OutDataTypeStr', 'fixdt(1,7,3)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/b17'], 'OutDataTypeStr', 'fixdt(1,18,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Sum', [name '/b18'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,14,6)', 'OutDataTypeStr', 'fixdt(1,14,6)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Logic and Bit Operations/Compare To Constant', [name '/b19'], 'const', '0', 'relop', '>=');
add_block('simulink/Math Operations/Gain', [name '/b20'], 'Gain', '0.75', 'OutDataTypeStr', 'fixdt(1,20,14)', 'ParamDataTypeStr', 'fixdt(1,4,3)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Gain', [name '/b21'], 'Gain', '0.5', 'OutDataTypeStr', 'fixdt(1,20,14)', 'ParamDataTypeStr', 'fixdt(1,4,3)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Routing/Switch', [name '/b22'], 'Criteria', 'u2 ~= 0', 'OutDataTypeStr', 'fixdt(1,20,14)');
add_block('simulink/Discontinuities/Saturation', [name '/b23'], 'LowerLimit', '-7', 'OutDataTypeStr', 'fixdt(1,20,14)', 'UpperLimit', '7');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/b24'], 'OutDataTypeStr', 'fixdt(1,7,3)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/b25'], 'OutDataTypeStr', 'fixdt(1,18,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Sum', [name '/b26'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,14,6)', 'OutDataTypeStr', 'fixdt(1,14,6)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Logic and Bit Operations/Compare To Constant', [name '/b27'], 'const', '0', 'relop', '>=');
add_block('simulink/Math Operations/Gain', [name '/b28'], 'Gain', '0.75', 'OutDataTypeStr', 'fixdt(1,20,14)', 'ParamDataTypeStr', 'fixdt(1,4,3)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Gain', [name '/b29'], 'Gain', '0.5', 'OutDataTypeStr', 'fixdt(1,20,14)', 'ParamDataTypeStr', 'fixdt(1,4,3)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Routing/Switch', [name '/b30'], 'Criteria', 'u2 ~= 0', 'OutDataTypeStr', 'fixdt(1,20,14)');
add_block('simulink/Discontinuities/Saturation', [name '/b31'], 'LowerLimit', '-7', 'OutDataTypeStr', 'fixdt(1,20,14)', 'UpperLimit', '7');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/b32'], 'OutDataTypeStr', 'fixdt(1,7,3)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/b33'], 'OutDataTypeStr', 'fixdt(1,18,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Routing/Mux', [name '/b34'], 'Inputs', '3');
add_block('simulink/Sources/Constant', [name '/b36'], 'OutDataTypeStr', 'fixdt(0,7,1)', 'Value', '9');
add_block('simulink/Sources/Constant', [name '/b38'], 'OutDataTypeStr', 'fixdt(0,7,1)', 'Value', '7');
add_block('simulink/Sinks/Out1', [name '/origin']);
set_param([name '/origin'], 'Port', '1');
add_block('simulink/Sinks/Out1', [name '/offset']);
set_param([name '/offset'], 'Port', '2');
add_block('simulink/Sinks/Out1', [name '/originBits']);
set_param([name '/originBits'], 'Port', '3');
add_block('simulink/Sinks/Out1', [name '/offsetBits']);
set_param([name '/offsetBits'], 'Port', '4');
add_line(name, 'heads/1', 'b3/1', 'autorouting', 'on');
add_line(name, 'pilot/1', 'b4/1', 'autorouting', 'on');
add_line(name, 'b4/1', 'b6/1', 'autorouting', 'on');
add_line(name, 'b5/1', 'b6/2', 'autorouting', 'on');
add_line(name, 'b6/1', 'b7/1', 'autorouting', 'on');
add_line(name, 'b7/1', 'b8/1', 'autorouting', 'on');
add_line(name, 'b8/1', 'origin/1', 'autorouting', 'on');
add_line(name, 'b3/1', 'b10/1', 'autorouting', 'on');
add_line(name, 'pilot/1', 'b10/2', 'autorouting', 'on');
add_line(name, 'b10/1', 'b11/1', 'autorouting', 'on');
add_line(name, 'b10/1', 'b12/1', 'autorouting', 'on');
add_line(name, 'b10/1', 'b13/1', 'autorouting', 'on');
add_line(name, 'b12/1', 'b14/1', 'autorouting', 'on');
add_line(name, 'b11/1', 'b14/2', 'autorouting', 'on');
add_line(name, 'b13/1', 'b14/3', 'autorouting', 'on');
add_line(name, 'b14/1', 'b15/1', 'autorouting', 'on');
add_line(name, 'b15/1', 'b16/1', 'autorouting', 'on');
add_line(name, 'b16/1', 'b17/1', 'autorouting', 'on');
add_line(name, 'b3/2', 'b18/1', 'autorouting', 'on');
add_line(name, 'pilot/1', 'b18/2', 'autorouting', 'on');
add_line(name, 'b18/1', 'b19/1', 'autorouting', 'on');
add_line(name, 'b18/1', 'b20/1', 'autorouting', 'on');
add_line(name, 'b18/1', 'b21/1', 'autorouting', 'on');
add_line(name, 'b20/1', 'b22/1', 'autorouting', 'on');
add_line(name, 'b19/1', 'b22/2', 'autorouting', 'on');
add_line(name, 'b21/1', 'b22/3', 'autorouting', 'on');
add_line(name, 'b22/1', 'b23/1', 'autorouting', 'on');
add_line(name, 'b23/1', 'b24/1', 'autorouting', 'on');
add_line(name, 'b24/1', 'b25/1', 'autorouting', 'on');
add_line(name, 'b3/3', 'b26/1', 'autorouting', 'on');
add_line(name, 'pilot/1', 'b26/2', 'autorouting', 'on');
add_line(name, 'b26/1', 'b27/1', 'autorouting', 'on');
add_line(name, 'b26/1', 'b28/1', 'autorouting', 'on');
add_line(name, 'b26/1', 'b29/1', 'autorouting', 'on');
add_line(name, 'b28/1', 'b30/1', 'autorouting', 'on');
add_line(name, 'b27/1', 'b30/2', 'autorouting', 'on');
add_line(name, 'b29/1', 'b30/3', 'autorouting', 'on');
add_line(name, 'b30/1', 'b31/1', 'autorouting', 'on');
add_line(name, 'b31/1', 'b32/1', 'autorouting', 'on');
add_line(name, 'b32/1', 'b33/1', 'autorouting', 'on');
add_line(name, 'b17/1', 'b34/1', 'autorouting', 'on');
add_line(name, 'b25/1', 'b34/2', 'autorouting', 'on');
add_line(name, 'b33/1', 'b34/3', 'autorouting', 'on');
add_line(name, 'b34/1', 'offset/1', 'autorouting', 'on');
add_line(name, 'b36/1', 'originBits/1', 'autorouting', 'on');
add_line(name, 'b38/1', 'offsetBits/1', 'autorouting', 'on');
end
