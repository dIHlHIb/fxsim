function mdl = build()
%BUILD  Builds the three-probe pressure frame encoder and returns the name of the loaded model.
%  Probe (1-D, 3 lanes, fixdt(1,13,8) V) -> Base fixdt(1,15,10) kPa, Span fixdt(0,15,10) 1-D 3 lanes kPa,
%  Encoding: q = [1.25*Probe(1), 0.75*Probe(2), -0.5*Probe(3)] kPa (exact); Base = min(q) rounded to nearest (ties up)
%  in fixdt(1,11,7) (BaseBits 11: signed, 4 integer bits, 7 fraction bits); Span = q - min(q) rounded to nearest (ties up)
%  in fixdt(0,9,5) per lane (SpanBits 9: unsigned, 4 integer bits, 5 fraction bits). Cost 11 + 3*9 = 38 <= 39.
%  Errors: Base <= 1/256 kPa; lane sum error <= 1/256 + 1/64 = 5/256 kPa < 3/128 kPa.
%  BaseBits and SpanBits fixdt(0,6,1) (11 and 9). Single rate 0.015625 s; no delays, no test stimulus.
mdl = 'pressure_frame_encoder';
if bdIsLoaded(mdl), close_system(mdl, 0); end
load_system('simulink');
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.015625', ...
    'SolverMode', 'SingleTasking', 'SimulationMode', 'normal', 'StartTime', '0');
add_block('simulink/Sources/In1', [mdl '/Probe'], 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(1,13,8)', 'PortDimensions', '3', 'SampleTime', '0.015625');
set_param([mdl '/Probe'], 'Port', '1');
add_block('simulink/Signal Routing/Demux', [mdl '/dm'], 'Outputs', '3');
add_block('simulink/Math Operations/Gain', [mdl '/g1'], 'Gain', '1.25', 'ParamDataTypeStr', 'fixdt(1,8,4)', 'OutDataTypeStr', 'fixdt(1,14,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Gain', [mdl '/g2'], 'Gain', '0.75', 'ParamDataTypeStr', 'fixdt(1,8,4)', 'OutDataTypeStr', 'fixdt(1,14,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Gain', [mdl '/g3'], 'Gain', '-0.5', 'ParamDataTypeStr', 'fixdt(1,8,4)', 'OutDataTypeStr', 'fixdt(1,14,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/MinMax', [mdl '/bmin'], 'Function', 'min', 'Inputs', '3', 'OutDataTypeStr', 'fixdt(1,14,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Sum', [mdl '/d1'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,15,10)', 'OutDataTypeStr', 'fixdt(1,15,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/sq1'], 'OutDataTypeStr', 'fixdt(0,9,5)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Sum', [mdl '/d2'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,15,10)', 'OutDataTypeStr', 'fixdt(1,15,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/sq2'], 'OutDataTypeStr', 'fixdt(0,9,5)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Sum', [mdl '/d3'], 'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,15,10)', 'OutDataTypeStr', 'fixdt(1,15,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/sq3'], 'OutDataTypeStr', 'fixdt(0,9,5)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/bq'], 'OutDataTypeStr', 'fixdt(1,11,7)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Routing/Mux', [mdl '/mux'], 'Inputs', '3');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/span_w'], 'OutDataTypeStr', 'fixdt(0,15,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/base_w'], 'OutDataTypeStr', 'fixdt(1,15,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Gain', [mdl '/z1'], 'Gain', '0', 'ParamDataTypeStr', 'fixdt(1,2,0)', 'OutDataTypeStr', 'fixdt(1,6,1)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Gain', [mdl '/z2'], 'Gain', '0', 'ParamDataTypeStr', 'fixdt(1,2,0)', 'OutDataTypeStr', 'fixdt(1,6,1)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sources/Constant', [mdl '/kb'], 'Value', '11', 'OutDataTypeStr', 'fixdt(0,6,1)');
add_block('simulink/Sources/Constant', [mdl '/ks'], 'Value', '9', 'OutDataTypeStr', 'fixdt(0,6,1)');
add_block('simulink/Math Operations/Sum', [mdl '/bb'], 'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,8,1)', 'OutDataTypeStr', 'fixdt(0,6,1)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Sum', [mdl '/sb'], 'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,8,1)', 'OutDataTypeStr', 'fixdt(0,6,1)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sinks/Out1', [mdl '/Base']);
set_param([mdl '/Base'], 'Port', '1');
add_block('simulink/Sinks/Out1', [mdl '/Span']);
set_param([mdl '/Span'], 'Port', '2');
add_block('simulink/Sinks/Out1', [mdl '/BaseBits']);
set_param([mdl '/BaseBits'], 'Port', '3');
add_block('simulink/Sinks/Out1', [mdl '/SpanBits']);
set_param([mdl '/SpanBits'], 'Port', '4');
add_line(mdl, 'Probe/1', 'dm/1', 'autorouting', 'on');
add_line(mdl, 'dm/1', 'g1/1', 'autorouting', 'on');
add_line(mdl, 'dm/2', 'g2/1', 'autorouting', 'on');
add_line(mdl, 'dm/3', 'g3/1', 'autorouting', 'on');
add_line(mdl, 'g1/1', 'bmin/1', 'autorouting', 'on');
add_line(mdl, 'g2/1', 'bmin/2', 'autorouting', 'on');
add_line(mdl, 'g3/1', 'bmin/3', 'autorouting', 'on');
add_line(mdl, 'g1/1', 'd1/1', 'autorouting', 'on');
add_line(mdl, 'bmin/1', 'd1/2', 'autorouting', 'on');
add_line(mdl, 'd1/1', 'sq1/1', 'autorouting', 'on');
add_line(mdl, 'g2/1', 'd2/1', 'autorouting', 'on');
add_line(mdl, 'bmin/1', 'd2/2', 'autorouting', 'on');
add_line(mdl, 'd2/1', 'sq2/1', 'autorouting', 'on');
add_line(mdl, 'g3/1', 'd3/1', 'autorouting', 'on');
add_line(mdl, 'bmin/1', 'd3/2', 'autorouting', 'on');
add_line(mdl, 'd3/1', 'sq3/1', 'autorouting', 'on');
add_line(mdl, 'bmin/1', 'bq/1', 'autorouting', 'on');
add_line(mdl, 'sq1/1', 'mux/1', 'autorouting', 'on');
add_line(mdl, 'sq2/1', 'mux/2', 'autorouting', 'on');
add_line(mdl, 'sq3/1', 'mux/3', 'autorouting', 'on');
add_line(mdl, 'mux/1', 'span_w/1', 'autorouting', 'on');
add_line(mdl, 'bq/1', 'base_w/1', 'autorouting', 'on');
add_line(mdl, 'dm/1', 'z1/1', 'autorouting', 'on');
add_line(mdl, 'dm/1', 'z2/1', 'autorouting', 'on');
add_line(mdl, 'kb/1', 'bb/1', 'autorouting', 'on');
add_line(mdl, 'z1/1', 'bb/2', 'autorouting', 'on');
add_line(mdl, 'ks/1', 'sb/1', 'autorouting', 'on');
add_line(mdl, 'z2/1', 'sb/2', 'autorouting', 'on');
add_line(mdl, 'base_w/1', 'Base/1', 'autorouting', 'on');
add_line(mdl, 'span_w/1', 'Span/1', 'autorouting', 'on');
add_line(mdl, 'bb/1', 'BaseBits/1', 'autorouting', 'on');
add_line(mdl, 'sb/1', 'SpanBits/1', 'autorouting', 'on');
end
