function mdl = build()
% Impact-monitor pickup conditioning.
%   d_n = |wave_n - p_{n-1}|            (departure, ideal)
%   e_n = max(d_n, p_{n-1} - 3/64)      (envelope, ideal)
%   p_n = e_n                           (exact feedback, double internal)
% Outputs are rounded to nearest and saturated to their types:
%   envelope : fixdt(0,9,6)   departure : fixdt(1,10,6)
% Payload: 1*1*9 + 2*1*10 = 29 bits.
Ts  = '0.001953125';
mdl = 'impact_monitor';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'StopTime', '1');

% Root inport: wave
add_block('simulink/Sources/In1', [mdl '/wave']);
set_param([mdl '/wave'], 'OutDataTypeStr', 'fixdt(1,12,8)', ...
    'PortDimensions', '1', 'SampleTime', Ts);

% wave -> double (exact)
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/wave_to_double']);
set_param([mdl '/wave_to_double'], 'OutDataTypeStr', 'double', ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'off', 'SampleTime', Ts);

% Feedback state p (initial 0)
add_block('simulink/Discrete/Unit Delay', [mdl '/p_state']);
set_param([mdl '/p_state'], 'InitialCondition', '0', 'SampleTime', Ts);

% d = v - p
add_block('simulink/Math Operations/Add', [mdl '/minus_p']);
set_param([mdl '/minus_p'], 'Inputs', '+-', 'IconShape', 'round');

% departure magnitude
add_block('simulink/Math Operations/Abs', [mdl '/departure_ideal']);

% p - 3/64
add_block('simulink/Math Operations/Bias', [mdl '/p_minus_3_64']);
set_param([mdl '/p_minus_3_64'], 'Bias', '-3/64');

% e = max(d, p - 3/64)
add_block('simulink/Math Operations/MinMax', [mdl '/envelope_ideal']);
set_param([mdl '/envelope_ideal'], 'Function', 'max', 'Inputs', '2');

% Output conversions (nearest, saturate)
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/env_out_cast']);
set_param([mdl '/env_out_cast'], 'OutDataTypeStr', 'fixdt(0,9,6)', ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on', 'SampleTime', Ts);
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/dep_out_cast']);
set_param([mdl '/dep_out_cast'], 'OutDataTypeStr', 'fixdt(1,10,6)', ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on', 'SampleTime', Ts);

% Root outports in required order
add_block('simulink/Sinks/Out1', [mdl '/envelope']);
set_param([mdl '/envelope'], 'Port', '1', 'OutDataTypeStr', 'fixdt(0,9,6)', ...
    'SampleTime', Ts);
add_block('simulink/Sinks/Out1', [mdl '/departure']);
set_param([mdl '/departure'], 'Port', '2', 'OutDataTypeStr', 'fixdt(1,10,6)', ...
    'SampleTime', Ts);

% Wiring
add_line(mdl, 'wave/1', 'wave_to_double/1');
add_line(mdl, 'wave_to_double/1', 'minus_p/1');
add_line(mdl, 'p_state/1', 'minus_p/2');
add_line(mdl, 'minus_p/1', 'departure_ideal/1');
add_line(mdl, 'p_state/1', 'p_minus_3_64/1');
add_line(mdl, 'departure_ideal/1', 'envelope_ideal/1');
add_line(mdl, 'p_minus_3_64/1', 'envelope_ideal/2');
add_line(mdl, 'envelope_ideal/1', 'p_state/1');
add_line(mdl, 'envelope_ideal/1', 'env_out_cast/1');
add_line(mdl, 'env_out_cast/1', 'envelope/1');
add_line(mdl, 'departure_ideal/1', 'dep_out_cast/1');
add_line(mdl, 'dep_out_cast/1', 'departure/1');
end
