function m = build()
m = 'pc041ec952b';
new_system(m);
add_block('simulink/Sources/In1', [m '/Drop'], 'Port', '1', 'OutDataTypeStr', 'fixdt(1,13,8)', 'PortDimensions', '1', 'SampleTime', '0.125', 'Interpolate', 'off');
add_block('simulink/Sources/Constant', [m '/b2'], 'Value', '0.125', 'OutDataTypeStr', 'fixdt(1,10,8)');
add_block('simulink/Math Operations/Sum', [m '/b3'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,15,8)', 'OutDataTypeStr', 'fixdt(1,15,8)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Gain', [m '/b4'], 'Gain', '0.375', 'ParamDataTypeStr', 'fixdt(1,5,3)', 'OutDataTypeStr', 'fixdt(1,16,11)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/b5'], 'OutDataTypeStr', 'fixdt(1,7,4)', 'RndMeth', 'Convergent', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Product', [m '/b6'], 'Inputs', '2', 'OutDataTypeStr', 'fixdt(1,30,22)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Gain', [m '/b7'], 'Gain', '2', 'ParamDataTypeStr', 'fixdt(1,4,0)', 'OutDataTypeStr', 'fixdt(1,30,22)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/b8'], 'OutDataTypeStr', 'fixdt(0,8,3)', 'RndMeth', 'Convergent', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sinks/Out1', [m '/Current'], 'Port', '1');
add_block('simulink/Sinks/Out1', [m '/Heat'], 'Port', '2');
add_line(m, 'Drop/1', 'b3/1');
add_line(m, 'b2/1', 'b3/2');
add_line(m, 'b3/1', 'b4/1');
add_line(m, 'b4/1', 'b5/1');
add_line(m, 'b4/1', 'b6/1');
add_line(m, 'b4/1', 'b6/2');
add_line(m, 'b6/1', 'b7/1');
add_line(m, 'b7/1', 'b8/1');
add_line(m, 'b5/1', 'Current/1');
add_line(m, 'b8/1', 'Heat/1');
end
