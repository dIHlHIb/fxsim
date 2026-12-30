function mdl = build()
%BUILD Parcel-sorter scale encoder: bridge (mV) -> mass (kg), room (fraction of span).
%   Memoryless discrete design on a 0.125 s grid (no latency, no states).
%   mass = max(0, (bridge - 1/4) * 13/8)            quantised to fixdt(0,9,5)  (step 1/32)
%   room = (12 - mass) / 16                         quantised to fixdt(1,9,8)  (step 1/256)
%   Quantisation is round-to-nearest in exact double arithmetic; the
%   fixed-point conversion then lands exactly on the grid and saturates.
mdl = 'parcel_scale_encoder';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125', 'StartTime', '0', 'StopTime', '10');

% ---- root input
add_block('simulink/Sources/In1', [mdl '/bridge'], 'Position', [30 100 60 114]);
set_param([mdl '/bridge'], 'OutDataTypeStr', 'fixdt(1,14,9)', ...
    'PortDimensions', '1', 'SampleTime', '0.125');

add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/x_real'], ...
    'Position', [100 100 150 114], 'OutDataTypeStr', 'double');

add_block('simulink/Math Operations/Bias', [mdl '/minus_tare'], ...
    'Position', [180 100 230 114], 'Bias', '-1/4');
add_block('simulink/Math Operations/Gain', [mdl '/times_13_8'], ...
    'Position', [260 100 310 114], 'Gain', '13/8');
add_block('simulink/Discontinuities/Saturation', [mdl '/clamp_zero'], ...
    'Position', [340 100 390 114], 'UpperLimit', 'inf', 'LowerLimit', '0');

% ---- mass branch: quantise to 1/32 kg, convert to fixdt(0,9,5)
add_block('simulink/Math Operations/Gain', [mdl '/mass_x32'], ...
    'Position', [440 60 490 74], 'Gain', '32');
add_block('simulink/Math Operations/Rounding Function', [mdl '/mass_round'], ...
    'Position', [520 60 570 74], 'Operator', 'round');
add_block('simulink/Math Operations/Gain', [mdl '/mass_div32'], ...
    'Position', [600 60 650 74], 'Gain', '1/32');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/mass_cast'], ...
    'Position', [680 60 730 74], 'OutDataTypeStr', 'fixdt(0,9,5)', ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sinks/Out1', [mdl '/mass'], 'Position', [780 60 810 74]);
set_param([mdl '/mass'], 'OutDataTypeStr', 'fixdt(0,9,5)', 'SampleTime', '0.125');

% ---- room branch: (12 - mass)/16, quantise to 1/256, convert to fixdt(1,9,8)
add_block('simulink/Math Operations/Gain', [mdl '/neg_mass'], ...
    'Position', [440 160 490 174], 'Gain', '-1');
add_block('simulink/Math Operations/Bias', [mdl '/plus_12'], ...
    'Position', [520 160 570 174], 'Bias', '12');
add_block('simulink/Math Operations/Gain', [mdl '/room_div16'], ...
    'Position', [600 160 650 174], 'Gain', '1/16');
add_block('simulink/Math Operations/Gain', [mdl '/room_x256'], ...
    'Position', [680 160 730 174], 'Gain', '256');
add_block('simulink/Math Operations/Rounding Function', [mdl '/room_round'], ...
    'Position', [760 160 810 174], 'Operator', 'round');
add_block('simulink/Math Operations/Gain', [mdl '/room_div256'], ...
    'Position', [840 160 890 174], 'Gain', '1/256');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/room_cast'], ...
    'Position', [920 160 970 174], 'OutDataTypeStr', 'fixdt(1,9,8)', ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sinks/Out1', [mdl '/room'], 'Position', [1020 160 1050 174]);
set_param([mdl '/room'], 'OutDataTypeStr', 'fixdt(1,9,8)', 'SampleTime', '0.125');

% ---- wiring (single lane, all feedthrough)
L = @(a, b) add_line(mdl, a, b, 'autorouting', 'on');
L('bridge/1', 'x_real/1');
L('x_real/1', 'minus_tare/1');
L('minus_tare/1', 'times_13_8/1');
L('times_13_8/1', 'clamp_zero/1');
L('clamp_zero/1', 'mass_x32/1');
L('mass_x32/1', 'mass_round/1');
L('mass_round/1', 'mass_div32/1');
L('mass_div32/1', 'mass_cast/1');
L('mass_cast/1', 'mass/1');
L('clamp_zero/1', 'neg_mass/1');
L('neg_mass/1', 'plus_12/1');
L('plus_12/1', 'room_div16/1');
L('room_div16/1', 'room_x256/1');
L('room_x256/1', 'room_round/1');
L('room_round/1', 'room_div256/1');
L('room_div256/1', 'room_cast/1');
L('room_cast/1', 'room/1');

end
