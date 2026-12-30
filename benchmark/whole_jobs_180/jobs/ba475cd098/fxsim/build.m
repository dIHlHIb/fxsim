function name = build()
%BUILD  Dual-range travel gauge (no test stimulus). Returns the loaded model name.
%   Trim range below 24 kPa: travel = -10 + 1.25 p, field fixdt(1,12,6).
%   Bulk range from 24 kPa: travel = 2.125 p - 31, field fixdt(1,13,5).
%   Output travel fixdt(1,19,10); trimBits = 12, bulkBits = 13 in fixdt(0,6,1).
%   All blocks are stateless: the model is purely combinational, sample time 0.5 s.
name = 'dual_range_gauge';
load_system('simulink');
if bdIsLoaded(name), close_system(name, 0); end
new_system(name);
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.5', 'SolverMode', 'SingleTasking', 'StartTime', '0', ...
    'SimulationMode', 'normal', 'SignalInfNanChecking', 'none', ...
    'IntegerOverflowMsg', 'none', 'IntegerSaturationMsg', 'none', ...
    'ParameterOverflowMsg', 'error', 'ParameterPrecisionLossMsg', 'none', ...
    'BlockReduction', 'off', 'ProdHWDeviceType', 'Intel->x86-64 (Windows64)');
blocks = {
    {'pressure','simulink/Sources/In1',{'Port', '1', 'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(0,12,6)', 'PortDimensions', '1', 'SampleTime', '0.5'}},
    {'p_trim','simulink/Discontinuities/Saturation',{'LowerLimit', '0', 'UpperLimit', '24', 'OutDataTypeStr', 'fixdt(0,12,6)'}},
    {'trim_slope','simulink/Math Operations/Gain',{'Gain', '1.25', 'ParamDataTypeStr', 'fixdt(0,4,2)', 'OutDataTypeStr', 'fixdt(0,16,8)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'}},
    {'m10','simulink/Sources/Constant',{'Value', '-10', 'OutDataTypeStr', 'fixdt(1,8,0)'}},
    {'trim_lin','simulink/Math Operations/Sum',{'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,16,8)', 'OutDataTypeStr', 'fixdt(1,16,8)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'}},
    {'trim_field','simulink/Signal Attributes/Data Type Conversion',{'OutDataTypeStr', 'fixdt(1,12,6)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'}},
    {'bulk_slope','simulink/Math Operations/Gain',{'Gain', '2.125', 'ParamDataTypeStr', 'fixdt(0,6,3)', 'OutDataTypeStr', 'fixdt(0,17,9)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'}},
    {'m31','simulink/Sources/Constant',{'Value', '-31', 'OutDataTypeStr', 'fixdt(1,8,0)'}},
    {'bulk_lin','simulink/Math Operations/Sum',{'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,18,9)', 'OutDataTypeStr', 'fixdt(1,18,9)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'}},
    {'bulk_field','simulink/Signal Attributes/Data Type Conversion',{'OutDataTypeStr', 'fixdt(1,13,5)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'}},
    {'in_trim','simulink/Logic and Bit Operations/Compare To Constant',{'relop', '<', 'const', '24'}},
    {'trim_dec','simulink/Signal Attributes/Data Type Conversion',{'OutDataTypeStr', 'fixdt(1,19,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'}},
    {'bulk_dec','simulink/Signal Attributes/Data Type Conversion',{'OutDataTypeStr', 'fixdt(1,19,10)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'}},
    {'travel_sel','simulink/Signal Routing/Switch',{'Criteria', 'u2 ~= 0', 'OutDataTypeStr', 'fixdt(1,19,10)'}},
    {'trimBits_c','simulink/Sources/Constant',{'Value', '12', 'OutDataTypeStr', 'fixdt(0,6,1)'}},
    {'bulkBits_c','simulink/Sources/Constant',{'Value', '13', 'OutDataTypeStr', 'fixdt(0,6,1)'}},
    {'travel','simulink/Sinks/Out1',{'Port', '1', 'OutDataTypeStr', 'fixdt(1,19,10)'}},
    {'trimBits','simulink/Sinks/Out1',{'Port', '2', 'OutDataTypeStr', 'fixdt(0,6,1)'}},
    {'bulkBits','simulink/Sinks/Out1',{'Port', '3', 'OutDataTypeStr', 'fixdt(0,6,1)'}}};
wires = {
    {'pressure',1,'p_trim',1},
    {'p_trim',1,'trim_slope',1},
    {'trim_slope',1,'trim_lin',1},
    {'m10',1,'trim_lin',2},
    {'trim_lin',1,'trim_field',1},
    {'pressure',1,'bulk_slope',1},
    {'bulk_slope',1,'bulk_lin',1},
    {'m31',1,'bulk_lin',2},
    {'bulk_lin',1,'bulk_field',1},
    {'pressure',1,'in_trim',1},
    {'trim_field',1,'trim_dec',1},
    {'bulk_field',1,'bulk_dec',1},
    {'trim_dec',1,'travel_sel',1},
    {'in_trim',1,'travel_sel',2},
    {'bulk_dec',1,'travel_sel',3},
    {'travel_sel',1,'travel',1},
    {'trimBits_c',1,'trimBits',1},
    {'bulkBits_c',1,'bulkBits',1}};
for j = 1:numel(blocks)
    b = blocks{j};
    add_block(b{2}, [name '/' b{1}], b{3}{:});
end
for j = 1:numel(wires)
    w = wires{j};
    add_line(name, sprintf('%s/%d', w{1}, w{2}), sprintf('%s/%d', w{3}, w{4}));
end
end
