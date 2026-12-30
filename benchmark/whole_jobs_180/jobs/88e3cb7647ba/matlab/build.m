function mdl = build()
% Bridge strain cleanup: 3-lane median-of-three despike + smoothing.
% Built from standard discrete blocks; all arithmetic is exact except the
% single convergent (round-half-even) conversion of the smoothed estimate.
mdl = 'bridge_strain_cleanup';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0078125', 'StopTime', '10');

Ts  = '0.0078125';
T13 = 'fixdt(1,13,5)';   % probe and smooth
T15 = 'fixdt(1,15,5)';   % spike
TW  = 'fixdt(1,20,7)';   % exact intermediate (two extra fraction bits)
TG  = 'fixdt(1,8,2)';    % exact gain parameter format

% ---- root ports -------------------------------------------------------
add_block('simulink/Sources/In1', [mdl '/probe'], ...
    'PortDimensions', '3', 'OutDataTypeStr', T13, 'SampleTime', Ts);
add_block('simulink/Sinks/Out1', [mdl '/smooth'], ...
    'PortDimensions', '3', 'OutDataTypeStr', T13, 'SampleTime', Ts);
add_block('simulink/Sinks/Out1', [mdl '/spike'], ...
    'PortDimensions', '3', 'OutDataTypeStr', T15, 'SampleTime', Ts);

% ---- raw history: previous two probes, zero before tick zero ----------
add_block('simulink/Discrete/Unit Delay', [mdl '/prevP1'], ...
    'InitialCondition', '0');
add_block('simulink/Discrete/Unit Delay', [mdl '/prevP2'], ...
    'InitialCondition', '0');
add_line(mdl, 'probe/1', 'prevP1/1');
add_line(mdl, 'prevP1/1', 'prevP2/1');

% ---- median of (probe, prevP1, prevP2) per lane -----------------------
% med = max( min(a,b), min(max(a,b), c) )
mk = @(name, fn) add_block('simulink/Math Operations/MinMax', [mdl '/' name], ...
    'Function', fn, 'Inputs', '2', 'OutDataTypeStr', T13);
mk('minAB', 'min');
mk('maxAB', 'max');
mk('minMaxC', 'min');
mk('med', 'max');
add_line(mdl, 'probe/1', 'minAB/1');
add_line(mdl, 'prevP1/1', 'minAB/2');
add_line(mdl, 'probe/1', 'maxAB/1');
add_line(mdl, 'prevP1/1', 'maxAB/2');
add_line(mdl, 'maxAB/1', 'minMaxC/1');
add_line(mdl, 'prevP2/1', 'minMaxC/2');
add_line(mdl, 'minAB/1', 'med/1');
add_line(mdl, 'minMaxC/1', 'med/2');

% ---- spike = raw probe - robust reading -------------------------------
add_block('simulink/Math Operations/Sum', [mdl '/spikeSum'], ...
    'Inputs', '+-', 'OutDataTypeStr', T15, 'AccumDataTypeStr', T15);
add_line(mdl, 'probe/1', 'spikeSum/1');
add_line(mdl, 'med/1', 'spikeSum/2');
add_line(mdl, 'spikeSum/1', 'spike/1');

% ---- smooth = 1/4 med + 3/4 previous smooth (exact), then one convergent round
add_block('simulink/Math Operations/Gain', [mdl '/gMed'], ...
    'Gain', '0.25', 'ParamDataTypeStr', TG, 'OutDataTypeStr', TW);
add_line(mdl, 'med/1', 'gMed/1');

add_block('simulink/Discrete/Unit Delay', [mdl '/prevSmooth'], ...
    'InitialCondition', '0');
add_block('simulink/Math Operations/Gain', [mdl '/gPrev'], ...
    'Gain', '0.25', 'ParamDataTypeStr', TG, 'OutDataTypeStr', TW);
add_line(mdl, 'prevSmooth/1', 'gPrev/1');

% sum = gMed + prev - gPrev  (= 1/4 med + 3/4 prev)
add_block('simulink/Math Operations/Sum', [mdl '/combine'], ...
    'Inputs', '++-', 'OutDataTypeStr', TW, 'AccumDataTypeStr', TW);
add_line(mdl, 'gMed/1', 'combine/1');
add_line(mdl, 'prevSmooth/1', 'combine/2');
add_line(mdl, 'gPrev/1', 'combine/3');

add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/roundOut'], ...
    'OutDataTypeStr', T13, 'RndMeth', 'Convergent', 'DoSatur', 'off');
add_line(mdl, 'combine/1', 'roundOut/1');
add_line(mdl, 'roundOut/1', 'prevSmooth/1');
add_line(mdl, 'roundOut/1', 'smooth/1');
end
