function m = build()
m = 'd046';
new_system(m);
set_param(m, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.25');
add_block('simulink/Sources/In1', [m '/pickup'], 'Port', '1', 'PortDimensions', '1', 'SampleTime', '0.25', 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(1,16,8)');
add_block('simulink/Sources/In1', [m '/tare'], 'Port', '2', 'PortDimensions', '1', 'SampleTime', '0.25', 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(1,16,8)');
add_block('simulink/Math Operations/Sum', [m '/corrected'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,23,13)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,23,13)');
add_block('simulink/Math Operations/Gain', [m '/scaled'], 'Gain', '0.3125', 'ParamDataTypeStr', 'fixdt(1,16,10)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,23,13)');
add_block('simulink/Sources/Constant', [m '/datum'], 'Value', '0.25', 'SampleTime', '0.25', 'OutDataTypeStr', 'fixdt(1,23,13)');
add_block('simulink/Math Operations/Sum', [m '/gross'], 'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,23,13)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,23,13)');
add_block('simulink/Discontinuities/Saturation', [m '/calibrated'], 'UpperLimit', '2.75', 'LowerLimit', '-2');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/sample'], 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on', 'OutDataTypeStr', 'fixdt(1,9,6)');
add_block('simulink/Sinks/Out1', [m '/loadCell'], 'Port', '1');
add_line(m, 'pickup/1', 'corrected/1');
add_line(m, 'tare/1', 'corrected/2');
add_line(m, 'corrected/1', 'scaled/1');
add_line(m, 'datum/1', 'gross/1');
add_line(m, 'scaled/1', 'gross/2');
add_line(m, 'gross/1', 'calibrated/1');
add_line(m, 'calibrated/1', 'sample/1');
add_line(m, 'sample/1', 'loadCell/1');
end
