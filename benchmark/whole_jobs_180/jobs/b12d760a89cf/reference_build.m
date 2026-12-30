function m = build()
m = 'd051';
new_system(m);
set_param(m, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.0625');
add_block('simulink/Sources/In1', [m '/bands'], 'Port', '1', 'PortDimensions', '3', 'SampleTime', '0.0625', 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(0,16,8)');
add_block('simulink/Signal Routing/Demux', [m '/split'], 'Outputs', '3');
add_block('simulink/Math Operations/Sum', [m '/weighted'], 'Inputs', '++++', 'AccumDataTypeStr', 'fixdt(1,20,10)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,20,10)');
add_block('simulink/Math Operations/Gain', [m '/mean'], 'Gain', '0.25', 'ParamDataTypeStr', 'fixdt(1,16,10)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,20,10)');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/baseCode'], 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(0,7,4)');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/expanded'], 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,20,10)');
add_block('simulink/Math Operations/Sum', [m '/differences'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,20,10)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,20,10)');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/correctionCode'], 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,9,5)');
add_block('simulink/Sinks/Out1', [m '/level'], 'Port', '1');
add_block('simulink/Sinks/Out1', [m '/detail'], 'Port', '2');
add_line(m, 'bands/1', 'split/1');
add_line(m, 'split/1', 'weighted/1');
add_line(m, 'split/2', 'weighted/2');
add_line(m, 'split/2', 'weighted/3');
add_line(m, 'split/3', 'weighted/4');
add_line(m, 'weighted/1', 'mean/1');
add_line(m, 'mean/1', 'baseCode/1');
add_line(m, 'baseCode/1', 'expanded/1');
add_line(m, 'bands/1', 'differences/1');
add_line(m, 'expanded/1', 'differences/2');
add_line(m, 'differences/1', 'correctionCode/1');
add_line(m, 'baseCode/1', 'level/1');
add_line(m, 'correctionCode/1', 'detail/1');
end
