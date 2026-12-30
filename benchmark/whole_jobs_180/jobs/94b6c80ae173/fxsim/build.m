function mdl = build()
% Bow and flutter targets of a moving web, quantised for an 18-bit link (bow 10 bits, flutter 8 bits).
% Builds the model in memory with no test stimulus and returns its name; the model stays loaded.
% Root Inport edges (fixdt(1,13,7), 2 lines, 0.03125 s); root Outports bow, flutter (fixdt(1,15,0) raw codes),
% bowBits, flutterBits (fixdt(0,5,0) constants 10 and 8).
mdl = 'web_bow_flutter';
load_system('simulink');
if bdIsLoaded(mdl), close_system(mdl, 0); end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.03125', 'SolverMode', 'SingleTasking');

add_block('simulink/Sources/In1', [mdl '/edges'], 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(1,13,7)', 'PortDimensions', '2', 'SampleTime', '0.03125');
add_block('simulink/Signal Routing/Demux', [mdl '/split'], 'Outputs', '2');
add_block('simulink/Math Operations/Sum', [mdl '/S'], 'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,14,7)', 'OutDataTypeStr', 'fixdt(1,14,7)');
add_block('simulink/Math Operations/Sum', [mdl '/D'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,14,7)', 'OutDataTypeStr', 'fixdt(1,14,7)');
add_block('simulink/Discrete/Unit Delay', [mdl '/S1'], 'InitialCondition', '0');
add_block('simulink/Discrete/Unit Delay', [mdl '/S2'], 'InitialCondition', '0');
add_block('simulink/Discrete/Unit Delay', [mdl '/D1'], 'InitialCondition', '0');
add_block('simulink/Discrete/Unit Delay', [mdl '/D2b'], 'InitialCondition', '0');
add_block('simulink/Math Operations/Gain', [mdl '/g8a'], 'Gain', '8', 'ParamDataTypeStr', 'fixdt(1,8,0)', 'OutDataTypeStr', 'fixdt(1,20,7)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Gain', [mdl '/g16'], 'Gain', '16', 'ParamDataTypeStr', 'fixdt(1,8,0)', 'OutDataTypeStr', 'fixdt(1,20,7)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Gain', [mdl '/g8b'], 'Gain', '8', 'ParamDataTypeStr', 'fixdt(1,8,0)', 'OutDataTypeStr', 'fixdt(1,20,7)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Sum', [mdl '/bsum'], 'Inputs', '+++', 'AccumDataTypeStr', 'fixdt(1,20,7)', 'OutDataTypeStr', 'fixdt(1,20,7)');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/bq'], 'OutDataTypeStr', 'fixdt(1,10,0)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/bowc'], 'OutDataTypeStr', 'fixdt(1,15,0)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Sum', [mdl '/dd'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,15,7)', 'OutDataTypeStr', 'fixdt(1,15,7)');
add_block('simulink/Math Operations/Gain', [mdl '/g4'], 'Gain', '4', 'ParamDataTypeStr', 'fixdt(1,8,0)', 'OutDataTypeStr', 'fixdt(1,20,7)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/fq'], 'OutDataTypeStr', 'fixdt(1,8,0)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/flutc'], 'OutDataTypeStr', 'fixdt(1,15,0)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sources/Constant', [mdl '/cbowBits'], 'Value', '10', 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', '0.03125');
add_block('simulink/Sources/Constant', [mdl '/cflutterBits'], 'Value', '8', 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', '0.03125');
add_block('simulink/Sinks/Out1', [mdl '/bow'], 'Port', '1');
add_block('simulink/Sinks/Out1', [mdl '/flutter'], 'Port', '2');
add_block('simulink/Sinks/Out1', [mdl '/bowBits'], 'Port', '3');
add_block('simulink/Sinks/Out1', [mdl '/flutterBits'], 'Port', '4');

add_line(mdl, 'edges/1', 'split/1', 'autorouting', 'on');
add_line(mdl, 'split/1', 'S/1', 'autorouting', 'on');
add_line(mdl, 'split/2', 'S/2', 'autorouting', 'on');
add_line(mdl, 'split/1', 'D/1', 'autorouting', 'on');
add_line(mdl, 'split/2', 'D/2', 'autorouting', 'on');
add_line(mdl, 'S/1', 'S1/1', 'autorouting', 'on');
add_line(mdl, 'S1/1', 'S2/1', 'autorouting', 'on');
add_line(mdl, 'D/1', 'D1/1', 'autorouting', 'on');
add_line(mdl, 'D1/1', 'D2b/1', 'autorouting', 'on');
add_line(mdl, 'S/1', 'g8a/1', 'autorouting', 'on');
add_line(mdl, 'S1/1', 'g16/1', 'autorouting', 'on');
add_line(mdl, 'S2/1', 'g8b/1', 'autorouting', 'on');
add_line(mdl, 'g8a/1', 'bsum/1', 'autorouting', 'on');
add_line(mdl, 'g16/1', 'bsum/2', 'autorouting', 'on');
add_line(mdl, 'g8b/1', 'bsum/3', 'autorouting', 'on');
add_line(mdl, 'bsum/1', 'bq/1', 'autorouting', 'on');
add_line(mdl, 'bq/1', 'bowc/1', 'autorouting', 'on');
add_line(mdl, 'D/1', 'dd/1', 'autorouting', 'on');
add_line(mdl, 'D2b/1', 'dd/2', 'autorouting', 'on');
add_line(mdl, 'dd/1', 'g4/1', 'autorouting', 'on');
add_line(mdl, 'g4/1', 'fq/1', 'autorouting', 'on');
add_line(mdl, 'fq/1', 'flutc/1', 'autorouting', 'on');
add_line(mdl, 'bowc/1', 'bow/1', 'autorouting', 'on');
add_line(mdl, 'flutc/1', 'flutter/1', 'autorouting', 'on');
add_line(mdl, 'cbowBits/1', 'bowBits/1', 'autorouting', 'on');
add_line(mdl, 'cflutterBits/1', 'flutterBits/1', 'autorouting', 'on');
end
