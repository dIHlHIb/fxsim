function mdl = build()
% Bipolar bridge scaling: Level = floor(((Bridge - 0.5) * 91/128 + 0.375) on a 2^-6 grid,
% saturated to [-8, 8-2^-6]; Scale = 91/128 (7-bit unsigned fraction); GainBits = 7; DataBits = 10.
% No test stimulus: Bridge is a root Inport, the four results are root Outports 1..4.
mdl = 'bridge_scale_gain';
if bdIsLoaded(mdl), close_system(mdl, 0); end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.001953125', 'SaveOutput', 'on', 'SaveTime', 'on', 'SaveState', 'off', ...
    'SignalLogging', 'off', 'LoadExternalInput', 'off', 'LoadInitialState', 'off', ...
    'IntegerOverflowMsg', 'none', 'IntegerSaturationMsg', 'none', ...
    'ParameterOverflowMsg', 'error', 'ParameterPrecisionLossMsg', 'none', ...
    'SignalInfNanChecking', 'none');

L_IN1   = 'simulink/Sources/In1';
L_CONST = 'simulink/Sources/Constant';
L_SUM   = 'simulink/Math Operations/Sum';
L_GAIN  = 'simulink/Math Operations/Gain';
L_DTC   = 'simulink/Signal Attributes/Data Type Conversion';
L_OUT   = 'simulink/Sinks/Out1';

% name, library, dialog parameters (name, value pairs)
blocks = {
  'Bridge',    L_IN1,   {'Interpolate','off','OutDataTypeStr','fixdt(1,13,8)','PortDimensions','1','SampleTime','0.001953125'}
  'c_half',    L_CONST, {'OutDataTypeStr','fixdt(0,1,1)','Value','0.5'}
  'Offset',    L_SUM,   {'Inputs','+-','AccumDataTypeStr','fixdt(1,15,8)','OutDataTypeStr','fixdt(1,15,8)','RndMeth','Floor','SaturateOnIntegerOverflow','off'}
  'Gain',      L_GAIN,  {'Gain','0.7109375','OutDataTypeStr','fixdt(1,22,15)','ParamDataTypeStr','fixdt(0,7,7)','RndMeth','Floor','SaturateOnIntegerOverflow','off'}
  'c_bias',    L_CONST, {'OutDataTypeStr','fixdt(0,3,3)','Value','0.375'}
  'Add',       L_SUM,   {'Inputs','++','AccumDataTypeStr','fixdt(1,22,15)','OutDataTypeStr','fixdt(1,22,15)','RndMeth','Floor','SaturateOnIntegerOverflow','off'}
  'ToGrid',    L_DTC,   {'OutDataTypeStr','fixdt(1,10,6)','RndMeth','Floor','SaturateOnIntegerOverflow','on'}
  'ToLevel',   L_DTC,   {'OutDataTypeStr','fixdt(1,12,8)','RndMeth','Floor','SaturateOnIntegerOverflow','on'}
  'Level',     L_OUT,   {'OutDataTypeStr','fixdt(1,12,8)'}
  'c_scale',   L_CONST, {'OutDataTypeStr','fixdt(0,9,8)','Value','0.7109375'}
  'Scale',     L_OUT,   {'OutDataTypeStr','fixdt(0,9,8)'}
  'c_gbits',   L_CONST, {'OutDataTypeStr','fixdt(0,5,0)','Value','7'}
  'GainBits',  L_OUT,   {'OutDataTypeStr','fixdt(0,5,0)'}
  'c_dbits',   L_CONST, {'OutDataTypeStr','fixdt(0,5,0)','Value','10'}
  'DataBits',  L_OUT,   {'OutDataTypeStr','fixdt(0,5,0)'}
};
for j = 1:size(blocks, 1)
    add_block(blocks{j,2}, [mdl '/' blocks{j,1}], blocks{j,3}{:});
end

% source, source port, destination, destination port
wires = {
  'Bridge',   1, 'Offset',   1
  'c_half',   1, 'Offset',   2
  'Offset',   1, 'Gain',     1
  'Gain',     1, 'Add',      1
  'c_bias',   1, 'Add',      2
  'Add',      1, 'ToGrid',   1
  'ToGrid',   1, 'ToLevel',  1
  'ToLevel',  1, 'Level',    1
  'c_scale',  1, 'Scale',    1
  'c_gbits',  1, 'GainBits', 1
  'c_dbits',  1, 'DataBits', 1
};
for j = 1:size(wires, 1)
    add_line(mdl, sprintf('%s/%d', wires{j,1}, wires{j,2}), sprintf('%s/%d', wires{j,3}, wires{j,4}));
end

% root Outport order: Level = 1, Scale = 2, GainBits = 3, DataBits = 4
set_param([mdl '/Level'], 'Port', '1');
set_param([mdl '/Scale'], 'Port', '2');
set_param([mdl '/GainBits'], 'Port', '3');
set_param([mdl '/DataBits'], 'Port', '4');
set_param([mdl '/Bridge'], 'Port', '1');
end
