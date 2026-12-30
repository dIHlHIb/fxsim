function mdl = build()
%BUILD  Bridge strain cleanup model. Returns the name of the loaded model.
%   Three gauge lanes (entry, centre, exit), one sample per tick at 2^-7 s.
%   Stored integers are in units of 2^-5 microstrain (fixdt(1,13,5) etc.).
%   Per lane, with raw history p(k-1), p(k-2) = 0 before tick 0:
%     robust(k) = median(p(k), p(k-1), p(k-2))
%                 = max(min(a,b), min(max(a,b), c)), built from MinMax blocks
%     smooth(k) = round_half_even( (robust(k) + 3*smooth(k-1)) / 4 )
%                 the quarter is exact in a wider type; one Convergent
%                 conversion to fixdt(1,13,5) rounds it once
%     spike(k)  = p(k) - robust(k), in fixdt(1,15,5)
%   The smooth estimate is fed back through a Unit Delay that starts at 0.

mdl = 'bridge_strain_cleanup';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0078125');

Ts  = '0.0078125';
T13 = 'fixdt(1,13,5)';
T15 = 'fixdt(1,15,5)';
T16 = 'fixdt(1,16,5)';

% ---- root ports -----------------------------------------------------------
add_block('simulink/Sources/In1', [mdl '/probe'], 'Port', '1', ...
    'PortDimensions', '3', 'OutDataTypeStr', T13, 'SampleTime', Ts);

% ---- raw history and robust reading ---------------------------------------
add_block('simulink/Discrete/Unit Delay', [mdl '/raw_1'], ...
    'InitialCondition', '0', 'OutDataTypeStr', T13, 'SampleTime', Ts);
add_block('simulink/Discrete/Unit Delay', [mdl '/raw_2'], ...
    'InitialCondition', '0', 'OutDataTypeStr', T13, 'SampleTime', Ts);

add_block('simulink/Math Operations/MinMax', [mdl '/lo'], ...
    'Function', 'min', 'Inputs', '2', 'OutDataTypeStr', T13);
add_block('simulink/Math Operations/MinMax', [mdl '/hi'], ...
    'Function', 'max', 'Inputs', '2', 'OutDataTypeStr', T13);
add_block('simulink/Math Operations/MinMax', [mdl '/hi_lo'], ...
    'Function', 'min', 'Inputs', '2', 'OutDataTypeStr', T13);
add_block('simulink/Math Operations/MinMax', [mdl '/robust'], ...
    'Function', 'max', 'Inputs', '2', 'OutDataTypeStr', T13);

% ---- spike output: raw minus robust, before smoothing ----------------------
add_block('simulink/Math Operations/Add', [mdl '/spike_calc'], ...
    'Inputs', '+-', 'AccumDataTypeStr', T15, 'OutDataTypeStr', T15);
add_block('simulink/Sinks/Out1', [mdl '/spike'], 'Port', '2', ...
    'OutDataTypeStr', T15);

% ---- smoothing: estimate = round((robust + 3*previous) / 4) ----------------
add_block('simulink/Discrete/Unit Delay', [mdl '/smooth_prev'], ...
    'InitialCondition', '0', 'OutDataTypeStr', T13, 'SampleTime', Ts);
add_block('simulink/Math Operations/Gain', [mdl '/times3'], ...
    'Gain', '3', 'ParamDataTypeStr', 'fixdt(1,8,0)', 'OutDataTypeStr', T16, ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Math Operations/Add', [mdl '/combine'], ...
    'Inputs', '++', 'AccumDataTypeStr', T16, 'OutDataTypeStr', T16);
add_block('simulink/Math Operations/Gain', [mdl '/quarter'], ...
    'Gain', '0.25', 'ParamDataTypeStr', 'fixdt(1,8,2)', ...
    'OutDataTypeStr', 'fixdt(1,17,7)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/estimate'], ...
    'OutDataTypeStr', T13, 'RndMeth', 'Convergent', ...
    'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sinks/Out1', [mdl '/smooth'], 'Port', '1', ...
    'OutDataTypeStr', T13);

% ---- wiring ----------------------------------------------------------------
add_line(mdl, 'probe/1', 'raw_1/1');
add_line(mdl, 'raw_1/1', 'raw_2/1');

add_line(mdl, 'probe/1', 'lo/1');
add_line(mdl, 'raw_1/1', 'lo/2');
add_line(mdl, 'probe/1', 'hi/1');
add_line(mdl, 'raw_1/1', 'hi/2');
add_line(mdl, 'hi/1', 'hi_lo/1');
add_line(mdl, 'raw_2/1', 'hi_lo/2');
add_line(mdl, 'lo/1', 'robust/1');
add_line(mdl, 'hi_lo/1', 'robust/2');

add_line(mdl, 'probe/1', 'spike_calc/1');
add_line(mdl, 'robust/1', 'spike_calc/2');
add_line(mdl, 'spike_calc/1', 'spike/1');

add_line(mdl, 'estimate/1', 'smooth_prev/1');
add_line(mdl, 'smooth_prev/1', 'times3/1');
add_line(mdl, 'robust/1', 'combine/1');
add_line(mdl, 'times3/1', 'combine/2');
add_line(mdl, 'combine/1', 'quarter/1');
add_line(mdl, 'quarter/1', 'estimate/1');
add_line(mdl, 'estimate/1', 'smooth/1');
end
