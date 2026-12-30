function mdl = build()
% Rail deflection logger: trend (smooth) and swing (rapid change) from bend.
%   trend_n = (x_n + 2 x_{n-1} + x_{n-2}) / 4        -> fixdt(1,10,6)
%   swing_n = x_n - x_{n-2}                          -> fixdt(1,10,5)
% Internal arithmetic is exact (sum on 2^-9 grid, quarter gain to 2^-11 grid);
% only the output casts round (nearest), so errors are <= 1/128 and <= 1/64.
mdl = 'rail_logger';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125', 'StartTime', '0', 'SaveOutput', 'off', ...
    'ReturnWorkspaceOutputs', 'on');
set_param(mdl, 'SingleTaskRateTransMsg', 'none');

ud = 'simulink/Discrete/Unit Delay';
sm = 'simulink/Math Operations/Sum';
gn = 'simulink/Math Operations/Gain';
dt = 'simulink/Signal Attributes/Data Type Conversion';
ip = 'simulink/Sources/In1';
op = 'simulink/Sinks/Out1';

% Root ports
add_block(ip, [mdl '/bend'], 'Position', [30 100 60 114]);
set_param([mdl '/bend'], 'OutDataTypeStr', 'fixdt(1,16,9)', ...
    'PortDimensions', '1', 'SampleTime', '0.125');

% Two-deep delay line of bend, zero history
add_block(ud, [mdl '/z1'], 'Position', [120 40 160 70]);
set_param([mdl '/z1'], 'InitialCondition', '0', 'SampleTime', '0.125');
add_block(ud, [mdl '/z2'], 'Position', [120 160 160 190]);
set_param([mdl '/z2'], 'InitialCondition', '0', 'SampleTime', '0.125');

% trend path: x + 2*z1 + z2 (exact), then *0.25 (exact), then round to 2^-6
add_block(sm, [mdl '/sumT'], 'Position', [230 60 260 110]);
set_param([mdl '/sumT'], 'Inputs', '++++', 'IconShape', 'rectangular', ...
    'OutDataTypeStr', 'fixdt(1,20,9)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'off');
add_block(gn, [mdl '/quarter'], 'Position', [300 70 340 100]);
set_param([mdl '/quarter'], 'Gain', '0.25', 'Multiplication', 'Element-wise(K.*u)', ...
    'ParamDataTypeStr', 'fixdt(1,4,2)', 'OutDataTypeStr', 'fixdt(1,20,11)', ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'off');
add_block(dt, [mdl '/roundT'], 'Position', [370 70 410 100]);
set_param([mdl '/roundT'], 'OutDataTypeStr', 'fixdt(1,10,6)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'off');
add_block(op, [mdl '/trend'], 'Position', [450 75 480 95]);
set_param([mdl '/trend'], 'OutDataTypeStr', 'fixdt(1,10,6)', 'PortDimensions', '1', ...
    'SampleTime', '0.125');

% swing path: x - z2 (exact), then round to 2^-5
add_block(sm, [mdl '/sumS'], 'Position', [230 170 260 210]);
set_param([mdl '/sumS'], 'Inputs', '+-', 'IconShape', 'rectangular', ...
    'OutDataTypeStr', 'fixdt(1,17,9)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'off');
add_block(dt, [mdl '/roundS'], 'Position', [300 170 340 200]);
set_param([mdl '/roundS'], 'OutDataTypeStr', 'fixdt(1,10,5)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'off');
add_block(op, [mdl '/swing'], 'Position', [450 175 480 195]);
set_param([mdl '/swing'], 'OutDataTypeStr', 'fixdt(1,10,5)', 'PortDimensions', '1', ...
    'SampleTime', '0.125');

% Wiring
add_line(mdl, 'bend/1', 'z1/1');
add_line(mdl, 'z1/1', 'z2/1');
add_line(mdl, 'bend/1', 'sumT/1');
add_line(mdl, 'z1/1', 'sumT/2');
add_line(mdl, 'z1/1', 'sumT/3');
add_line(mdl, 'z2/1', 'sumT/4');
add_line(mdl, 'sumT/1', 'quarter/1');
add_line(mdl, 'quarter/1', 'roundT/1');
add_line(mdl, 'roundT/1', 'trend/1');
add_line(mdl, 'bend/1', 'sumS/1');
add_line(mdl, 'z2/1', 'sumS/2');
add_line(mdl, 'sumS/1', 'roundS/1');
add_line(mdl, 'roundS/1', 'swing/1');

end
