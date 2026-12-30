function m = build()
m = 'd011';
new_system(m);
set_param(m, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.03125', 'StartTime', '0', 'LoadExternalInput', 'off', 'LoadInitialState', 'off', 'SaveOutput', 'on', 'OutputSaveName', 'yout', 'SaveFormat', 'Dataset', 'ReturnWorkspaceOutputs', 'on', 'LimitDataPoints', 'off', 'Decimation', '1');
add_block('simulink/Sources/In1', [m '/travel'], 'Port', '1', 'OutDataTypeStr', 'fixdt(1,12,6)', 'PortDimensions', '1', 'SampleTime', '0.03125', 'Interpolate', 'off');
add_block('simulink/Discrete/Unit Delay', [m '/before'], 'InitialCondition', '0', 'SampleTime', '0.03125');
add_block('simulink/Math Operations/Sum', [m '/pair'], 'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,40,16)', 'OutDataTypeStr', 'fixdt(1,40,16)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Sum', [m '/motion'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,40,16)', 'OutDataTypeStr', 'fixdt(1,40,16)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sources/Constant', [m '/ma'], 'Value', '9', 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', '0.03125');
add_block('simulink/Sources/Constant', [m '/mb'], 'Value', '8', 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', '0.03125');
add_block('simulink/Math Operations/Gain', [m '/average'], 'Gain', '8', 'ParamDataTypeStr', 'fixdt(1,24,14)', 'OutDataTypeStr', 'fixdt(1,12,0)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on', 'Multiplication', 'Element-wise(K.*u)');
add_block('simulink/Math Operations/Gain', [m '/slope'], 'Gain', '4', 'ParamDataTypeStr', 'fixdt(1,24,14)', 'OutDataTypeStr', 'fixdt(1,12,0)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on', 'Multiplication', 'Element-wise(K.*u)');
add_block('simulink/Sinks/Out1', [m '/meanBits'], 'Port', '1');
add_block('simulink/Sinks/Out1', [m '/detailBits'], 'Port', '2');
add_block('simulink/Sinks/Out1', [m '/bed'], 'Port', '3');
add_block('simulink/Sinks/Out1', [m '/chatter'], 'Port', '4');
add_line(m, 'travel/1', 'before/1');
add_line(m, 'travel/1', 'pair/1');
add_line(m, 'before/1', 'pair/2');
add_line(m, 'travel/1', 'motion/1');
add_line(m, 'before/1', 'motion/2');
add_line(m, 'pair/1', 'average/1');
add_line(m, 'motion/1', 'slope/1');
add_line(m, 'ma/1', 'meanBits/1');
add_line(m, 'mb/1', 'detailBits/1');
add_line(m, 'average/1', 'bed/1');
add_line(m, 'slope/1', 'chatter/1');
end
