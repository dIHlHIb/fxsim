function m = build()
m = 'd026';
new_system(m);
set_param(m, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.0625');
add_block('simulink/Sources/In1', [m '/mass'], 'Port', '1', 'PortDimensions', '1', 'SampleTime', '0.0625', 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(0,12,4)');
add_block('simulink/Discrete/Unit Delay', [m '/carried'], 'InitialCondition', '2', 'SampleTime', '0.0625');
add_block('simulink/Sources/Constant', [m '/empty'], 'Value', '0', 'SampleTime', '0.0625', 'OutDataTypeStr', 'fixdt(0,8,1)');
add_block('simulink/Sources/Constant', [m '/piece'], 'Value', '1', 'SampleTime', '0.0625', 'OutDataTypeStr', 'fixdt(0,8,1)');
add_block('simulink/Signal Routing/Switch', [m '/qualifies'], 'Criteria', 'u2 >= Threshold', 'Threshold', '3.5');
add_block('simulink/Math Operations/Sum', [m '/count'], 'Inputs', '++', 'AccumDataTypeStr', 'fixdt(0,8,1)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(0,8,1)');
add_block('simulink/Signal Routing/Switch', [m '/full'], 'Criteria', 'u2 >= Threshold', 'Threshold', '5');
add_block('simulink/Signal Routing/Switch', [m '/residue'], 'Criteria', 'u2 >= Threshold', 'Threshold', '5');
add_block('simulink/Sinks/Out1', [m '/seal'], 'Port', '1');
add_block('simulink/Sinks/Out1', [m '/loose'], 'Port', '2');
add_line(m, 'residue/1', 'carried/1');
add_line(m, 'piece/1', 'qualifies/1');
add_line(m, 'mass/1', 'qualifies/2');
add_line(m, 'empty/1', 'qualifies/3');
add_line(m, 'carried/1', 'count/1');
add_line(m, 'qualifies/1', 'count/2');
add_line(m, 'piece/1', 'full/1');
add_line(m, 'count/1', 'full/2');
add_line(m, 'empty/1', 'full/3');
add_line(m, 'empty/1', 'residue/1');
add_line(m, 'count/1', 'residue/2');
add_line(m, 'count/1', 'residue/3');
add_line(m, 'full/1', 'seal/1');
add_line(m, 'residue/1', 'loose/1');
end
