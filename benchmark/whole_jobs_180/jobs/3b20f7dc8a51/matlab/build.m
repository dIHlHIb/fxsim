function mdl = build()
%BUILD  Rinse-flow trim controller (decaying trim with bounded, floored update).
%   Returns the name of the loaded Simulink model. No arguments, no test
%   stimulus, no external files.
%
%   Per tick k (period 0.125 s), with Y = trim word of previous tick (units 1/64 V):
%     s  = 7/8 * Y/64 + 3/16 * (demand - flow)          [V]
%     s  = min(max(s, -3), 5)                            [V]
%     Y  = floor(64*s)                                    (trim = Y/64, fixdt(1,11,6))
%   Every step is an exact dyadic operation in double precision (all operands are
%   multiples of 1/32 V or 1/64 V with bounded magnitude), so the arithmetic is exact.

mdl = 'rinse_trim_ctrl';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
open_system(mdl);

Ts = '0.125';
inT  = 'fixdt(1,13,5)';
outT = 'fixdt(1,11,6)';

% ---- root ports -------------------------------------------------------------
add_block('simulink/Sources/In1', [mdl '/demand'], 'Position', [30 40 60 54]);
set_param([mdl '/demand'], 'Port', '1', 'OutDataTypeStr', inT, 'PortDimensions', '1', ...
    'SampleTime', Ts, 'Interpolate', 'off');
add_block('simulink/Sources/In1', [mdl '/flow'], 'Position', [30 120 60 134]);
set_param([mdl '/flow'], 'Port', '2', 'OutDataTypeStr', inT, 'PortDimensions', '1', ...
    'SampleTime', Ts, 'Interpolate', 'off');
add_block('simulink/Sinks/Out1', [mdl '/trim'], 'Position', [980 80 1010 94]);
set_param([mdl '/trim'], 'Port', '1', 'OutDataTypeStr', outT, 'PortDimensions', '1', ...
    'SampleTime', Ts);

% ---- measured-flow error in double (exact) ----------------------------------
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/cvt_demand'], ...
    'OutDataTypeStr', 'double', 'Position', [100 40 150 60]);
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/cvt_flow'], ...
    'OutDataTypeStr', 'double', 'Position', [100 120 150 140]);
add_block('simulink/Math Operations/Sum', [mdl '/err'], ...
    'Inputs', '+-', 'Position', [200 80 230 110]);
add_block('simulink/Math Operations/Gain', [mdl '/gain_err'], ...
    'Gain', '3/16', 'Position', [270 80 320 110]);

% ---- decaying previous trim ---------------------------------------------------
add_block('simulink/Discrete/Unit Delay', [mdl '/prev_trim'], ...
    'InitialCondition', '-0.5', 'SampleTime', Ts, 'Position', [270 200 310 230]);
add_block('simulink/Math Operations/Gain', [mdl '/gain_decay'], ...
    'Gain', '7/8', 'Position', [350 200 400 230]);

% ---- combine, bound, quantize -------------------------------------------------
add_block('simulink/Math Operations/Sum', [mdl '/sum'], ...
    'Inputs', '++', 'Position', [440 100 470 150]);
add_block('simulink/Discontinuities/Saturation', [mdl '/bound'], ...
    'UpperLimit', '5', 'LowerLimit', '-3', 'Position', [500 100 540 130]);
add_block('simulink/Math Operations/Gain', [mdl '/to_units'], ...
    'Gain', '64', 'Position', [570 100 620 130]);
add_block('simulink/Math Operations/Rounding Function', [mdl '/round_down'], ...
    'Operator', 'floor', 'Position', [650 100 700 130]);
add_block('simulink/Math Operations/Gain', [mdl '/to_volts'], ...
    'Gain', '1/64', 'Position', [730 100 780 130]);
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/cvt_out'], ...
    'OutDataTypeStr', outT, 'Position', [820 100 870 130]);

% ---- wiring -------------------------------------------------------------------
add_line(mdl, 'demand/1', 'cvt_demand/1');
add_line(mdl, 'flow/1', 'cvt_flow/1');
add_line(mdl, 'cvt_demand/1', 'err/1');
add_line(mdl, 'cvt_flow/1', 'err/2');
add_line(mdl, 'err/1', 'gain_err/1');
add_line(mdl, 'prev_trim/1', 'gain_decay/1');
add_line(mdl, 'gain_decay/1', 'sum/1');
add_line(mdl, 'gain_err/1', 'sum/2');
add_line(mdl, 'sum/1', 'bound/1');
add_line(mdl, 'bound/1', 'to_units/1');
add_line(mdl, 'to_units/1', 'round_down/1');
add_line(mdl, 'round_down/1', 'to_volts/1');
add_line(mdl, 'to_volts/1', 'cvt_out/1');
add_line(mdl, 'cvt_out/1', 'trim/1');
add_line(mdl, 'to_volts/1', 'prev_trim/1');

% ---- solver: fixed-step discrete at 0.125 s ---------------------------------
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts);
Simulink.BlockDiagram.arrangeSystem(mdl);
end
