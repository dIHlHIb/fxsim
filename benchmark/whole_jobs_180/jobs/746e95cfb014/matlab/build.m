function mdlName = build()
% BUILD  Foil gauge spike removal model (one-tick look-ahead clamp).
%   profile[n] = clamp(h[n-1], min(h[n-2],h[n]) - 3/16, max(h[n-2],h[n]) + 3/16)
%   removed[n] = h[n-1] - profile[n]
%   Returns the name of the loaded Simulink model.

mdlName = 'foil_despike';
if bdIsLoaded(mdlName)
    close_system(mdlName, 0);
end
new_system(mdlName);

% Solver: fixed-step discrete, 1 s base period
set_param(mdlName, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '1', 'StopTime', '10');

L = 'simulink/';
pos = @(x, y, w, h) [x, y, x + w, y + h];

% ---- root inports
add_block([L 'Sources/In1'], [mdlName '/height'], 'Position', pos(30, 100, 30, 14));
set_param([mdlName '/height'], 'OutDataTypeStr', 'fixdt(1,11,4)', 'SampleTime', '1');

% convert input to double (exact: multiples of 1/16 in small range)
add_block([L 'Signal Attributes/Data Type Conversion'], [mdlName '/to_dbl_in'], ...
    'Position', pos(80, 100, 40, 14), 'OutDataTypeStr', 'double');

% ---- one-tick history
add_block([L 'Discrete/Unit Delay'], [mdlName '/h_n1'], 'Position', pos(80, 160, 40, 20), ...
    'InitialCondition', '0', 'SampleTime', '1');
add_block([L 'Discrete/Unit Delay'], [mdlName '/h_n2'], 'Position', pos(80, 220, 40, 20), ...
    'InitialCondition', '0', 'SampleTime', '1');

% ---- envelope: lo = min(h2,h0) - 3/16 ; hi = max(h2,h0) + 3/16
add_block([L 'Math Operations/MinMax'], [mdlName '/env_min'], 'Position', pos(170, 220, 40, 30), ...
    'Function', 'min', 'Inputs', '2');
add_block([L 'Math Operations/MinMax'], [mdlName '/env_max'], 'Position', pos(170, 280, 40, 30), ...
    'Function', 'max', 'Inputs', '2');
add_block([L 'Math Operations/Bias'], [mdlName '/lo'], 'Position', pos(240, 220, 40, 20), ...
    'Bias', '-0.1875');
add_block([L 'Math Operations/Bias'], [mdlName '/hi'], 'Position', pos(240, 280, 40, 20), ...
    'Bias', '0.1875');

% ---- closest point of [lo,hi] to h[n-1] : min(max(x,lo),hi)
add_block([L 'Math Operations/MinMax'], [mdlName '/clamp_lo'], 'Position', pos(300, 160, 40, 30), ...
    'Function', 'max', 'Inputs', '2');
add_block([L 'Math Operations/MinMax'], [mdlName '/clamp_hi'], 'Position', pos(360, 160, 40, 30), ...
    'Function', 'min', 'Inputs', '2');

% ---- removed = h[n-1] - profile
add_block([L 'Math Operations/Sum'], [mdlName '/removed_sum'], 'Position', pos(420, 200, 30, 40), ...
    'Inputs', '+-', 'IconShape', 'rectangular');

% ---- output conversions
add_block([L 'Signal Attributes/Data Type Conversion'], [mdlName '/to_profile'], ...
    'Position', pos(420, 100, 40, 14), 'OutDataTypeStr', 'fixdt(1,11,4)', ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block([L 'Signal Attributes/Data Type Conversion'], [mdlName '/to_removed'], ...
    'Position', pos(490, 205, 40, 14), 'OutDataTypeStr', 'fixdt(1,12,4)', ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');

% ---- root outports
add_block([L 'Sinks/Out1'], [mdlName '/profile'], 'Position', pos(500, 100, 30, 14));
set_param([mdlName '/profile'], 'Port', '1', 'OutDataTypeStr', 'fixdt(1,11,4)');
add_block([L 'Sinks/Out1'], [mdlName '/removed'], 'Position', pos(560, 205, 30, 14));
set_param([mdlName '/removed'], 'Port', '2', 'OutDataTypeStr', 'fixdt(1,12,4)');

% ---- wiring
add_line(mdlName, 'height/1', 'to_dbl_in/1');
add_line(mdlName, 'to_dbl_in/1', 'h_n1/1');       % h[n-1] is delayed copy of h[n]
add_line(mdlName, 'h_n1/1', 'h_n2/1');            % h[n-2]
add_line(mdlName, 'h_n2/1', 'env_min/1');
add_line(mdlName, 'to_dbl_in/1', 'env_min/2');    % h[n] (current)
add_line(mdlName, 'h_n2/1', 'env_max/1');
add_line(mdlName, 'to_dbl_in/1', 'env_max/2');
add_line(mdlName, 'env_min/1', 'lo/1');
add_line(mdlName, 'env_max/1', 'hi/1');
add_line(mdlName, 'h_n1/1', 'clamp_lo/1');        % x = h[n-1]
add_line(mdlName, 'lo/1', 'clamp_lo/2');
add_line(mdlName, 'clamp_lo/1', 'clamp_hi/1');
add_line(mdlName, 'hi/1', 'clamp_hi/2');
add_line(mdlName, 'clamp_hi/1', 'to_profile/1');
add_line(mdlName, 'to_profile/1', 'profile/1');
add_line(mdlName, 'h_n1/1', 'removed_sum/1');
add_line(mdlName, 'clamp_hi/1', 'removed_sum/2');
add_line(mdlName, 'removed_sum/1', 'to_removed/1');
add_line(mdlName, 'to_removed/1', 'removed/1');

end
