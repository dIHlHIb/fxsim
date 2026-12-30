function m = build()
% Builds the vibration split design as a Simulink model and returns its name. No stimulus, no check.
% Fixed-step discrete, period 0.015625 s. Root ports: probe (In), floorCode, localCode, layout (Out).
m = 'vibration_split';
if bdIsLoaded(m), close_system(m, 0); end
new_system(m);
set_param(m, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.015625', ...
    'SaveOutput', 'off', 'SaveState', 'off', 'SignalLogging', 'off', 'SaveTime', 'off', 'ProdHWDeviceType', 'Intel->x86-64 (Windows64)');
add_block('simulink/Signal Routing/Demux', [m '/dm'], 'Outputs', '2');
add_block('simulink/Math Operations/Gain', [m '/g64a'], 'Gain', '64', 'ParamDataTypeStr', 'fixdt(1,8,0)', 'OutDataTypeStr', 'fixdt(1,12,0)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Gain', [m '/g64b'], 'Gain', '64', 'ParamDataTypeStr', 'fixdt(1,8,0)', 'OutDataTypeStr', 'fixdt(1,12,0)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Sum', [m '/S'], 'Inputs', '++', 'OutDataTypeStr', 'fixdt(1,13,0)', 'AccumDataTypeStr', 'fixdt(1,13,0)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Discrete/Unit Delay', [m '/S1'], 'InitialCondition', '0');
add_block('simulink/Discrete/Unit Delay', [m '/S2'], 'InitialCondition', '0');
add_block('simulink/Math Operations/Gain', [m '/twoS1'], 'Gain', '2', 'ParamDataTypeStr', 'fixdt(1,8,0)', 'OutDataTypeStr', 'fixdt(1,14,0)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Sum', [m '/G'], 'Inputs', '+++', 'OutDataTypeStr', 'fixdt(1,16,0)', 'AccumDataTypeStr', 'fixdt(1,16,0)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [m '/eight1'], 'Gain', '8', 'ParamDataTypeStr', 'fixdt(1,8,0)', 'OutDataTypeStr', 'fixdt(1,16,0)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [m '/eight2'], 'Gain', '8', 'ParamDataTypeStr', 'fixdt(1,8,0)', 'OutDataTypeStr', 'fixdt(1,16,0)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Sum', [m '/loc1'], 'Inputs', '+-', 'OutDataTypeStr', 'fixdt(1,17,0)', 'AccumDataTypeStr', 'fixdt(1,17,0)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Sum', [m '/loc2'], 'Inputs', '+-', 'OutDataTypeStr', 'fixdt(1,17,0)', 'AccumDataTypeStr', 'fixdt(1,17,0)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [m '/fq'], 'Gain', '0.25', 'ParamDataTypeStr', 'fixdt(1,8,2)', 'OutDataTypeStr', 'fixdt(1,16,2)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [m '/lq1'], 'Gain', '0.0625', 'ParamDataTypeStr', 'fixdt(1,8,4)', 'OutDataTypeStr', 'fixdt(1,22,4)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [m '/lq2'], 'Gain', '0.0625', 'ParamDataTypeStr', 'fixdt(1,8,4)', 'OutDataTypeStr', 'fixdt(1,22,4)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/fcast'], 'OutDataTypeStr', 'fixdt(1,15,0)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/lcast1'], 'OutDataTypeStr', 'fixdt(1,15,0)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/lcast2'], 'OutDataTypeStr', 'fixdt(1,15,0)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Routing/Mux', [m '/lmux'], 'Inputs', '2');
add_block('simulink/Sources/Constant', [m '/layoutC'], 'Value', '[13 12]', 'OutDataTypeStr', 'fixdt(0,5,0)');
add_block('simulink/Sources/In1', [m '/probe'], 'SampleTime', '0.015625', 'PortDimensions', '2', 'OutDataTypeStr', 'fixdt(1,11,6)', 'Port', '1', 'Interpolate', 'off');
add_block('simulink/Sinks/Out1', [m '/floorCode'], 'Port', '1');
add_block('simulink/Sinks/Out1', [m '/localCode'], 'Port', '2');
add_block('simulink/Sinks/Out1', [m '/layout'], 'Port', '3');
add_line(m, 'probe/1', 'dm/1', 'autorouting', 'on');
add_line(m, 'dm/1', 'g64a/1', 'autorouting', 'on');
add_line(m, 'dm/2', 'g64b/1', 'autorouting', 'on');
add_line(m, 'g64a/1', 'S/1', 'autorouting', 'on');
add_line(m, 'g64b/1', 'S/2', 'autorouting', 'on');
add_line(m, 'S/1', 'S1/1', 'autorouting', 'on');
add_line(m, 'S1/1', 'S2/1', 'autorouting', 'on');
add_line(m, 'S1/1', 'twoS1/1', 'autorouting', 'on');
add_line(m, 'S/1', 'G/1', 'autorouting', 'on');
add_line(m, 'twoS1/1', 'G/2', 'autorouting', 'on');
add_line(m, 'S2/1', 'G/3', 'autorouting', 'on');
add_line(m, 'g64a/1', 'eight1/1', 'autorouting', 'on');
add_line(m, 'g64b/1', 'eight2/1', 'autorouting', 'on');
add_line(m, 'eight1/1', 'loc1/1', 'autorouting', 'on');
add_line(m, 'G/1', 'loc1/2', 'autorouting', 'on');
add_line(m, 'eight2/1', 'loc2/1', 'autorouting', 'on');
add_line(m, 'G/1', 'loc2/2', 'autorouting', 'on');
add_line(m, 'G/1', 'fq/1', 'autorouting', 'on');
add_line(m, 'fq/1', 'fcast/1', 'autorouting', 'on');
add_line(m, 'fcast/1', 'floorCode/1', 'autorouting', 'on');
add_line(m, 'loc1/1', 'lq1/1', 'autorouting', 'on');
add_line(m, 'loc2/1', 'lq2/1', 'autorouting', 'on');
add_line(m, 'lq1/1', 'lcast1/1', 'autorouting', 'on');
add_line(m, 'lq2/1', 'lcast2/1', 'autorouting', 'on');
add_line(m, 'lcast1/1', 'lmux/1', 'autorouting', 'on');
add_line(m, 'lcast2/1', 'lmux/2', 'autorouting', 'on');
add_line(m, 'lmux/1', 'localCode/1', 'autorouting', 'on');
add_line(m, 'layoutC/1', 'layout/1', 'autorouting', 'on');
end
