function mdl = build()
%BUILD Builds the vibration platform-motion rejection model in memory.
%   Root ports: In 1 "pickup" fixdt(1,11,5) [3] Ts 1/64 s
%               Out 1 "local"  fixdt(1,10,5) [3] Ts 1/64 s
%
%   Algorithm (integer domain, exact):
%     X   = pickup stored words (units 1/32 mm/s)
%     V   = X1 + 2*X2 + X3                  (support, units 1/128 mm/s)
%     R   = 4*X - V                         (residual, units 1/128 mm/s, exact)
%     S   = R(n) + 2*R(n-1) + R(n-2)        (weighted sum, units 1/128)
%     W   = floor((S + 8)/16)               (mean rounded to 1/32, halves up)
%     out = saturate(W, -512, 511) / 32
%   The residual history is kept in a persistent state of the MATLAB
%   Function block, which starts at zero for each run.

mdl = 'platform_motion_reject';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);

% Solver: fixed-step discrete at the port period, no extra latency
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.015625', 'StopTime', '1');

% Root inport
inB = [mdl '/pickup'];
add_block('simulink/Sources/In1', inB, 'Position', [30 60 60 74]);
set_param(inB, 'OutDataTypeStr', 'fixdt(1,11,5)', 'PortDimensions', '3', ...
    'SampleTime', '0.015625');

% Core computation
fcnB = [mdl '/Local_residual_mean'];
add_block('simulink/User-Defined Functions/MATLAB Function', fcnB, ...
    'Position', [120 45 260 95]);
rt = sfroot;
chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', fcnB);
chart.Script = [ ...
'function y = fcn(x)' newline ...
'persistent r1 r2' newline ...
'if isempty(r1)' newline ...
'    r1 = zeros(3,1);' newline ...
'    r2 = zeros(3,1);' newline ...
'end' newline ...
'X = round(double(x)*32);' newline ...
'V = X(1) + 2*X(2) + X(3);' newline ...
'R = 4*X - V;' newline ...
'S = R + 2*r1 + r2;' newline ...
'W = floor((S + 8)/16);' newline ...
'W = min(max(W, -512), 511);' newline ...
'y = W/32;' newline ...
'r2 = r1;' newline ...
'r1 = R;' newline ...
'end' newline];

% Output conversion to the port type (values are exact multiples of 1/32)
cvB = [mdl '/To_local_type'];
add_block('simulink/Signal Attributes/Data Type Conversion', cvB, ...
    'Position', [300 60 340 74]);
set_param(cvB, 'OutDataTypeStr', 'fixdt(1,10,5)');
set_param(cvB, 'SaturateOnIntegerOverflow', 'on');
set_param(cvB, 'RndMeth', 'Floor');

% Root outport
outB = [mdl '/local'];
add_block('simulink/Sinks/Out1', outB, 'Position', [380 60 410 74]);
set_param(outB, 'OutDataTypeStr', 'fixdt(1,10,5)', 'PortDimensions', '3', ...
    'SampleTime', '0.015625');

add_line(mdl, 'pickup/1', 'Local_residual_mean/1');
add_line(mdl, 'Local_residual_mean/1', 'To_local_type/1');
add_line(mdl, 'To_local_type/1', 'local/1');

