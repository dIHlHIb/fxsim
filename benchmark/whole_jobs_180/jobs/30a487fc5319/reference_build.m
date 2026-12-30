function m = build()
m = 'd016';
new_system(m);
set_param(m, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.5');
add_block('simulink/Sources/In1', [m '/demand'], 'Port', '1', 'PortDimensions', '1', 'SampleTime', '0.5', 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(1,16,5)');
add_block('simulink/Sources/In1', [m '/draft'], 'Port', '2', 'PortDimensions', '1', 'SampleTime', '0.5', 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(1,16,5)');
add_block('simulink/Discrete/Unit Delay', [m '/lastEffort'], 'InitialCondition', '-0.5', 'SampleTime', '0.5');
add_block('simulink/Math Operations/Gain', [m '/friction'], 'Gain', '0.75', 'ParamDataTypeStr', 'fixdt(1,16,10)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,20,7)');
add_block('simulink/Math Operations/Sum', [m '/deviation'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,20,7)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,20,7)');
add_block('simulink/Math Operations/Gain', [m '/drive'], 'Gain', '0.5', 'ParamDataTypeStr', 'fixdt(1,16,10)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,20,7)');
add_block('simulink/Math Operations/Sum', [m '/duty'], 'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,20,7)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,20,7)');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/proposal'], 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,16,5)');
add_block('simulink/Discontinuities/Saturation', [m '/applied'], 'UpperLimit', '2.5', 'LowerLimit', '-2.5');
add_block('simulink/Sinks/Out1', [m '/trim'], 'Port', '1');
add_line(m, 'applied/1', 'lastEffort/1');
add_line(m, 'lastEffort/1', 'friction/1');
add_line(m, 'demand/1', 'deviation/1');
add_line(m, 'draft/1', 'deviation/2');
add_line(m, 'deviation/1', 'drive/1');
add_line(m, 'friction/1', 'duty/1');
add_line(m, 'drive/1', 'duty/2');
add_line(m, 'duty/1', 'proposal/1');
add_line(m, 'proposal/1', 'applied/1');
add_line(m, 'applied/1', 'trim/1');
end
