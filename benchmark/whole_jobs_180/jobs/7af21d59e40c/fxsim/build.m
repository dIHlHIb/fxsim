function mdl = build()
% build  Builds the echo-spike rejection model and returns its name. Nothing is saved to disk.
%   Root Inport  echo  : fixdt(1,13,6), scalar, sample time 0.25 s (metres, -12..12)
%   Root Outport draft : fixdt(1,13,6), scalar, sample time 0.25 s
%
%   Per tick, with the current echo e0 and the three previous echoes e1, e2, e3 (zero before tick 0):
%     middle two = (e0+e1+e2+e3) - max(e0..e3) - min(e0..e3)     (one largest and one smallest removed)
%     draft      = (middle two + 1/64) / 2, floored onto the 1/64 m grid
%   Flooring (m + 1/64)/2 onto the grid rounds the exact mean to the nearest 1/64 m, halves toward +inf
%   (this includes negative halves). All values are integers in 1/64 m units inside the model.
mdl = 'echo_spike_gate';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.25');

ECHO = 'fixdt(1,13,6)';
ACC  = 'fixdt(1,16,6)';

% root input
add_block('simulink/Sources/In1', [mdl '/echo'], 'Position', [30 60 60 74]);
set_param([mdl '/echo'], 'SampleTime', '0.25', 'OutDataTypeStr', ECHO, ...
          'PortDimensions', '1');

% echo history: e1 = previous echo, e2 and e3 older (zero initial conditions)
add_block('simulink/Discrete/Unit Delay', [mdl '/d1'], 'Position', [120 110 150 130]);
add_block('simulink/Discrete/Unit Delay', [mdl '/d2'], 'Position', [190 110 220 130]);
add_block('simulink/Discrete/Unit Delay', [mdl '/d3'], 'Position', [260 110 290 130]);
set_param([mdl '/d1'], 'InitialCondition', '0');
set_param([mdl '/d2'], 'InitialCondition', '0');
set_param([mdl '/d3'], 'InitialCondition', '0');

% largest and smallest of the four window values
add_block('simulink/Math Operations/MinMax', [mdl '/mx'], 'Position', [350 40 390 90]);
set_param([mdl '/mx'], 'Function', 'max', 'Inputs', '4', 'InputSameDT', 'off', ...
          'OutDataTypeStr', ECHO, 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/MinMax', [mdl '/mn'], 'Position', [350 150 390 200]);
set_param([mdl '/mn'], 'Function', 'min', 'Inputs', '4', 'InputSameDT', 'off', ...
          'OutDataTypeStr', ECHO, 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');

% sum of the four window values, minus the largest, minus the smallest = middle two
add_block('simulink/Math Operations/Add', [mdl '/s'], 'Position', [440 90 470 150]);
set_param([mdl '/s'], 'Inputs', '++++--', 'InputSameDT', 'off', ...
          'AccumDataTypeStr', ACC, 'OutDataTypeStr', ACC, 'RndMeth', 'Floor', ...
          'SaturateOnIntegerOverflow', 'off');

% add half a grid step (1/64 m) so that the following floor rounds halves upward
add_block('simulink/Sources/Constant', [mdl '/c'], 'Position', [440 200 470 220]);
set_param([mdl '/c'], 'Value', '1/64', 'OutDataTypeStr', ACC, 'SampleTime', 'inf');
add_block('simulink/Math Operations/Add', [mdl '/t'], 'Position', [510 120 540 160]);
set_param([mdl '/t'], 'Inputs', '++', 'InputSameDT', 'off', ...
          'AccumDataTypeStr', ACC, 'OutDataTypeStr', ACC, 'RndMeth', 'Floor', ...
          'SaturateOnIntegerOverflow', 'off');

% halve and floor onto the 1/64 m grid
add_block('simulink/Math Operations/Gain', [mdl '/h'], 'Position', [580 120 620 160]);
set_param([mdl '/h'], 'Gain', '0.5', 'ParamDataTypeStr', 'fixdt(1,16,15)', ...
          'OutDataTypeStr', ECHO, 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');

% root output
add_block('simulink/Sinks/Out1', [mdl '/draft'], 'Position', [660 130 690 144]);
set_param([mdl '/draft'], 'SampleTime', '0.25');

% wiring: echo feeds the first delay and the window
add_line(mdl, 'echo/1', 'd1/1', 'autorouting', 'on');
add_line(mdl, 'd1/1', 'd2/1', 'autorouting', 'on');
add_line(mdl, 'd2/1', 'd3/1', 'autorouting', 'on');
add_line(mdl, 'echo/1', 'mx/1', 'autorouting', 'on');
add_line(mdl, 'd1/1', 'mx/2', 'autorouting', 'on');
add_line(mdl, 'd2/1', 'mx/3', 'autorouting', 'on');
add_line(mdl, 'd3/1', 'mx/4', 'autorouting', 'on');
add_line(mdl, 'echo/1', 'mn/1', 'autorouting', 'on');
add_line(mdl, 'd1/1', 'mn/2', 'autorouting', 'on');
add_line(mdl, 'd2/1', 'mn/3', 'autorouting', 'on');
add_line(mdl, 'd3/1', 'mn/4', 'autorouting', 'on');
add_line(mdl, 'echo/1', 's/1', 'autorouting', 'on');
add_line(mdl, 'd1/1', 's/2', 'autorouting', 'on');
add_line(mdl, 'd2/1', 's/3', 'autorouting', 'on');
add_line(mdl, 'd3/1', 's/4', 'autorouting', 'on');
add_line(mdl, 'mx/1', 's/5', 'autorouting', 'on');
add_line(mdl, 'mn/1', 's/6', 'autorouting', 'on');
add_line(mdl, 's/1', 't/1', 'autorouting', 'on');
add_line(mdl, 'c/1', 't/2', 'autorouting', 'on');
add_line(mdl, 't/1', 'h/1', 'autorouting', 'on');
add_line(mdl, 'h/1', 'draft/1', 'autorouting', 'on');
end
