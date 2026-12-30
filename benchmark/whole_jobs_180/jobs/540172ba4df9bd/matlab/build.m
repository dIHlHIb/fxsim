function mdl = build()
% BUILD  Isolated gauge spike remover: median of current and two previous Gap samples.
%   Center  = median(Gap(k), Gap(k-1), Gap(k-2)), with zeros before startup.
%   Discard = Gap(k) - Center(k), exact in fixdt(1,11,4).
mdl = 'gap_despike';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
Ts = '0.125';
T16 = 'fixdt(1,10,4)';
T17 = 'fixdt(1,11,4)';

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'StopTime', 'inf');

% Root ports
add_block('simulink/Sources/In1', [mdl '/Gap'], 'Position', [30 60 60 74]);
set_param([mdl '/Gap'], 'OutDataTypeStr', T16, 'SampleTime', Ts, 'PortDimensions', '1');

% Two unit delays for previous raw samples (zero initial conditions)
add_block('simulink/Discrete/Unit Delay', [mdl '/Delay1'], 'Position', [120 120 150 150]);
set_param([mdl '/Delay1'], 'InitialCondition', '0', 'SampleTime', Ts);
add_block('simulink/Discrete/Unit Delay', [mdl '/Delay2'], 'Position', [120 200 150 230]);
set_param([mdl '/Delay2'], 'InitialCondition', '0', 'SampleTime', Ts);

% median(a,b,c) = max( min(a,b), min( max(a,b), c ) ), a=Gap, b=Delay1, c=Delay2
add_block('simulink/Math Operations/MinMax', [mdl '/MinAB'], 'Position', [220 60 260 100]);
set_param([mdl '/MinAB'], 'Function', 'min', 'Inputs', '2');
add_block('simulink/Math Operations/MinMax', [mdl '/MaxAB'], 'Position', [220 130 260 170]);
set_param([mdl '/MaxAB'], 'Function', 'max', 'Inputs', '2');
add_block('simulink/Math Operations/MinMax', [mdl '/MinMaxC'], 'Position', [300 130 340 170]);
set_param([mdl '/MinMaxC'], 'Function', 'min', 'Inputs', '2');
add_block('simulink/Math Operations/MinMax', [mdl '/Median'], 'Position', [380 90 420 130]);
set_param([mdl '/Median'], 'Function', 'max', 'Inputs', '2');

% Center output
add_block('simulink/Sinks/Out1', [mdl '/Center'], 'Position', [480 100 510 114]);
set_param([mdl '/Center'], 'OutDataTypeStr', T16, 'SampleTime', Ts, 'PortDimensions', '1');

% Discard = Gap - Center, exact in 11 bits
add_block('simulink/Math Operations/Sum', [mdl '/Discard_Sum'], 'Position', [480 200 510 230]);
set_param([mdl '/Discard_Sum'], 'Inputs', '+-', 'OutDataTypeStr', T17, ...
    'SaturateOnIntegerOverflow', 'off', 'RndMeth', 'Floor');
add_block('simulink/Sinks/Out1', [mdl '/Discard'], 'Position', [580 200 610 214]);
set_param([mdl '/Discard'], 'OutDataTypeStr', T17, 'SampleTime', Ts, 'PortDimensions', '1');

% Wiring
add_line(mdl, 'Gap/1', 'Delay1/1');
add_line(mdl, 'Delay1/1', 'Delay2/1');
add_line(mdl, 'Gap/1', 'MinAB/1');
add_line(mdl, 'Delay1/1', 'MinAB/2');
add_line(mdl, 'Gap/1', 'MaxAB/1');
add_line(mdl, 'Delay1/1', 'MaxAB/2');
add_line(mdl, 'MaxAB/1', 'MinMaxC/1');
add_line(mdl, 'Delay2/1', 'MinMaxC/2');
add_line(mdl, 'MinAB/1', 'Median/1');
add_line(mdl, 'MinMaxC/1', 'Median/2');
add_line(mdl, 'Median/1', 'Center/1');
add_line(mdl, 'Gap/1', 'Discard_Sum/1');
add_line(mdl, 'Median/1', 'Discard_Sum/2');
add_line(mdl, 'Discard_Sum/1', 'Discard/1');
end
