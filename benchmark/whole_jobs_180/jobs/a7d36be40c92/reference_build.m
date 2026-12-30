function m = build()
m = 'd001';
new_system(m);
set_param(m, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.125');
add_block('simulink/Sources/In1', [m '/Feed'], 'Port', '1', 'PortDimensions', '1', 'SampleTime', '0.125', 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(0,5,0)');
add_block('simulink/Discrete/Unit Delay', [m '/b2'], 'InitialCondition', '9', 'SampleTime', '0.125');
add_block('simulink/Math Operations/Sum', [m '/b3'], 'Inputs', '++', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(0,7,0)');
add_block('simulink/Sources/Constant', [m '/b4'], 'Value', '37', 'SampleTime', '0.125', 'OutDataTypeStr', 'fixdt(0,7,0)');
add_block('simulink/Logic and Bit Operations/Relational Operator', [m '/b5'], 'Operator', '>=');
add_block('simulink/Sources/Constant', [m '/b6'], 'Value', '0', 'SampleTime', '0.125', 'OutDataTypeStr', 'fixdt(0,7,0)');
add_block('simulink/Signal Routing/Switch', [m '/b7'], 'Criteria', 'u2 ~= 0');
add_block('simulink/Math Operations/Sum', [m '/b8'], 'Inputs', '+-', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(0,6,0)');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/b9'], 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(0,2,0)');
add_block('simulink/Sinks/Out1', [m '/Offset'], 'Port', '1');
add_block('simulink/Sinks/Out1', [m '/Cut'], 'Port', '2');
add_line(m, 'b2/1', 'b3/1');
add_line(m, 'Feed/1', 'b3/2');
add_line(m, 'b3/1', 'b5/1');
add_line(m, 'b4/1', 'b5/2');
add_line(m, 'b4/1', 'b7/1');
add_line(m, 'b5/1', 'b7/2');
add_line(m, 'b6/1', 'b7/3');
add_line(m, 'b3/1', 'b8/1');
add_line(m, 'b7/1', 'b8/2');
add_line(m, 'b8/1', 'b2/1');
add_line(m, 'b5/1', 'b9/1');
add_line(m, 'b8/1', 'Offset/1');
add_line(m, 'b9/1', 'Cut/1');
end
