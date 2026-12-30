function m = build()
m = 'd026';
new_system(m);
set_param(m, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.5', 'StartTime', '0', 'LoadExternalInput', 'off', 'LoadInitialState', 'off', 'SaveOutput', 'on', 'OutputSaveName', 'yout', 'SaveFormat', 'Dataset', 'ReturnWorkspaceOutputs', 'on', 'LimitDataPoints', 'off', 'Decimation', '1');
add_block('simulink/Sources/In1', [m '/arrivals'], 'Port', '1', 'OutDataTypeStr', 'fixdt(0,5,0)', 'PortDimensions', '1', 'SampleTime', '0.5', 'Interpolate', 'off');
add_block('simulink/Discrete/Unit Delay', [m '/partial'], 'InitialCondition', '4', 'SampleTime', '0.5');
add_block('simulink/Math Operations/Sum', [m '/count'], 'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,40,16)', 'OutDataTypeStr', 'fixdt(0,5,0)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sources/Constant', [m '/capacity'], 'Value', '11', 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', '0.5');
add_block('simulink/Logic and Bit Operations/Relational Operator', [m '/full'], 'Operator', '>=');
add_block('simulink/Math Operations/Sum', [m '/surplus'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,40,16)', 'OutDataTypeStr', 'fixdt(0,5,0)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Routing/Switch', [m '/remain'], 'Criteria', 'u2 ~= 0');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/produced'], 'OutDataTypeStr', 'fixdt(0,3,0)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sinks/Out1', [m '/packed'], 'Port', '1');
add_block('simulink/Sinks/Out1', [m '/loose'], 'Port', '2');
add_line(m, 'remain/1', 'partial/1');
add_line(m, 'partial/1', 'count/1');
add_line(m, 'arrivals/1', 'count/2');
add_line(m, 'count/1', 'full/1');
add_line(m, 'capacity/1', 'full/2');
add_line(m, 'count/1', 'surplus/1');
add_line(m, 'capacity/1', 'surplus/2');
add_line(m, 'surplus/1', 'remain/1');
add_line(m, 'full/1', 'remain/2');
add_line(m, 'count/1', 'remain/3');
add_line(m, 'full/1', 'produced/1');
add_line(m, 'produced/1', 'packed/1');
add_line(m, 'remain/1', 'loose/1');
end
