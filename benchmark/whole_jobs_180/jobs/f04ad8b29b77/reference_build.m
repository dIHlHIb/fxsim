function m = build()
m = 'd006';
new_system(m);
set_param(m, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.125');
add_block('simulink/Sources/In1', [m '/bend'], 'Port', '1', 'PortDimensions', '1', 'SampleTime', '0.125', 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(1,16,9)');
add_block('simulink/Discrete/Unit Delay', [m '/last'], 'InitialCondition', '0', 'SampleTime', '0.125');
add_block('simulink/Discrete/Unit Delay', [m '/older'], 'InitialCondition', '0', 'SampleTime', '0.125');
add_block('simulink/Math Operations/Sum', [m '/twice'], 'Inputs', '++++', 'AccumDataTypeStr', 'fixdt(1,18,9)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,18,9)');
add_block('simulink/Math Operations/Sum', [m '/span'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,18,9)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,18,9)');
add_block('simulink/Math Operations/Gain', [m '/storeSlow'], 'Gain', '0.25', 'ParamDataTypeStr', 'fixdt(1,16,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,10,6)');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/storeFast'], 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,9,4)');
add_block('simulink/Sinks/Out1', [m '/trend'], 'Port', '1');
add_block('simulink/Sinks/Out1', [m '/swing'], 'Port', '2');
add_line(m, 'bend/1', 'last/1');
add_line(m, 'last/1', 'older/1');
add_line(m, 'bend/1', 'twice/1');
add_line(m, 'last/1', 'twice/2');
add_line(m, 'last/1', 'twice/3');
add_line(m, 'older/1', 'twice/4');
add_line(m, 'bend/1', 'span/1');
add_line(m, 'older/1', 'span/2');
add_line(m, 'twice/1', 'storeSlow/1');
add_line(m, 'span/1', 'storeFast/1');
add_line(m, 'storeSlow/1', 'trend/1');
add_line(m, 'storeFast/1', 'swing/1');
end
