function m = build()
m = 'p07bca42de1';
new_system(m);
add_block('simulink/Sources/In1', [m '/Travel'], 'Port', '1', 'OutDataTypeStr', 'fixdt(1,11,7)', 'PortDimensions', '1', 'SampleTime', '0.015625', 'Interpolate', 'off');
add_block('simulink/Discrete/Unit Delay', [m '/b2'], 'InitialCondition', '0', 'SampleTime', '0.015625');
add_block('simulink/Discrete/Unit Delay', [m '/b3'], 'InitialCondition', '0', 'SampleTime', '0.015625');
add_block('simulink/Math Operations/Sum', [m '/b4'], 'Inputs', '++++', 'AccumDataTypeStr', 'fixdt(1,16,9)', 'OutDataTypeStr', 'fixdt(1,16,9)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Gain', [m '/b5'], 'Gain', '0.25', 'ParamDataTypeStr', 'fixdt(1,4,2)', 'OutDataTypeStr', 'fixdt(1,16,9)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/b6'], 'OutDataTypeStr', 'fixdt(1,8,4)', 'RndMeth', 'Convergent', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Sum', [m '/b7'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,16,9)', 'OutDataTypeStr', 'fixdt(1,16,9)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/b8'], 'OutDataTypeStr', 'fixdt(1,7,3)', 'RndMeth', 'Convergent', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sinks/Out1', [m '/Slow'], 'Port', '1');
add_block('simulink/Sinks/Out1', [m '/Fast'], 'Port', '2');
add_line(m, 'Travel/1', 'b2/1');
add_line(m, 'b2/1', 'b3/1');
add_line(m, 'Travel/1', 'b4/1');
add_line(m, 'b2/1', 'b4/2');
add_line(m, 'b2/1', 'b4/3');
add_line(m, 'b3/1', 'b4/4');
add_line(m, 'b4/1', 'b5/1');
add_line(m, 'b5/1', 'b6/1');
add_line(m, 'Travel/1', 'b7/1');
add_line(m, 'b5/1', 'b7/2');
add_line(m, 'b7/1', 'b8/1');
add_line(m, 'b6/1', 'Slow/1');
add_line(m, 'b8/1', 'Fast/1');
end
