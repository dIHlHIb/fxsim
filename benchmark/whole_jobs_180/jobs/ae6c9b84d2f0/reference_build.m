function m = build()
m = 'd001';
new_system(m);
set_param(m, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.25');
add_block('simulink/Sources/In1', [m '/portBend'], 'Port', '1', 'PortDimensions', '1', 'SampleTime', '0.25', 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(1,16,6)');
add_block('simulink/Sources/In1', [m '/starBend'], 'Port', '2', 'PortDimensions', '1', 'SampleTime', '0.25', 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(1,16,6)');
add_block('simulink/Math Operations/Abs', [m '/portSize']);
add_block('simulink/Math Operations/Abs', [m '/starSize']);
add_block('simulink/Logic and Bit Operations/Relational Operator', [m '/usePort'], 'Operator', '>=', 'OutDataTypeStr', 'boolean');
add_block('simulink/Signal Routing/Switch', [m '/leader'], 'Criteria', 'u2 ~= 0');
add_block('simulink/Math Operations/Abs', [m '/amplitude']);
add_block('simulink/Sources/Constant', [m '/level'], 'Value', '0', 'SampleTime', '0.25', 'OutDataTypeStr', 'fixdt(1,16,6)');
add_block('simulink/Signal Routing/Switch', [m '/active'], 'Criteria', 'u2 >= Threshold', 'Threshold', '1.25');
add_block('simulink/Discontinuities/Saturation', [m '/rail'], 'UpperLimit', '6.5', 'LowerLimit', '-6.5');
add_block('simulink/Sinks/Out1', [m '/pointer'], 'Port', '1');
add_line(m, 'portBend/1', 'portSize/1');
add_line(m, 'starBend/1', 'starSize/1');
add_line(m, 'portSize/1', 'usePort/1');
add_line(m, 'starSize/1', 'usePort/2');
add_line(m, 'portBend/1', 'leader/1');
add_line(m, 'usePort/1', 'leader/2');
add_line(m, 'starBend/1', 'leader/3');
add_line(m, 'leader/1', 'amplitude/1');
add_line(m, 'leader/1', 'active/1');
add_line(m, 'amplitude/1', 'active/2');
add_line(m, 'level/1', 'active/3');
add_line(m, 'active/1', 'rail/1');
add_line(m, 'rail/1', 'pointer/1');
end
