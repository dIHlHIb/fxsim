function m = build()
m = 'd02036';
new_system(m);
set_param(m, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.25');
add_block('simulink/Sources/In1', [m '/bridge'], 'Port', '1', 'PortDimensions', '1', 'SampleTime', '0.25', 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(1,12,5)');
add_block('simulink/Sources/Constant', [m '/b001'], 'Value', '1.376953125', 'OutDataTypeStr', 'fixdt(1,13,11)', 'SampleTime', '0.25');
add_block('simulink/Math Operations/Product', [m '/b002'], 'Inputs', '**', 'OutDataTypeStr', 'fixdt(1,27,16)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sources/Constant', [m '/b003'], 'Value', '0.015625', 'OutDataTypeStr', 'fixdt(1,27,16)', 'SampleTime', '0.25');
add_block('simulink/Math Operations/Sum', [m '/b004'], 'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,27,16)', 'OutDataTypeStr', 'fixdt(1,27,16)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/b005'], 'OutDataTypeStr', 'fixdt(1,12,5)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/b006'], 'OutDataTypeStr', 'fixdt(1,15,8)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sources/Constant', [m '/b007'], 'Value', '11', 'OutDataTypeStr', 'fixdt(1,8,2)', 'SampleTime', '0.25');
add_block('simulink/Sources/Constant', [m '/b008'], 'Value', '12', 'OutDataTypeStr', 'fixdt(1,8,2)', 'SampleTime', '0.25');
add_block('simulink/Sinks/Out1', [m '/force'], 'Port', '1');
add_block('simulink/Sinks/Out1', [m '/gainUsed'], 'Port', '2');
add_block('simulink/Sinks/Out1', [m '/firstBits'], 'Port', '3');
add_block('simulink/Sinks/Out1', [m '/secondBits'], 'Port', '4');
add_line(m, 'bridge/1', 'b002/1');
add_line(m, 'b001/1', 'b002/2');
add_line(m, 'b002/1', 'b004/1');
add_line(m, 'b003/1', 'b004/2');
add_line(m, 'b004/1', 'b005/1');
add_line(m, 'b005/1', 'b006/1');
add_line(m, 'b006/1', 'force/1');
add_line(m, 'b001/1', 'gainUsed/1');
add_line(m, 'b007/1', 'firstBits/1');
add_line(m, 'b008/1', 'secondBits/1');
end
