function m = build()
% Thickness trend and local spread of the thickness departures (mm), one sample per tick, T = 0.25 s.
% Window: current reading and the two previous raw readings (zero before the start).
% level: median of the window, rounded to fixdt(1,10,5) (M = 10), reported as fixdt(1,13,8).
% spread: max - min of the window, rounded to fixdt(0,9,4) (S = 9), reported as fixdt(0,13,8).
% levelBits = M and spreadBits = S, as fixdt(0,6,1). No test stimulus is included.
m = 'thickness_trend';
if bdIsLoaded(m), close_system(m, 0); end
new_system(m);
set_param(m, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.25', 'SolverMode', 'SingleTasking', 'StartTime', '0', 'ProdHWDeviceType', 'Intel->x86-64 (Windows64)');
add_block('simulink/Sources/In1', [m '/errorMm'], 'Port', '1', 'SampleTime', '0.25', 'OutDataTypeStr', 'fixdt(1,13,8)', 'Interpolate', 'off', 'PortDimensions', '1');
add_block('simulink/Discrete/Unit Delay', [m '/d1'], 'InitialCondition', '0');
add_block('simulink/Discrete/Unit Delay', [m '/d2'], 'InitialCondition', '0');
add_block('simulink/Math Operations/MinMax', [m '/mn_ab'], 'Function', 'min', 'Inputs', '2', 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/MinMax', [m '/mx_ab'], 'Function', 'max', 'Inputs', '2', 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/MinMax', [m '/mn_mx_c'], 'Function', 'min', 'Inputs', '2', 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/MinMax', [m '/med'], 'Function', 'max', 'Inputs', '2', 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/MinMax', [m '/mx3'], 'Function', 'max', 'Inputs', '2', 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/MinMax', [m '/mn3'], 'Function', 'min', 'Inputs', '2', 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Sum', [m '/rng'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,15,8)', 'OutDataTypeStr', 'fixdt(0,13,8)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/lv_q'], 'OutDataTypeStr', 'fixdt(1,10,5)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/sp_q'], 'OutDataTypeStr', 'fixdt(0,9,4)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/lv_r'], 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/sp_r'], 'OutDataTypeStr', 'fixdt(0,13,8)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sources/Constant', [m '/c_lb'], 'Value', '10', 'OutDataTypeStr', 'fixdt(0,6,1)');
add_block('simulink/Sources/Constant', [m '/c_sb'], 'Value', '9', 'OutDataTypeStr', 'fixdt(0,6,1)');
add_block('simulink/Sinks/Out1', [m '/level'], 'Port', '1', 'OutDataTypeStr', 'fixdt(1,13,8)');
add_block('simulink/Sinks/Out1', [m '/spread'], 'Port', '2', 'OutDataTypeStr', 'fixdt(0,13,8)');
add_block('simulink/Sinks/Out1', [m '/levelBits'], 'Port', '3', 'OutDataTypeStr', 'fixdt(0,6,1)');
add_block('simulink/Sinks/Out1', [m '/spreadBits'], 'Port', '4', 'OutDataTypeStr', 'fixdt(0,6,1)');
add_line(m, 'errorMm/1', 'd1/1', 'autorouting', 'on');
add_line(m, 'd1/1', 'd2/1', 'autorouting', 'on');
add_line(m, 'errorMm/1', 'mn_ab/1', 'autorouting', 'on');
add_line(m, 'd1/1', 'mn_ab/2', 'autorouting', 'on');
add_line(m, 'errorMm/1', 'mx_ab/1', 'autorouting', 'on');
add_line(m, 'd1/1', 'mx_ab/2', 'autorouting', 'on');
add_line(m, 'mx_ab/1', 'mn_mx_c/1', 'autorouting', 'on');
add_line(m, 'd2/1', 'mn_mx_c/2', 'autorouting', 'on');
add_line(m, 'mn_ab/1', 'med/1', 'autorouting', 'on');
add_line(m, 'mn_mx_c/1', 'med/2', 'autorouting', 'on');
add_line(m, 'mx_ab/1', 'mx3/1', 'autorouting', 'on');
add_line(m, 'd2/1', 'mx3/2', 'autorouting', 'on');
add_line(m, 'mn_ab/1', 'mn3/1', 'autorouting', 'on');
add_line(m, 'd2/1', 'mn3/2', 'autorouting', 'on');
add_line(m, 'mx3/1', 'rng/1', 'autorouting', 'on');
add_line(m, 'mn3/1', 'rng/2', 'autorouting', 'on');
add_line(m, 'med/1', 'lv_q/1', 'autorouting', 'on');
add_line(m, 'rng/1', 'sp_q/1', 'autorouting', 'on');
add_line(m, 'lv_q/1', 'lv_r/1', 'autorouting', 'on');
add_line(m, 'sp_q/1', 'sp_r/1', 'autorouting', 'on');
add_line(m, 'lv_r/1', 'level/1', 'autorouting', 'on');
add_line(m, 'sp_r/1', 'spread/1', 'autorouting', 'on');
add_line(m, 'c_lb/1', 'levelBits/1', 'autorouting', 'on');
add_line(m, 'c_sb/1', 'spreadBits/1', 'autorouting', 'on');
end
