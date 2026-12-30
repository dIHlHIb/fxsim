function mdl = build()
% Builds, without test stimulus, the Simulink model of the platform gauge encoder: root Inport Heights (fixdt(1,11,6), 4 elements,
% period 0.5 s); root Outports Modes fixdt(1,13,8), Playback fixdt(1,15,8), Widths fixdt(0,5,0), each 4 elements, in that order.
% Widths = [11 10 10 9]: common, pitch, roll, twist field widths (40 bits in all). Returns the name of the loaded model.
mdl = 'platform_gauges';
if bdIsLoaded(mdl), close_system(mdl, 0); end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.5', 'SolverMode', 'SingleTasking', ...
    'StartTime', '0', 'StopTime', '10', 'SimulationMode', 'normal', 'SignalInfNanChecking', 'none', ...
    'IntegerOverflowMsg', 'none', 'IntegerSaturationMsg', 'none', 'ParameterOverflowMsg', 'error', ...
    'ParameterPrecisionLossMsg', 'none', 'BlockReduction', 'off', 'ProdHWDeviceType', 'Intel->x86-64 (Windows64)', ...
    'SaveOutput', 'off', 'SaveState', 'off', 'SaveFinalState', 'off', 'SignalLogging', 'off', 'LoadExternalInput', 'off', 'LoadInitialState', 'off');
add_block('simulink/Sources/In1', [mdl '/Heights'], 'MakeNameUnique', 'off', 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(1,11,6)', 'PortDimensions', '4', 'SampleTime', '0.5', 'Port', '1');
add_block('simulink/Signal Routing/Demux', [mdl '/dm'], 'MakeNameUnique', 'off', 'Outputs', '4');
add_block('simulink/Math Operations/Sum', [mdl '/common_sum'], 'MakeNameUnique', 'off', 'Inputs', '++++', 'AccumDataTypeStr', 'fixdt(1,14,6)', 'OutDataTypeStr', 'fixdt(1,14,6)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [mdl '/common_q'], 'MakeNameUnique', 'off', 'Gain', '1/4', 'ParamDataTypeStr', 'fixdt(1,8,4)', 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/common_field'], 'MakeNameUnique', 'off', 'OutDataTypeStr', 'fixdt(1,11,6)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/common_mode'], 'MakeNameUnique', 'off', 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Sum', [mdl '/pitch_sum'], 'MakeNameUnique', 'off', 'Inputs', '++--', 'AccumDataTypeStr', 'fixdt(1,14,6)', 'OutDataTypeStr', 'fixdt(1,14,6)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [mdl '/pitch_q'], 'MakeNameUnique', 'off', 'Gain', '1/4', 'ParamDataTypeStr', 'fixdt(1,8,4)', 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/pitch_field'], 'MakeNameUnique', 'off', 'OutDataTypeStr', 'fixdt(1,10,5)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/pitch_mode'], 'MakeNameUnique', 'off', 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Sum', [mdl '/roll_sum'], 'MakeNameUnique', 'off', 'Inputs', '+--+', 'AccumDataTypeStr', 'fixdt(1,14,6)', 'OutDataTypeStr', 'fixdt(1,14,6)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [mdl '/roll_q'], 'MakeNameUnique', 'off', 'Gain', '1/4', 'ParamDataTypeStr', 'fixdt(1,8,4)', 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/roll_field'], 'MakeNameUnique', 'off', 'OutDataTypeStr', 'fixdt(1,10,5)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/roll_mode'], 'MakeNameUnique', 'off', 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Sum', [mdl '/twist_sum'], 'MakeNameUnique', 'off', 'Inputs', '+-+-', 'AccumDataTypeStr', 'fixdt(1,14,6)', 'OutDataTypeStr', 'fixdt(1,14,6)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [mdl '/twist_q'], 'MakeNameUnique', 'off', 'Gain', '1/4', 'ParamDataTypeStr', 'fixdt(1,8,4)', 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/twist_field'], 'MakeNameUnique', 'off', 'OutDataTypeStr', 'fixdt(1,9,4)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/twist_mode'], 'MakeNameUnique', 'off', 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Routing/Mux', [mdl '/Modes_mux'], 'MakeNameUnique', 'off', 'Inputs', '4');
add_block('simulink/Sinks/Out1', [mdl '/Modes'], 'MakeNameUnique', 'off', 'Port', '1');
add_block('simulink/Math Operations/Sum', [mdl '/pb0'], 'MakeNameUnique', 'off', 'Inputs', '++++', 'AccumDataTypeStr', 'fixdt(1,15,8)', 'OutDataTypeStr', 'fixdt(1,15,8)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Sum', [mdl '/pb1'], 'MakeNameUnique', 'off', 'Inputs', '++--', 'AccumDataTypeStr', 'fixdt(1,15,8)', 'OutDataTypeStr', 'fixdt(1,15,8)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Sum', [mdl '/pb2'], 'MakeNameUnique', 'off', 'Inputs', '+--+', 'AccumDataTypeStr', 'fixdt(1,15,8)', 'OutDataTypeStr', 'fixdt(1,15,8)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Sum', [mdl '/pb3'], 'MakeNameUnique', 'off', 'Inputs', '+-+-', 'AccumDataTypeStr', 'fixdt(1,15,8)', 'OutDataTypeStr', 'fixdt(1,15,8)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Routing/Mux', [mdl '/Playback_mux'], 'MakeNameUnique', 'off', 'Inputs', '4');
add_block('simulink/Sinks/Out1', [mdl '/Playback'], 'MakeNameUnique', 'off', 'Port', '2');
add_block('simulink/Sources/Constant', [mdl '/widths'], 'MakeNameUnique', 'off', 'Value', '[11 10 10 9]', 'OutDataTypeStr', 'fixdt(0,5,0)', 'VectorParams1D', 'on');
add_block('simulink/Sinks/Out1', [mdl '/Widths'], 'MakeNameUnique', 'off', 'Port', '3');
add_line(mdl, 'Heights/1', 'dm/1', 'autorouting', 'on');
add_line(mdl, 'dm/1', 'common_sum/1', 'autorouting', 'on');
add_line(mdl, 'dm/2', 'common_sum/2', 'autorouting', 'on');
add_line(mdl, 'dm/3', 'common_sum/3', 'autorouting', 'on');
add_line(mdl, 'dm/4', 'common_sum/4', 'autorouting', 'on');
add_line(mdl, 'common_sum/1', 'common_q/1', 'autorouting', 'on');
add_line(mdl, 'common_q/1', 'common_field/1', 'autorouting', 'on');
add_line(mdl, 'common_field/1', 'common_mode/1', 'autorouting', 'on');
add_line(mdl, 'dm/1', 'pitch_sum/1', 'autorouting', 'on');
add_line(mdl, 'dm/2', 'pitch_sum/2', 'autorouting', 'on');
add_line(mdl, 'dm/3', 'pitch_sum/3', 'autorouting', 'on');
add_line(mdl, 'dm/4', 'pitch_sum/4', 'autorouting', 'on');
add_line(mdl, 'pitch_sum/1', 'pitch_q/1', 'autorouting', 'on');
add_line(mdl, 'pitch_q/1', 'pitch_field/1', 'autorouting', 'on');
add_line(mdl, 'pitch_field/1', 'pitch_mode/1', 'autorouting', 'on');
add_line(mdl, 'dm/1', 'roll_sum/1', 'autorouting', 'on');
add_line(mdl, 'dm/2', 'roll_sum/2', 'autorouting', 'on');
add_line(mdl, 'dm/3', 'roll_sum/3', 'autorouting', 'on');
add_line(mdl, 'dm/4', 'roll_sum/4', 'autorouting', 'on');
add_line(mdl, 'roll_sum/1', 'roll_q/1', 'autorouting', 'on');
add_line(mdl, 'roll_q/1', 'roll_field/1', 'autorouting', 'on');
add_line(mdl, 'roll_field/1', 'roll_mode/1', 'autorouting', 'on');
add_line(mdl, 'dm/1', 'twist_sum/1', 'autorouting', 'on');
add_line(mdl, 'dm/2', 'twist_sum/2', 'autorouting', 'on');
add_line(mdl, 'dm/3', 'twist_sum/3', 'autorouting', 'on');
add_line(mdl, 'dm/4', 'twist_sum/4', 'autorouting', 'on');
add_line(mdl, 'twist_sum/1', 'twist_q/1', 'autorouting', 'on');
add_line(mdl, 'twist_q/1', 'twist_field/1', 'autorouting', 'on');
add_line(mdl, 'twist_field/1', 'twist_mode/1', 'autorouting', 'on');
add_line(mdl, 'common_mode/1', 'Modes_mux/1', 'autorouting', 'on');
add_line(mdl, 'pitch_mode/1', 'Modes_mux/2', 'autorouting', 'on');
add_line(mdl, 'roll_mode/1', 'Modes_mux/3', 'autorouting', 'on');
add_line(mdl, 'twist_mode/1', 'Modes_mux/4', 'autorouting', 'on');
add_line(mdl, 'Modes_mux/1', 'Modes/1', 'autorouting', 'on');
add_line(mdl, 'common_mode/1', 'pb0/1', 'autorouting', 'on');
add_line(mdl, 'pitch_mode/1', 'pb0/2', 'autorouting', 'on');
add_line(mdl, 'roll_mode/1', 'pb0/3', 'autorouting', 'on');
add_line(mdl, 'twist_mode/1', 'pb0/4', 'autorouting', 'on');
add_line(mdl, 'common_mode/1', 'pb1/1', 'autorouting', 'on');
add_line(mdl, 'pitch_mode/1', 'pb1/2', 'autorouting', 'on');
add_line(mdl, 'roll_mode/1', 'pb1/3', 'autorouting', 'on');
add_line(mdl, 'twist_mode/1', 'pb1/4', 'autorouting', 'on');
add_line(mdl, 'common_mode/1', 'pb2/1', 'autorouting', 'on');
add_line(mdl, 'pitch_mode/1', 'pb2/2', 'autorouting', 'on');
add_line(mdl, 'roll_mode/1', 'pb2/3', 'autorouting', 'on');
add_line(mdl, 'twist_mode/1', 'pb2/4', 'autorouting', 'on');
add_line(mdl, 'common_mode/1', 'pb3/1', 'autorouting', 'on');
add_line(mdl, 'pitch_mode/1', 'pb3/2', 'autorouting', 'on');
add_line(mdl, 'roll_mode/1', 'pb3/3', 'autorouting', 'on');
add_line(mdl, 'twist_mode/1', 'pb3/4', 'autorouting', 'on');
add_line(mdl, 'pb0/1', 'Playback_mux/1', 'autorouting', 'on');
add_line(mdl, 'pb1/1', 'Playback_mux/2', 'autorouting', 'on');
add_line(mdl, 'pb2/1', 'Playback_mux/3', 'autorouting', 'on');
add_line(mdl, 'pb3/1', 'Playback_mux/4', 'autorouting', 'on');
add_line(mdl, 'Playback_mux/1', 'Playback/1', 'autorouting', 'on');
add_line(mdl, 'widths/1', 'Widths/1', 'autorouting', 'on');
end
