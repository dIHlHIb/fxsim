function mdl = build()
% Stray-echo rejecter: running median of the three most recent Echo readings
% (current + two previous, zero-initialised), then saturation to [-6.25, 6.25] mm.
% Fixed-step discrete, period 0.0625 s. Built in memory, no files written.
mdl = 'stray_echo_reject';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0625', 'StartTime', '0', 'StopTime', '10');

dt = 'fixdt(1,9,4)';
ts = '0.0625';

% Root ports
inE = add_block('simulink/Sources/In1', [mdl '/Echo'], 'Position', [30 80 60 94]);
set_param(inE, 'OutDataTypeStr', dt, 'PortDimensions', '1', 'SampleTime', ts);

% History: d1 = Echo[k-1], d2 = Echo[k-2]
d1 = add_block('simulink/Discrete/Unit Delay', [mdl '/Delay1'], 'Position', [110 40 150 70]);
set_param(d1, 'InitialCondition', '0', 'SampleTime', ts);
d2 = add_block('simulink/Discrete/Unit Delay', [mdl '/Delay2'], 'Position', [110 120 150 150]);
set_param(d2, 'InitialCondition', '0', 'SampleTime', ts);

% median(a,b,c) = max( min(a,b), min( max(a,b), c ) ), a=Echo, b=Echo[k-1], c=Echo[k-2]
mnAB = add_block('simulink/Math Operations/MinMax', [mdl '/MinAB'], 'Position', [220 40 250 70]);
set_param(mnAB, 'Function', 'min', 'Inputs', '2', 'OutDataTypeStr', dt);
mxAB = add_block('simulink/Math Operations/MinMax', [mdl '/MaxAB'], 'Position', [220 100 250 130]);
set_param(mxAB, 'Function', 'max', 'Inputs', '2', 'OutDataTypeStr', dt);
mnC = add_block('simulink/Math Operations/MinMax', [mdl '/MinMaxAB_C'], 'Position', [300 100 330 130]);
set_param(mnC, 'Function', 'min', 'Inputs', '2', 'OutDataTypeStr', dt);
mdN = add_block('simulink/Math Operations/MinMax', [mdl '/Median'], 'Position', [380 60 410 110]);
set_param(mdN, 'Function', 'max', 'Inputs', '2', 'OutDataTypeStr', dt);

% Pin to [-6.25, 6.25] mm
sat = add_block('simulink/Discontinuities/Saturation', [mdl '/Clamp'], 'Position', [450 70 490 100]);
set_param(sat, 'UpperLimit', '6.25', 'LowerLimit', '-6.25', 'OutDataTypeStr', dt);

outL = add_block('simulink/Sinks/Out1', [mdl '/Level'], 'Position', [530 80 560 94]);
set_param(outL, 'OutDataTypeStr', dt, 'PortDimensions', '1', 'SampleTime', ts);

% Wiring
add_line(mdl, 'Echo/1', 'Delay1/1');
add_line(mdl, 'Delay1/1', 'Delay2/1');
add_line(mdl, 'Echo/1', 'MinAB/1');
add_line(mdl, 'Delay1/1', 'MinAB/2');
add_line(mdl, 'Echo/1', 'MaxAB/1');
add_line(mdl, 'Delay1/1', 'MaxAB/2');
add_line(mdl, 'MaxAB/1', 'MinMaxAB_C/1');
add_line(mdl, 'Delay2/1', 'MinMaxAB_C/2');
add_line(mdl, 'MinAB/1', 'Median/1');
add_line(mdl, 'MinMaxAB_C/1', 'Median/2');
add_line(mdl, 'Median/1', 'Clamp/1');
add_line(mdl, 'Clamp/1', 'Level/1');
end
