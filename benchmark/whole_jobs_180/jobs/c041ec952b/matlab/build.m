function mdl = build()
%BUILD  Heater test stand telemetry model (ordinary discrete Simulink model).
%
%   Drop  (fixdt(1,13,8), mV, 1 component)  -> v = q/256 mV
%   m     = v - 0.125 mV                    (zero-offset correction, exact)
%   Current = (3/8)*m        mA   -> Outport fixdt(1,8,5)  (step 1/32, err <= 1/64)
%   Heat    = 2*Current^2    mW   -> Outport fixdt(0,8,3)  (step 1/8,  err <  1/16)
%
%   Link budget: 8 + 8 = 16 bits per tick.
%   All arithmetic before the output casts is double precision, which is exact
%   for every legal input (dyadic values with at most ~30 significant bits).
%   The output casts round to nearest.  No states, no latency, T = 0.125 s.

mdl = 'heater_telemetry';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);

Ts = '0.125';

% ---- root inport -----------------------------------------------------------
inD = [mdl '/Drop'];
add_block('simulink/Sources/In1', inD, 'Position', [30 80 60 94]);
set_param(inD, 'Port', '1', 'PortDimensions', '1', 'SampleTime', Ts, ...
    'OutDataTypeStr', 'fixdt(1,13,8)');

% ---- exact conversion to double -------------------------------------------
toD = [mdl '/ToDouble'];
add_block('simulink/Signal Attributes/Data Type Conversion', toD, 'Position', [100 75 150 100]);
set_param(toD, 'OutDataTypeStr', 'double', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'off');

% ---- zero offset correction: m = v - 0.125 ---------------------------------
offC = [mdl '/ZeroOffset'];
add_block('simulink/Sources/Constant', offC, 'Position', [100 130 140 150]);
set_param(offC, 'Value', '0.125', 'OutDataTypeStr', 'double', 'SampleTime', Ts);

sumM = [mdl '/CorrectedDrop'];
add_block('simulink/Math Operations/Sum', sumM, 'Position', [190 80 220 110]);
set_param(sumM, 'Inputs', '+-', 'OutDataTypeStr', 'double', ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'off');

% ---- current path: I = 3/8 * m ---------------------------------------------
gI = [mdl '/CurrentGain'];
add_block('simulink/Math Operations/Gain', gI, 'Position', [260 75 300 105]);
set_param(gI, 'Gain', '3/8', 'OutDataTypeStr', 'double', ...
    'ParamDataTypeStr', 'double');

cI = [mdl '/CurrentCast'];
add_block('simulink/Signal Attributes/Data Type Conversion', cI, 'Position', [330 75 380 105]);
set_param(cI, 'OutDataTypeStr', 'fixdt(1,8,5)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'off');

outC = [mdl '/Current'];
add_block('simulink/Sinks/Out1', outC, 'Position', [420 80 450 94]);
set_param(outC, 'Port', '1', 'PortDimensions', '1', 'SampleTime', Ts, 'OutDataTypeStr', 'fixdt(1,8,5)');

% ---- heat path: H = 2*(3/8*m)^2 = 9/32 * m^2 ------------------------------
sq = [mdl '/Square'];
add_block('simulink/Math Operations/Product', sq, 'Position', [260 160 300 200]);
set_param(sq, 'Inputs', '2', 'OutDataTypeStr', 'double', ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'off');

gH = [mdl '/HeatGain'];
add_block('simulink/Math Operations/Gain', gH, 'Position', [330 160 370 190]);
set_param(gH, 'Gain', '9/32', 'OutDataTypeStr', 'double', ...
    'ParamDataTypeStr', 'double');

cH = [mdl '/HeatCast'];
add_block('simulink/Signal Attributes/Data Type Conversion', cH, 'Position', [400 160 450 190]);
set_param(cH, 'OutDataTypeStr', 'fixdt(0,8,3)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'off');

outH = [mdl '/Heat'];
add_block('simulink/Sinks/Out1', outH, 'Position', [500 165 530 179]);
set_param(outH, 'Port', '2', 'PortDimensions', '1', 'SampleTime', Ts, 'OutDataTypeStr', 'fixdt(0,8,3)');

% ---- wiring ----------------------------------------------------------------
add_line(mdl, 'Drop/1', 'ToDouble/1');
add_line(mdl, 'ToDouble/1', 'CorrectedDrop/1');
add_line(mdl, 'ZeroOffset/1', 'CorrectedDrop/2');
add_line(mdl, 'CorrectedDrop/1', 'CurrentGain/1');
add_line(mdl, 'CurrentGain/1', 'CurrentCast/1');
add_line(mdl, 'CurrentCast/1', 'Current/1');
add_line(mdl, 'CorrectedDrop/1', 'Square/1');
add_line(mdl, 'CorrectedDrop/1', 'Square/2');
add_line(mdl, 'Square/1', 'HeatGain/1');
add_line(mdl, 'HeatGain/1', 'HeatCast/1');
add_line(mdl, 'HeatCast/1', 'Heat/1');

% ---- solver: fixed-step discrete, T = 0.125 s, start at 0 -------------------
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'StartTime', '0', ...
    'SaveFormat', 'Dataset', 'SaveOutput', 'on', 'SaveTime', 'on');
end
