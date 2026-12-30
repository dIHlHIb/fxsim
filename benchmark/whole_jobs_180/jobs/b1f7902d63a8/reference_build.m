function m = build()
m = 'd006';
new_system(m);
set_param(m, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.25', 'StartTime', '0', 'LoadExternalInput', 'off', 'LoadInitialState', 'off', 'SaveOutput', 'on', 'OutputSaveName', 'yout', 'SaveFormat', 'Dataset', 'ReturnWorkspaceOutputs', 'on', 'LimitDataPoints', 'off', 'Decimation', '1');
add_block('simulink/Sources/In1', [m '/bridge'], 'Port', '1', 'OutDataTypeStr', 'fixdt(1,12,7)', 'PortDimensions', '1', 'SampleTime', '0.25', 'Interpolate', 'off');
add_block('simulink/Math Operations/Gain', [m '/cal'], 'Gain', '1.625', 'ParamDataTypeStr', 'fixdt(1,24,14)', 'OutDataTypeStr', 'fixdt(1,40,16)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'Multiplication', 'Element-wise(K.*u)');
add_block('simulink/Sources/Constant', [m '/zeroBias'], 'Value', '0.375', 'OutDataTypeStr', 'fixdt(1,40,16)', 'SampleTime', '0.25');
add_block('simulink/Math Operations/Sum', [m '/tare'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,40,16)', 'OutDataTypeStr', 'fixdt(1,40,16)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Gain', [m '/encode'], 'Gain', '16', 'ParamDataTypeStr', 'fixdt(1,24,14)', 'OutDataTypeStr', 'fixdt(1,12,0)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on', 'Multiplication', 'Element-wise(K.*u)');
add_block('simulink/Sources/Constant', [m '/length'], 'Value', '10', 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', '0.25');
add_block('simulink/Sources/Constant', [m '/binaryPoint'], 'Value', '4', 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', '0.25');
add_block('simulink/Sinks/Out1', [m '/bits'], 'Port', '1');
add_block('simulink/Sinks/Out1', [m '/places'], 'Port', '2');
add_block('simulink/Sinks/Out1', [m '/packet'], 'Port', '3');
add_line(m, 'bridge/1', 'cal/1');
add_line(m, 'cal/1', 'tare/1');
add_line(m, 'zeroBias/1', 'tare/2');
add_line(m, 'tare/1', 'encode/1');
add_line(m, 'length/1', 'bits/1');
add_line(m, 'binaryPoint/1', 'places/1');
add_line(m, 'encode/1', 'packet/1');
end
