function m = build()
% Builds the rail joint-step model and returns its name. The model is left loaded and unsaved.
% Root Inport: motion fixdt(1,8,5), 0.015625 s. Root Outports: level fixdt(1,13,7), swing fixdt(1,13,7),
% levelBits and swingBits fixdt(0,5,0). Levels: 7-bit signed, 4 integer bits (step 1/8); swing: 8-bit signed, 5 integer bits (step 1/8).
m = 'rail_joint_step';
if bdIsLoaded(m), close_system(m, 0); end
new_system(m);
set_param(m, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.015625', ...
    'IntegerOverflowMsg', 'none', 'IntegerSaturationMsg', 'none', ...
    'ParameterOverflowMsg', 'error', 'ParameterPrecisionLossMsg', 'none');
add_block('simulink/Sources/In1', [m '/motion'], 'Port', '1', 'SampleTime', '0.015625', 'OutDataTypeStr', 'fixdt(1,8,5)', 'Interpolate', 'off');
add_block('simulink/Discrete/Unit Delay', [m '/d1'], 'InitialCondition', '0');
add_block('simulink/Discrete/Unit Delay', [m '/d2'], 'InitialCondition', '0');
add_block('simulink/Discrete/Unit Delay', [m '/d3'], 'InitialCondition', '0');
add_block('simulink/Math Operations/Sum', [m '/sumL'], 'Inputs', '++++', 'AccumDataTypeStr', 'fixdt(1,16,5)', 'OutDataTypeStr', 'fixdt(1,16,5)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [m '/meanG'], 'Gain', '0.25', 'ParamDataTypeStr', 'fixdt(1,16,7)', 'OutDataTypeStr', 'fixdt(1,16,7)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Sources/Constant', [m '/halfC'], 'Value', '0.0625', 'OutDataTypeStr', 'fixdt(1,16,7)');
add_block('simulink/Math Operations/Sum', [m '/lvlPre'], 'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,16,7)', 'OutDataTypeStr', 'fixdt(1,16,7)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/lvlQ'], 'OutDataTypeStr', 'fixdt(1,7,3)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/lvlOut'], 'OutDataTypeStr', 'fixdt(1,13,7)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sources/Constant', [m '/swC'], 'Value', '0.0625', 'OutDataTypeStr', 'fixdt(1,16,5)');
add_block('simulink/Math Operations/Sum', [m '/swPre'], 'Inputs', '+-+', 'AccumDataTypeStr', 'fixdt(1,16,5)', 'OutDataTypeStr', 'fixdt(1,16,5)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/swQ'], 'OutDataTypeStr', 'fixdt(1,8,3)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [m '/swOut'], 'OutDataTypeStr', 'fixdt(1,13,7)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sources/Constant', [m '/lBits'], 'Value', '7', 'OutDataTypeStr', 'fixdt(0,5,0)');
add_block('simulink/Sources/Constant', [m '/sBits'], 'Value', '8', 'OutDataTypeStr', 'fixdt(0,5,0)');
add_block('simulink/Sinks/Out1', [m '/level'], 'Port', '1');
add_block('simulink/Sinks/Out1', [m '/swing'], 'Port', '2');
add_block('simulink/Sinks/Out1', [m '/levelBits'], 'Port', '3');
add_block('simulink/Sinks/Out1', [m '/swingBits'], 'Port', '4');
add_line(m, 'motion/1', 'd1/1', 'autorouting', 'on');
add_line(m, 'd1/1', 'd2/1', 'autorouting', 'on');
add_line(m, 'd2/1', 'd3/1', 'autorouting', 'on');
add_line(m, 'motion/1', 'sumL/1', 'autorouting', 'on');
add_line(m, 'd1/1', 'sumL/2', 'autorouting', 'on');
add_line(m, 'd2/1', 'sumL/3', 'autorouting', 'on');
add_line(m, 'd3/1', 'sumL/4', 'autorouting', 'on');
add_line(m, 'sumL/1', 'meanG/1', 'autorouting', 'on');
add_line(m, 'meanG/1', 'lvlPre/1', 'autorouting', 'on');
add_line(m, 'halfC/1', 'lvlPre/2', 'autorouting', 'on');
add_line(m, 'lvlPre/1', 'lvlQ/1', 'autorouting', 'on');
add_line(m, 'lvlQ/1', 'lvlOut/1', 'autorouting', 'on');
add_line(m, 'lvlOut/1', 'level/1', 'autorouting', 'on');
add_line(m, 'motion/1', 'swPre/1', 'autorouting', 'on');
add_line(m, 'd3/1', 'swPre/2', 'autorouting', 'on');
add_line(m, 'swC/1', 'swPre/3', 'autorouting', 'on');
add_line(m, 'swPre/1', 'swQ/1', 'autorouting', 'on');
add_line(m, 'swQ/1', 'swOut/1', 'autorouting', 'on');
add_line(m, 'swOut/1', 'swing/1', 'autorouting', 'on');
add_line(m, 'lBits/1', 'levelBits/1', 'autorouting', 'on');
add_line(m, 'sBits/1', 'swingBits/1', 'autorouting', 'on');
end
