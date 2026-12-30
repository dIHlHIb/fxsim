function mdl = build()
%BUILD  Bipolar bridge-strain scaler with fixed widths GainBits=7, DataBits=10.
%
%   Stored gain  : 91/128 V/mV exactly (7 unsigned fraction bits, Scale fixdt(0,9,8)).
%   Level sample : signed 10-bit, 4 integer bits incl. sign, grid 2^-6 V.
%   Charge check : g + 2d = 7 + 20 = 27 bits.
%
%   Level = clip(floor(((Bridge - 0.5) * G + 0.375) * 64) / 64, -8, 8 - 1/64)
%   The offset (-0.5 mV) is removed before the gain. All blocks are
%   combinational (no state, no latency). Only root ports are exposed.

Ts  = 0.001953125;          % 1/512 s
mdl = 'bridge_strain_logger';

if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);

% Solver: fixed-step discrete at Ts
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', num2str(Ts, '%.17g'));

% ---- root inport --------------------------------------------------------
add_block('simulink/Sources/In1', [mdl '/Bridge'], ...
    'Position', [30 60 60 74]);
set_param([mdl '/Bridge'], 'OutDataTypeStr', 'fixdt(1,13,8)', ...
    'SampleTime', num2str(Ts, '%.17g'), 'PortDimensions', '1');

% bridge word -> double (exact: value = word * 2^-8 mV)
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/ToDouble'], ...
    'Position', [100 55 160 80]);
set_param([mdl '/ToDouble'], 'OutDataTypeStr', 'double');

% sensor-side offset removal: B - 0.5 mV
add_block('simulink/Math Operations/Bias', [mdl '/RemoveOffset'], ...
    'Position', [190 55 240 80]);
set_param([mdl '/RemoveOffset'], 'Bias', '-0.5');

% gain: (B-0.5) * 91/128 * 2^6  (= 45.5 ), scaled to 1/64 V units
add_block('simulink/Math Operations/Gain', [mdl '/GainTimes64'], ...
    'Position', [270 55 320 80]);
set_param([mdl '/GainTimes64'], 'Gain', '45.5');

% add 0.375 V * 64 = 24 (offset term)
add_block('simulink/Math Operations/Bias', [mdl '/AddOffset'], ...
    'Position', [350 55 400 80]);
set_param([mdl '/AddOffset'], 'Bias', '24');

% round down to the 2^-6 V grid
add_block('simulink/Math Operations/Rounding Function', [mdl '/RoundDown'], ...
    'Position', [430 55 480 80]);
set_param([mdl '/RoundDown'], 'Operator', 'floor');

% saturate to [-8, 8 - 1/64] V  -> integer range [-512, 511]
add_block('simulink/Discontinuities/Saturation', [mdl '/SatSample'], ...
    'Position', [510 55 560 80]);
set_param([mdl '/SatSample'], 'UpperLimit', '511', 'LowerLimit', '-512');

% back to volts
add_block('simulink/Math Operations/Gain', [mdl '/ToVolts'], ...
    'Position', [590 55 640 80]);
set_param([mdl '/ToVolts'], 'Gain', '0.015625');

% Level port type fixdt(1,12,8)
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/ToLevel'], ...
    'Position', [670 55 730 80]);
set_param([mdl '/ToLevel'], 'OutDataTypeStr', 'fixdt(1,12,8)', ...
    'RndMeth', 'Floor', 'DoSatur', 'on');

% ---- constants ----------------------------------------------------------
add_block('simulink/Sources/Constant', [mdl '/ScaleConst'], ...
    'Position', [670 130 720 150]);
set_param([mdl '/ScaleConst'], 'Value', '91/128', ...
    'OutDataTypeStr', 'fixdt(0,9,8)', 'SampleTime', num2str(Ts, '%.17g'));

add_block('simulink/Sources/Constant', [mdl '/GainBitsConst'], ...
    'Position', [670 190 720 210]);
set_param([mdl '/GainBitsConst'], 'Value', '7', ...
    'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', num2str(Ts, '%.17g'));

add_block('simulink/Sources/Constant', [mdl '/DataBitsConst'], ...
    'Position', [670 250 720 270]);
set_param([mdl '/DataBitsConst'], 'Value', '10', ...
    'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', num2str(Ts, '%.17g'));

% ---- root outports ------------------------------------------------------
add_block('simulink/Sinks/Out1', [mdl '/Level'], 'Position', [800 55 830 70]);
set_param([mdl '/Level'], 'Port', '1', 'OutDataTypeStr', 'fixdt(1,12,8)', ...
    'SampleTime', num2str(Ts, '%.17g'));

add_block('simulink/Sinks/Out1', [mdl '/Scale'], 'Position', [800 130 830 145]);
set_param([mdl '/Scale'], 'Port', '2', 'OutDataTypeStr', 'fixdt(0,9,8)', ...
    'SampleTime', num2str(Ts, '%.17g'));

add_block('simulink/Sinks/Out1', [mdl '/GainBits'], 'Position', [800 190 830 205]);
set_param([mdl '/GainBits'], 'Port', '3', 'OutDataTypeStr', 'fixdt(0,5,0)', ...
    'SampleTime', num2str(Ts, '%.17g'));

add_block('simulink/Sinks/Out1', [mdl '/DataBits'], 'Position', [800 250 830 265]);
set_param([mdl '/DataBits'], 'Port', '4', 'OutDataTypeStr', 'fixdt(0,5,0)', ...
    'SampleTime', num2str(Ts, '%.17g'));

% ---- wiring -------------------------------------------------------------
chain = {'Bridge','ToDouble','RemoveOffset','GainTimes64','AddOffset', ...
         'RoundDown','SatSample','ToVolts','ToLevel','Level'};
for i = 1:numel(chain)-1
    add_line(mdl, [chain{i} '/1'], [chain{i+1} '/1'], 'autorouting', 'on');
end
add_line(mdl, 'ScaleConst/1',    'Scale/1',    'autorouting', 'on');
add_line(mdl, 'GainBitsConst/1', 'GainBits/1', 'autorouting', 'on');
add_line(mdl, 'DataBitsConst/1', 'DataBits/1', 'autorouting', 'on');

% sanity: model must compile
set_param(mdl, 'SimulationCommand', 'update');
end
